#!/usr/bin/env python3
"""
Synthesizes the sounds of the alarm clock (DESIGN.md sections 6 and 12). Nothing is random, so two runs give
identical files.

    src/sounds/<name>.snd    what the BUSY Bar plays: raw 16-bit little-endian mono PCM at 44.1 kHz, no header
    tools/sounds/<name>.wav  the same sounds as WAV files, to listen to on a computer (not committed)
    tools/sounds.json        every sound with its length, its level and when it plays: make_art.py copies it into
                             clock.json, and the code needs the lengths (AudioStop is only legal while one plays)

    ../../.tools/venv/bin/python tools/make_sounds.py    (from the app folder; no packages needed)

Four alarm tones, each in two files: `<tone>_soft.snd` and `<tone>_loud.snd`. The bar cannot change the volume of
one sound, so an alarm gets louder by switching files and by leaving shorter gaps (the ring stages of clock.json).
A file holds only the phrase, with no silence after it: the code's timer makes the gaps, and a second of silence
would cost 88 KB.

    chime   two bell notes, falling: ding, dong
    birds   a few chirps, each a quick upward whistle
    beeps   the alarm clock everybody knows, with round edges: four short beeps
    rise    four marimba notes going up

The soft file of a tone is the same phrase, low and mellow (peak 0.25, almost a pure tone). The loud file is at
full level and has more overtones, which a small speaker turns into loudness.

The rules checked at the end: every file starts and ends at zero (no click), soft files peak at 0.25 and loud ones
at 0.92, the interface sounds stay under 0.4, and everything together stays under 600 KB.
"""

import json
import math
import struct
import wave
from pathlib import Path

RATE = 44100
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "sounds"
PREVIEW = ROOT / "tools" / "sounds"
TAU = 2 * math.pi

SOFT_PEAK = 0.25
LOUD_PEAK = 0.92
UI_PEAK = 0.36
BUDGET_BYTES = 600 * 1024

C5, D5, E5, F5, G5, A5, C6, E6, G6 = 523.25, 587.33, 659.25, 698.46, 783.99, 880.0, 1046.5, 1318.5, 1567.98


def silence(seconds):
    return [0.0] * round(seconds * RATE)


def mix(parts, seconds):
    """Adds sounds that start at their own times into one buffer of the given length."""
    buf = silence(seconds)
    for at, part in parts:
        start = round(at * RATE)
        for i, v in enumerate(part[: len(buf) - start]):
            buf[start + i] += v
    return buf


def bell(freq, seconds, decay, bright=0.0):
    """A struck bell: a fundamental with partials that die sooner the higher they are. `bright` adds the upper
    partials (0 = nearly a pure tone, 1 = a small brass bell)."""
    partials = [(1.0, 1.0, 1.0), (2.0, 0.22 + 0.3 * bright, 0.6), (3.0, 0.05 + 0.4 * bright, 0.42), (4.2, 0.3 * bright, 0.3), (5.4, 0.18 * bright, 0.2)]
    out = []
    for i in range(round(seconds * RATE)):
        t = i / RATE
        v = sum(level * math.sin(TAU * freq * ratio * t) * math.exp(-t / (decay * life)) for ratio, level, life in partials)
        out.append(v * min(1.0, t / 0.004))
    return out


def marimba(freq, seconds, decay, bright=0.0):
    """A wooden bar: the fundamental, the fourth harmonic that a marimba bar is tuned to, and a knock."""
    out = []
    for i in range(round(seconds * RATE)):
        t = i / RATE
        v = math.sin(TAU * freq * t) * math.exp(-t / decay)
        v += (0.25 + 0.45 * bright) * math.sin(TAU * freq * 4 * t) * math.exp(-t / (decay * 0.25))
        v += (0.08 + 0.3 * bright) * math.sin(TAU * freq * 10 * t) * math.exp(-t / (decay * 0.06))
        out.append(v * min(1.0, t / 0.002))
    return out


def chirp(f0, f1, seconds, bend=1.0, overtone=0.0):
    """One bird note: a whistle that slides from f0 to f1, swelling and dying away."""
    out, phase = [], 0.0
    count = round(seconds * RATE)
    for i in range(count):
        part = i / count
        phase += TAU * (f0 + (f1 - f0) * part**bend) / RATE
        env = math.sin(math.pi * part) ** 0.8
        out.append(env * (math.sin(phase) + overtone * math.sin(2 * phase)))
    return out


def beep(freq, seconds, edge=0.0):
    """A beep with round corners: a sine, with a little of its third and fifth harmonics when `edge` is up."""
    out = []
    for i in range(round(seconds * RATE)):
        t = i / RATE
        w = TAU * freq * t
        v = math.sin(w) + edge * (math.sin(3 * w) / 3 + math.sin(5 * w) / 5)
        out.append(v * min(1.0, t / 0.006, (seconds - t) / 0.010))
    return out


def glide(f0, f1, seconds):
    out, phase = [], 0.0
    count = round(seconds * RATE)
    for i in range(count):
        part = i / count
        phase += TAU * (f0 + (f1 - f0) * part) / RATE
        out.append((math.sin(phase) + 0.15 * math.sin(2 * phase)) * math.sin(math.pi * part) ** 0.6)
    return out


def finish(samples, peak):
    """Fades the two ends to zero and scales the sound to its peak level."""
    count = len(samples)
    lead, tail = round(0.002 * RATE), round(0.012 * RATE)
    shaped = [v * min(1.0, i / lead, (count - 1 - i) / tail) for i, v in enumerate(samples)]
    top = max(abs(v) for v in shaped)
    return [v * peak / top for v in shaped]


# ------------------------------------------------------------------------------------------------- the sounds


def chime(loud):
    bright = 0.75 if loud else 0.0
    notes = [(0.0, G5, 0.75), (0.30, E5, 0.45)]
    parts = [(at, [v * (1.0 if n == 0 else 0.9) for v in bell(f, d, 0.22, bright)]) for n, (at, f, d) in enumerate(notes)]
    if loud:  # the same two notes an octave up, quietly: a second, smaller bell
        parts += [(at, [v * 0.3 for v in bell(f * 2, d, 0.12, 0.4)]) for at, f, d in notes]
    return mix(parts, 0.75)


def birds(loud):
    if not loud:
        notes = [(0.00, 2500, 3500, 0.09), (0.16, 2700, 3900, 0.09), (0.36, 2400, 3300, 0.07), (0.47, 2600, 3700, 0.12)]
        return mix([(at, chirp(a, b, d, 0.7)) for at, a, b, d in notes], 0.65)
    notes = [(0.00, 2500, 3700, 0.08), (0.11, 2800, 4100, 0.08), (0.24, 2500, 3600, 0.06), (0.32, 2700, 3900, 0.06), (0.40, 2900, 4200, 0.06), (0.52, 4200, 2600, 0.20)]
    return mix([(at, chirp(a, b, d, 0.7, 0.35)) for at, a, b, d in notes], 0.75)


def beeps(loud):
    freq, edge = (G6, 0.5) if loud else (C6 * 1.25, 0.0)
    return mix([(k * 0.14, beep(freq, 0.075, edge)) for k in range(4)], 0.56)


def rise(loud):
    bright = 0.8 if loud else 0.0
    notes = [(0.00, C5, 0.30), (0.15, E5, 0.30), (0.30, G5, 0.30), (0.45, C6, 0.30)]
    return mix([(at, marimba(f, d, 0.16, bright)) for at, f, d in notes], 0.75)


TONES = [
    ("chime", "CHIME", chime, "two bell notes, falling: ding, dong", "the same bell with its upper partials and a small second bell an octave up"),
    ("birds", "BIRDS", birds, "four chirps, each a quick upward whistle", "six chirps, closer together, with an overtone, the last one falling"),
    ("beeps", "BEEPS", beeps, "four short round beeps, a pure tone", "the same four beeps a fifth higher, with an edge"),
    ("rise", "RISE", rise, "four marimba notes going up: C E G C", "the same four notes with the bar's knock and its bright overtone"),
]


def interface():
    """The small sounds of the keys: soft, because the clock stands beside a bed."""
    return [
        ("on", mix([(0, bell(C5, 0.09, 0.05, 0.2)), (0.07, bell(G5, 0.09, 0.06, 0.2))], 0.16), "an alarm is switched on (Start on its card, or leaving the edit)", "two quick notes going up"),
        ("off", mix([(0, bell(G5, 0.09, 0.05, 0.2)), (0.07, bell(C5, 0.09, 0.06, 0.2))], 0.16), "an alarm is switched off (Start on its card)", "the same two notes going down"),
        ("snooze", glide(520, 370, 0.25), "the alarm is snoozed", "a soft low slide down, a yawn"),
        ("stop", mix([(0, bell(C5, 0.2, 0.09, 0.3)), (0.1, bell(E5, 0.2, 0.09, 0.3)), (0.2, bell(G5, 0.3, 0.14, 0.3))], 0.5), "the alarm is switched off after ringing (a button held)", "three warm notes going up, the last one held"),
    ]


def write(name, samples):
    """Writes one sound as .snd and as a WAV preview; returns its bytes."""
    assert samples[0] == 0.0 and abs(samples[-1]) < 1e-9, f"{name}: does not start and end at zero"
    pcm = b"".join(struct.pack("<h", max(-32767, min(32767, round(v * 32767)))) for v in samples)
    OUT.mkdir(parents=True, exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.snd").write_bytes(pcm)
    with wave.open(str(PREVIEW / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return len(pcm)


def main():
    listing, tones, total = [], [], 0

    def add(name, samples, peak, kind, when, character):
        nonlocal total
        shaped = finish(samples, peak)
        size = write(name, shaped)
        total += size
        ms = round(len(shaped) / RATE * 1000)
        listing.append({"name": name, "file": f"sounds/{name}.snd", "ms": ms, "bytes": size, "peak": peak, "kind": kind, "when": when, "character": character})
        print(f"src/sounds/{name}.snd: {ms:>4} ms  peak {peak:.2f}  {size:>6} bytes")
        return ms

    for key, label, make, soft_words, loud_words in TONES:
        soft_ms = add(f"{key}_soft", make(False), SOFT_PEAK, "alarm, soft", f"the {label} alarm in its first two stages, and its preview in the edit", soft_words)
        loud_ms = add(f"{key}_loud", make(True), LOUD_PEAK, "alarm, loud", f"the {label} alarm from its third stage on", loud_words)
        tones.append({"key": key, "label": label, "soft": f"sounds/{key}_soft.snd", "loud": f"sounds/{key}_loud.snd", "soft_ms": soft_ms, "loud_ms": loud_ms})
    for name, samples, when, character in interface():
        add(name, samples, UI_PEAK, "interface", when, character)

    # The rules.
    for entry in listing:
        raw = (OUT / f"{entry['name']}.snd").read_bytes()
        assert len(raw) % 2 == 0 and raw[:2] == b"\0\0" and raw[-2:] == b"\0\0", entry["name"]
        top = max(abs(v) for (v,) in struct.iter_unpack("<h", raw)) / 32767
        want = entry["peak"]
        assert abs(top - want) < 0.002, f"{entry['name']}: peak {top:.3f}, not {want}"
    for tone in tones:
        assert tone["soft_ms"] <= 800 and tone["loud_ms"] <= 800, f"{tone['key']}: a phrase has to fit the shortest gap of the ring stages"
    assert LOUD_PEAK / SOFT_PEAK > 3.5, "the loud file has to be clearly louder: at least 11 dB"
    assert total <= BUDGET_BYTES, f"{total} bytes of sound: over the budget of {BUDGET_BYTES}"
    assert sorted(p.name for p in OUT.glob("*.snd")) == sorted(f"{e['name']}.snd" for e in listing), "src/sounds holds a file this script does not write"

    data = {"rate": RATE, "format": "raw 16-bit little-endian mono PCM, no header", "total_bytes": total, "tones": tones, "sounds": listing}
    target = ROOT / "tools" / "sounds.json"
    target.write_text(json.dumps(data, indent=1) + "\n")
    print(f"{len(listing)} sounds, {total} bytes ({total / 1024:.0f} KB of {BUDGET_BYTES // 1024} KB); tools/sounds.json written; previews in tools/sounds/")


if __name__ == "__main__":
    main()
