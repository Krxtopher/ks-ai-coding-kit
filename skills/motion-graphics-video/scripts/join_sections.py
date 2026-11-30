#!/usr/bin/env python3
"""Join section videos without re-encoding, and lay one continuous soundtrack over them.

  python3 join_sections.py out.mp4 section1.mp4 section2.mp4 ... [--audio soundtrack.wav] [--end 41.5]

Sections must share codec settings, size and frame rate (encode them with the same arguments).
Their own audio is ignored when --audio is given; otherwise the sections' audio is joined as is
(which can click at boundaries, so prefer one soundtrack). The video's start time is reset to 0,
because the concat demuxer otherwise keeps the first file's encoder delay as an offset.
"""
import argparse, os, subprocess, tempfile


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('sections', nargs='+')
    ap.add_argument('--audio', help='one soundtrack for the whole video')
    ap.add_argument('--end', type=float, help='cut the result at this many seconds')
    a = ap.parse_args()
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as f:
        for s in a.sections:
            f.write(f"file '{os.path.abspath(s)}'\n")
        lst = f.name
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst]
    if a.audio:
        cmd += ['-i', a.audio, '-map', '0:v', '-map', '1:a']
    else:
        cmd += ['-map', '0']
    cmd += ['-c:v', 'copy', '-bsf:v', 'setts=pts=PTS-STARTPTS:dts=DTS-STARTPTS',
            '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart']
    if a.end:
        cmd += ['-t', str(a.end)]
    subprocess.run(cmd + [a.out], check=True)
    os.unlink(lst)
    print(a.out)


if __name__ == '__main__':
    main()
