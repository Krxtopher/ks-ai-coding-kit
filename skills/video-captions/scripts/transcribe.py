#!/usr/bin/env python3
"""Get word-level timings for a video's speech with Amazon Transcribe (batch).

Extracts the audio (mono 16 kHz FLAC), uploads it to S3, runs a transcription
job, downloads the JSON and, unless --keep-s3, deletes the objects it uploaded.
Uses the AWS CLI, so any profile it can use works (SSO, credential_process, ...).

Usage:
  transcribe.py VIDEO --bucket NAME [--create-bucket] [--profile P] [--region R]
      [--language en-US] [--out VIDEO.transcript.json] [--keep-s3]

Cost: Transcribe bills per second of audio (see current pricing); S3 use is tiny.
"""
import argparse, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path


def die(msg):
    sys.exit(f"transcribe: {msg}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--bucket", required=True, help="S3 bucket for the audio and the job output")
    ap.add_argument("--create-bucket", action="store_true",
                    help="create the bucket if missing (private, public access blocked)")
    ap.add_argument("--profile"); ap.add_argument("--region")
    ap.add_argument("--language", default="en-US", help="Transcribe language code (default en-US)")
    ap.add_argument("--out", help="output JSON path (default: VIDEO.transcript.json next to the video)")
    ap.add_argument("--keep-s3", action="store_true", help="leave the uploaded audio and job JSON in S3")
    a = ap.parse_args()

    for tool in ("aws", "ffmpeg"):
        if not shutil.which(tool):
            die(f"{tool} not found")
    video = Path(a.video).resolve()
    if not video.exists():
        die(f"video not found: {video}")
    out = Path(a.out) if a.out else video.with_suffix(".transcript.json")

    base = ["aws"] + (["--profile", a.profile] if a.profile else []) + (["--region", a.region] if a.region else [])

    def aws(*args, capture=True, check=True):
        r = subprocess.run(base + list(args), capture_output=capture, text=True)
        if check and r.returncode:
            die(f"aws {' '.join(args[:2])} failed:\n{r.stderr.strip()}")
        return r

    region = a.region or aws("configure", "get", "region", check=False).stdout.strip() or "us-east-1"

    if aws("s3api", "head-bucket", "--bucket", a.bucket, check=False).returncode:
        if not a.create_bucket:
            die(f"bucket {a.bucket} not found or not accessible (pass --create-bucket to create it)")
        cfg = [] if region == "us-east-1" else ["--create-bucket-configuration", f"LocationConstraint={region}"]
        aws("s3api", "create-bucket", "--bucket", a.bucket, *cfg)
        aws("s3api", "put-public-access-block", "--bucket", a.bucket, "--public-access-block-configuration",
            "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true")
        print(f"Created private bucket s3://{a.bucket} in {region}", file=sys.stderr)

    job = f"captions-{''.join(c if c.isalnum() else '-' for c in video.stem)[:60]}-{int(time.time())}"
    prefix = f"video-captions/{job}/"
    with tempfile.TemporaryDirectory() as td:
        audio = Path(td) / "audio.flac"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                            "-c:a", "flac", str(audio)], capture_output=True, text=True)
        if r.returncode:
            die(f"could not extract audio (does the video have a sound track?):\n{r.stderr.strip()}")
        aws("s3", "cp", str(audio), f"s3://{a.bucket}/{prefix}audio.flac", "--only-show-errors")

    aws("transcribe", "start-transcription-job", "--transcription-job-name", job,
        "--language-code", a.language, "--media", f"MediaFileUri=s3://{a.bucket}/{prefix}audio.flac",
        "--media-format", "flac", "--output-bucket-name", a.bucket, "--output-key", prefix)
    print(f"Started Transcribe job {job}", file=sys.stderr)
    while True:
        st = json.loads(aws("transcribe", "get-transcription-job", "--transcription-job-name", job).stdout)
        status = st["TranscriptionJob"]["TranscriptionJobStatus"]
        if status == "COMPLETED":
            break
        if status == "FAILED":
            die(f"job failed: {st['TranscriptionJob'].get('FailureReason')}")
        time.sleep(5)

    aws("s3", "cp", f"s3://{a.bucket}/{prefix}{job}.json", str(out), "--only-show-errors")
    if not a.keep_s3:
        aws("s3", "rm", f"s3://{a.bucket}/{prefix}", "--recursive", "--only-show-errors")
    text = json.load(open(out))["results"]["transcripts"][0]["transcript"]
    print(text)
    print(f"\nSaved {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
