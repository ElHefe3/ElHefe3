#!/usr/bin/env python3
"""Compose the profile ship scene: sky hue, sun, moon (real phase), stars, local time.

Usage: python scripts/ship_scene.py --out assets/ship.webp [--at 2026-12-11T14:00]
Reads the animated ship clips in assets/ship/ and writes one animated WebP.
Johannesburg has no daylight saving, so SAST is a fixed UTC+2.
"""
import argparse, math, random, datetime as dt, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

LAT, LON = -26.2041, 28.0473           # Johannesburg / Pretoria area
TZ = dt.timezone(dt.timedelta(hours=2))
W, H = 960, 400
HORIZON = 372
ARC_H = 285
NF = 60                                 # frames, matches the ship clips

# ---------------------------------------------------------------- astronomy
def solar(dtl):
    """Return (altitude_deg, solar_noon_local_hours, sunrise_h, sunset_h) for a local datetime."""
    utc = dtl.astimezone(dt.timezone.utc)
    n = utc.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1 + (utc.hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868*math.cos(g) - 0.032077*math.sin(g) - 0.014615*math.cos(2*g) - 0.040849*math.sin(2*g))
    dec = 0.006918 - 0.399912*math.cos(g) + 0.070257*math.sin(g) - 0.006758*math.cos(2*g) + 0.000907*math.sin(2*g) - 0.002697*math.cos(3*g) + 0.00148*math.sin(3*g)
    tst = utc.hour*60 + utc.minute + utc.second/60 + eqt + 4*LON       # true solar time, minutes
    ha = math.radians(tst/4 - 180)
    lat = math.radians(LAT)
    alt = math.degrees(math.asin(math.sin(lat)*math.sin(dec) + math.cos(lat)*math.cos(dec)*math.cos(ha)))
    cosh0 = (math.cos(math.radians(90.833)) - math.sin(lat)*math.sin(dec)) / (math.cos(lat)*math.cos(dec))
    h0 = math.degrees(math.acos(max(-1, min(1, cosh0))))
    noon_utc_min = 720 - 4*LON - eqt
    noon = (noon_utc_min/60 + 2) % 24
    return alt, noon, noon - h0/15, noon + h0/15

def moon_age(dtl):
    ref = dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)      # a new moon
    days = (dtl.astimezone(dt.timezone.utc) - ref).total_seconds() / 86400
    return days % 29.530588853

# ---------------------------------------------------------------- colours
def lerp(a, b, t): return tuple(a[i] + (b[i]-a[i])*t for i in range(3))
def stops(alt, table):
    if alt <= table[0][0]: return table[0][1], table[0][2]
    for (a0, t0, b0), (a1, t1, b1) in zip(table, table[1:]):
        if alt <= a1:
            f = (alt - a0) / (a1 - a0)
            return lerp(t0, t1, f), lerp(b0, b1, f)
    return table[-1][1], table[-1][2]
NIGHT = ((8, 12, 28), (20, 28, 54))
DAWN  = [(-14, *NIGHT), (-6, (40, 44, 92), (150, 98, 130)), (-1, (92, 96, 160), (255, 170, 125)), (6, (126, 168, 226), (255, 214, 170)), (16, (110, 168, 232), (208, 230, 247))]
DAY   = [(16, (104, 166, 232), (206, 229, 247))]
DUSK  = [(-14, *NIGHT), (-6, (36, 30, 84), (158, 78, 118)), (-1, (84, 64, 150), (246, 126, 96)), (6, (112, 150, 214), (255, 196, 140)), (16, (110, 168, 232), (208, 230, 247))]

# ---------------------------------------------------------------- drawing
def font(size):
    for p in (r"C:\Windows\Fonts\segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
        if os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def glow(img, cx, cy, r, color, alpha):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(14, 0, -1):
        rr = r * (1 + i*0.28)
        d.ellipse((cx-rr, cy-rr, cx+rr, cy+rr), fill=color + (int(alpha*(1-i/15)**2 * 0.55),))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(r*0.5)))

def moon_sprite(age, r):
    """RGBA sprite of the moon with its real phase. Southern-hemisphere view: waxing is lit on the left."""
    S = 4; n = int(2*r*S)
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0)); px = img.load()
    alpha = 2*math.pi*age/29.530588853
    L = (-math.sin(alpha), 0.0, -math.cos(alpha))
    for y in range(n):
        for x in range(n):
            u = (x + .5)/n*2 - 1; v = (y + .5)/n*2 - 1
            q = u*u + v*v
            if q > 1: continue
            z = math.sqrt(1 - q)
            lit = u*L[0] + z*L[2]
            b = 0.10 + 0.90*max(0.0, min(1.0, lit*3.2))        # soft terminator, faint earthshine
            tex = 1 - 0.07*((math.sin(u*7+v*3)*math.sin(v*6-u*2))**2)   # a little surface mottling
            c = (int(245*b*tex+10), int(243*b*tex+12), int(228*b*tex+18))
            px[x, y] = c + (int(255*min(1.0, 0.16 + 0.84*max(0.0, min(1.0, lit*3.2)) + 0.0)),)
    return img.resize((int(2*r), int(2*r)), Image.LANCZOS)

def sun_pos(tl, rise, set_):
    p = (tl - rise) / (set_ - rise)
    return p

def pos(p):
    x = 70 + (W - 140) * p
    y = HORIZON - math.sin(math.pi * p) * ARC_H
    return x, y

def sky_state(at):
    """Everything about the sky at one moment: colours, sun/moon position, star visibility."""
    alt, noon, rise, set_ = solar(at)
    tl = at.hour + at.minute/60
    morning = tl < noon
    age = moon_age(at)
    frac = age / 29.530588853
    if alt >= 16: top, bot = DAY[0][1], DAY[0][2]
    else: top, bot = stops(alt, DAWN if morning else DUSK)
    mt = (noon + frac*24) % 24
    return dict(alt=alt, morning=morning, top=top, bot=bot, age=age, rise=rise, set=set_,
                sp=(tl - rise)/(set_ - rise),                       # sun progress along its arc (0..1 while up)
                mq=((tl - (mt - 6)) % 24) / 12,                     # moon progress (0..1 while up)
                stars=max(0.0, min(1.0, (-alt - 3) / 11)))

def ease(t): return t*t*(3 - 2*t)

def build(at):
    prev = sky_state(at - dt.timedelta(hours=1))
    cur = sky_state(at)
    if cur["mq"] - prev["mq"] < -1: prev["mq"] -= 2            # moon progress wrapped past 2
    age = cur["age"]; alt = cur["alt"]; morning = cur["morning"]
    illum = (1 - math.cos(2*math.pi*age/29.530588853))/2
    if alt < -8: clip = "22"
    elif alt < 6: clip = "06" if morning else "18"
    else: clip = "10" if morning else "14"
    ship = Image.open(os.path.join(os.path.dirname(__file__), "..", "assets", "ship", f"ship-{clip}.webp"))
    SC = 1.3
    sx, sy = int(ship.size[0]*SC), int(ship.size[1]*SC)
    ox, oy = (W - sx)//2 - 40, H - sy - 14
    star_rng = random.Random(11)
    stars = [(star_rng.uniform(20, W-20), star_rng.uniform(14, 250), star_rng.uniform(.7, 1.9), star_rng.random()) for _ in range(95)]
    MR = 17
    moon_img = moon_sprite(age, MR)
    f_big = font(15); f_small = font(11)
    SKY_FRAMES, HOLD = NF, NF                                   # 4 s moving into place, then 4 s holding
    out = []
    for k in range(SKY_FRAMES + HOLD):
        e = ease(min(1.0, k / (SKY_FRAMES - 1)))
        top = lerp(prev["top"], cur["top"], e); bot = lerp(prev["bot"], cur["bot"], e)
        sky_alt = prev["alt"] + (cur["alt"] - prev["alt"]) * e
        star_vis = prev["stars"] + (cur["stars"] - prev["stars"]) * e
        sp = prev["sp"] + (cur["sp"] - prev["sp"]) * e
        mq = prev["mq"] + (cur["mq"] - prev["mq"]) * e
        fr = Image.new("RGBA", (W, H))
        sd = ImageDraw.Draw(fr)
        for y in range(H):
            f = (y / (H-1)) ** 1.15
            fade = min(1.0, y / (H*0.18)) if y < H*0.42 else max(0.0, 1 - (y - H*0.42) / (H*0.50))
            sd.line((0, y, W, y), fill=tuple(int(v) for v in lerp(top, bot, f)) + (int(255 * fade * fade * (3 - 2*fade)),))
        d = ImageDraw.Draw(fr)
        pulse = k % NF / NF * 2 * math.pi
        if star_vis > 0:
            for x, y, s_, ph in stars:
                a_ = star_vis * (0.55 + 0.45*math.sin(pulse*2 + ph*6.283))
                d.ellipse((x-s_/2, y-s_/2, x+s_/2, y+s_/2), fill=(255, 255, 240, int(255*a_)))
        if 0 <= sp <= 1 and sky_alt > -3:
            sxp, syp = pos(sp)
            warm = max(0.0, min(1.0, (14 - sky_alt) / 14))
            col = tuple(int(v) for v in lerp((255, 244, 214), (255, 150, 80), warm))
            glow(fr, sxp, syp, 14, col, 190*(0.9 + 0.1*math.sin(pulse)))
            ImageDraw.Draw(fr).ellipse((sxp-14, syp-14, sxp+14, syp+14), fill=col + (255,))
        if 0 <= mq <= 1:
            mx, my = pos(mq)
            visible = max(0.0, min(1.0, (6 - sky_alt) / 10)) if illum > 0.08 else max(0.0, min(1.0, (-4 - sky_alt) / 8))
            if visible > 0.02:
                glow(fr, mx, my, MR, (200, 214, 255), (25 + 110*illum)*visible)
                m = moon_img.copy(); m.putalpha(m.getchannel("A").point(lambda v: int(v*visible)))
                fr.alpha_composite(m, (int(mx-MR), int(my-MR)))
        ship.seek(k % ship.n_frames)
        s2 = ship.convert("RGBA"); s2 = s2.resize((int(s2.width*SC), int(s2.height*SC)), Image.LANCZOS)
        fr.alpha_composite(s2, (ox, oy))
        d = ImageDraw.Draw(fr)
        tc = (214, 222, 240, 215) if alt < 0 else (40, 52, 80, 215)
        d.text((24, H//2 - 4), at.strftime("%H:%M") + "  SAST", font=f_big, fill=tc)
        d.text((24, H//2 - 22), "my local time", font=f_small, fill=tc[:3] + (150,))
        out.append(fr)
    return out, dict(alt=round(alt, 1), clip=clip, age=round(age, 1), frames=len(out))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--at")
    a = ap.parse_args()
    at = dt.datetime.fromisoformat(a.at).replace(tzinfo=TZ) if a.at else dt.datetime.now(TZ)
    frames, info = build(at)
    frames[0].save(a.out, save_all=True, append_images=frames[1:], duration=66, loop=0, quality=78, method=4, lossless=False)
    print(os.path.getsize(a.out), info)
