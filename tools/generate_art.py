"""Render every animation frame, the icons and illustrations.

Usage: python tools/generate_art.py [state ...]     (set MIMI_FRIEND=1 to render Mochi instead)
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "assets" / "cat"
FRIEND = os.environ.get("MIMI_FRIEND") == "1"
OUT = ROOT / "assets" / "friend" if FRIEND else CAT

# state: (fps, frames, loop)
STATES = {
    "idle": (15, 60, True), "look_left": (15, 30, False), "look_right": (15, 30, False), "look_up": (15, 30, False),
    "sleeping": (12, 48, True), "sleeping_loaf": (12, 48, True), "yawning": (20, 40, False),
    "walking": (24, 24, True), "stretching": (24, 64, False), "happy": (24, 40, False), "drinking": (24, 92, False),
    "attention": (24, 36, True), "love": (24, 52, False), "petting": (20, 48, False), "eating": (20, 56, False),
    "playing": (24, 64, False), "dragged": (15, 30, True), "react": (24, 26, False), "grooming": (20, 56, False),
    "butterfly": (24, 76, False), "boxed": (20, 72, False), "scratching": (20, 60, False), "meditating": (12, 96, True),
}
FRIEND_STATES = ["idle", "look_left", "look_right", "sleeping", "walking", "happy", "petting", "playing"]


def sin(t):
    return math.sin(2 * math.pi * t)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ramp(t, a, b, c=2.0, d=2.1):
    """0 -> 1 between a..b, back to 0 between c..d."""
    return ease((t - a) / (b - a)) * (1 - ease((t - c) / (d - c)))


def blink(t, *centres, w=.035):
    o = 1.0
    for c in centres:
        o = min(o, min(1, abs(t - c) / w))
    return o


def flick(t, c, w=.03, amp=14):
    return amp * max(0, 1 - abs(t - c) / w)


def sit(face, **a):
    k = {n: a.pop(n) for n in ("y", "squash", "over", "under", "lean", "top", "back", "clip", "shadow", "shadow_a") if n in a}
    return {"pose": "sit", "args": {"face": face, **a}, **k}


def spec(state, i, n):
    import cat_rig as R
    t = i / n
    if state == "idle":
        g = ramp(t, .5, .56, .74, .8)
        return sit({"open": blink(t, .2, .28, .85), "gaze": (g * .5, 0), "tilt": 1.5 * sin(t),
                    "ear_l": flick(t, .42), "ear_r": flick(t, .62) + flick(t, .68)},
                   breath=sin(t * 2), tail=.55 * sin(t), swing=3 * sin(t))
    if state.startswith("look_"):
        k = ramp(t, 0, .22, .8, 1)
        dx, dy = {"look_left": (-1, 0), "look_right": (1, 0), "look_up": (0, -1)}[state]
        return sit({"turn": dx * k * .8, "nod": dy * k * .7, "gaze": (dx * k, dy * k), "open": blink(t, .1, .55),
                    "tilt": dx * k * 4, "ear_l": flick(t, .4), "ear_r": flick(t, .5)},
                   breath=sin(t), tail=.5 * sin(t), hx=dx * k * 5, hy=dy * k * 4, swing=-dx * k * 6)
    if state in ("sleeping", "sleeping_loaf"):
        b = sin(t)
        return {"pose": "curl" if state == "sleeping" else "loaf", "shadow": 150, "args": {
            "breath": b, "tilt": .8 * b, "tail": sin(t + .2),
            "face": {"eyes": "closed", "blush": .75, "ear_l": flick(t, .6, .04, 9), "whisk": b * .5}}}
    if state == "yawning":
        k = ramp(t, .15, .4, .62, .85)
        return sit({"eyes": "closed" if .12 < t < .88 else "open", "open": .5 if t < .12 else .8, "mouth": k * 1.25,
                    "nod": -k * .6, "ear_l": -k * 14, "ear_r": -k * 14, "whisk": -k, "tilt": -3 * k},
                   breath=k * 2, hy=-5 * k, tail=.3 * sin(t))
    if state == "walking":
        def leg(ph):
            c = 2 * math.pi * (t + ph)
            return 24 * math.sin(c), 1 - .17 * max(0, math.cos(c + .15))
        f = [leg(.5), leg(.75), leg(0), leg(.25)]
        legs = [(62, -f[0][0], f[0][1]), (-58, -f[1][0], f[1][1]), (52, -f[2][0], f[2][1]), (-66, -f[3][0], f[3][1])]
        bob = abs(sin(t)) * 5
        return {"pose": "side", "args": {"legs": legs, "by": 366 - bob, "rot": 1.2 * sin(t * 2), "tail": sin(t),
                "head": (322 + 2 * sin(t * 2), 262 - bob * 1.3), "swing": 12 * sin(t),
                "face": {"turn": .75, "scale": .92, "tilt": 2 * sin(t), "ear_l": 3 * sin(t * 2), "ear_r": 3 * sin(t * 2),
                         "gaze": (.5, 0)}}}
    if state == "stretching":
        k = ramp(t, .12, .38, .7, .92)
        wob = k * sin(t * 6) * .6
        legs = [(66, -66 * k, 1 + .5 * k), (-58, 8 * k, 1 + .15 * k), (52, -68 * k, 1 + .5 * k), (-66, 6 * k, 1 + .15 * k)]
        return {"pose": "side", "shadow": 118 + 26 * k, "shadow_x": 256 + 12 * k, "args": {
            "legs": legs, "by": 366 + 14 * k, "bx": 224 - 14 * k, "rot": 17 * k + wob, "tail": k * .8 + .5 * sin(t * 2),
            "breath": k, "head": (324 - 6 * k, 262 + 80 * k + wob), "collar": k < .55,
            "face": {"turn": .7, "scale": .92, "eyes": "happy" if .25 < t < .82 else "open", "mouth": .7 * ramp(t, .3, .45, .55, .7),
                     "blush": .6 + .3 * k, "nod": -.4 * k, "ear_l": -8 * k, "ear_r": -8 * k}}}
    if state == "happy":
        y = sq = 0
        for a in (.12, .54):
            u = (t - a) / .3
            if 0 <= u <= 1:
                y = 58 * 4 * u * (1 - u)
            for c in (a - .02, a + .32):
                sq += .11 * max(0, 1 - abs(t - c) / .06)
        up = ramp(t, .08, .2, .82, .95)
        return sit({"eyes": "happy" if .06 < t < .94 else "open", "mouth": up, "blush": .6 + .4 * up,
                    "ear_l": 6 * sin(t * 4), "ear_r": 6 * sin(t * 4)},
                   y=y, squash=sq - y / 58 * .04, paw_l=up * .8, paw_r=up * .8, tail=1.1 * sin(t * 4), tail_up=up * .8,
                   swing=16 * sin(t * 4))
    if state == "drinking":
        walk = ramp(t, .04, .06, .18, .2)
        go = ease((t - .04) / .16)
        k = ramp(t, .22, .32, .78, .86)
        lap = max(0, sin(t * 13)) if k > .97 else 0
        c = sin(t * 11) * walk
        legs = [(62, -16 * c - 10 * k, 1 - .16 * k), (-58, 16 * c, 1), (52, 16 * c - 14 * k, 1 - .16 * k), (-66, -16 * c, 1)]
        pop = ease(t / .05)
        bx = 434

        def behind(p):
            p.save(); p.translate(bx, GR); p.scale(pop, pop); p.translate(-bx, -GR)
            R.draw_bowl(p, bx, GR - 4, t * 9); p.restore()

        def front(p):
            p.save(); p.translate(bx, GR); p.scale(pop, pop); p.translate(-bx, -GR)
            R.draw_bowl(p, bx, GR - 4, front=True); p.restore()
            if .3 < t < .84:
                for j in range(5):
                    u = (t * 8 + j * .21) % 1
                    s = -1 if j % 2 else 1
                    R.draw_drop(p, bx - 6 + s * (24 + 40 * u), 420 - 120 * u * (1 - u) * (1 + j % 3 * .3), 5 + j % 3,
                                int(235 * (1 - u) * min(1, u * 6)))
        GR = R.GROUND
        done = ramp(t, .86, .9, .97, 1)
        return {"pose": "side", "shadow": 165, "shadow_x": 270, "args": {
            "legs": legs, "bx": 176 + 28 * go, "by": 366 + 9 * k, "rot": 8 * k, "tail": .8 * sin(t * 3), "swing": 8 * c,
            "head": (272 + 34 * go + 34 * k, 262 + 86 * k + 4 * lap), "behind_head": behind, "front": front, "collar": k < .5,
            "face": {"turn": .8, "scale": .88, "nod": .75 * k, "eyes": "closed" if .28 < t < .8 else ("happy" if t > .85 else "open"),
                     "tongue": lap if k > .97 else (done * .7 if done > .1 else 0), "gaze": (.6, .7), "blush": .6 + .3 * done,
                     "tilt": 6 * k, "ear_l": 4 * lap, "ear_r": 4 * lap}}}
    if state == "attention":
        # loops while a reminder is on screen: ears up, bright eyes, a small wave
        w = ramp(t, .1, .25, .8, .95)
        return sit({"wide": 1.07, "open": blink(t, .97, w=.03), "mouth": .45 + .2 * sin(t * 2), "blush": .8,
                    "ear_l": 7 + 5 * sin(t * 3), "ear_r": 7 + 5 * sin(t * 3 + .5), "tilt": 5 * sin(t)},
                   hy=-5, breath=sin(t), tail=.9 * sin(t * 2), tail_up=.6, paw_r=w * (.8 + .13 * sin(t * 4)), swing=9 * sin(t * 2))
    if state == "love":
        k = ramp(t, .06, .2, .85, .97)
        beat = 1 + .1 * sin(t * 4)

        def heart(p):
            if k < .02:
                return
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QColor, QLinearGradient, QPen
            s = 27 * k * beat
            g = QLinearGradient(0, 372 - s, 0, 372 + s)
            g.setColorAt(0, QColor(255, 146, 178)); g.setColorAt(1, QColor(240, 82, 130))
            p.setPen(QPen(QColor(216, 64, 112), 2.4)); p.setBrush(g)
            p.drawPath(R.heart_path(256, 372, s))
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 190))
            p.drawEllipse(int(256 - s * .72), int(372 - s * .55), int(s * .42), int(s * .32))
            for s_ in (-1, 1):  # paws hugging the heart
                R.put(p, "paw", 256 + s_ * (34 + 4 * k), 386, -s_ * 24, .95, 1.05)
        return sit({"eyes": "happy" if k > .3 else "open", "mouth": .5 * k, "blush": .6 + .4 * k, "tilt": 6 * sin(t * 2) * k,
                    "ear_l": 5 * sin(t * 4), "ear_r": 5 * sin(t * 4)}, front=heart, tail=sin(t * 2), tail_up=.4 * k,
                   breath=sin(t * 2), lean=2 * sin(t * 2) * k)
    if state == "petting":
        k = ramp(t, 0, .15, .85, 1)
        return sit({"eyes": "closed" if .06 < t < .94 else "open", "blush": .6 + .4 * k, "tilt": 9 * sin(t * 2) * k, "nod": .15 * k,
                    "ear_l": -13 * k, "ear_r": -13 * k, "whisk": .7 * k},
                   hx=9 * sin(t * 2) * k, hy=7 * k, squash=.025 * k * (1 + sin(t * 4)), tail=.9 * sin(t * 2), breath=sin(t * 3))
    if state == "eating":
        k = ramp(t, .02, .15, .88, .97)
        bites = min(1, max(0, int((t - .2) / .13)) * .2)
        chew = max(0, sin((t - .2) / .13)) if .2 < t < .86 else 0

        def treat(p):
            if bites < 1 and t > .02:
                y = 332 - 60 * (1 - ease(t / .15))
                R.draw_treat(p, 256 + 14 * bites, y, 1.15 * ease(t / .1), bites, -6)
                for s_ in (-1, 1):
                    R.put(p, "paw", 256 + s_ * 34, 344, -s_ * 20, .85, .9)
        d = sit({"eyes": "happy" if t > .18 else "open", "wide": 1.1, "gaze": (0, .9), "mouth": .15 + .5 * chew if .15 < t < .88 else 0,
                 "tongue": .8 if t > .9 else 0, "blush": .6 + .4 * k, "nod": .5 * k},
                hy=5 * chew, tail=sin(t * 4), tail_up=.5 * k, breath=sin(t * 2), over=treat)
        return d
    if state == "playing":
        k = ramp(t, .04, .16, .86, .97)
        x = 256 + 96 * sin(t * 2)
        side = 1 if sin(t * 2) > 0 else -1
        bat = max(0, abs(sin(t * 2)) - .3) / .7

        def yarn(p):
            r = 31 * ease(t / .1) * (1 - ease((t - .93) / .07))
            if r > 1:
                hop = 26 * abs(sin(t * 4))
                p.setBrush(0)
                R.draw_yarn(p, x, R.GROUND - r + 6 - hop, r, x * 2.2)
        return sit({"turn": .55 * sin(t * 2) * k, "nod": .8 * k, "gaze": (sin(t * 2), .9), "wide": 1.05, "mouth": .5 * k, "blush": .8,
                    "tilt": 7 * sin(t * 2) * k, "ear_l": 6 * k, "ear_r": 6 * k},
                   hx=16 * sin(t * 2) * k, hy=8 * k, tail=1.2 * sin(t * 6), tail_up=.5 * k, lean=4 * sin(t * 2) * k,
                   paw_l=.32 * bat * k if side < 0 else 0, paw_r=.32 * bat * k if side > 0 else 0, over=yarn, swing=12 * sin(t * 4))
    if state == "dragged":
        return {"pose": "dangle", "shadow_a": 0, "args": {"sway": sin(t), "face": {
            "wide": 1.1, "open": blink(t, .5), "mouth": .35, "gaze": (0, -.5), "blush": .7, "ear_l": -5 + 3 * sin(t * 2),
            "ear_r": -5 - 3 * sin(t * 2)}}}
    if state == "react":
        k = ramp(t, 0, .18, .75, 1)
        return sit({"open": blink(t, .3, .48, w=.09), "wide": 1 + .06 * k, "tilt": 10 * k, "blush": .6 + .3 * k, "mouth": .4 * k,
                    "ear_l": 9 * sin(t * 3) * k, "ear_r": 8 * k}, squash=-.02 * k, tail=sin(t * 2), hy=-3 * k)
    if state == "grooming":
        k = ramp(t, .04, .2, .84, .98)
        lick = sin(t * 7) * k
        return sit({"eyes": "closed" if .16 < t < .88 else "open", "tongue": .5 + .5 * lick if .2 < t < .82 else 0,
                    "tilt": (8 + 4 * lick) * k, "nod": .5 * k, "turn": .25 * k, "ear_r": -6 * k},
                   paw_r=k * (.62 + .06 * lick), hy=(6 + 3 * lick) * k, hx=8 * k, tail=.6 * sin(t), breath=sin(t * 2))
    if state == "butterfly":
        a = 2 * math.pi * t * 1.5
        k = ramp(t, .05, .15, .88, .98)
        bx, by = 256 + 150 * math.sin(a), 118 + 46 * math.sin(a * 2) - 150 * (1 - k)
        swat = max(0, math.sin(a) - .55) / .45

        def fly(p):
            R.draw_butterfly(p, bx, by, abs(math.sin(t * 60)), 14 * math.cos(a))
        dx = math.sin(a)
        return sit({"turn": .6 * dx * k, "nod": -.7 * k, "gaze": (dx, -1), "wide": 1.06, "mouth": .4 * k, "blush": .8, "tilt": 5 * dx * k,
                    "ear_l": 6 * k, "ear_r": 6 * k}, hx=8 * dx * k, hy=-4 * k, tail=1.1 * sin(t * 4), tail_up=.6 * k, paw_r=swat * k * .95,
                   lean=2.5 * dx * k, top=fly)
    if state == "boxed":
        up, down = ramp(t, .26, .38, .89, .97), ramp(t, .07, .17, .89, .97)
        lid = ease(t / .07) * (1 - ease((t - .94) / .06))
        depth = 235 * down - 165 * up + 5 * sin(t * 4) * up
        return sit({"wide": 1.06, "gaze": (sin(t * 2) * up, -.1), "open": blink(t, .5, .66), "blush": .85, "mouth": .5 * ramp(t, .5, .56, .75, .8),
                    "tilt": 7 * sin(t * 2) * up, "ear_l": flick(t, .42), "ear_r": flick(t, .6)}, y=-depth, clip=462 if depth > 4 else None,
                   no_tail=.05 < t < .97, shadow=140, back=lambda p: R.draw_box(p, lid, False), top=lambda p: R.draw_box(p, lid, True))
    if state == "scratching":
        k = ramp(t, .08, .22, .82, .95)
        c = sin(t * 9) * k
        legs = [(64, -74 * k - 13 * c, 1 + .1 * k), (-58, 16 * k, 1), (54, -80 * k + 13 * c, 1 + .1 * k), (-66, 20 * k, 1)]
        pop = ease(t / .06) * (1 - ease((t - .96) / .04))
        return {"pose": "side", "back": lambda p: R.draw_post(p, 440, pop), "shadow": 150, "shadow_x": 280, "args": {
            "legs": legs, "bx": 214 + 8 * k, "by": 366 - 22 * k, "rot": -34 * k, "tail": .8 * sin(t * 3),
            "head": (312 - 2 * k, 262 - 54 * k + 3 * c),
            "face": {"turn": .75, "scale": .92, "eyes": "happy" if .2 < t < .85 else "open", "mouth": .5 * k, "blush": .9, "tilt": -6 * k + 2 * c}}}
    if state == "meditating":
        b = (1 - math.cos(2 * math.pi * t)) / 2  # 4 s in, 4 s out
        return sit({"eyes": "closed", "blush": .7 + .2 * b, "nod": -.2 * b, "ear_l": -3 * b, "ear_r": -3 * b}, breath=3.2 * b - .6,
                   hy=-3 * b, tail=.3 * sin(t))
    raise KeyError(state)


_app = None


def work(job):
    global _app
    from PySide6.QtGui import QGuiApplication
    _app = QGuiApplication.instance() or QGuiApplication([])
    import cat_rig as R
    state, i, n = job
    im = R.render(spec(state, i, n))
    if R.FRIEND:
        from PIL import Image
        return im.resize((384, 384), Image.LANCZOS).save(OUT / state / f"{i:03d}.webp", quality=84, alpha_quality=90, method=4)
    im.save(CAT / state / f"{i:03d}.webp", quality=88, alpha_quality=95, method=4)


def anchors():
    """Where hats, glasses and scarves go in every frame."""
    from PySide6.QtGui import QGuiApplication
    global _app
    _app = QGuiApplication.instance() or QGuiApplication([])
    import cat_rig as R
    out = {}
    for s, (_, n, _) in STATES.items():
        out[s] = []
        for i in range(n):
            R.ANCHORS = {}
            R.render(spec(s, i, n))
            out[s].append({k: [round(v, 3) for v in a] for k, a in R.ANCHORS.items()})
    R.ANCHORS = None
    (CAT / "anchors.json").write_text(json.dumps(out, separators=(",", ":")))


def extras():
    from PIL import Image
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPainterPath
    app = QGuiApplication.instance() or QGuiApplication([])
    import cat_rig as R
    # icon: her face on a pastel tile
    img = R.new_image(512, 512)
    p = R.hq(QPainter(img))
    p.scale(R.S, R.S)
    g = QLinearGradient(0, 0, 512, 512)
    g.setColorAt(0, QColor(255, 196, 218)); g.setColorAt(1, QColor(190, 178, 250))
    tile = QPainterPath(); tile.addRoundedRect(8, 8, 496, 496, 126, 126)
    p.fillPath(tile, g)
    p.setClipPath(tile)
    p.translate(256, 296); p.scale(1.72, 1.72)
    R.draw_head(p, 0, 0, {"wide": 1.12, "blush": .9})
    p.end()
    icon = R.to_pil(img).resize((512, 512), Image.LANCZOS)
    out = ROOT / "assets" / "icons"
    icon.resize((256, 256), Image.LANCZOS).save(out / "mimi.png")
    icon.save(out / "mimi.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    ill = ROOT / "assets" / "illustrations"
    R.render(sit({"eyes": "open", "wide": 1.05, "mouth": .8, "blush": .9, "tilt": -5}, paw_r=.85, tail=.6, tail_up=.5)).save(ill / "welcome.webp", quality=92)
    R.render(spec("sleeping_loaf", 6, 48)).save(ill / "sleepy.webp", quality=92)
    R.render(spec("drinking", 45, 92)).save(ill / "drinking.webp", quality=92)
    R.render(spec("love", 22, 52)).save(ill / "love.webp", quality=92)


def main():
    only = sys.argv[1:] or (FRIEND_STATES if FRIEND else list(STATES))
    jobs = []
    for s in only:
        shutil.rmtree(OUT / s, ignore_errors=True)
        (OUT / s).mkdir(parents=True)
        jobs += [(s, i, STATES[s][1]) for i in range(STATES[s][1])]
    with ProcessPoolExecutor(max(2, (os.cpu_count() or 4) // 2)) as ex:
        list(ex.map(work, jobs, chunksize=6))
    states = {s: v for s, v in STATES.items() if not FRIEND or s in FRIEND_STATES}
    (OUT / "manifest.json").write_text(json.dumps({s: {"fps": f, "frames": n, "loop": l} for s, (f, n, l) in states.items()}, indent=1))
    if not FRIEND:
        anchors()
        extras()
        import wardrobe
        wardrobe.main()
    print(len(jobs), "frames")


if __name__ == "__main__":
    main()
