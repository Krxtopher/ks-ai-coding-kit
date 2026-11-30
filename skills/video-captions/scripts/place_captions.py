#!/usr/bin/env python3
"""Choose where each caption phrase goes, so it covers the least busy part of the frame.

"Busy" = edges + motion, measured on a small greyscale copy of the video (via ffmpeg).
Candidates are a centred one- or two-line band at many heights, and a wrapped
column in the left or right margin. A Viterbi pass picks one per phrase and charges
for moving, so captions only jump when it's worth it (moving is cheap across a cut).

make_captions.py calls place(); the CLI is for experimenting:
  place_captions.py caps.json measure.json video.mp4 out.json
      [--position auto|bottom|top|left|right] [--column-width 0.24] [--move-cost 0.6]
"""
import argparse, json, subprocess

GW, GH, FPS = 160, 90, 6
POSITIONS = ("auto", "bottom", "top", "left", "right")


def _gray_frames(video, filt):
    # Filter at 4x the map size so small text still counts as busy, then average down.
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf",
                          f"fps={FPS},scale={GW * 4}:{GH * 4},format=gray{filt},scale={GW}:{GH}:flags=area",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    n = GW * GH
    return [raw[i:i + n] for i in range(0, len(raw) - n + 1, n)]


def scene_cuts(video, threshold=0.25):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", video, "-vf",
                        f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-"],
                       capture_output=True, text=True)
    return [float(x.split(":")[1]) for x in r.stderr.split() if x.startswith("pts_time:")]


def _busy_maps(video):
    g = _gray_frames(video, "")
    e = _gray_frames(video, ",edgedetect=low=0.08:high=0.25")
    maps = []
    for i in range(min(len(g), len(e))):
        prev = g[i - 1] if i else g[i]
        maps.append([min(1.0, 3 * e[i][k] / 255) + 2.0 * min(1.0, abs(g[i][k] - prev[k]) / 40)
                     for k in range(GW * GH)])
    return maps


def _sat(m):
    s = [[0.0] * (GW + 1) for _ in range(GH + 1)]
    for y in range(GH):
        row = 0.0
        for x in range(GW):
            row += m[y * GW + x]
            s[y + 1][x + 1] = s[y][x + 1] + row
    return s


def _box_mean(s, x0, y0, x1, y1):
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(GW, int(x1 + 0.999)), min(GH, int(y1 + 0.999))
    if x1 <= x0 or y1 <= y0:
        return 1e9
    return (s[y1][x1] - s[y0][x1] - s[y1][x0] + s[y0][x0]) / ((x1 - x0) * (y1 - y0))


def _wrap(widths, space, maxw):
    lines, cur, cw = [], [], 0.0
    for i, w in enumerate(widths):
        if w > maxw:
            return None
        add = w if not cur else cw + space + w
        if cur and add > maxw:
            lines.append(cur); cur, cw = [i], w
        else:
            cur.append(i); cw = add
    lines.append(cur)
    return lines


def _line_width(idx, widths, space):
    return sum(widths[i] for i in idx) + space * (len(idx) - 1)


def _candidates(widths, m, W, H, colw, position):
    sp, lh = m["space"], m["lineHeight"]
    margin = 0.05 * H
    out = []
    if position in ("auto", "bottom", "top"):
        lines = _wrap(widths, sp, 0.86 * W)
        if lines and len(lines) <= 2:
            bh = lh * len(lines)
            steps = {"auto": range(23), "top": [0], "bottom": [22]}[position]
            for k in steps:
                out.append(("band", lines, W / 2, margin + bh / 2 + k * (H - 2 * margin - bh) / 22, bh))
    if position in ("auto", "left", "right"):
        lines = _wrap(widths, sp, colw * W)
        if lines and len(lines) <= 4:
            bh = lh * len(lines)
            sides = [s for s in ("left", "right") if position in ("auto", s)]
            for side in sides:
                cx = (0.5 * colw + 0.03) * W if side == "left" else W - (0.5 * colw + 0.03) * W
                for k in (range(15) if position == "auto" else [14]):
                    out.append((side, lines, cx, margin + bh / 2 + k * (H - 2 * margin - bh) / 14, bh))
    if not out:   # phrase too long for the requested spot: fall back to a wrapped band
        lines = _wrap(widths, sp, 0.9 * W) or [list(range(len(widths)))]
        bh = lh * len(lines)
        out.append(("band", lines, W / 2, H - margin - bh / 2, bh))
    return out


def place(phrases, m, video, W, H, position="auto", column_width=0.24, move_cost=0.6, log=print):
    """Return copies of phrases, each with a "layout" for the renderer (caption_page.html).

    phrases and m["widths"] must line up (m comes from `render_captions measure`).
    """
    maps = _busy_maps(video)
    cuts = scene_cuts(video)
    sx, sy = GW / W, GH / H

    table = []
    for p, widths in zip(phrases, m["widths"]):
        f0 = int(p["start"] * FPS)
        fr = maps[f0:max(f0 + 1, int(p["end"] * FPS + 0.999))] or [maps[-1]]
        s = _sat([sum(col) / len(fr) for col in zip(*fr)])
        row = []
        for kind, lines, cx, cy, bh in _candidates(widths, m, W, H, column_width, position):
            bw = max(_line_width(l, widths, m["space"]) for l in lines)
            pad = 0.25 * m["size"]
            c = _box_mean(s, (cx - bw / 2 - pad) * sx, (cy - bh / 2 - pad) * sy,
                          (cx + bw / 2 + pad) * sx, (cy + bh / 2 + pad) * sy)
            c += 0.03 * abs(cy / H - 0.82)     # mild preference for the usual lower third
            if kind != "band":
                c += 0.02                       # and for a single centred line
            row.append((c, kind, lines, cx, cy))
        table.append(row)

    def move(prev, cur, t_prev_end, t_start):
        cut = any(t_prev_end - 0.1 <= c <= t_start + 0.1 for c in cuts)
        d = abs(prev[3] - cur[3]) / W + abs(prev[4] - cur[4]) / H + (0.3 if prev[1] != cur[1] else 0)
        return move_cost * (0.15 if cut else 1.0) * min(d, 1.0) + (0 if d < 1e-6 else 0.01)

    best = [[(c[0], -1) for c in table[0]]]
    for i in range(1, len(table)):
        tp, tc = phrases[i - 1]["end"], phrases[i]["start"]
        row = []
        for cur in table[i]:
            j, v = min(((j, best[i - 1][j][0] + move(prev, cur, tp, tc)) for j, prev in enumerate(table[i - 1])),
                       key=lambda x: x[1])
            row.append((v + cur[0], j))
        best.append(row)
    k = min(range(len(best[-1])), key=lambda j: best[-1][j][0])
    choice = [0] * len(table)
    for i in range(len(table) - 1, -1, -1):
        choice[i] = k; k = best[i][k][1]

    out = []
    lh = m["lineHeight"]
    for p, row, k in zip(phrases, table, choice):
        c, kind, lines, cx, cy = row[k]
        top = cy - lh * len(lines) / 2
        q = dict(p)
        q["layout"] = {"size": m["size"], "lines": [
            {"words": l, "cx": round(cx, 1), "cy": round(top + lh * (n + 0.5), 1)} for n, l in enumerate(lines)]}
        out.append(q)
        if log:
            log(f"{p['start']:6.2f}s  {kind:5} y={cy / H:4.2f} busy={c:.3f}  {' '.join(w['text'] for w in p['words'])}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("caps"); ap.add_argument("measure"); ap.add_argument("video"); ap.add_argument("out")
    ap.add_argument("--position", choices=POSITIONS, default="auto")
    ap.add_argument("--column-width", type=float, default=0.24)
    ap.add_argument("--move-cost", type=float, default=0.6)
    a = ap.parse_args()
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", a.video],
                           capture_output=True, text=True, check=True).stdout.strip().split(",")
    phrases = place(json.load(open(a.caps))["phrases"], json.load(open(a.measure)), a.video,
                    int(probe[0]), int(probe[1]), a.position, a.column_width, a.move_cost)
    json.dump({"phrases": phrases}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
