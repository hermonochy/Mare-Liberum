"""Make the sounds in assets/audio. Needs numpy and soundfile; the game needs neither.

    python tools/bake_sounds.py                 everything
    python tools/bake_sounds.py splash thunder  only these

A sound with several takes is written as name_1.ogg, name_2.ogg and so on, and the game picks between them.
Any of them can be replaced by a recording of the same name, as .ogg or .wav.
"""
import sys
import zlib
from pathlib import Path

import numpy as np
import soundfile

RATE = 44100
ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "audio"
CREAKING_HULL = ROOT / "tools" / "recordings" / "wooden_hull_creak.mp3"
TAU = 2 * np.pi
RECIPES = {}


def recipe(takes=1, peak=0.9):
    def register(function):
        RECIPES[function.__name__] = (function, takes, peak)
        return function
    return register


def seconds(length):
    return int(length * RATE)


def clock(length):
    return np.arange(seconds(length)) / RATE


def spectrum_shaped(signal, response):
    """Filter a whole sound at once. The result joins up end to end, so a loop stays a loop."""
    frequencies = np.fft.rfftfreq(len(signal), 1 / RATE)
    return np.fft.irfft(np.fft.rfft(signal) * response(np.maximum(frequencies, 1.0)), len(signal))


def band(low, high, steepness=4):
    return lambda f: 1 / np.sqrt((1 + (low / f) ** (2 * steepness)) * (1 + (f / high) ** (2 * steepness)))


def noise(rng, length, low=20, high=18000, steepness=3, tilt=0.0):
    """Noise between two pitches. A tilt of -3 loses three decibels an octave, like most things outdoors."""
    shape = band(low, high, steepness)
    signal = spectrum_shaped(rng.standard_normal(seconds(length)), lambda f: shape(f) * (f / np.sqrt(low * high)) ** (tilt / 6.02))
    return signal / (np.sqrt(np.mean(signal ** 2)) + 1e-9)


def swell(rng, length, slowest, fastest, floor=0.0):
    """A slow wandering level between floor and 1 that ends where it began."""
    count = seconds(length)
    cycles = np.arange(max(1, int(slowest * length)), max(2, int(fastest * length)) + 1)
    phase = np.arange(count) / count * TAU
    wander = sum(np.cos(phase * k + rng.uniform(0, TAU)) * rng.uniform(0.4, 1.0) / np.sqrt(k) for k in cycles)
    wander = (wander - wander.min()) / (np.ptp(wander) + 1e-9)
    return floor + (1 - floor) * wander


def pulse(length, attack, decay, curve=1.0):
    t = clock(length)
    return (1 - np.exp(-t / max(attack, 1e-4))) ** curve * np.exp(-t / decay)


def ringing(rng, length, pitches, decays, levels):
    """A struck object: a handful of tones dying away together."""
    t = clock(length)
    return sum(level * np.sin(TAU * pitch * t + rng.uniform(0, TAU)) * np.exp(-t / decay)
               for pitch, decay, level in zip(pitches, decays, levels))


def blast(rng, length, decays):
    """A burst of noise in which each octave dies at its own rate. decays maps a pitch to seconds."""
    result = np.zeros(seconds(length))
    t = clock(length)
    for pitch, (decay, level) in decays.items():
        result += noise(rng, length, pitch / 1.42, pitch * 1.42, 3) * np.exp(-t / decay) * level
    return result


def drive(signal, amount):
    return np.tanh(signal * amount) / np.tanh(amount)


def add(track, piece, at=0.0, level=1.0, wrap=False):
    """Lay one sound into another. With wrap, whatever runs off the end comes round to the beginning."""
    start = seconds(at) if at >= 0 else 0
    if wrap:
        positions = (start + np.arange(len(piece))) % len(track)
        np.add.at(track, positions, piece * level)
        return
    end = min(len(track), start + len(piece))
    if end > start:
        track[start:end] += piece[:end - start] * level


def echoed(rng, signal, length, echoes, tail_level, tail_decay, ceiling):
    """The same sound heard with the water and the hills answering it."""
    out = np.zeros(seconds(length))
    add(out, signal)
    for delay, level, dullness in echoes:
        add(out, spectrum_shaped(np.pad(signal, (0, seconds(0.1))), band(40, dullness, 2)), delay, level)
    answer = blast(rng, length, {60: (tail_decay * 1.2, 1.0), 120: (tail_decay, 0.9), 240: (tail_decay * 0.75, 0.6), 480: (tail_decay * 0.5, 0.35), 960: (tail_decay * 0.3, 0.18)})
    answer *= 1 - np.exp(-clock(length) / 0.05)
    size = 2 * max(len(out), len(answer))
    wet = np.fft.irfft(np.fft.rfft(np.abs(signal[:seconds(0.08)]).sum() * 0.0004 * answer, size), size)[:len(out)]
    return out + spectrum_shaped(wet, band(35, ceiling, 2)) * tail_level


def bubbles(rng, length, count, low, high, start=0.0, end=None, decay=(0.008, 0.03)):
    """Water closing over air. Each bubble is a short tone that rises as it shrinks."""
    out = np.zeros(seconds(length))
    for _ in range(count):
        at = rng.uniform(start, end if end is not None else length)
        pitch, fade = np.exp(rng.uniform(np.log(low), np.log(high))), rng.uniform(*decay)
        t = clock(min(fade * 6, 0.5))
        tone = np.sin(TAU * (pitch * t + pitch * rng.uniform(0.6, 2.5) * t ** 2)) * np.exp(-t / fade) * np.minimum(1, t / 0.0015)
        add(out, tone, at, rng.uniform(0.2, 1.0) * (low / pitch) ** 0.3, wrap=end is None)
    return out


def fractures(rng, length, count, low, high, spread, decay=(0.003, 0.02)):
    """Timber giving way: many small dry cracks, thick at first and then thinning out."""
    out = np.zeros(seconds(length))
    for _ in range(count):
        at = min(rng.exponential(spread), length - 0.05)
        pitches = np.exp(rng.uniform(np.log(low), np.log(high), 5))
        chip = ringing(rng, 0.06, pitches, rng.uniform(*decay, 5), rng.uniform(0.3, 1.0, 5)) + noise(rng, 0.06, low, high) * pulse(0.06, 0.0003, 0.003) * 1.4
        add(out, chip, at, rng.uniform(0.25, 1.0) * np.exp(-at / (spread * 3)))
    return out


def widened(rng, left, amount=0.35, low=300):
    """A stereo pair in which only the upper part of the sound is spread out."""
    delay = seconds(rng.uniform(0.006, 0.013))
    side = spectrum_shaped(np.roll(left, delay), band(low, 16000, 1)) * amount
    return np.stack([left + side, left - side], axis=1)


def faded(signal, start=0.002, end=0.05):
    ramp_in, ramp_out = seconds(start), seconds(end)
    signal = np.array(signal, dtype=float)
    shape = (slice(None),) + (None,) * (signal.ndim - 1)
    signal[:ramp_in] *= np.linspace(0, 1, ramp_in)[shape]
    signal[-ramp_out:] *= np.linspace(1, 0, ramp_out)[shape]
    return signal


def stretched(signal, factor):
    """Play it slower and lower, or faster and higher."""
    return np.interp(np.arange(0, len(signal) - 1, 1 / factor), np.arange(len(signal)), signal)


_creaks = []


def creaks():
    """The separate creaks in the recording, with the rumble underneath taken out."""
    if _creaks:
        return _creaks
    recording, rate = soundfile.read(CREAKING_HULL)
    mono = recording.mean(axis=1) if recording.ndim > 1 else recording
    mono = np.interp(np.arange(0, len(mono) / rate, 1 / RATE), np.arange(len(mono)) / rate, mono)
    size, hop = 2048, 512
    window = np.hanning(size)
    frames = np.array([np.fft.rfft(mono[i:i + size] * window) for i in range(0, len(mono) - size, hop)])
    level = np.abs(frames)
    hush = np.quantile(level, 0.35, axis=0) * 1.9
    frames *= np.clip((level - hush) / (level + 1e-12), 0, 1)
    frames *= band(190, 9000, 4)(np.maximum(np.fft.rfftfreq(size, 1 / RATE), 1.0))
    clean = np.zeros(len(mono))
    for index, frame in enumerate(frames):
        clean[index * hop:index * hop + size] += np.fft.irfft(frame, size) * window
    loudness = np.sqrt(np.convolve(clean ** 2, np.ones(seconds(0.12)) / seconds(0.12), "same"))
    loud = loudness > np.quantile(loudness, 0.62)
    edges = np.flatnonzero(np.diff(np.concatenate(([0], loud.astype(int), [0]))))
    for start, end in zip(edges[::2], edges[1::2]):
        if seconds(0.35) < end - start < seconds(2.6):
            clip = clean[max(0, start - seconds(0.04)):end + seconds(0.08)]
            _creaks.append(faded(clip / np.abs(clip).max(), 0.03, 0.08))
    _creaks.sort(key=lambda clip: -np.mean(np.abs(clip)))
    return _creaks


@recipe(takes=5)
def cannon_fire(rng, take):
    """The crack, the boom that you feel, hot gas, the carriage running back, and the bay answering."""
    size = rng.uniform(0.88, 1.14)
    t = clock(1.6)
    crack = np.zeros_like(t)
    for delay, level in ((0.0, 1.0), (0.0031, -0.6), (0.0074, 0.45), (0.0121, -0.25)):
        since = np.maximum(t - delay * size, 0) / (0.0021 * size)
        crack += level * (t >= delay * size) * (1 - since) * np.exp(-since)
    report = blast(rng, 1.6, {220: (0.050, 0.7), 440: (0.044, 0.9), 880: (0.036, 1.0), 1760: (0.028, 0.95), 3500: (0.021, 0.8), 7000: (0.014, 0.6)})
    front = drive(crack * 1.6 + report * 0.55, 2.6)
    pitch = 52 / size + 105 / size * np.exp(-t / 0.045)
    thump = np.sin(TAU * np.cumsum(pitch) / RATE) * np.exp(-t / (0.15 * size)) * np.minimum(1, t / 0.003)
    boom = blast(rng, 1.6, {55: (0.20, 0.22), 110: (0.21, 0.42), 220: (0.19, 0.62), 440: (0.14, 0.60), 880: (0.095, 0.42), 1760: (0.06, 0.26)}) * np.minimum(1, t / 0.006)
    gas = noise(rng, 1.6, 500, 5200, 2, -4) * pulse(1.6, 0.015, 0.11)
    body = drive(front * 0.85 + thump * 0.62 + boom * 0.36 + gas * 0.13, 1.3)
    carriage = ringing(rng, 0.4, [118, 187, 262, 418], [0.07, 0.05, 0.04, 0.02], [1, 0.7, 0.5, 0.3]) + noise(rng, 0.4, 180, 900) * pulse(0.4, 0.03, 0.09) * 0.35
    add(body, carriage, 0.13 * size, 0.09)
    echoes = [(rng.uniform(0.17, 0.25), 0.12, 1500), (rng.uniform(0.36, 0.5), 0.08, 950), (rng.uniform(0.66, 0.9), 0.05, 620), (rng.uniform(1.05, 1.4), 0.03, 420)]
    near = echoed(rng, body, 3.2, echoes, 0.22, 0.8, 1700)
    return faded(widened(rng, near, 0.3), 0.0002, 0.7)


@recipe(takes=4, peak=0.8)
def cannon_far(rng, take):
    """What reaches you from a mile away: no crack, just the roll of it."""
    t = clock(3.6)
    roll = np.zeros_like(t)
    for index in range(rng.integers(4, 7)):
        burst = blast(rng, 2.2, {50: (0.6, 0.8), 100: (0.5, 1.0), 200: (0.34, 0.8), 400: (0.18, 0.45), 750: (0.09, 0.2)}) * (1 - np.exp(-clock(2.2) / 0.022))
        add(roll, burst, 0 if index == 0 else rng.uniform(0.12, 1.3), 1.0 if index == 0 else rng.uniform(0.12, 0.42))
    return faded(widened(rng, drive(spectrum_shaped(roll, band(45, 620, 2)) * 0.45, 1.6), 0.45, 120), 0.004, 0.9)


@recipe(takes=5)
def hull_hit(rng, take):
    """A ball coming in through oak."""
    thud = ringing(rng, 0.9, [78, 121, 176, 243], [0.13, 0.11, 0.07, 0.05], [1.0, 0.9, 0.6, 0.5])
    planks = ringing(rng, 0.9, rng.uniform(280, 1300, 9), rng.uniform(0.02, 0.08, 9), rng.uniform(0.2, 0.7, 9))
    slam = noise(rng, 0.9, 150, 5000, 2, -4) * pulse(0.9, 0.0008, 0.035) * 1.5
    out = np.zeros(seconds(1.3))
    add(out, drive((thud * 0.9 + planks * 0.7 + slam) * 0.55, 2.2))
    add(out, fractures(rng, 1.2, 34, 420, 4800, 0.11), 0.004, 0.42)
    add(out, noise(rng, 0.9, 900, 7000, 2, -5) * pulse(0.9, 0.02, 0.13), 0.02, 0.10)
    return faded(widened(rng, out, 0.3), 0.0003, 0.25)


@recipe(takes=5)
def splash(rng, take):
    """A ball going into the sea: the slap, the column going up, and all of it falling back."""
    out = np.zeros(seconds(2.1))
    slap = noise(rng, 0.5, 250, 5200, 2, -3) * pulse(0.5, 0.0015, 0.045)
    t = clock(0.5)
    gulp = np.sin(TAU * np.cumsum(150 - 80 * np.minimum(1, t / 0.16)) / RATE) * pulse(0.5, 0.006, 0.075)
    add(out, slap * 0.75 + gulp * 0.8)
    add(out, noise(rng, 1.4, 600, 7800, 2, -4) * pulse(1.4, 0.05, rng.uniform(0.17, 0.25)), 0.02, 0.42)
    fall = clock(1.6)
    curtain = np.exp(-((fall - rng.uniform(0.38, 0.5)) / 0.24) ** 2)
    add(out, noise(rng, 1.6, 900, 9000, 2, -3) * curtain * (0.55 + 0.45 * swell(rng, 1.6, 6, 40)), 0.3, 0.24)
    add(out, bubbles(rng, 2.0, 90, 420, 2600, 0.08, 1.5), 0, 0.16)
    add(out, bubbles(rng, 2.0, 16, 140, 420, 0.05, 0.8, (0.02, 0.06)), 0, 0.22)
    return faded(widened(rng, out, 0.45), 0.0005, 0.4)


@recipe(takes=3)
def ground_hit(rng, take):
    """A ball going into sand and stones."""
    out = np.zeros(seconds(1.1))
    add(out, drive((ringing(rng, 0.4, [62, 97, 140], [0.09, 0.07, 0.05], [1, 0.8, 0.5]) + noise(rng, 0.4, 90, 1600, 2, -4) * pulse(0.4, 0.001, 0.05)) * 0.6, 2))
    add(out, fractures(rng, 1.0, 60, 900, 5200, 0.24, (0.001, 0.005)), 0.05, 0.2)
    return faded(widened(rng, out, 0.3), 0.0004, 0.3)


@recipe(takes=6, peak=0.75)
def hull_creak(rng, take):
    return faded(widened(rng, creaks()[take * 2], 0.25), 0.03, 0.12)


@recipe(takes=3, peak=0.8)
def sail_luff(rng, take):
    """Loose canvas shaking in the wind."""
    out = np.zeros(seconds(2.0))
    at = 0.03
    for _ in range(rng.integers(5, 9)):
        strength = rng.uniform(0.45, 1.0)
        flap = noise(rng, 0.22, 240, 3200, 2, -5) * pulse(0.22, 0.003, 0.03) + np.sin(TAU * rng.uniform(70, 125) * clock(0.22)) * pulse(0.22, 0.008, 0.04) * 0.9
        add(out, flap, at, strength * 0.7)
        at += rng.uniform(0.08, 0.27)
    rustle = noise(rng, 2.0, 500, 5200, 2, -4) * swell(rng, 2.0, 3, 24) * np.exp(-((clock(2.0) - at / 2) / (at / 2 + 0.05)) ** 2)
    return faded(widened(rng, out + rustle * 0.16, 0.5), 0.02, 0.35)


@recipe(takes=3, peak=0.85)
def sail_fill(rng, take):
    """Sheets running out through their blocks, and the canvas filling with a thump."""
    out = np.zeros(seconds(2.0))
    run = rng.uniform(0.5, 0.7)
    add(out, noise(rng, run, 700, 4200, 2, -4) * np.hanning(seconds(run)) * (0.6 + 0.4 * np.sign(np.sin(TAU * 31 * clock(run)))), 0, 0.16)
    squeal = stretched(creaks()[take + 9], 0.62)[:seconds(0.5)]
    add(out, faded(squeal, 0.02, 0.1), 0.06, 0.20)
    whump = np.sin(TAU * np.cumsum(120 - 55 * np.minimum(1, clock(0.6) / 0.12)) / RATE) * pulse(0.6, 0.012, 0.10)
    add(out, whump * 0.95 + noise(rng, 0.6, 160, 2400, 2, -5) * pulse(0.6, 0.006, 0.06), run, 0.8)
    add(out, noise(rng, 1.0, 400, 3600, 2, -5) * pulse(1.0, 0.05, 0.22), run + 0.02, 0.14)
    return faded(widened(rng, out, 0.4), 0.02, 0.4)


@recipe(takes=4, peak=0.7)
def oar_stroke(rng, take):
    """Leather working against wood, blades going in, and the drip as they come out."""
    out = np.zeros(seconds(1.9))
    add(out, faded(stretched(creaks()[take + 13], 0.8)[:seconds(0.45)], 0.03, 0.12), 0.0, 0.30)
    for blade in range(4):
        at = 0.30 + rng.uniform(0, 0.09)
        add(out, noise(rng, 0.5, 300, 3600, 2, -4) * pulse(0.5, 0.012, 0.07), at, 0.28)
        add(out, noise(rng, 0.7, 180, 1400, 2, -3) * pulse(0.7, 0.10, 0.16), at + 0.03, 0.13)
    add(out, bubbles(rng, 1.9, 34, 260, 1300, 0.35, 1.05, (0.012, 0.045)), 0, 0.16)
    add(out, bubbles(rng, 1.9, 26, 900, 3200, 0.95, 1.75, (0.005, 0.014)), 0, 0.10)
    return faded(widened(rng, out, 0.5), 0.02, 0.2)


@recipe(peak=0.8)
def ship_bell(rng, take):
    """Two strokes, close together, as they are struck at sea."""
    out = np.zeros(seconds(5.0))
    for at, level in ((0.02, 1.0), (0.44, 0.86)):
        note = 1180.0
        partials = [0.5, 1.0, 1.183, 1.506, 2.0, 2.514, 2.662, 3.011, 4.166, 5.433]
        stroke = ringing(rng, 4.4, [note * p for p in partials], [2.6, 1.9, 1.5, 1.0, 1.1, 0.5, 0.45, 0.4, 0.22, 0.12], [0.35, 0.75, 0.6, 0.35, 1.0, 0.3, 0.3, 0.35, 0.3, 0.2])
        beating = 1 + 0.12 * np.sin(TAU * 4.3 * clock(4.4))
        add(out, stroke * beating + noise(rng, 4.4, 2500, 9000) * pulse(4.4, 0.0004, 0.006) * 0.8, at, level)
    return faded(widened(rng, out, 0.25, 900), 0.0005, 1.0)


@recipe(takes=4)
def swordplay(rng, take):
    """Steel on steel, a pistol, and boots on the planking."""
    out = np.zeros(seconds(1.9))
    for _ in range(rng.integers(4, 7)):
        at, root = rng.uniform(0.0, 1.25), rng.uniform(1750, 2700)
        pitches = [root * p for p in (1.0, 1.41, 2.09, 2.56, 3.39, 4.08)]
        clash = ringing(rng, 0.6, pitches, rng.uniform(0.03, 0.16, 6), rng.uniform(0.3, 1.0, 6)) + noise(rng, 0.6, 2600, 9500) * pulse(0.6, 0.0004, 0.012) * 1.3
        add(out, clash, at, rng.uniform(0.18, 0.36))
        if rng.random() < 0.5:
            scrape = noise(rng, 0.25, 3000, 8000, 3) * np.hanning(seconds(0.25)) * (0.5 + 0.5 * swell(rng, 0.25, 20, 90))
            add(out, scrape, at + 0.05, 0.10)
    for _ in range(rng.integers(3, 6)):
        add(out, ringing(rng, 0.2, [92, 148, 231, 390], [0.04, 0.035, 0.02, 0.012], [1, 0.8, 0.5, 0.3]), rng.uniform(0, 1.5), rng.uniform(0.15, 0.35))
    if take % 2 == 0:
        shot = drive(blast(rng, 0.7, {160: (0.09, 0.8), 320: (0.08, 1), 640: (0.06, 1), 1280: (0.045, 0.9), 2600: (0.03, 0.8), 5200: (0.02, 0.6)}) * 0.6, 2.2)
        add(out, shot, rng.uniform(0.3, 1.0), 0.75)
    return faded(widened(rng, out, 0.45), 0.002, 0.3)


@recipe(takes=2)
def ship_sinking(rng, take):
    """Timbers under more weight than they were cut for, and the sea coming in."""
    length = 7.0
    out = np.zeros(seconds(length))
    for index in range(5):
        groan = stretched(creaks()[(take * 5 + index) % 24], rng.uniform(2.3, 3.4))
        add(out, faded(groan[:seconds(2.8)], 0.2, 0.6), rng.uniform(0, 4.0), rng.uniform(0.35, 0.7))
    add(out, fractures(rng, 4.0, 26, 200, 1800, 1.1, (0.006, 0.05)), 0.4, 0.5)
    t = clock(length)
    rising = np.clip(t / 3.5, 0, 1) * np.clip((length - t) / 2.2, 0, 1)
    out += noise(rng, length, 140, 2600, 2, -5) * rising * (0.6 + 0.4 * swell(rng, length, 1, 9)) * 0.22
    add(out, bubbles(rng, length, 150, 90, 620, 1.5, 6.4, (0.03, 0.11)), 0, 0.30)
    return faded(widened(rng, out, 0.4), 0.05, 1.2)


@recipe(takes=2)
def grounding(rng, take):
    """Keel over rock."""
    length = 1.8
    t = clock(length)
    grip = np.maximum(0, np.sin(TAU * np.cumsum(16 + 13 * swell(rng, length, 1, 6)) / RATE)) ** 3
    scrape = noise(rng, length, 110, 1900, 2, -4) * (0.35 + grip) * np.exp(-((t - 0.7) / 0.55) ** 2)
    out = drive(scrape * 0.5 + fractures(rng, length, 24, 220, 1700, 0.45, (0.006, 0.04)) * 0.45, 1.6)
    add(out, faded(stretched(creaks()[take + 3], 1.9)[:seconds(1.3)], 0.1, 0.4), 0.2, 0.4)
    return faded(widened(rng, out, 0.35), 0.02, 0.4)


@recipe(takes=2, peak=0.8)
def boat_away(rng, take):
    """Falls squealing through their blocks as a boat goes down the side, and the smack of her on the water."""
    out = np.zeros(seconds(2.9))
    for index in range(3):
        squeak = stretched(creaks()[take * 3 + index + 6], rng.uniform(0.5, 0.75))[:seconds(0.42)]
        add(out, faded(squeak, 0.03, 0.12), 0.05 + index * 0.4 + rng.uniform(0, 0.08), 0.45)
    add(out, noise(rng, 1.3, 500, 3200, 2, -4) * np.hanning(seconds(1.3)) * (0.5 + 0.5 * np.sign(np.sin(TAU * 17 * clock(1.3)))), 0, 0.08)
    add(out, ringing(rng, 0.5, [96, 152, 236, 410], [0.09, 0.07, 0.04, 0.03], [1, 0.8, 0.5, 0.4]), 1.42, 0.5)
    add(out, noise(rng, 1.2, 260, 5200, 2, -4) * pulse(1.2, 0.01, 0.16), 1.42, 0.6)
    add(out, bubbles(rng, 2.9, 60, 280, 1700, 1.5, 2.5, (0.01, 0.04)), 0, 0.18)
    return faded(widened(rng, out, 0.45), 0.02, 0.4)


@recipe(takes=3, peak=0.6)
def page_turn(rng, take):
    out = np.zeros(seconds(0.55))
    for at, width, level in ((0.0, 0.16, 0.7), (rng.uniform(0.10, 0.16), 0.2, 1.0), (rng.uniform(0.27, 0.33), 0.09, 0.45)):
        rub = noise(rng, width, 900, 9500, 2, -2) * np.hanning(seconds(width)) ** 1.6 * (0.35 + 0.65 * swell(rng, width, 30, 220))
        add(out, rub, at, level * 0.4)
    return faded(widened(rng, out, 0.4), 0.004, 0.08)


@recipe(takes=4, peak=0.6)
def coins(rng, take):
    """A few gold pieces changing hands."""
    out = np.zeros(seconds(0.95))
    at = 0.0
    for index in range(rng.integers(4, 8)):
        root = rng.uniform(2900, 4600)
        clink = ringing(rng, 0.35, [root, root * 1.58, root * 2.24, root * 2.92], [0.07, 0.05, 0.035, 0.02], [1.0, 0.8, 0.5, 0.3])
        add(out, clink + noise(rng, 0.35, 3500, 11000) * pulse(0.35, 0.0003, 0.004) * 0.6, at, rng.uniform(0.3, 1.0) * 0.4)
        at += rng.uniform(0.03, 0.13)
    return faded(widened(rng, out, 0.4), 0.0005, 0.15)


@recipe(takes=3, peak=0.45)
def tap(rng, take):
    """A knuckle on the chart table."""
    root = rng.uniform(380, 470)
    knock = ringing(rng, 0.16, [root, root * 1.72, root * 2.6, root * 4.1], [0.022, 0.016, 0.010, 0.006], [1.0, 0.7, 0.45, 0.3])
    return faded(widened(rng, knock + noise(rng, 0.16, 900, 6000) * pulse(0.16, 0.0003, 0.003) * 0.5, 0.2), 0.0005, 0.05)


@recipe(takes=5, peak=0.55)
def gull(rng, take):
    """One bird, some way off, making its usual complaint."""
    cries = rng.integers(2, 6)
    out = np.zeros(seconds(0.5 * cries + 1.2))
    at = 0.02
    for index in range(cries):
        length = rng.uniform(0.26, 0.44) * (1 - 0.05 * index)
        t = clock(length) / length
        pitch = rng.uniform(820, 960) * (1 + 0.62 * np.exp(-((t - 0.22) / 0.2) ** 2) - 0.22 * t)
        phase = np.cumsum(pitch) / RATE * TAU
        phase += np.cumsum(noise(rng, length, 20, 260, 2, -3)) * 0.012
        voice = sum(np.sin(phase * n + n) * level for n, level in ((1, 0.35), (2, 1.0), (3, 0.8), (4, 0.45), (5, 0.25), (6, 0.12)))
        voice += noise(rng, length, 1500, 5200, 2, -2) * 0.28
        rasp = 1 - 0.45 * (0.5 + 0.5 * np.sin(TAU * np.cumsum(np.full(len(t), rng.uniform(58, 84))) / RATE)) * t
        add(out, voice * rasp * np.sin(np.pi * np.minimum(1, t * 1.02)) ** 0.7 * np.minimum(1, (1 - t) * 6), at, rng.uniform(0.6, 1.0))
        at += length + rng.uniform(0.05, 0.16)
    distant = echoed(rng, spectrum_shaped(out, band(700, 4200, 2)) * 0.4, len(out) / RATE + 0.4, [(0.09, 0.22, 2600), (0.21, 0.14, 1900), (0.4, 0.07, 1400)], 0.0, 0.4, 3000)
    return faded(widened(rng, distant, 0.35), 0.005, 0.3)


@recipe(takes=4)
def thunder(rng, take):
    length = 9.0
    out = np.zeros(seconds(length))
    near = take % 2 == 0
    if near:
        add(out, fractures(rng, 0.9, 46, 260, 5200, 0.16, (0.002, 0.012)), 0.0, 0.5)
        add(out, blast(rng, 2.0, {90: (0.5, 1), 180: (0.4, 1), 360: (0.25, 0.9), 720: (0.16, 0.7), 1500: (0.1, 0.5), 3000: (0.07, 0.4)}), 0.05, 0.55)
    for index in range(rng.integers(9, 14)):
        at = rng.uniform(0.0, 4.6) if index else 0.1
        dull = np.exp(-at / 3.5)
        clap = blast(rng, 3.4, {42: (1.3, 0.9), 84: (1.1, 1.0), 170: (0.7, 0.75 * dull), 340: (0.4, 0.45 * dull), 680: (0.22, 0.22 * dull)}) * (1 - np.exp(-clock(3.4) / rng.uniform(0.04, 0.2)))
        add(out, clap, at, rng.uniform(0.2, 0.6) * np.exp(-at / 4.0))
    return faded(widened(rng, drive(out * 0.42, 1.7), 0.55, 90), 0.01, 2.5)


def rolling_sea(rng, length, breakers, height):
    """Open water: the long swell, and crests that rise, topple and hiss away on either hand."""
    sides = [np.zeros(seconds(length)), np.zeros(seconds(length))]
    heave = swell(rng, length, 0.10, 0.24, 0.3)
    for side in sides:
        side += noise(rng, length, 45, 320, 2, -3) * heave * 0.22
        side += noise(rng, length, 220, 1500, 2, -5) * swell(rng, length, 0.14, 0.5, 0.2) * 0.11
        side += noise(rng, length, 1400, 6500, 2, -5) * swell(rng, length, 0.18, 0.7, 0.15) * 0.045
    for index in range(breakers):
        span = rng.uniform(2.6, 5.2)
        t = clock(span) / span
        body = noise(rng, span, 180, 1300, 2, -4) * np.sin(np.pi * t ** 0.75) ** 2.2
        hiss = noise(rng, span, 1200, 7500, 2, -4) * np.sin(np.pi * t ** 1.35) ** 2.6
        at, pan, strength = (index + rng.uniform(0, 0.8)) * length / breakers, rng.uniform(0.15, 0.85), rng.uniform(0.35, 1.0) * height
        for side, share in zip(sides, (np.sqrt(1 - pan), np.sqrt(pan))):
            add(side, body * 0.50 + hiss * 0.24, at, strength * share, wrap=True)
    return sides


@recipe(peak=0.8)
def sea(rng, take):
    length = 36.0
    sides = rolling_sea(rng, length, 11, 0.8)
    for side in sides:
        side += bubbles(rng, length, 260, 220, 900, decay=(0.015, 0.05)) * swell(rng, length, 0.2, 0.9) ** 2 * 0.05
    return np.stack(sides, axis=1)


@recipe(peak=0.85)
def heavy_sea(rng, take):
    length = 32.0
    sides = rolling_sea(rng, length, 16, 1.5)
    for side in sides:
        side += noise(rng, length, 30, 160, 2, -2) * swell(rng, length, 0.12, 0.4, 0.2) * 0.45
    for _ in range(5):
        at, thump = rng.uniform(0, length), noise(rng, 1.8, 60, 900, 2, -4) * pulse(1.8, 0.03, 0.28)
        spray = noise(rng, 2.4, 900, 7500, 2, -4) * pulse(2.4, 0.16, 0.45)
        for side in sides:
            add(side, thump, at, 0.5, wrap=True)
            add(side, spray, at + rng.uniform(0.08, 0.2), 0.20, wrap=True)
    return np.stack(sides, axis=1)


@recipe(peak=0.8)
def bow_wash(rng, take):
    """Water peeling off the stem and running down the side."""
    length = 22.0
    plunge = swell(rng, length, 0.25, 0.42, 0.35)
    sides = []
    for _ in range(2):
        quick = swell(rng, length, 1.2, 9.0, 0.45)
        side = noise(rng, length, 260, 2400, 2, -4) * plunge * quick * 0.42
        side += noise(rng, length, 1800, 8000, 2, -5) * plunge ** 1.8 * swell(rng, length, 2.0, 14.0, 0.3) * 0.16
        side += bubbles(rng, length, 1500, 340, 1900, decay=(0.006, 0.028)) * plunge * 0.07
        sides.append(side)
    return np.stack(sides, axis=1)


def moaning_wind(rng, length, centre, reach, gusts, whistle):
    """Air over canvas and cordage. The note climbs with each gust and slackens after it."""
    gust = swell(rng, length, *gusts, 0.12)
    out = noise(rng, length, 60, 420, 2, -3) * (0.15 + 0.85 * gust ** 1.4) * 0.42
    note = np.log2(centre) + (gust - 0.45) * reach
    for pitch in np.geomspace(centre / 2.6, centre * 3.2, 15):
        closeness = np.exp(-((np.log2(pitch) - note) / 0.42) ** 2)
        out += noise(rng, length, pitch / 1.13, pitch * 1.13, 5) * closeness * (0.12 + 0.88 * gust ** 1.3) * 0.36 * (centre / pitch) ** 0.6
    for pitch in np.exp(rng.uniform(np.log(centre * 1.6), np.log(centre * 3.6), 4)):
        out += noise(rng, length, pitch / 1.012, pitch * 1.012, 8) * np.clip(gust * swell(rng, length, 0.2, 0.9) * 1.7 - 0.6, 0, 1) ** 1.5 * whistle
    return out, gust


@recipe(peak=0.75)
def wind(rng, take):
    length = 40.0
    return np.stack([moaning_wind(np.random.default_rng(rng.integers(1 << 30)), length, 330, 1.0, (0.05, 0.22), 0.03)[0] for _ in range(2)], axis=1)


@recipe(peak=0.85)
def gale(rng, take):
    length = 34.0
    sides = [moaning_wind(np.random.default_rng(rng.integers(1 << 30)), length, 470, 1.5, (0.09, 0.4), 0.10)[0] for _ in range(2)]
    shared = noise(rng, length, 35, 220, 2, -2) * swell(rng, length, 0.1, 0.6, 0.25) * 0.35
    return np.stack([side + shared for side in sides], axis=1)


@recipe(peak=0.8)
def rain(rng, take):
    """Rain on the sea all round you, and drops on the deck close by."""
    length = 24.0
    sides = []
    for _ in range(2):
        side = noise(rng, length, 1100, 9500, 2, -2) * swell(rng, length, 0.15, 1.2, 0.72) * 0.17 + noise(rng, length, 260, 1500, 2, -3) * 0.07
        for _ in range(2600):
            root = np.exp(rng.uniform(np.log(700), np.log(3400)))
            drop = ringing(rng, 0.035, [root, root * 1.83], [rng.uniform(0.002, 0.008)] * 2, [1.0, 0.5])
            add(side, drop, rng.uniform(0, length), min(3.0, rng.exponential(0.7)) * 0.11, wrap=True)
        sides.append(side)
    return np.stack(sides, axis=1)


@recipe(peak=0.7)
def harbour(rng, take):
    """A quay: water under the piles, a mallet somewhere, blocks and rope, a bell, birds."""
    length = 48.0
    sides = [noise(rng, length, 90, 700, 2, -4) * swell(rng, length, 0.2, 0.8, 0.3) * 0.10 for _ in range(2)]
    pieces = []
    for _ in range(26):
        lap = noise(rng, 0.9, 220, 2200, 2, -4) * np.hanning(seconds(0.9)) ** 1.5 * 0.5 + bubbles(rng, 0.9, 12, 200, 900, 0.1, 0.7, (0.02, 0.06)) * 0.5
        pieces.append((lap, rng.uniform(0, length), rng.uniform(0.10, 0.34)))
    for start in (rng.uniform(4, 9), rng.uniform(26, 33)):
        root = rng.uniform(520, 640)
        for index in range(rng.integers(6, 11)):
            knock = ringing(rng, 0.25, [root, root * 1.6, root * 2.7, root * 0.5], [0.03, 0.022, 0.012, 0.05], [1, 0.6, 0.35, 0.6])
            pieces.append((echoed(rng, knock, 1.0, [(0.07, 0.3, 1600), (0.16, 0.18, 1100)], 0.0, 0.3, 1800), start + index * 0.62 + rng.uniform(-0.03, 0.03), rng.uniform(0.09, 0.14)))
    for index in range(7):
        pieces.append((creaks()[index + 2], rng.uniform(0, length), rng.uniform(0.05, 0.11)))
    for index in range(5):
        cry = gull(np.random.default_rng(rng.integers(1 << 30)), index).mean(axis=1)
        pieces.append((cry, rng.uniform(0, length), rng.uniform(0.09, 0.2)))
    toll = spectrum_shaped(ship_bell(rng, 0).mean(axis=1), band(300, 2600, 2))
    pieces.append((toll, rng.uniform(16, 24), 0.05))
    for piece, at, level in pieces:
        pan = rng.uniform(0.1, 0.9)
        for side, share in zip(sides, (np.sqrt(1 - pan), np.sqrt(pan))):
            add(side, piece, at, level * share * 1.4, wrap=True)
    return np.stack(sides, axis=1)


def write(path, sound):
    """In short pieces, because the encoder fails on a long sound handed to it whole."""
    with soundfile.SoundFile(path, "w", RATE, sound.shape[1], format="OGG", subtype="VORBIS", compression_level=0.6) as file:
        for start in range(0, len(sound), RATE):
            file.write(sound[start:start + RATE].astype(np.float32))


def bake(names):
    unknown = sorted(set(names).difference(RECIPES))
    if unknown:
        raise SystemExit(f"No recipe for {', '.join(unknown)}. Known: {', '.join(RECIPES)}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name in names or RECIPES:
        function, takes, peak = RECIPES[name]
        for take in range(takes):
            sound = function(np.random.default_rng(zlib.crc32(f"{name}{take}".encode())), take)
            sound = sound - sound.mean(axis=0)
            path = OUTPUT / (f"{name}_{take + 1}.ogg" if takes > 1 else f"{name}.ogg")
            write(path, sound / np.abs(sound).max() * peak)
        print(f"{name}: {takes} x {len(sound) / RATE:.1f}s")


if __name__ == "__main__":
    bake(sys.argv[1:])
