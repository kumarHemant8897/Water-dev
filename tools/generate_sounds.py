"""Synthesise Mimi's gentle sound effects (original, no samples).  Usage: python tools/generate_sounds.py"""
import array
import math
import random
import wave
from pathlib import Path

SR = 32000
OUT = Path(__file__).resolve().parent.parent / "assets" / "sounds"


def save(name, samples, peak):
    m = max(abs(s) for s in samples) or 1
    fade = int(SR * .008)
    n = len(samples)
    data = array.array("h", (int(s / m * peak * 32767 * min(1, i / fade, (n - 1 - i) / fade)) for i, s in enumerate(samples)))
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(data.tobytes())


def lerp(points, t):
    for (a, x), (b, y) in zip(points, points[1:]):
        if t <= b:
            k = (t - a) / (b - a)
            k = k * k * (3 - 2 * k)
            return x + (y - x) * k
    return points[-1][1]


def meow(dur, pitch, f1, f2, amp):
    """Harmonic voice shaped by two moving formants."""
    out, ph = [], 0.0
    for i in range(int(SR * dur)):
        t = i / SR / dur
        f0 = lerp(pitch, t) * (1 + .012 * math.sin(2 * math.pi * 6 * t * dur))
        ph += 2 * math.pi * f0 / SR
        a, b, s = lerp(f1, t), lerp(f2, t), 0
        for h in range(1, 9):
            f = f0 * h
            g = math.exp(-((f - a) / 330) ** 2) + .55 * math.exp(-((f - b) / 420) ** 2) + .05 / h
            s += g * math.sin(ph * h)
        out.append(s * lerp(amp, t))
    return out


def bell(freqs, dur, gap):
    out = [0.0] * int(SR * dur)
    for k, f in enumerate(freqs):
        st = int(k * gap * SR)
        for i in range(st, len(out)):
            t = (i - st) / SR
            out[i] += (math.sin(2 * math.pi * f * t) + .3 * math.sin(4 * math.pi * f * t) * math.exp(-6 * t)) * math.exp(-4.5 * t) * min(1, t * 200)
    return out


def blips(times, f0, f1, d, dur):
    out = [0.0] * int(SR * dur)
    for st in times:
        ph = 0
        for i in range(int(d * SR)):
            t = i / SR / d
            ph += 2 * math.pi * (f0 + (f1 - f0) * t) / SR
            j = int(st * SR) + i
            if j < len(out):
                out[j] += math.sin(ph) * math.sin(math.pi * t) ** 1.5
    return out


def lowpass(x, k):
    y, out = 0, []
    for v in x:
        y += k * (v - y)
        out.append(y)
    return out


def main():
    rnd = random.Random(3)
    save("meow", meow(.62, [(0, 520), (.25, 760), (.6, 690), (1, 470)], [(0, 500), (.35, 1050), (1, 560)],
                      [(0, 2300), (.4, 1800), (1, 1000)], [(0, 0), (.15, .8), (.6, 1), (1, 0)]), .34)
    save("mew", meow(.3, [(0, 720), (.4, 940), (1, 780)], [(0, 700), (.5, 1150), (1, 800)],
                     [(0, 2300), (1, 1500)], [(0, 0), (.25, 1), (1, 0)]), .26)
    noise = lowpass(lowpass([rnd.uniform(-1, 1) for _ in range(int(SR * 2.2))], .09), .14)
    save("purr", [(noise[i] * 3 + .3 * math.sin(2 * math.pi * 96 * i / SR)) * (.25 + .75 * max(0, math.sin(2 * math.pi * 23 * i / SR)))
                  * (.6 + .4 * math.sin(2 * math.pi * .9 * i / SR)) * min(1, (2.2 - i / SR) * 2) for i in range(len(noise))], .30)
    save("reminder", bell([783.99, 987.77, 1174.66], 1.5, .16), .24)
    save("drink", blips([.05, .32, .59, .86, 1.13], 380, 820, .1, 1.35), .24)
    save("treat", [a + b for a, b in zip(lowpass([rnd.uniform(-1, 1) * (1 if (i / SR) % .2 < .05 else 0) for i in range(int(SR * .8))], .3),
                                         blips([.62], 700, 1300, .12, .8))], .2)
    save("pop", blips([0.01], 420, 980, .09, .13), .2)
    save("yay", bell([659.26, 783.99, 1046.5, 1318.5], 1.3, .09), .22)


if __name__ == "__main__":
    main()
