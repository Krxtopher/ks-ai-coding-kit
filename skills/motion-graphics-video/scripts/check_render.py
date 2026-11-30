#!/usr/bin/env python3
"""Look at and measure a render. Standard library + ffmpeg only.

  python3 check_render.py sheet  VIDEO OUT.jpg --times 1 2.5 4 [--width 480] [--cols 4]
      one frame per time, tiled (a contact sheet)
  python3 check_render.py strip  VIDEO OUT.jpg --start 3.0 --end 3.5 [--fps 60] [--crop W:H:X:Y] [--width 240]
      every frame across a motion, in a row (crop first to look at one element)
  python3 check_render.py crop   VIDEO OUT.png --time 5 --crop W:H:X:Y
      one full-resolution crop, for edges, corners, outlines and text
  python3 check_render.py motion VIDEO --start 3.0 --end 4.0 [--crop W:H:X:Y] [--threshold 0.02]
      which frames changed from the previous one. During an animation every frame should change;
      once something has settled, nothing should. Prints unchanged frames and the last change.
"""
import argparse, subprocess, sys


def ff(args):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], capture_output=True)
    if r.returncode:
        sys.exit(r.stderr.decode()[-2000:])
    return r.stdout


def sheet(a):
    ins, chains = [], []
    for i, t in enumerate(a.times):
        ins += ['-ss', str(t), '-i', a.video]
        chains.append(f"[{i}]scale={a.width}:-2,setsar=1[s{i}]")
    n = len(a.times); cols = min(a.cols, n); rows = -(-n // cols)
    layout = '|'.join(f"{'+'.join(['w0'] * (i % cols)) or '0'}_{'+'.join(['h0'] * (i // cols)) or '0'}" for i in range(n))
    graph = ';'.join(chains) + ';' + ''.join(f"[s{i}]" for i in range(n)) + \
        (f"xstack=inputs={n}:layout={layout}:fill=black" if n > 1 else 'null')
    ff([*ins, '-filter_complex', graph, '-frames:v', '1', a.out])
    print(a.out)


def strip(a):
    crop = f"crop={a.crop}," if a.crop else ''
    n = max(1, round((a.end - a.start) * a.fps))
    ff(['-ss', str(a.start), '-t', str(a.end - a.start), '-i', a.video, '-vf',
        f"fps={a.fps},{crop}scale={a.width}:-2,tile={n}x1", '-frames:v', '1', a.out])
    print(f"{a.out} ({n} frames)")


def crop(a):
    ff(['-ss', str(a.time), '-i', a.video, '-frames:v', '1', '-vf', f"crop={a.crop}", a.out])
    print(a.out)


def motion(a):
    W, H = 160, 90
    crop = f"crop={a.crop}," if a.crop else ''
    raw = ff(['-ss', str(a.start), '-t', str(a.end - a.start), '-i', a.video, '-vf',
              f"{crop}scale={W}:{H},format=gray", '-f', 'rawvideo', '-'])
    n = W * H
    frames = [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]
    rate = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=r_frame_rate',
                           '-of', 'csv=p=0', a.video], capture_output=True, text=True).stdout.strip()
    num, _, den = rate.partition('/')
    fps = float(num) / float(den or 1)
    unchanged, last_change = [], None
    for i in range(1, len(frames)):
        d = sum(abs(x - y) for x, y in zip(frames[i], frames[i - 1])) / n
        t = a.start + i / fps
        if d < a.threshold:
            unchanged.append(round(t, 3))
        else:
            last_change = round(t, 3)
    print(f"{len(frames) - 1} frame steps from {a.start}s to {a.end}s at {fps:g} fps")
    print(f"unchanged: {len(unchanged)} {unchanged if len(unchanged) <= 40 else unchanged[:40] + ['...']}")
    print(f"last change at: {last_change}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('sheet'); p.add_argument('video'); p.add_argument('out')
    p.add_argument('--times', type=float, nargs='+', required=True); p.add_argument('--width', type=int, default=480)
    p.add_argument('--cols', type=int, default=4); p.set_defaults(f=sheet)
    p = sub.add_parser('strip'); p.add_argument('video'); p.add_argument('out')
    p.add_argument('--start', type=float, required=True); p.add_argument('--end', type=float, required=True)
    p.add_argument('--fps', type=float, default=60); p.add_argument('--crop'); p.add_argument('--width', type=int, default=240)
    p.set_defaults(f=strip)
    p = sub.add_parser('crop'); p.add_argument('video'); p.add_argument('out')
    p.add_argument('--time', type=float, required=True); p.add_argument('--crop', required=True); p.set_defaults(f=crop)
    p = sub.add_parser('motion'); p.add_argument('video')
    p.add_argument('--start', type=float, required=True); p.add_argument('--end', type=float, required=True)
    p.add_argument('--crop'); p.add_argument('--threshold', type=float, default=0.02); p.set_defaults(f=motion)
    a = ap.parse_args(); a.f(a)


if __name__ == '__main__':
    main()
