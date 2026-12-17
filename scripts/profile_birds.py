"""Optional bird layer for the repository's script-free banner image.

Render into the existing sky/sea/text after the original build. No internet,
activity intake, fixture, dock state, time source, or credential belongs here.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import datetime as dt
import hashlib
import io
import json
import math
from pathlib import Path
import random
import re
import sys

from PIL import Image

@dataclass(frozen=True)
class Bird:
    start: float
    approach: float
    rest: float
    leave: float
    face: int
    size: float
    entry_y: float
    exit_y: float
    bend: float
    wing_period: float

    @property
    def kind(self):
        return 'perch' if self.rest else 'flyby'

    @property
    def end(self):
        return self.start + self.approach + self.rest + self.leave


def schedule(seed: int, horizon: float = 180.7) -> list[Bird]:
    """Unweighted decisions; idle time and routes sampled, not scripted per loop."""
    if horizon <= 0 or not math.isfinite(horizon):
        raise ValueError('a positive finite horizon is required')
    rng = random.Random(seed)
    now = 2.2  # never force an entrance at first paint
    out = []
    while True:
        now += rng.expovariate(1 / 16)
        if now + 22.0 > horizon:
            break  # reserve the same maximum runtime before drawing either kind
        perch = rng.random() < .5
        direction = -1 if rng.random() < .5 else 1
        if perch:
            approach, rest, leave = rng.uniform(2.7, 4), rng.uniform(6, 14), rng.uniform(2.2, 3.6)
        else:
            approach, rest, leave = rng.uniform(3.8, 6.8), 0, 0
        event = Bird(now, approach, rest, leave, direction, rng.choice((.83, 1)),
                     rng.uniform(24, 84), rng.uniform(16, 89),
                     rng.uniform(-19, 19), rng.uniform(.3, .47))
        out.append(event)
        now = event.end + rng.uniform(1.5, 3)
    return out


SHIP_IMAGE = re.compile(
    r'<image x="([\d.]+)" y="(-?[\d.]+)" width="([\d.]+)" height="([\d.]+)" '
    r'href="data:image/webp;base64,([A-Za-z0-9+/=]+)" '
    r'xlink:href="data:image/webp;base64,\5"/>')
COLS = 8
HORIZON = 180.7


@dataclass(frozen=True)
class Mast:
    x: float
    y: float
    angle: float


def mast_pose(frame):
    """Locate the light cap and mast pole in the actual alpha/color of each pose.
    This scene ships raster frames, not a Three.js source or live world transforms.
    Use two visible features rather than a free-running wave or guessed bounce.
    """
    rgba = frame.load()
    candidates = []
    for y in range(7, 145):
        for x in range(85, 105):
            a = rgba[x, y][3]
            if a >= 100:
                candidates.append((x + .5, y + .5, a / 255))
        if candidates:
            break
    if not candidates:
        raise ValueError('Original ship mast cap could not be tracked: leave the published banner as it is')
    yt = candidates[0][1]
    # The cap's leading edge, not the middle or lower body of the mast.
    xt = sum(x * weight for x, _, weight in candidates) / sum(weight for _, _, weight in candidates)
    poles = []
    for y in range(int(yt)+43, int(yt)+54):
        opaque = []
        for x in range(max(84, int(xt)-5), min(104, int(xt)+6)):
            r, g, b, a = rgba[x, y]
            if a >= 170 and max(r, g, b) < 145:
                opaque.append((x + .5, a / 255))
        if opaque and len(opaque) <= 5:
            poles.append((sum(x * v for x, v in opaque) / sum(v for _, v in opaque), y+.5))
    if len(poles) < 7:
        # Lighting can darken or saturate WebP colors; use the central opaque pole
        # run when color cannot distinguish it from the diagonals.
        poles=[]
        for y in range(int(yt)+37, int(yt)+61):
            visible=[x for x in range(max(85,int(xt)-5),min(105,int(xt)+6)) if rgba[x,y][3]>162]
            if not visible:
                continue
            center=min(visible,key=lambda x:abs(x+.5-xt))
            run=[center]
            for sign in (-1,1):
                x=center+sign
                while x in visible and len(run)<6:
                    run.append(x)
                    x+=sign
            poles.append((sum(x+.5 for x in run)/len(run),y+.5))
    if len(poles) < 7:
        raise ValueError('Original ship mast pole could not be tracked across the asset')
    xb, yb = (sum(p[i] for p in poles) / len(poles) for i in (0,1))
    return Mast(xt, yt - .23, math.degrees(math.atan2(xt-xb, yb-yt)))


@dataclass
class Clip:
    frames: list
    masts: list[Mast]
    durations: list[int]
    x: float
    y: float
    w: float
    h: float
    atlas_uri: str
    atlas_wh: tuple[int, int]
    crop: tuple[int, int, int, int]

    @property
    def cycle(self):
        return sum(self.durations) / 1000

    @property
    def scale(self):
        ow, oh = self.frames[0].size
        return self.w / ow, self.h / oh

    def world_mast(self, i):
        tx, ty = self.scale
        m = self.masts[i]
        return self.x + tx*m.x, self.y + ty*m.y, m.angle


def data_image(im, fmt='WEBP'):
    buf=io.BytesIO()
    if fmt == 'WEBP':
        im.save(buf, fmt, lossless=True, method=1, exact=False)
    else:
        im.save(buf, fmt)
    return f'data:image/{fmt.lower()};base64,' + base64.b64encode(buf.getvalue()).decode()


def extract_clip(baseline):
    match = SHIP_IMAGE.search(baseline)
    if match is None or len(list(SHIP_IMAGE.finditer(baseline))) != 1:
        raise ValueError('Unexpected published renderer format, expected exactly one original ship image.')
    x,y,w,h = map(float, match.groups()[:4])
    im = Image.open(io.BytesIO(base64.b64decode(match[5])))
    if im.format != 'WEBP' or im.n_frames != 48 or im.width > 400 or im.height > 350:
        raise ValueError('This ship sprite is not a supported profile frame source')
    frames, durations = [], []
    for i in range(im.n_frames):
        im.seek(i)
        frames.append(im.convert('RGBA'))
        durations.append(im.info['duration'])
    if not all(40 <= duration <= 120 for duration in durations):
        raise ValueError('Unsupported source frame timing')
    masts = [mast_pose(frame) for frame in frames]
    boxes = [im.getbbox() for im in frames]
    crop = tuple(f(box[i] for box in boxes) for i,f in enumerate((min,min,max,max)))
    crop = (crop[0], max(0, crop[1]-15), crop[2], crop[3])  # room for the perched silhouette
    cw,ch = crop[2]-crop[0], crop[3]-crop[1]
    atlas = Image.new('RGBA', (cw*COLS, math.ceil(len(frames)/COLS)*ch))
    for i, frame in enumerate(frames):
        atlas.paste(frame.crop(crop), ((i%COLS)*cw, (i//COLS)*ch))
    return match, Clip(frames,masts,durations,x,y,w,h,data_image(atlas),atlas.size,crop)


def n(v):
    return f'{v:.4f}'.rstrip('0').rstrip('.') or '0'


def a_el(attr, points, duration, *, typ=None, discrete=False, repeat=True):
    el = 'animateTransform' if typ else 'animate'
    ty = f' type="{typ}"' if typ else ''
    pace = ' calcMode="discrete"' if discrete else ''
    retr = ' repeatCount="indefinite"' if repeat else ' fill="freeze"'
    keys = ';'.join(f'{t/duration:.9f}' for t,_ in points)
    vals = ';'.join(v for _,v in points)
    return (
        f'<{el} attributeName="{attr}"{ty} begin="0s" dur="{duration:.6f}s"'
        f'{pace}{retr} keyTimes="{keys}" values="{vals}"/>'
    )


def xy_anim(points, duration=HORIZON, *, discrete=False, repeat=True):
    return a_el('transform', [(t, f'{n(x)} {n(y)}') for t,x,y in points],
                duration, typ='translate', discrete=discrete, repeat=repeat)


def visibility(spans, duration=HORIZON, *, repeat=True, initially=False):
    points = [(0, '1' if initially else '0')]
    for t0,t1 in spans:
        points += [(t0, '0' if initially else '1'), (t1, '1' if initially else '0')]
    points.append((duration, points[-1][1]))
    return a_el('opacity', points, duration, discrete=True, repeat=repeat)

# Travel wings in two halves, animating only the wings; body and feet retain a
# common origin with the perched silhouette. The bird's feet are at local (0,0).
GLYPHS = """
 <g id="pv-bird-base">
   <path d="M-5,-3.6 -8.1,-2.8 -6,-5.8 -1.5,-6.5C.6,-8 3.4,-7.1 4,-5.2L6,-4.65 4,-4.2C1.9,-2.35 -2,-2.3 -5,-3.6Z"
         fill="#e1e5de" stroke="#253744" stroke-width=".31" stroke-linejoin="round"/>
   <path d="M3.7,-5.1 6.2,-4.6 3.85,-4.0Z" fill="#d6aa6e"/>
   <circle cx="2.9" cy="-5.9" r=".44" fill="#233848"/>
 </g>
 <g id="pv-bird-tucked">
   <use href="#pv-bird-base"/>
   <path d="M1.2,-6.5C-1.5-7.2-3.5-5.8-6.5-3.3C-3.8-3-1-3.05 1.7-4.55Z"
         fill="#a0afb1" stroke="#415566" stroke-width=".26"/>
   <path d="M.35,-3.2V-.37H1.3M-1.5,-3.2V-.4H-.65"
         fill="none" stroke="#dda96d" stroke-width=".61" stroke-linecap="round"/>
 </g>
"""


def flying_pose(ev, amplitude, phase):
    period = ev.wing_period
    wings = (f'<g transform="translate(-1.15 -5.35) scale({amplitude:.3f})">'
             f'<g><animateTransform attributeName="transform" type="scale" begin="{phase:.3f}s" '
             f'dur="{period:.4f}s" values="1 1;1 .3;1 -.64;1 .3;1 1" repeatCount="indefinite"/>'
             '<path d="M0,1.6C-2.25-1.8-4.7-5.7-6.6-9.4C-5.7-9.6-2.05-7.52'
             ' 2.5-4.7L3.3-2.75 1.6-.6Z" fill="#c4ced1" stroke="#304956" stroke-width=".33"/>'
             '<path d="M-6.6,-9.4C-5.8-9.5-4.7-8.9-3.42-8.13L-4.66-6.7Z" fill="#405764"/>'
             '<path d="M.8,.55C-.6-.6-2.7-2.8-4-5.25C-2.7-5.05 1.7-3.33 4.9-2.3L5.5-.9 3.2.4Z" '
             'fill="#e5e9e7" stroke="#435765" stroke-width=".28"/></g></g>')
    return wings + '<use href="#pv-bird-base"/>'


def mix(a,b,p):
    return a+(b-a)*p


def soft(x):
    return x*x*(3-2*x)


def path(s,e,fn,cadence=.10):
    count = math.ceil((e-s)/cadence)
    return [(t, *fn(k/count)) for k in range(count+1) for t in [mix(s,e,k/count)]]


def scoped_path(points, shape, ev, opacity, cls, horizon):
    t0, t1 = points[0][0], points[-1][0]
    sign=ev.face
    a=xy_anim([(0,*points[0][1:]),*points,(horizon,*points[-1][1:])],horizon)
    op=a_el('opacity', [(0,'0'),*opacity,(horizon,'0')],horizon)
    return (f'<g class="{cls}" opacity="0">{op}<g>{a}'
            f'<g transform="scale({n(sign*ev.size)} {n(ev.size)})">{shape}</g></g></g>')


def flyby(ev, horizon):
    start = ev.start
    end = ev.end
    y0,y1 = ev.entry_y,ev.exit_y
    sign = ev.face
    left, right = 680 - abs(ev.bend)*1.7, 1223 + abs(ev.bend)
    points=path(start,end,lambda p: (mix(left,right,p) if sign>0 else mix(right,left,p),
                                    mix(y0,y1,p) + ev.bend * 1.4*math.sin(math.pi*p)))
    return scoped_path(points,flying_pose(ev,1.0,.0),ev,
                       [(start,'0'),(start+.38,'1'),(end-.34,'1'),(end,'0')],
                       'pv-flyby',horizon)


def chase(ev,horizon):
    """Paths use a moving mast origin, so the last/first point is physically the
    same contact point at every cycle phase. The perched glyph additionally tilts
    with the actual mast; flight doesn't inherit the rotational jitter.
    """
    t=ev.start
    at=t+ev.approach
    lift=at+ev.rest
    end=ev.end
    sign=ev.face
    inx=-sign*(204+abs(ev.bend)*2.2) if sign>0 else 330+abs(ev.bend)
    outx=sign*(330+abs(ev.bend)) if sign>0 else (-200-abs(ev.bend)*1.1)
    approach=path(t,at,lambda p: (inx*(1-p)**1.7,
                           (-47+ev.entry_y*.43)*(1-p) + ev.bend*.55*math.sin(math.pi*p) + 9*p*(1-p)))
    takeoff=path(lift,end,lambda p: (outx*p**1.42,
                            -17*math.sin(p*math.pi*.78) + (ev.exit_y*.45-42)*p))
    def travel_shape(s,e,incoming):
        # Blend the tucked silhouette into the flight glyph without moving the body origin.
        fade=.23
        op = [(0,'0'),(s,'0'),(s+fade,'1'),(e,'1'),(horizon,'1')] if not incoming else [
            (0,'1'),(s,'1'),(e-fade,'1'),(e,'0'),(horizon,'0')]
        return (f'<g>{a_el("opacity",op,horizon)}{flying_pose(ev,1.0,0.0)}</g>'
                f'<g>{a_el("opacity",[(u,n(1-float(v))) for u,v in op],horizon)}'
                '<use href="#pv-bird-tucked"/></g>')
    A=scoped_path(approach,travel_shape(t,at,True),ev,
                  [(t,'0'),(t+.28,'1'),(at,'1'),(at+.0001,'0')],'pv-landing',horizon)
    B=scoped_path(takeoff,travel_shape(lift,end,False),ev,
                  [(lift-.0001,'0'),(lift,'1'),(end-.28,'1'),(end,'0')],'pv-takeoff',horizon)
    C=(f'<g opacity="0" transform="scale({n(ev.face*ev.size)} {n(ev.size)})">'
       f'{visibility([(at,lift)],horizon)}<use href="#pv-bird-tucked"/></g>')
    return A+B,C


def sea_ship(clip, events, horizon):
    """One clipped sprite sheet. While perched, exactly the same translation
    selects the original ship frame and its own corresponding contact pose.
    The world-space landing/takeoff origin shares the same document keytimes.
    There is no independent animated raster decoder clock.
    """
    x1,y1,x2,y2=clip.crop
    cw,ch=x2-x1,y2-y1
    sx,sy=clip.scale
    aw,ah=clip.atlas_wh
    anchored=[]; perched=[]; passing=[]
    for event in events:
        if event.rest:
            ab,c=chase(event,horizon); anchored.append(ab); perched.append(c)
        else:
            passing.append(flyby(event,horizon))
    marks=[]; selectors=[]; origin=[]; elapsed=0
    for i,(pose,d) in enumerate(zip(clip.masts,clip.durations)):
        ax,ay=(i%COLS)*cw,(i//COLS)*ch
        mx,my,angle=clip.world_mast(i)
        origin.append((elapsed,mx,my))
        selectors.append((elapsed,-ax,-ay))
        elapsed += d/1000
        marks.append(
            f'<g class="pv-mast-pose" transform="translate({n(ax+pose.x-x1)} {n(ay+pose.y-y1)}) rotate({n(angle)})">'
            f'<use href="#pv-perch-defs" transform="scale({n(1/sx)} {n(1/sy)})"/></g>')
    selectors.append((clip.cycle,*selectors[-1][1:]))
    origin.append((clip.cycle,*origin[-1][1:]))
    return (
        '<defs>'+GLYPHS+f'<g id="pv-perch-defs">{"".join(perched)}</g></defs>'
        +f'<svg x="{n(clip.x+x1*sx)}" y="{n(clip.y+y1*sy)}" width="{n(cw*sx)}" height="{n(ch*sy)}"'
        +f' viewBox="0 0 {cw} {ch}" overflow="hidden" preserveAspectRatio="none">'
        +f'<g id="pv-frame-clock">{xy_anim(selectors,clip.cycle,discrete=True)}'
        +f'<image width="{aw}" height="{ah}" href="{clip.atlas_uri}"/>{"".join(marks)}</g></svg>'
        +f'<g id="pv-chasing-origin">{xy_anim(origin,clip.cycle,discrete=True)}{"".join(anchored)}</g>'
        +f'<g mask="url(#scene)">{"".join(passing)}</g>'
    )




# Guard the existing profile's time/cost and fall back on any unsupported input.
# This is our local cap, not a purported GitHub proxy size limit.
MAX_SVG_BYTES = 2_500_000
FLAGS = Path(__file__).resolve().parent.parent / 'assets' / 'profile-effects.json'


def hour_seed(at):
    """Stable across retries in this hour, different as the sky's hour advances."""
    hour_utc = at.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:00Z')
    token = ('lekker-skippie-birds-v1:' + hour_utc).encode()
    return int.from_bytes(hashlib.sha256(token).digest()[:8], 'big')


def read_enabled(path):
    try:
        raw = path.read_bytes()
        if len(raw) > 512:
            return False
        flags = json.loads(raw)
        return isinstance(flags, dict) and flags.get('birds') is True
    except (OSError, ValueError):
        return False


def open_sea_with_birds(original, seed):
    match, clip = extract_clip(original)
    events = schedule(seed, HORIZON)
    bob = sea_ship(clip, events, HORIZON)
    styles=('<style>.pv-still{display:none}@media(prefers-reduced-motion:reduce)'
            '{.pv-motion{display:none}.pv-still{display:inline}}</style>')
    sprite=(f'<image class="pv-still" x="{clip.x}" y="{clip.y}" '
            f'width="{clip.w}" height="{clip.h}" href="{data_image(clip.frames[0])}"/>')
    return (original[:match.start()] + styles + sprite
            + f'<g class="pv-motion" id="pv-at-sea">{bob}</g>' + original[match.end():])


def maybe_add_birds(original, at, flags_path=FLAGS):
    """Optional extra: a bad config, altered source or large image is not fatal."""
    if not read_enabled(flags_path):
        return original
    try:
        next_svg = open_sea_with_birds(original, hour_seed(at))
        if len(next_svg.encode('utf-8')) > MAX_SVG_BYTES:
            print('Bird layer skipped: local image-size budget exceeded.', file=sys.stderr)
            return original
        return next_svg
    except Exception as error:
        # A future clip or decoder change should never stop the hourly baseline.
        print(f'Bird layer skipped: {type(error).__name__}.', file=sys.stderr)
        return original
