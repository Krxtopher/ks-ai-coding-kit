#!/usr/bin/env python3
"""
Cold open orchestrator for the narrator-kokoro skill — real-time mixer.

Reads a cold-open.yaml definition from a personality folder and produces a
radio-show-style opening sequence: continuous music playback with smooth volume
ducking interleaved with TTS narration segments.

Architecture (real-time mixing via sounddevice):
    1. Load the music bed into memory as a numpy array
    2. Start an OutputStream that plays the music immediately
    3. In a background thread, load the Kokoro model and synthesize each
       speech segment into a numpy buffer. The mixer callback applies volume
       ducking to the music and overlays the speech, all in real-time.
    4. After all segments play, apply a smooth fade-out and stop.

The model loads while the music intro plays, so the 2-3 second load time is
hidden behind the music instead of delaying it.

Usage:
    python orchestrate_open.py --personality-dir ./personalities/tal-parody \\
        --teaser "So. Today we're looking at a Python file..." \\
        --workspace "my-project" \\
        --agent "Kiro"

Dependencies:
    - kokoro-onnx (local speech synthesis)
    - sounddevice (PortAudio bindings for real-time playback)
    - numpy (array math for mixing and volume ramps)
    - soundfile (decode music files into numpy arrays)
    - pyyaml (cold-open.yaml parsing)
"""

import argparse
import logging
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
import sounddevice as sd
import soundfile as sf
import yaml

import narrator_bus  # same directory; run as a script, so it's on sys.path
import settings
import voices  # same directory

BUS_ENGINE = "kokoro"  # how this narrator is named in the shared speech queue

# ─── Paths ───────────────────────────────────────────────────────────────────

SCRIPT_DIR = Path(__file__).resolve().parent
MODEL_PATH = SCRIPT_DIR / "kokoro-v1.0.onnx"
VOICES_PATH = SCRIPT_DIR / "voices-v1.0.bin"

# ─── Defaults ────────────────────────────────────────────────────────────────

# Mixer output settings
SAMPLE_RATE = 44100
CHANNELS = 2  # Stereo output

logger = logging.getLogger(__name__)


# ─── Audio helpers ───────────────────────────────────────────────────────────


def to_mix_format(audio: np.ndarray, sr: int) -> np.ndarray:
    """Convert audio to float32 stereo at the mixer's sample rate."""
    audio = audio.astype(np.float32, copy=False)
    if audio.ndim == 1:
        audio = np.column_stack([audio, audio])
    if sr != SAMPLE_RATE:
        n_samples = int(len(audio) * SAMPLE_RATE / sr)
        indices = np.linspace(0, len(audio) - 1, n_samples).astype(int)
        audio = audio[indices]
    return audio


# ─── Real-time mixer ────────────────────────────────────────────────────────


class RealtimeMixer:
    """Multi-track audio mixer using sounddevice OutputStream.

    Plays a music bed continuously while allowing speech tracks to be
    overlaid with smooth volume ducking on the music channel.

    Volume transitions use linear ramps computed per-sample for maximum
    smoothness.
    """

    def __init__(
        self,
        music_data: np.ndarray,
        music_volume: float = 0.8,
        ramp_duration: float = 0.4,
        loop: bool = True,
    ):
        self.music_data = music_data
        self.music_volume = music_volume
        self.ramp_duration = ramp_duration
        self.ramp_samples = int(ramp_duration * SAMPLE_RATE)
        self.loop = loop

        # Playback position in the music track
        self.music_pos = 0

        # Current music gain (starts at music_volume)
        self.current_gain = music_volume

        # Target gain for ramps
        self.target_gain = music_volume

        # Samples remaining in the current ramp (0 = no ramp active)
        self.ramp_remaining = 0

        # Gain step per sample during a ramp
        self.gain_step = 0.0

        # Speech overlay buffer and position
        self.speech_data: np.ndarray | None = None
        self.speech_pos = 0

        # Whether we're done (all segments played, fade complete)
        self.finished = False

        # Lock for thread-safe access to speech buffer
        self._lock = threading.Lock()

        # Event to signal that speech has finished playing
        self._speech_done = threading.Event()
        self._speech_done.set()  # Initially no speech playing

        # Fade-out state
        self._fading = False

    def _start_ramp(self, target: float) -> None:
        """Begin a gain ramp toward the target volume."""
        if self.ramp_samples == 0:
            self.current_gain = target
            self.target_gain = target
            self.ramp_remaining = 0
            return

        self.target_gain = target
        self.ramp_remaining = self.ramp_samples
        self.gain_step = (target - self.current_gain) / self.ramp_samples

    def duck(self, duck_volume: float) -> None:
        """Duck the music to the specified volume."""
        with self._lock:
            self._start_ramp(duck_volume)

    def unduck(self) -> None:
        """Restore music to full volume."""
        with self._lock:
            self._start_ramp(self.music_volume)

    def fade_out(self, duration: float) -> None:
        """Begin a fade-out to silence over the given duration."""
        with self._lock:
            self._fading = True
            self.ramp_remaining = int(duration * SAMPLE_RATE)
            self.target_gain = 0.0
            if self.ramp_remaining > 0:
                self.gain_step = (0.0 - self.current_gain) / self.ramp_remaining
            else:
                self.current_gain = 0.0

    def set_speech(self, audio_data: np.ndarray) -> None:
        """Load a speech clip for overlay. Resets playback position."""
        with self._lock:
            self.speech_data = audio_data
            self.speech_pos = 0
            self._speech_done.clear()

    def wait_speech_done(self, timeout: float = 60.0) -> bool:
        """Block until current speech clip finishes playing."""
        return self._speech_done.wait(timeout=timeout)

    def callback(self, outdata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
        """sounddevice OutputStream callback — mixes music + speech in real-time."""
        if status:
            logger.debug("Stream status: %s", status)

        with self._lock:
            # ── Music track ──────────────────────────────────────────
            music_end = self.music_pos + frames
            if music_end <= len(self.music_data):
                music_chunk = self.music_data[self.music_pos:music_end].copy()
            elif self.loop:
                # Loop the music if we reach the end
                remaining = len(self.music_data) - self.music_pos
                music_chunk = np.zeros((frames, CHANNELS), dtype=np.float32)
                if remaining > 0:
                    music_chunk[:remaining] = self.music_data[self.music_pos:]
                # Wrap around
                wrapped = frames - remaining
                if wrapped > 0 and len(self.music_data) > 0:
                    wrap_end = min(wrapped, len(self.music_data))
                    music_chunk[remaining:remaining + wrap_end] = self.music_data[:wrap_end]
                music_end = wrapped
            else:
                # No looping — play remaining samples then silence
                remaining = max(0, len(self.music_data) - self.music_pos)
                music_chunk = np.zeros((frames, CHANNELS), dtype=np.float32)
                if remaining > 0:
                    music_chunk[:remaining] = self.music_data[self.music_pos:self.music_pos + remaining]
                music_end = self.music_pos + frames

            self.music_pos = music_end if music_end <= len(self.music_data) else (music_end % max(len(self.music_data), 1) if self.loop else music_end)

            # ── Apply gain envelope to music ─────────────────────────
            if self.ramp_remaining > 0:
                ramp_frames = min(frames, self.ramp_remaining)

                gain_start = self.current_gain
                gain_end = self.current_gain + self.gain_step * ramp_frames
                gain_ramp = np.linspace(gain_start, gain_end, ramp_frames, dtype=np.float32)

                music_chunk[:ramp_frames] *= gain_ramp[:, np.newaxis]

                if ramp_frames < frames:
                    music_chunk[ramp_frames:] *= self.target_gain

                self.current_gain = gain_end
                self.ramp_remaining -= ramp_frames

                if self.ramp_remaining <= 0:
                    self.current_gain = self.target_gain
                    self.ramp_remaining = 0
                    if self._fading and self.target_gain == 0.0:
                        self.finished = True
            else:
                music_chunk *= self.current_gain

            # ── Speech overlay ───────────────────────────────────────
            if self.speech_data is not None and self.speech_pos < len(self.speech_data):
                speech_end = min(self.speech_pos + frames, len(self.speech_data))
                speech_frames = speech_end - self.speech_pos
                speech_chunk = self.speech_data[self.speech_pos:speech_end]

                music_chunk[:speech_frames] += speech_chunk

                self.speech_pos = speech_end

                if self.speech_pos >= len(self.speech_data):
                    self.speech_data = None
                    self.speech_pos = 0
                    self._speech_done.set()

            # ── Clip to prevent distortion ───────────────────────────
            np.clip(music_chunk, -1.0, 1.0, out=music_chunk)

            outdata[:] = music_chunk


# ─── Background TTS ──────────────────────────────────────────────────────────


class TtsFuture:
    """A speech clip that a background worker fills in. Call .result() to wait for it."""

    def __init__(self, text: str):
        self.text = text
        self._result: np.ndarray | None = None
        self._done = threading.Event()

    def set(self, audio: np.ndarray | None) -> None:
        self._result = audio
        self._done.set()

    def result(self, timeout: float = 30.0) -> np.ndarray | None:
        """Block until synthesis completes. Returns audio array or None."""
        self._done.wait(timeout=timeout)
        return self._result


def start_tts_worker(futures: list[TtsFuture], voice: str, speed: float) -> None:
    """Load Kokoro once, then synthesize every clip in order on one thread.

    Kokoro runs on the CPU, so parallel requests wouldn't finish any sooner.
    Synthesizing in segment order means the first clip is ready first.
    """

    def work() -> None:
        try:
            from kokoro_onnx import Kokoro  # slow import, kept off the music's critical path

            kokoro = Kokoro(str(MODEL_PATH), str(VOICES_PATH))
        except Exception as e:
            print(f"Error: Could not load the Kokoro model: {e}", file=sys.stderr)
            for future in futures:
                future.set(None)
            return

        lang = settings.lang_for_voice(voice)
        gain = np.float32(10 ** (voices.gain_for_id(voice) / 20))  # evens out loudness across voices
        for future in futures:
            try:
                samples, sr = kokoro.create(future.text, voice=voice, speed=speed, lang=lang)
                if gain != 1:
                    samples = np.clip(samples * gain, -1.0, 1.0)
                future.set(to_mix_format(samples, sr))
            except Exception as e:
                print(f"Error: Kokoro synthesis failed: {e}", file=sys.stderr)
                future.set(None)

    threading.Thread(target=work, daemon=True).start()


# ─── Orchestration engine ───────────────────────────────────────────────────


def run_cold_open(
    config_path: Path,
    teaser: str,
    workspace: str,
    agent: str,
    voice: str,
    speed: float,
) -> None:
    """Execute the cold open sequence with real-time mixing.

    Music starts playing immediately. Speech is synthesized in the background
    during the preceding music-only segments, so the audio is ready (or nearly
    ready) by the time it's needed. Ducking and speech start together, with no
    dead air between the volume dip and the voice.
    """
    cold_open = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    personality_dir = config_path.parent

    music_file = personality_dir / cold_open["music"]
    if not music_file.exists():
        print(f"Error: Music file not found: {music_file}", file=sys.stderr)
        sys.exit(1)

    music_volume = cold_open.get("music_volume", 0.8)
    loop = cold_open.get("loop", True)
    segments = cold_open.get("segments", [])

    # Template variables for speech text
    template_vars = {
        "teaser": teaser,
        "workspace": workspace,
        "agent": agent,
    }

    # ── Load music into memory ───────────────────────────────────────────
    try:
        music_data, sr = sf.read(str(music_file), dtype="float32")
    except Exception as e:
        print(f"Error: Could not load music file: {e}", file=sys.stderr)
        sys.exit(1)
    music_data = to_mix_format(music_data, sr)

    tts_futures: dict[int, TtsFuture] = {
        i: TtsFuture(segment.get("text", "").format(**template_vars))
        for i, segment in enumerate(segments)
        if segment["type"] == "speech"
    }

    # ── Initialize the mixer ─────────────────────────────────────────────
    mixer = RealtimeMixer(
        music_data=music_data,
        music_volume=music_volume,
        ramp_duration=0.4,
        loop=loop,
    )

    # ── Start the audio stream — music plays immediately ─────────────────
    stream = sd.OutputStream(
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype="float32",
        callback=mixer.callback,
        blocksize=1024,
    )
    stream.start()

    # Start synthesis only after the music is already playing
    start_tts_worker(list(tts_futures.values()), voice, speed)

    try:
        # ── Walk through segments ────────────────────────────────────
        for i, segment in enumerate(segments):
            if mixer.finished:
                break

            seg_type = segment["type"]

            if seg_type == "music-only":
                # Let the music play at full volume while speech synthesizes
                duration = segment.get("duration", 2.0)
                time.sleep(duration)

            elif seg_type == "speech":
                duck_vol = segment.get("duck_volume", 0.15)

                future = tts_futures.get(i)
                if future is None:
                    continue

                tts_audio = future.result(timeout=30.0)
                if tts_audio is None:
                    # Synthesis failed — skip this segment
                    continue

                # Duck and start speech simultaneously — no gap
                mixer.duck(duck_vol)
                mixer.set_speech(tts_audio)

                # Wait for speech to finish playing
                mixer.wait_speech_done(timeout=60.0)

                # Small breath after speech ends
                time.sleep(0.15)

                # Unduck the music
                mixer.unduck()
                time.sleep(mixer.ramp_duration)

            elif seg_type == "fade-out":
                duration = segment.get("duration", 2.5)
                mixer.fade_out(duration)
                time.sleep(duration + 0.1)

        # ── Ensure we fade out if not already ────────────────────────
        if not mixer.finished:
            mixer.fade_out(0.5)
            time.sleep(0.6)

    finally:
        stream.stop()
        stream.close()


# ─── CLI ─────────────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Orchestrate a cold open sequence with music and TTS narration (real-time mixer, Kokoro)."
    )
    parser.add_argument(
        "--personality-dir",
        type=Path,
        required=True,
        help="Path to the personality directory containing cold-open.yaml and music file",
    )
    parser.add_argument(
        "--teaser",
        required=True,
        help="AI-generated teaser text for the {teaser} placeholder",
    )
    parser.add_argument(
        "--workspace",
        default="workspace",
        help="Workspace directory name for the {workspace} placeholder",
    )
    parser.add_argument(
        "--agent",
        default="Kiro",
        help="AI assistant name for the {agent} placeholder",
    )
    parser.add_argument(
        "--background", "-b",
        action="store_true",
        help="Run in a detached process — script returns immediately, cold open plays asynchronously",
    )
    parser.add_argument("--session", default=None, help="This narrator's session id (from startup.py)")
    parser.add_argument(
        "--name",
        default=None,
        help='How this narrator is named mid-sentence, e.g. "the docs agent". When a different narrator spoke last, the teaser starts with an introduction',
    )
    # Internal: the queue entry a detached --background child plays.
    parser.add_argument("--bus-entry", help=argparse.SUPPRESS)
    args = parser.parse_args()

    # ── Locate cold-open.yaml ────────────────────────────────────────────
    config_path = args.personality_dir / "cold-open.yaml"
    if not config_path.exists():
        # No cold open defined — silent no-op
        return

    # ── Run ──────────────────────────────────────────────────────────────
    # Join the shared speech queue first, so the cold open waits for any
    # narrator that's already talking and nobody talks over the music.
    entry_id = args.bus_entry or narrator_bus.enqueue(args.session, args.name, BUS_ENGINE, final=True)

    if args.background:
        # Spawn a detached child process instead of forking. os.fork() after
        # threads are created (sounddevice, onnxruntime) causes deadlocks on
        # Python 3.12+ / macOS. Re-invoke the same script without --background.
        import subprocess

        cmd = [
            sys.executable, __file__,
            "--personality-dir", str(args.personality_dir),
            "--teaser", args.teaser,
            "--workspace", args.workspace,
            "--agent", args.agent,
            "--bus-entry", entry_id,  # may be narrator_bus.UNQUEUED
        ]
        if args.session:
            cmd += ["--session", args.session]  # so the child speaks in the session's voice
        child = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        narrator_bus.hand_off(entry_id, child.pid)
        return

    voice, speed = settings.resolve(settings.load_config(), session=args.session)
    with narrator_bus.turn(entry_id) as turn:
        if not turn.skip:
            run_cold_open(config_path, turn.prefix(args.teaser), args.workspace, args.agent, voice, speed)


if __name__ == "__main__":
    main()
