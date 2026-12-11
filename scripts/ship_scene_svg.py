#!/usr/bin/env python3
"""Draw the profile scene as one animated SVG.

The sky (gradient, sun, moon with its real phase, stars) is vector and animates ONCE on load:
it starts where the sky was an hour ago and eases into the current position, then stays.
The three.js ship is embedded as its looping animated WebP.

Usage: python scripts/ship_scene_svg.py --out assets/ship.svg [--at 2026-12-11T14:00]
"""
import argparse, base64, io, math, os, random, datetime as dt
from ship_scene import TZ, W, H, NF, sky_state, ease, lerp, pos, moon_sprite

DUR = 4          # seconds for the sky to move into place
STEPS = 24       # keyframes sampled along the eased move


def hexc(c): return "#%02x%02x%02x" % tuple(int(round(v)) for v in c)


def build(at):
    prev, cur = sky_state(at - dt.timedelta(hours=1)), sky_state(at)
    if cur["mq"] - prev["mq"] < -1: prev["mq"] -= 2
    alt, age, morning = cur["alt"], cur["age"], cur["morning"]
    illum = (1 - math.cos(2 * math.pi * age / 29.530588853)) / 2
    clip = "22" if alt < -8 else ("06" if morning else "18") if alt < 6 else ("10" if morning else "14")

    ts = [ease(i / (STEPS - 1)) for i in range(STEPS)]
    kt = ";".join(f"{i/(STEPS-1):.4f}" for i in range(STEPS))
    def at_t(key, t): return prev[key] + (cur[key] - prev[key]) * t
    def anim(attr, vals, extra=""):
        return f'<animate attributeName="{attr}" dur="{DUR}s" fill="freeze" calcMode="linear" keyTimes="{kt}" values="{";".join(vals)}"{extra}/>'
    def move(xy):
        return (f'<animateTransform attributeName="transform" type="translate" dur="{DUR}s" fill="freeze" '
                f'calcMode="linear" keyTimes="{kt}" values="{";".join(f"{x:.1f} {y:.1f}" for x, y in xy)}"/>')

    # sky gradient
    tops = [hexc(lerp(prev["top"], cur["top"], t)) for t in ts]
    bots = [hexc(lerp(prev["bot"], cur["bot"], t)) for t in ts]
    mids = [hexc(lerp(lerp(prev["top"], cur["top"], t), lerp(prev["bot"], cur["bot"], t), 0.5)) for t in ts]

    # sun
    sun_xy, sun_op, sun_col = [], [], []
    for t in ts:
        sp, a = at_t("sp", t), at_t("alt", t)
        sun_xy.append(pos(min(1, max(0, sp))))
        sun_op.append("1" if 0 <= sp <= 1 and a > -3 else "0")
        warm = max(0.0, min(1.0, (14 - a) / 14))
        sun_col.append(hexc(lerp((255, 244, 214), (255, 150, 80), warm)))

    # moon
    moon_xy, moon_op = [], []
    for t in ts:
        mq, a = at_t("mq", t), at_t("alt", t)
        vis = max(0.0, min(1.0, (6 - a) / 10)) if illum > 0.08 else max(0.0, min(1.0, (-4 - a) / 8))
        moon_xy.append(pos(min(1, max(0, mq))))
        moon_op.append(f"{vis if 0 <= mq <= 1 else 0:.3f}")
    MR = 17
    buf = io.BytesIO(); moon_sprite(age, MR).save(buf, "PNG")
    moon_png = base64.b64encode(buf.getvalue()).decode()

    # stars
    rng = random.Random(11)
    stars = "".join(
        f'<circle cx="{rng.uniform(20, W-20):.1f}" cy="{rng.uniform(14, 250):.1f}" r="{rng.uniform(.5, 1.25):.2f}" '
        f'fill="#fffff0" opacity="{0.55 + 0.45*math.sin(rng.random()*6.283):.2f}"/>' for _ in range(95))
    star_op = [f"{at_t('stars', t):.3f}" for t in ts]

    # ship
    ship_path = os.path.join(os.path.dirname(__file__), "..", "assets", "ship", f"ship-{clip}.webp")
    from PIL import Image
    sw, sh = Image.open(ship_path).size
    SC = 1.3; sw, sh = sw * SC, sh * SC
    ox, oy = (W - sw) / 2 - 40, H - sh - 14
    ship_b64 = base64.b64encode(open(ship_path, "rb").read()).decode()

    tc = "#d6def0" if alt < 0 else "#283450"
    sx, sy = sun_xy[-1]; mx, my = moon_xy[-1]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<title>Lekker Skippie at {at:%H:%M} SAST</title>
<defs>
 <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="{tops[-1]}">{anim("stop-color", tops)}</stop>
  <stop offset="0.5" stop-color="{mids[-1]}">{anim("stop-color", mids)}</stop>
  <stop offset="1" stop-color="{bots[-1]}">{anim("stop-color", bots)}</stop>
 </linearGradient>
 <linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#fff" stop-opacity="0"/>
  <stop offset="0.18" stop-color="#fff" stop-opacity="1"/>
  <stop offset="0.42" stop-color="#fff" stop-opacity="1"/>
  <stop offset="0.62" stop-color="#fff" stop-opacity="0.68"/>
  <stop offset="0.80" stop-color="#fff" stop-opacity="0.2"/>
  <stop offset="0.92" stop-color="#fff" stop-opacity="0"/>
 </linearGradient>
 <mask id="m"><rect width="{W}" height="{H}" fill="url(#fade)"/></mask>
 <radialGradient id="sunglow"><stop offset="0" stop-color="#fff3d6" stop-opacity=".75"/><stop offset="1" stop-color="#fff3d6" stop-opacity="0"/></radialGradient>
 <radialGradient id="moonglow"><stop offset="0" stop-color="#c8d6ff" stop-opacity="{0.15 + 0.4*illum:.2f}"/><stop offset="1" stop-color="#c8d6ff" stop-opacity="0"/></radialGradient>
</defs>
<rect width="{W}" height="{H}" fill="url(#sky)" mask="url(#m)"/>
<g opacity="{star_op[-1]}">{anim("opacity", star_op)}{stars}</g>
<g transform="translate({sx:.1f} {sy:.1f})" opacity="{sun_op[-1]}">{move(sun_xy)}{anim("opacity", sun_op, ' calcMode="discrete"').replace(' calcMode="linear"', '', 1)}
 <circle r="46" fill="url(#sunglow)"/><circle r="14" fill="{sun_col[-1]}">{anim("fill", sun_col)}</circle>
</g>
<g transform="translate({mx:.1f} {my:.1f})" opacity="{moon_op[-1]}">{move(moon_xy)}{anim("opacity", moon_op)}
 <circle r="44" fill="url(#moonglow)"/>
 <image x="-{MR}" y="-{MR}" width="{2*MR}" height="{2*MR}" href="data:image/png;base64,{moon_png}" xlink:href="data:image/png;base64,{moon_png}"/>
</g>
<image x="{ox:.1f}" y="{oy:.1f}" width="{sw:.1f}" height="{sh:.1f}" href="data:image/webp;base64,{ship_b64}" xlink:href="data:image/webp;base64,{ship_b64}"/>
<g font-family="Segoe UI, Helvetica, Arial, sans-serif" fill="{tc}">
 <text x="24" y="{H//2 - 12}" font-size="11" opacity=".6">my local time</text>
 <text x="24" y="{H//2 + 8}" font-size="15">{at:%H:%M}  SAST</text>
</g>
</svg>
'''


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--at")
    a = ap.parse_args()
    at = dt.datetime.fromisoformat(a.at).replace(tzinfo=TZ) if a.at else dt.datetime.now(TZ)
    svg = build(at)
    open(a.out, "w", encoding="utf-8").write(svg)
    print(a.out, len(svg))
