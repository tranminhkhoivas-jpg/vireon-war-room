# Soundtrack for polish/demo-final.mp4 (Remotion Story, 139.5 s): a quiet synthesized music bed plus SFX on the animation cues.
# Everything is generated here (numpy + stdlib wave), so no licence questions. Cue times = Story.tsx part starts + in-scene delays.
# Run: python atenos-strategy/polish/audio.py   -> polish/audio.wav, then ffmpeg muxes it onto demo-final-silent.mp4.
import wave, pathlib
import numpy as np

SR, DUR = 48000, 139.5
N = int(SR * DUR)
rng = np.random.default_rng(7)
t_all = np.arange(N) / SR
mix = np.zeros(N)

def env(n, a=0.005, d=0.1):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)

def add(sig, at, gain):
    gain *= 1.6  # SFX sit above the bed
    i = int(at * SR); j = min(N, i + len(sig))
    if i < N: mix[i:j] += gain * sig[: j - i]

def tone(f, sec):
    return np.sin(2 * np.pi * f * np.arange(int(sec * SR)) / SR)

def noise(sec):
    return rng.standard_normal(int(sec * SR))

def smooth(x, k):  # moving average = crude low-pass
    return np.convolve(x, np.ones(k) / k, mode="same")

def pop():
    n = int(0.09 * SR); t = np.arange(n) / SR
    f = 300 + 700 * np.exp(-t / 0.02)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.03)

def tick():
    n = int(0.03 * SR); return tone(2200, 0.03) * env(n, 0.0005, 0.006)

def whoosh(sec=0.45):
    n = int(sec * SR); x = smooth(noise(sec), 24); x /= np.abs(x).max()
    return x * np.sin(np.pi * np.arange(n) / n) ** 2

def thud():
    n = int(0.3 * SR); t = np.arange(n) / SR
    body = np.sin(2 * np.pi * np.cumsum(90 * np.exp(-t / 0.15) + 45) / SR) * env(n, 0.002, 0.09)
    return body + 0.3 * smooth(noise(0.3), 6) / 3 * env(n, 0.001, 0.02)

def crack():
    out = np.zeros(int(1.2 * SR))
    for k, at in enumerate([0, 0.18, 0.31, 0.55, 0.8, 1.0]):
        b = np.diff(noise(0.12), prepend=0) * env(int(0.12 * SR), 0.0005, 0.025) * (1 - k * 0.1)
        i = int(at * SR); out[i:i + len(b)] += b[: len(out) - i]
    return out / np.abs(out).max()

def ding(f=1320):
    n = int(0.7 * SR)
    return (tone(f, 0.7) + 0.4 * tone(f * 1.5, 0.7) + 0.2 * tone(f * 2, 0.7)) / 1.6 * env(n, 0.002, 0.18)

def buzz():
    n = int(0.25 * SR); x = np.sign(tone(130, 0.25)) * 0.6 + tone(65, 0.25) * 0.4
    return smooth(x, 12) * env(n, 0.003, 0.08)

# ---- music bed: slow pad (Am - F - C - G, 4 s each) + soft plucked arpeggio at 96 bpm ----
CH = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [261.63, 329.63, 392.0], [196.0, 246.94, 293.66]]
pad = np.zeros(N)
for c in range(int(DUR // 4) + 1):
    i = int(c * 4 * SR); n = min(N - i, int(5.2 * SR))
    if n <= 0: break
    t = np.arange(n) / SR
    e = np.minimum(1, t / 0.6) * np.minimum(1, (5.2 - t) / 1.2).clip(0)  # chords overlap 1.2 s, no dip
    for f in CH[c % 4]:
        pad[i:i + n] += e * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2.003 * t)) / 3
beat = 60 / 96 / 2  # eighth notes
arp = np.zeros(N)
for k in range(int(DUR / beat)):
    at = k * beat; chord = CH[int(at // 4) % 4]; f = chord[[0, 1, 2, 1][k % 4]] * 2
    n = int(0.35 * SR); i = int(at * SR); s = tone(f, 0.35) * env(n, 0.003, 0.09)
    j = min(N, i + n); arp[i:j] += s[: j - i]
fade = np.minimum(1, t_all / 2) * np.minimum(1, (DUR - t_all) / 3)
music = (0.06 * pad + 0.04 * arp) * fade
# quieter under the walkthrough (64-114.5 s) so the captions carry it, back up for the close
duck = np.interp(t_all, [0, 63, 65, 113.5, 115.5, DUR], [1, 1, 0.75, 0.75, 1, 1])
mix += music * duck

# ---- SFX on Story.tsx cues (part starts: title 0, open 4, how 25, chart 40, numbers 50, walk 64, close 114.5, end 133.5) ----
for at in [4, 25, 40, 50, 64, 114.5, 133.5]: add(whoosh(), at - 0.2, 0.10)
for i in range(6): add(pop(), (6 + 4 * i) / 30, 0.22)                      # title words
add(thud(), 6.0, 0.5)                                                       # APPROVED stamp
for i in range(4): add(pop(), 10.5 + i * 0.6, 0.2); add(tick(), 10.83 + i * 0.6, 0.25)  # world actors + bubbles
add(crack(), 20.0, 0.35)                                                    # plan slide cracks
for at in [25.5, 27, 29, 31, 32.5]: add(pop(), at, 0.2)                     # how-it-works boxes
for at in [26.5, 28.5, 30.5, 32, 33.5]: add(whoosh(0.3), at, 0.06)          # arrows draw
for k in range(3):                                                          # response chart: each answer inks its line
    for i in range(8): add(tick(), 40 + 1.2 + 2.4 * k + i * 4 / 30, 0.28)
add(ding(990), 44.6, 0.22)                                                  # surprise diamond
for at, dur in [(51, 20 / 30), (54, 20 / 30), (58, 10 / 30)]:               # stats pop + count-up ticks
    add(pop(), at, 0.25)
    for q in np.arange(0, dur, 1 / 30 * 2): add(tick(), at + q, 0.12)
add(whoosh(0.25), 56, 0.12)                                                 # 52 of 60 struck out
for at in [64 + x for x in [3, 7.5, 17.5, 22.5, 28, 32.5, 38, 44.5]]: add(whoosh(0.35), at - 0.15, 0.05)  # walkthrough cuts
for i in range(3): add(pop(), 115 + i * 1.8, 0.2); add(buzz(), 115.9 + i * 1.8, 0.22)  # usual ways, crossed out
for i in range(4): add(ding(1320), 124.1 + i * 1.3, 0.2)                    # four checks
add(pop(), 128.5, 0.22)                                                     # one-page card
add(pop(), 133.7, 0.2); add(pop(), 134.4, 0.2)
end = np.zeros(int(3 * SR))                                                 # closing chord
for f in [261.63, 329.63, 392.0, 523.25]: end += tone(f, 3) * env(len(end), 0.01, 0.9) / 4
add(end, 134.5, 0.25)

out = np.tanh(mix * 1.4) / np.tanh(1.4) * 0.9
pcm = (np.clip(out, -1, 1) * 32767).astype(np.int16)
p = pathlib.Path(__file__).with_name("audio.wav")
with wave.open(str(p), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print(p, f"{DUR}s peak {np.abs(out).max():.2f} rms {np.sqrt((out**2).mean()):.3f}")
