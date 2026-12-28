"""Music and effects made in code. 100 BPM, A minor: Am F C G. Effects are CC0 files from the sound-effects kit."""
import json, subprocess, sys
import numpy as np
SR = 48000; D = json.load(open("cues.json")); T = D["length"]; N = int(SR * (T + 0.5)); out = np.zeros((N, 2)); music = np.zeros((N, 2)); rng = np.random.default_rng(4)
beat = 0.6; bar = 4 * beat; drop = D["drop"]; end = D["end"]
def put(buf, sig, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= N or i < 0: return
    s = sig[: N - i]; buf[i:i + len(s), 0] += s * gain * np.cos((pan + 1) * np.pi / 4) * 1.2; buf[i:i + len(s), 1] += s * gain * np.sin((pan + 1) * np.pi / 4) * 1.2
f = lambda m: 440 * 2 ** ((m - 69) / 12)
def low(x, cut):  # smooth low pass in the frequency domain
    X = np.fft.rfft(x); w = np.fft.rfftfreq(len(x), 1 / SR); return np.fft.irfft(X / np.sqrt(1 + (w / cut) ** 6), len(x))
def pad(notes, d, cut):
    t = np.arange(int(SR * (d + 1.2))) / SR; x = sum(np.sin(2 * np.pi * f(n) * (1 + c) * t + p) + 0.35 * np.sin(4 * np.pi * f(n) * (1 + c) * t) for n in notes for c, p in ((-0.0016, 0), (0.0016, 1.3)))
    return low(x, cut) * np.minimum(1, t / 0.7) * np.clip((d + 1.2 - t) / 1.2, 0, 1) / len(notes) / 2
def pluck(n, d=1.1):
    t = np.arange(int(SR * d)) / SR; return (np.sin(2 * np.pi * f(n) * t) + 0.4 * np.sin(4 * np.pi * f(n) * t) * np.exp(-t * 9) + 0.15 * np.sin(6 * np.pi * f(n) * t) * np.exp(-t * 16)) * np.exp(-t * 4.6) * np.minimum(1, t / 0.004)
def bass(n, d):
    t = np.arange(int(SR * d)) / SR; return np.tanh(1.6 * np.sin(2 * np.pi * f(n) * t)) * np.minimum(1, t / 0.01) * np.clip((d - t) / 0.08, 0, 1)
t = np.arange(int(SR * 0.32)) / SR; kick = np.sin(2 * np.pi * (46 * t + 9 * (1 - np.exp(-t * 34)))) * np.exp(-t * 13)
t = np.arange(int(SR * 0.05)) / SR; hat = rng.normal(size=len(t)) * np.exp(-t * 110); hat -= low(hat, 7000)
t = np.arange(int(SR * 0.2)) / SR; clap = rng.normal(size=len(t)) * np.exp(-t * 26); clap = low(clap, 5200) - low(clap, 900)
CH = [([57, 60, 64, 71], 33), ([53, 57, 60, 67], 29), ([55, 60, 64, 67], 36), ([55, 59, 62, 69], 31)]; ARP = [0, 2, 1, 3, 2, 1, 3, 2]
first = drop - bar * int(drop / bar); k = 0; at = first - bar
while at < T:
    notes, root = CH[k % 4]; on = at >= drop - 0.01 and at < end - 0.1; quiet = any(a <= at < b for a, b in D["quiet"])
    if at >= 0: put(music, pad(notes, bar, 900 if not on else 1500), at, 0.34)
    if on or at < 0:
        pass
    for s in range(8):
        w = at + s * beat / 2
        if w >= 0 and (on or s % 2 == 0): put(music, pluck(notes[ARP[s]] + 12), w, 0.12 if on else 0.07, 0.5 * (-1) ** s); put(music, pluck(notes[ARP[s]] + 12), w + 0.45, 0.035, -0.6 * (-1) ** s)
    if on and not quiet:
        for b in range(4): put(music, kick, at + b * beat, 0.42)
        for b in (1, 3): put(music, clap, at + b * beat, 0.12)
        for s in range(8): put(music, hat, at + s * beat / 2, 0.05 if s % 2 else 0.025, 0.3)
        for b, d in ((0, 1.4), (2.5, 0.5), (3, 0.9)): put(music, bass(root, d * beat), at + b * beat, 0.16)
    at += bar; k += 1
K = "skills/sound-effects/sfx/"
def load(p):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", K + p, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout; x = np.frombuffer(raw, np.float32).astype(float); return x / max(1e-6, np.abs(x).max())
S = {n: load(p) for n, p in {"click": "kit/click.ogg", "pop": "kit/pop.ogg", "tick": "kit/tick.ogg", "whoosh": "kit/whoosh.ogg", "impact": "kit/impact.ogg", "riser": "kit/riser.ogg", "ding": "ding/kenney-interface-confirmation-001.ogg"}.items()}
for t0, name, gain in D["sfx"]:
    x = S[name]; peak = int(np.abs(x).argmax()) / SR; put(out, x, max(0, t0 - (peak if name in ("whoosh", "riser") else 0)), gain)
def voice(p, far):
    chain = "highpass=f=140,equalizer=f=3000:t=q:w=1.2:g=3,acompressor=threshold=-20dB:ratio=3:attack=5:release=90,aecho=0.8:0.7:38|71:0.22|0.13" if far else "highpass=f=80,equalizer=f=220:t=q:w=1:g=1.5,equalizer=f=4200:t=q:w=1.2:g=2.5,acompressor=threshold=-20dB:ratio=3:attack=6:release=110"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-af", chain, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout; x = np.frombuffer(raw, np.float32).astype(float); return x * 0.13 / np.sqrt(np.mean(x[np.abs(x) > 0.01] ** 2))
duck = np.ones(N); said = np.zeros((N, 2))
for i, (name, at) in enumerate(D["voice"]):
    far = name[0] == "p"; x = voice(f"vo/{name}-t.wav", far); put(said, x, at, 0.95 if far else 1.1, (-0.55, 0.55, -0.3, 0.2)[i % 4] if far else 0); a, b = int(at * SR), min(N, int(at * SR) + len(x)); duck[max(0, a - SR // 8):b + SR // 6] = 0.34
k = int(SR * 0.09); duck = np.convolve(duck, np.ones(k) / k, mode="same")
tt = np.arange(N) / SR; fade = np.clip(tt / 0.25, 0, 1) * np.clip((T - tt) / 0.9, 0, 1); mix = music * (fade * duck)[:, None] * 0.95 + out * (0.45 + 0.55 * duck)[:, None] + said; mix = np.tanh(mix * 1.05)
raw = (np.clip(mix[: int(SR * T)], -1, 1) * 32767).astype("<i2").tobytes()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ac", "2", "-ar", str(SR), "-i", "-", "-af", "loudnorm=I=-15:TP=-1.5:LRA=9", "-ar", str(SR), "a/sound.wav"], input=raw, check=True)
