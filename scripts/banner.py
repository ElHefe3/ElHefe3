#!/usr/bin/env python3
"""Build the profile header: name, tagline and terminal on the left, the Lekker Skippie
ship scene fading in on the right, all in one animated SVG.

The sky (muted toward the header colours) animates ONCE on load: it starts where the sky
was an hour ago and eases into place. Sun and moon (real phase) rise from and set into a
gentle sea that bobs with the three.js ship, which is embedded as a looping animated WebP.

Usage: python scripts/banner.py --out assets/banner.svg [--at 2026-12-11T14:00]
"""
import argparse, base64, io, math, os, random, datetime as dt
from PIL import Image
from ship_scene import TZ, sky_state, ease, lerp, moon_sprite

W, H = 1200, 270
BG = (16, 26, 47)                  # header navy the scene is blended toward
MUTE = 0.35                        # how far the sky/sea lean to the header colour
SX0, SX1 = 700, 900                # scene fades in between these x positions
WL = 214                           # sea level
CX = 965                           # middle of the scene
SC = 0.92                          # ship clip scale
LOOP = 4                           # ship clip loop (s); the sea bobs with it
DUR, STEPS = 4, 24                 # sky move on load


def hexc(c): return "#%02x%02x%02x" % tuple(int(round(v)) for v in c)
def mute(c, k=MUTE): return lerp(c, BG, k)


def arc(p):
    """Sun/moon path inside the scene, rising from and setting into the sea."""
    return CX - 230 + 460 * p, WL + 4 - math.sin(math.pi * p) * (WL - 34)


def wave_path(y0, amp, lam, phase, bottom=H + 10, closed=True):
    pts, x = [], -lam
    while x <= W + 2 * lam:
        pts.append(f"{x:.1f},{y0 + amp * math.sin(2 * math.pi * x / lam + phase):.1f}")
        x += lam / 16
    d = "M" + " L".join(pts)
    return d + (f" L{W + 2*lam:.1f},{bottom} L{-lam:.1f},{bottom} Z" if closed else "")


def keel_row(img):
    rows = []
    for k in range(0, img.n_frames, 10):
        img.seek(k); a = img.convert("RGBA").getchannel("A"); w, h = a.size
        for y in range(h - 1, 0, -1):
            if any(a.getpixel((x, y)) > 200 for x in range(int(w * .40), int(w * .55), 3)):
                rows.append(y); break
    return sum(rows) / len(rows)


def light_clip(img):
    """Re-encode the ship loop lighter: 12 fps instead of 15, a little more compression."""
    frames = []
    for k in range(img.n_frames):
        if k % 5 == 4: continue
        img.seek(k); frames.append(img.convert("RGBA"))
    buf = io.BytesIO()
    frames[0].save(buf, "WEBP", save_all=True, append_images=frames[1:], duration=int(LOOP * 1000 / len(frames)),
                   loop=0, quality=72, method=6)
    return buf.getvalue()


def build(at):
    prev, cur = sky_state(at - dt.timedelta(hours=1)), sky_state(at)
    if cur["mq"] - prev["mq"] < -1: prev["mq"] -= 2
    alt, age, morning = cur["alt"], cur["age"], cur["morning"]
    illum = (1 - math.cos(2 * math.pi * age / 29.530588853)) / 2
    clip = "22" if alt < -8 else ("06" if morning else "18") if alt < 6 else ("10" if morning else "14")

    ts = [ease(i / (STEPS - 1)) for i in range(STEPS)]
    kt = ";".join(f"{i/(STEPS-1):.4f}" for i in range(STEPS))
    def at_t(key, t): return prev[key] + (cur[key] - prev[key]) * t
    def anim(attr, vals, mode="linear"):
        return (f'<animate attributeName="{attr}" dur="{DUR}s" fill="freeze" calcMode="{mode}" '
                f'keyTimes="{kt}" values="{";".join(vals)}"/>')
    def move(xy):
        return (f'<animateTransform attributeName="transform" type="translate" dur="{DUR}s" fill="freeze" '
                f'keyTimes="{kt}" values="{";".join(f"{x:.1f} {y:.1f}" for x, y in xy)}"/>')
    def ramp(f): return [hexc(f(t)) for t in ts]

    tops = ramp(lambda t: mute(lerp(prev["top"], cur["top"], t)))
    bots = ramp(lambda t: mute(lerp(prev["bot"], cur["bot"], t)))

    def sea(st):
        a = st["alt"]
        deep = (8, 22, 44) if a < -6 else lerp((8, 22, 44), (18, 62, 112), min(1.0, (a + 6) / 22))
        return mute(lerp(st["bot"], deep, 0.55)), mute(deep), mute(lerp(deep, (2, 8, 18), 0.45))
    sea_top = ramp(lambda t: lerp(sea(prev)[0], sea(cur)[0], t))
    sea_mid = ramp(lambda t: lerp(sea(prev)[1], sea(cur)[1], t))
    sea_bot = ramp(lambda t: lerp(sea(prev)[2], sea(cur)[2], t))
    crest = hexc(lerp(mute(cur["bot"]), (255, 255, 255), 0.3))

    # sea bobs with the ship (its clip lifts by sin(2*pi*t/LOOP + 0.5)), at half the old amplitude
    bob = ";".join(f"0 {-1.2*math.sin(2*math.pi*i/24 + 0.5):.2f}" for i in range(25))
    def layer(y0, amp, lam, phase, fill, op, drift, line=True):
        crest_d = wave_path(y0, amp, lam, phase, closed=False)
        return (f'<g><animateTransform attributeName="transform" type="translate" dur="{LOOP}s" repeatCount="indefinite" values="{bob}"/>'
                f'<g><animateTransform attributeName="transform" type="translate" dur="{drift}s" repeatCount="indefinite" values="0 0;{-lam:.1f} 0"/>'
                f'<path d="{wave_path(y0, amp, lam, phase)}" fill="{fill}" opacity="{op}"/>'
                + (f'<path d="{crest_d}" fill="none" stroke="{crest}" stroke-width="1" opacity=".28"/>' if line else "")
                + '</g></g>')
    sea_back = layer(WL - 5, 1.8, 110, 0.0, "url(#sea)", 1, 12, line=False)
    sea_front = layer(WL + 3, 2.4, 150, 1.1, "url(#sea)", .93, 10) + layer(WL + 24, 2.8, 200, 2.3, "url(#sea2)", .92, 11)

    sun_xy, sun_op, sun_col = [], [], []
    for t in ts:
        sp, a = at_t("sp", t), at_t("alt", t)
        sun_xy.append(arc(min(1, max(0, sp))))
        sun_op.append("1" if 0 <= sp <= 1 and a > -3 else "0")
        warm = max(0.0, min(1.0, (14 - a) / 14))
        sun_col.append(hexc(lerp((250, 238, 210), (245, 150, 90), warm)))
    moon_xy, moon_op = [], []
    for t in ts:
        mq, a = at_t("mq", t), at_t("alt", t)
        vis = max(0.0, min(1.0, (6 - a) / 10)) if illum > 0.08 else max(0.0, min(1.0, (-4 - a) / 8))
        moon_xy.append(arc(min(1, max(0, mq))))
        moon_op.append(f"{(vis if 0 <= mq <= 1 else 0) * 0.9:.3f}")
    MR = 12
    buf = io.BytesIO(); moon_sprite(age, MR).save(buf, "PNG")
    moon_png = base64.b64encode(buf.getvalue()).decode()

    rng = random.Random(11)
    stars = "".join(
        f'<circle cx="{rng.uniform(SX0, W - 10):.1f}" cy="{rng.uniform(10, WL - 30):.1f}" r="{rng.uniform(.5, 1.1):.2f}" '
        f'fill="#fffff0" opacity="{0.45 + 0.4*math.sin(rng.random()*6.283):.2f}"/>' for _ in range(55))
    star_op = [f"{at_t('stars', t):.3f}" for t in ts]

    simg = Image.open(os.path.join(os.path.dirname(__file__), "..", "assets", "ship", f"ship-{clip}.webp"))
    keel = keel_row(simg)
    sw, sh = simg.size[0] * SC, simg.size[1] * SC
    ox, oy = CX - sw / 2 + 10, WL - (keel - 27) * SC
    ship_b64 = base64.b64encode(light_clip(simg)).decode()

    sx, sy = sun_xy[-1]; mx, my = moon_xy[-1]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">
<title id="t">Kobus Oberholzer</title>
<desc id="d">Backend engineer who builds his own tools for a self-hosted home lab, mostly in Rust. Beside the name, the Lekker Skippie ship sails under the sky as it is in Pretoria, updated every hour.</desc>
<defs>
 <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0b1220"/><stop offset="1" stop-color="#14213d"/></linearGradient>
 <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2dd4bf"/><stop offset="1" stop-color="#a78bfa"/></linearGradient>
 <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="#ffffff" stroke-opacity="0.04"/></pattern>
 <clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath>
 <linearGradient id="fadeX" gradientUnits="userSpaceOnUse" x1="{SX0}" y1="0" x2="{SX1}" y2="0">
  <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".55" stop-color="#fff" stop-opacity=".7"/><stop offset="1" stop-color="#fff" stop-opacity="1"/>
 </linearGradient>
 <mask id="scene"><rect width="{W}" height="{H}" fill="url(#fadeX)"/></mask>
 <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="{tops[-1]}">{anim("stop-color", tops)}</stop>
  <stop offset="1" stop-color="{bots[-1]}">{anim("stop-color", bots)}</stop>
 </linearGradient>
 <linearGradient id="sea" gradientUnits="userSpaceOnUse" x1="0" y1="{WL-6}" x2="0" y2="{H}">
  <stop offset="0" stop-color="{sea_top[-1]}">{anim("stop-color", sea_top)}</stop>
  <stop offset=".45" stop-color="{sea_mid[-1]}">{anim("stop-color", sea_mid)}</stop>
  <stop offset="1" stop-color="{sea_bot[-1]}">{anim("stop-color", sea_bot)}</stop>
 </linearGradient>
 <linearGradient id="sea2" gradientUnits="userSpaceOnUse" x1="0" y1="{WL+16}" x2="0" y2="{H}">
  <stop offset="0" stop-color="{sea_mid[-1]}">{anim("stop-color", sea_mid)}</stop>
  <stop offset="1" stop-color="{sea_bot[-1]}">{anim("stop-color", sea_bot)}</stop>
 </linearGradient>
 <radialGradient id="sunglow"><stop offset="0" stop-color="#fff3d6" stop-opacity=".45"/><stop offset="1" stop-color="#fff3d6" stop-opacity="0"/></radialGradient>
 <radialGradient id="moonglow"><stop offset="0" stop-color="#c8d6ff" stop-opacity="{0.1 + 0.3*illum:.2f}"/><stop offset="1" stop-color="#c8d6ff" stop-opacity="0"/></radialGradient>
 <style>
  .name{{font:700 44px 'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif;fill:#e6edf3}}
  .sub{{font:400 20px 'Segoe UI',Ubuntu,'Helvetica Neue',Arial,sans-serif;fill:#9fb0c3}}
  .mono{{font:500 15px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
  .prompt{{fill:#2dd4bf}}.cmd{{fill:#e6edf3}}.ok{{fill:#4ade80}}
  @media (prefers-reduced-motion:no-preference){{
   .cursor{{animation:blink 1.1s steps(1) infinite}}
   .type{{animation:type 2.4s steps(33) .4s backwards}}
   .fade{{animation:fade .6s ease 3s backwards}}
  }}
  @keyframes blink{{50%{{opacity:0}}}}
  @keyframes type{{from{{clip-path:inset(0 100% 0 0)}}to{{clip-path:inset(0 0 0 0)}}}}
  @keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
 </style>
</defs>
<g clip-path="url(#card)">
 <rect width="{W}" height="{H}" fill="url(#bg)"/>
 <g mask="url(#scene)">
  <rect width="{W}" height="{H}" fill="url(#sky)"/>
  <g opacity="{star_op[-1]}">{anim("opacity", star_op)}{stars}</g>
  <g transform="translate({sx:.1f} {sy:.1f})" opacity="{sun_op[-1]}">{move(sun_xy)}{anim("opacity", sun_op, "discrete")}
   <circle r="30" fill="url(#sunglow)"/><circle r="10" fill="{sun_col[-1]}">{anim("fill", sun_col)}</circle>
  </g>
  <g transform="translate({mx:.1f} {my:.1f})" opacity="{moon_op[-1]}">{move(moon_xy)}{anim("opacity", moon_op)}
   <circle r="30" fill="url(#moonglow)"/>
   <image x="-{MR}" y="-{MR}" width="{2*MR}" height="{2*MR}" href="data:image/png;base64,{moon_png}" xlink:href="data:image/png;base64,{moon_png}"/>
  </g>
  {sea_back}
 </g>
 <image x="{ox:.1f}" y="{oy:.1f}" width="{sw:.1f}" height="{sh:.1f}" href="data:image/webp;base64,{ship_b64}" xlink:href="data:image/webp;base64,{ship_b64}"/>
 <g mask="url(#scene)">{sea_front}</g>
 <rect width="{W}" height="{H}" fill="url(#grid)"/>
</g>
<rect x="48" y="44" width="6" height="96" rx="3" fill="url(#accent)"/>
<text x="74" y="88" class="name">Kobus Oberholzer</text>
<text x="76" y="126" class="sub">Backend engineer · building my own tools for a self-hosted home lab</text>
<rect x="70" y="160" width="600" height="78" rx="10" fill="#0a0f1a" fill-opacity=".92" stroke="#22314d"/>
<circle cx="90" cy="176" r="5" fill="#f87171"/><circle cx="106" cy="176" r="5" fill="#fbbf24"/><circle cx="122" cy="176" r="5" fill="#4ade80"/>
<g class="mono">
 <text x="90" y="204"><tspan class="prompt">~$ </tspan><tspan class="cmd type">docker compose up -d document-mcp</tspan></text>
 <text x="90" y="226" class="fade"><tspan class="ok">✓ started · health check passing · MCP tools ready</tspan><tspan class="cmd cursor"> ▌</tspan></text>
</g>
</svg>
'''


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--at")
    a = ap.parse_args()
    at = dt.datetime.fromisoformat(a.at).replace(tzinfo=TZ) if a.at else dt.datetime.now(TZ)
    svg = build(at)
    try:
        from profile_birds import maybe_add_birds
    except Exception as error:
        print(f'Bird layer unavailable: {type(error).__name__}.')
    else:
        svg = maybe_add_birds(svg, at)
    open(a.out, "w", encoding="utf-8").write(svg)
    print(a.out, len(svg))
