# narrator-kokoro: missing model files after install

**Date:** 2026-11-09
**Skill source:** `~/Git/GitHub/ks-ai-coding-kit/skills/narrator-kokoro`
**Installed to:** `qualtrics-quota/.agents/skills/narrator-kokoro`. `.kiro/skills/narrator-kokoro` is a symlink to it.
**Installed by:** `npx skills`, local source. See `skills-lock.json`.

## What happened

1. `preflight.py` found `kokoro-onnx` missing and tried to install it. That failed:
   ```
   .venv/bin/python: No module named pip
   ```
   The workspace venv was created by `uv`, and uv venvs don't include `pip`. Installing with `uv pip install --python .venv/bin/python kokoro-onnx` worked.
2. `preflight.py` then reported `All dependencies satisfied.`
3. The first `speak.py` call failed with only this message:
   ```
   Error: Could not start TTS daemon
   ```
4. The real cause was that `scripts/kokoro-v1.0.onnx` and `scripts/voices-v1.0.bin` didn't exist.

## Root cause

The source repo's `.gitignore` excludes the model files:

```
.gitignore:43:*.onnx
.gitignore:44:voices-*.bin
```

The files were never committed (`git log` has no history for them). They also aren't in the source working directory, so the installer had nothing to copy. REFERENCE.md still says the skill "ships with" them.

## Things that made it hard to diagnose

- **Preflight checks only Python imports.** It passes even when the model files are missing.
- **The daemon's error is discarded.** `tts_daemon.py` prints `Error: Model not found at ...` and exits, but `speak.py` starts it with `stdout/stderr=subprocess.DEVNULL`. The user only sees a generic timeout message.
- **Preflight assumes `pip`.** It runs `sys.executable -m pip install`, which fails in uv-created venvs.

## Workaround applied

Downloaded both files from the official kokoro-onnx release into `scripts/`:
https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0

| File | Size | SHA-256 |
|---|---|---|
| `kokoro-v1.0.onnx` | 310 MB | `7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5` |
| `voices-v1.0.bin` | 27 MB | `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d` |

After that, speech worked.

## Possible fixes

### Getting the model files to users

**A. Download on first use in `preflight.py` (recommended).** Fetch pinned release URLs, check SHA-256, and fail loudly if either step fails.
- Pros: the repo stays small, the current `.gitignore` stays as is, and it works with any installer.
- Cons: the first run needs network access and downloads about 100–340 MB, depending on which model is used.

**B. Store the files in a shared cache instead of the skill folder.** For example, use `~/.cache/narrator-kokoro/`, with an env var override such as `KOKORO_MODEL_DIR`. This pairs well with A.
- Pros: one download covers every workspace. Today each workspace install would need its own 337 MB copy.
- Cons: the files live outside the skill, so uninstalling the skill leaves them behind.

**C. Commit the files with Git LFS.**
- Pros: the files are versioned alongside the code.
- Cons: everyone needs LFS installed. It's unclear whether `npx skills` copies the real LFS content or just the pointer files, so this would need testing. Each install still gets a full copy.

**D. Commit the files directly.** Not viable for the fp32 model, because GitHub rejects files over 100 MB. The int8 model (about 88 MB) would fit but would bloat the repo history.

**E. Document a manual download step in REFERENCE.md.** This is the smallest change, but users will miss it. That's essentially what happened here.

### Choosing the model variant

REFERENCE.md says `kokoro-v1.0.onnx` is about 80 MB. The release file with that name is the 310 MB fp32 model. The release also has `kokoro-v1.0.fp16.onnx` and `kokoro-v1.0.int8.onnx`. The ~80 MB figure probably refers to the int8 file. Decide which one to use and make `MODEL_PATH` in `tts_daemon.py`, the download step, and the docs agree. int8 would cut the download and memory use, but its voice quality should be checked first.

The docs list `voices-v1.0.bin` as about 15 MB. The actual file is 27 MB.

### Better errors

- **Check the model files in `preflight.py`** and exit non-zero with the expected paths when they're missing (or download them, under option A).
- **Show the daemon's startup errors.** Write daemon stderr to a log file such as `/tmp/kiro-tts-daemon-<UID>.log` instead of `DEVNULL`, and include its last lines in the `Could not start TTS daemon` message. A cheaper alternative is to check that the model files exist in `speak.py` before starting the daemon.

### Installing dependencies

In `preflight.py`, if `sys.executable -m pip` isn't available, fall back to `uv pip install --python sys.executable -r requirements.txt`. If neither works, print the exact command for the user to run.

## Related

`narrator-polly`'s `preflight.py` has the same `pip` problem. It failed the same way earlier in this session.
