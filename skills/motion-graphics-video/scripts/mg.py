#!/usr/bin/env python3
"""Small helpers for building video sections as ffmpeg filter graphs. Standard library only.

Import it from a section script (sys.path.insert(0, '<skill>/scripts'); import mg), or copy the
functions you need. Nothing here decides how anything looks: sizes, radii, curves and colours are
always arguments.

    probe(path)                         -> dict: width, height, fps, duration, has_audio, color tags
    rounded_mask(w, h, radius, out)     -> PNG: antialiased rounded rectangle (white on black)
    soft_shadow(mask, pad, blur, opacity, out) -> PNG: RGBA shadow, pad px larger than the mask on each side
    spring_expr(tau, start=0.9, hz=3, damping=0.6, settle_size=None) -> ffmpeg expression for start -> 1
    ease_expr(t, t0, dur, kind='in', power=2) -> ffmpeg expression for 0 -> 1
    even(n)                             -> n rounded up to an even number
    BT709_OUT                           -> filter chain to end a graph with: RGB -> BT.709 YUV, fully tagged
    encode_args(crf=16, preset='medium') -> H.264 + BT.709 tags + AAC
    run(cmd)                            -> runs ffmpeg, raises with the tail of stderr on failure
"""
import json, math, subprocess


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed:\n{r.stderr[-3000:]}")
    return r.stdout


def probe(path):
    j = json.loads(run(['ffprobe', '-v', 'error', '-show_entries',
                        'stream=codec_type,width,height,r_frame_rate,color_space,color_primaries,color_transfer'
                        ':format=duration', '-of', 'json', path]))
    v = next((s for s in j['streams'] if s.get('codec_type') == 'video'), {})
    num, den = (v.get('r_frame_rate') or '0/1').split('/')
    return dict(width=v.get('width'), height=v.get('height'),
                fps=float(num) / float(den or 1) if float(den or 1) else 0.0,
                duration=float(j.get('format', {}).get('duration') or 0),
                has_audio=any(s.get('codec_type') == 'audio' for s in j['streams']),
                color=dict(space=v.get('color_space'), primaries=v.get('color_primaries'), transfer=v.get('color_transfer')))


def even(n):
    n = int(math.ceil(n))
    return n + n % 2


def rounded_mask(w, h, radius, out):
    """Antialiased rounded-rectangle mask (grey PNG) from a signed-distance expression."""
    r = radius
    sdf = f"hypot(max(abs(X-{w}/2+0.5)-{w / 2 - r},0),max(abs(Y-{h}/2+0.5)-{h / 2 - r},0))-{r}"
    run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=black:s={w}x{h}:d=1', '-frames:v', '1',
         '-vf', f"format=gray,geq=lum='255*clip(0.5-({sdf}),0,1)'", out])
    return out


def soft_shadow(mask, pad, blur, opacity, out, color='black'):
    """RGBA shadow from a mask: padded by `pad` px on every side, Gaussian-blurred, alpha scaled."""
    w, h = (int(x) for x in run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height',
                                 '-of', 'csv=p=0', mask]).strip().split(','))
    W, H = w + 2 * pad, h + 2 * pad
    run(['ffmpeg', '-v', 'error', '-y', '-i', mask, '-frames:v', '1', '-filter_complex',
         f"[0]pad={W}:{H}:{pad}:{pad}:black,gblur=sigma={blur},lutyuv=y='val*{opacity}'[a];"
         f"color={color}:s={W}x{H},format=rgba[c];[c][a]alphamerge,format=rgba", out])
    return out


def spring_expr(tau, start=0.9, hz=3.0, damping=0.6, settle_size=None, settle_px=0.5):
    """Damped spring from `start` to 1, as an ffmpeg expression in `tau` (seconds since it began).

    Holds at `start` before tau=0. If `settle_size` (the largest pixel size this value multiplies)
    is given, the value snaps to exactly 1 once the wobble is under `settle_px`, so integer
    rounding can't flicker the size forever afterwards.
    """
    w = 2 * math.pi * hz
    z = damping
    if not 0 < z < 1:
        raise ValueError('damping must be between 0 and 1 (exclusive)')
    wd = w * math.sqrt(1 - z * z)
    a = 1 - start
    T = f"max({tau},0)"
    body = f"(1-{a:.6f}*exp(-{z * w:.5f}*{T})*(cos({wd:.5f}*{T})+{z * w / wd:.5f}*sin({wd:.5f}*{T})))"
    if settle_size and a:
        settle = math.log(max(abs(a) * settle_size / settle_px, 1.0001) * math.sqrt(1 + (z * w / wd) ** 2)) / (z * w)
        return f"if(gte({tau},{settle:.4f}),1,{body})"
    return body


def ease_expr(t, t0, dur, kind='in', power=2.0):
    """0 -> 1 between t0 and t0+dur. kind: 'in' (u^p), 'out' (1-(1-u)^p), 'inout', 'linear'."""
    u = f"clip(({t}-{t0})/{dur},0,1)"
    return {'linear': u,
            'in': f"pow({u},{power})",
            'out': f"(1-pow(1-{u},{power}))",
            'inout': f"if(lt({u},0.5),pow(2*{u},{power})/2,1-pow(2-2*{u},{power})/2)"}[kind]


# End every graph with this (after any final scale). The setparams step is what reliably tags
# primaries and transfer: ffmpeg's -color_primaries/-color_trc output flags alone are often dropped.
BT709_OUT = ("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
             "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")


def encode_args(crf=16, preset='medium', audio=True):
    """H.264 4:2:0 with BT.709 tags. End the graph with BT709_OUT too, or the tags may not stick."""
    a = ['-c:v', 'libx264', '-crf', str(crf), '-preset', preset, '-pix_fmt', 'yuv420p',
         '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']
    return a + (['-c:a', 'aac', '-b:a', '256k'] if audio else ['-an'])
