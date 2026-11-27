"""Synthesize a soft wintery ambient track: pads + music-box arpeggio + sleigh shimmer."""
import numpy as np, wave, sys

SR = 44100
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 47.0
N = int(SR * DUR)
t = np.arange(N) / SR
rng = np.random.default_rng(7)
L = np.zeros(N); R = np.zeros(N)

def note(m): return 440.0 * 2 ** ((m - 69) / 12)

BPM = 84
beat = 60 / BPM
bar = beat * 4
# Am - F - C - G (classic wintery progression), 2 bars each? 1 bar each
chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]]
bass = [45, 41, 48, 43]

def env_adsr(n, a, r):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na)
    e[-nr:] *= np.linspace(1, 0, nr)
    return e

# Pads
nbars = int(DUR / bar) + 1
for b in range(nbars):
    ch = chords[b % 4]
    s = int(b * bar * SR); n = int(bar * 1.25 * SR)
    if s >= N: break
    n = min(n, N - s)
    tt = np.arange(n) / SR
    e = env_adsr(n, 0.9, 1.0)
    for i, m in enumerate(ch):
        f = note(m)
        for det, pan in ((-0.12, 0.3), (0.12, 0.7)):
            w = np.sin(2 * np.pi * (f + det) * tt) + 0.25 * np.sin(2 * np.pi * 2 * (f + det) * tt)
            L[s:s + n] += 0.035 * w * e * (1 - pan)
            R[s:s + n] += 0.035 * w * e * pan
    # bass
    fb = note(bass[b % 4])
    eb = env_adsr(n, 0.05, 0.8) * np.exp(-tt * 0.6)
    wb = np.sin(2 * np.pi * fb * tt)
    L[s:s + n] += 0.12 * wb * eb; R[s:s + n] += 0.12 * wb * eb

# Music box / glockenspiel arpeggio (8th notes)
pattern = [0, 2, 3, 1, 3, 2, 0, 3]
step = beat / 2
k = 0
while k * step < DUR - 0.5:
    b = int((k * step) // bar)
    ch = chords[b % 4]
    m = ch[pattern[k % 8]] + 24
    if b >= 1 or k % 2 == 0:
        s = int(k * step * SR); n = min(int(1.6 * SR), N - s)
        tt = np.arange(n) / SR
        f = note(m)
        w = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 2.756 * tt) * np.exp(-tt * 8)
             + 0.2 * np.sin(2 * np.pi * f * 5.404 * tt) * np.exp(-tt * 14))
        e = np.exp(-tt * 3.2) * np.minimum(1, tt / 0.003)
        pan = 0.5 + 0.3 * np.sin(k * 0.7)
        L[s:s + n] += 0.07 * w * e * (1 - pan)
        R[s:s + n] += 0.07 * w * e * pan
    k += 1

# Sleigh-bell shimmer on beats 2 & 4 after first 2 bars
k = 0
while k * beat < DUR:
    if k >= 8 and k % 2 == 1:
        s = int(k * beat * SR); n = min(int(0.35 * SR), N - s)
        tt = np.arange(n) / SR
        nz = rng.standard_normal(n)
        # crude high-pass
        nz = nz - np.convolve(nz, np.ones(6) / 6, mode='same')
        bells = sum(np.sin(2 * np.pi * f * tt) for f in (5200, 6300, 7400)) / 3
        w = (0.6 * nz + 0.4 * bells) * np.exp(-tt * 14)
        L[s:s + n] += 0.03 * w; R[s:s + n] += 0.03 * w
    k += 1

# Soft kick (felt) from bar 4 for subtle groove
k = 0
while k * beat < DUR:
    if k >= 16:
        s = int(k * beat * SR); n = min(int(0.3 * SR), N - s)
        tt = np.arange(n) / SR
        f = 55 + 70 * np.exp(-tt * 30)
        w = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 12)
        L[s:s + n] += 0.12 * w; R[s:s + n] += 0.12 * w
    k += 1

# simple stereo reverb-ish (multi-tap feedback delays)
def verb(x, taps=((0.031, .35), (0.047, .3), (0.073, .25), (0.113, .2), (0.167, .15))):
    y = x.copy()
    for d, g in taps:
        n = int(d * SR)
        for rep in range(1, 5):
            y[n * rep:] += x[:-n * rep] * (g ** rep)
    return y
L = verb(L); R = verb(R[::-1])[::-1] * 0 + verb(R)

# master fades
fade = np.ones(N)
fi, fo = int(1.5 * SR), int(3.0 * SR)
fade[:fi] = np.linspace(0, 1, fi); fade[-fo:] = np.linspace(1, 0, fo)
L *= fade; R *= fade
peak = max(np.abs(L).max(), np.abs(R).max())
L /= peak / 0.9; R /= peak / 0.9
out = np.stack([L, R], 1)
with wave.open(sys.argv[1], 'w') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((out * 32767).astype(np.int16).tobytes())
print('ok', DUR)
