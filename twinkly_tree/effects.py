"""4-channel RGBW effects with calibrated warm white and gamma correction."""
import colorsys
import math

EFFECTS = (
    "pure_w",
    "custom_rgbw",
    "warm_glow",
    "warm_twinkle",
    "candlelight",
    "ember_drift",
    "christmas_wave",
    "aurora",
    "winter_frost",
    "festive_sparkle",
)


def _clamp01(value):
    return max(0.0, min(1.0, float(value)))


def _lerp(a, b, t):
    return a + (b - a) * _clamp01(t)


def warm_rgbw(warmth_k=2200, intensity=1.0):
    """Return calibrated (r, g, b, w) in 0..1 for warm candle/incandescent white.

    Keeps R:G around 2.9:1..3.75:1 (golden amber without green or red cast) and
    ramps W from 0.08 (1800K) -> 0.29 (2200K) -> 0.61 (2700K) -> 1.00 (3500K).
    """
    k = max(1800, min(3500, int(warmth_k)))
    if k <= 2200:
        t = (k - 1800) / 400.0
        r = _lerp(0.90, 0.80, t)
        g = _lerp(0.24, 0.26, t)
        b = 0.0
        w = _lerp(0.08, 0.29, t)
    elif k <= 2700:
        t = (k - 2200) / 500.0
        r = _lerp(0.80, 0.55, t)
        g = _lerp(0.26, 0.19, t)
        b = 0.0
        w = _lerp(0.29, 0.61, t)
    else:
        t = (k - 2700) / 800.0
        r = _lerp(0.55, 0.0, t)
        g = _lerp(0.19, 0.0, t)
        b = 0.0
        w = _lerp(0.61, 1.00, t)
    s = _clamp01(intensity) ** 1.3
    return (r * s, g * s, b * s, w * s)


def warm_rgb(warmth_k=2200, intensity=1.0):
    """Return calibrated (r, g, b, 0.0) in 0..1 for 3-channel RGB strings (no W diode).

    Tuned around warm tungsten/candle ratios (low B to avoid pink/magenta cast).
    """
    k = max(1800, min(3500, int(warmth_k)))
    if k <= 2200:
        t = (k - 1800) / 400.0
        r = _lerp(0.80, 0.78, t)
        g = _lerp(0.22, 0.26, t)
        b = _lerp(0.01, 0.045, t)
    elif k <= 2700:
        t = (k - 2200) / 500.0
        r = _lerp(0.78, 0.86, t)
        g = _lerp(0.26, 0.38, t)
        b = _lerp(0.045, 0.14, t)
    else:
        t = (k - 2700) / 800.0
        r = _lerp(0.86, 1.00, t)
        g = _lerp(0.38, 0.62, t)
        b = _lerp(0.14, 0.34, t)
    s = _clamp01(intensity) ** 1.3
    return (r * s, g * s, b * s, 0.0)


def warm_color(warmth_k=2200, intensity=1.0, rgb_only=False):
    return warm_rgb(warmth_k, intensity) if rgb_only else warm_rgbw(warmth_k, intensity)


def encode_rgbw(r, g, b, w, gamma=1.0):
    """Convert 0..1 channels to 0..255 ints while preserving exact channel ratios."""
    def ch(v):
        v = _clamp01(v)
        if v <= 0.0:
            return 0
        return max(1, min(255, int(round((v ** gamma) * 255.0))))
    return (ch(r), ch(g), ch(b), ch(w))


def _hash01(index, salt=0):
    x = ((index + 1) * 374761393 + salt * 668265263) & 0xFFFFFFFF
    x = ((x ^ (x >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((x ^ (x >> 16)) & 0xFFFFFF) / float(0x1000000)


def _mix_rgbw(c1, c2, t):
    t = _clamp01(t)
    return tuple(a + (b - a) * t for a, b in zip(c1, c2))


def render_frame(effect, num_leds, elapsed_s, warmth_k=2300, speed=1.0, custom_rgbw=(0, 0, 0, 255), rgb_only=False):
    """Render one frame of (r, g, b, w) uint8 tuples for num_leds."""
    if num_leds <= 0:
        return []
    t = elapsed_s * max(0.1, float(speed))
    base_warm = warm_color(warmth_k, 1.0, rgb_only=rgb_only)
    pixels = []

    if effect == "pure_w":
        px = encode_rgbw(*warm_rgb(3200, 1.0)) if rgb_only else (0, 0, 0, 255)
        return [px] * num_leds

    if effect == "custom_rgbw":
        px = tuple(max(0, min(255, int(c))) for c in custom_rgbw)
        return [px] * num_leds

    if effect == "warm_glow":
        px = encode_rgbw(*base_warm)
        return [px] * num_leds

    if effect == "warm_twinkle":
        dim_base = warm_color(warmth_k, 0.52, rgb_only=rgb_only)
        peak_gold = (
            min(1.0, base_warm[0] * 1.15 + 0.15),
            min(1.0, base_warm[1] * 1.10 + 0.06),
            base_warm[2],
            0.0 if rgb_only else min(1.0, base_warm[3] * 1.10 + 0.15),
        )
        for i in range(num_leds):
            period = 3.2 + _hash01(i, 1) * 4.5
            phase = _hash01(i, 2) * math.tau
            wave = 0.5 + 0.5 * math.sin((t / period) * math.tau + phase)
            spark = wave ** 5.0
            c = _mix_rgbw(dim_base, peak_gold, spark)
            pixels.append(encode_rgbw(*c))
        return pixels

    if effect == "candlelight":
        for i in range(num_leds):
            p1 = _hash01(i, 3) * math.tau
            p2 = _hash01(i, 4) * math.tau
            p3 = _hash01(i, 7) * math.tau
            s1 = 0.8 + _hash01(i, 5) * 0.65
            s2 = 2.4 + _hash01(i, 6) * 2.1
            s3 = 6.5 + _hash01(i, 8) * 4.5
            breath = 0.5 + 0.5 * math.sin(t * s1 + p1)
            dance = 0.5 + 0.5 * math.sin(t * s2 + p2)
            flutter = (0.5 + 0.5 * math.sin(t * s3 + p3)) ** 3.0
            flicker = 0.32 + 0.68 * (0.45 * breath + 0.35 * dance + 0.20 * flutter)
            k_shift = max(1800, min(3500, int(warmth_k - (1.0 - flicker) * 550 + (flicker - 0.7) * 150)))
            c = warm_color(k_shift, flicker, rgb_only=rgb_only)
            pixels.append(encode_rgbw(*c))
        return pixels

    if effect == "ember_drift":
        deep_ember = (0.72, 0.11, 0.0, 0.0 if rgb_only else 0.14)
        for i in range(num_leds):
            pos = (i / max(1, num_leds)) * 6.0
            w1 = 0.5 + 0.5 * math.sin(pos * math.tau - t * 0.65 + _hash01(i, 5) * 0.8)
            w2 = 0.5 + 0.5 * math.sin(pos * math.tau * 0.5 + t * 0.42)
            mix = (0.6 * w1 + 0.4 * w2) ** 1.4
            c = _mix_rgbw(deep_ember, base_warm, mix)
            pixels.append(encode_rgbw(*c))
        return pixels

    if effect == "christmas_wave":
        palette = (
            (0.85, 0.02, 0.01, 0.04),   # Deep Christmas red
            base_warm,                  # Calibrated warm gold/white
            (0.02, 0.68, 0.04, 0.06),   # Forest green
            base_warm,                  # Calibrated warm gold/white
        )
        n = len(palette)
        for i in range(num_leds):
            u = ((i / max(1, num_leds)) * 3.0 - t * 0.18) % n
            idx = int(u)
            frac = 0.5 - 0.5 * math.cos((u - idx) * math.pi)
            c = _mix_rgbw(palette[idx], palette[(idx + 1) % n], frac)
            pixels.append(encode_rgbw(*c))
        return pixels

    if effect == "aurora":
        for i in range(num_leds):
            pos = i / max(1, num_leds)
            w1 = 0.5 + 0.5 * math.sin(pos * 10.0 - t * 0.45 + _hash01(i, 6) * 0.5)
            w2 = 0.5 + 0.5 * math.sin(pos * 6.0 + t * 0.30)
            hue = (0.34 + 0.24 * w1 + 0.12 * w2) % 1.0  # Emerald -> cyan -> blue -> violet
            val = 0.40 + 0.55 * (w1 * 0.6 + w2 * 0.4)
            r, g, b = colorsys.hsv_to_rgb(hue, 0.88, val)
            pixels.append(encode_rgbw(r, g, b, 0.04 * val))
        return pixels

    if effect == "winter_frost":
        ice_blue = (0.08, 0.35, 0.85, 0.25)
        snow_white = (0.12, 0.22, 0.35, 0.88)
        for i in range(num_leds):
            pos = i / max(1, num_leds)
            wave = 0.5 + 0.5 * math.sin(pos * 14.0 - t * 0.35)
            c = _mix_rgbw(ice_blue, snow_white, wave)
            glint_phase = _hash01(i, 7) * math.tau
            glint = max(0.0, math.sin(t * (1.2 + _hash01(i, 8)) + glint_phase)) ** 10
            c = _mix_rgbw(c, (0.3, 0.5, 0.8, 1.0), glint)
            pixels.append(encode_rgbw(*c))
        return pixels

    if effect == "festive_sparkle":
        jewels = (
            (0.90, 0.03, 0.04, 0.0),   # Ruby
            (0.04, 0.72, 0.10, 0.0),   # Emerald
            (0.06, 0.24, 0.90, 0.0),   # Sapphire
            (0.85, 0.45, 0.02, 0.25),  # Gold
        )
        dim_base = warm_rgbw(warmth_k, 0.55)
        for i in range(num_leds):
            period = 4.0 + _hash01(i, 9) * 5.0
            phase = _hash01(i, 10) * math.tau
            spark = (0.5 + 0.5 * math.sin((t / period) * math.tau + phase)) ** 6.0
            jewel = jewels[int(_hash01(i, 11) * len(jewels)) % len(jewels)]
            c = _mix_rgbw(dim_base, jewel, spark)
            pixels.append(encode_rgbw(*c))
        return pixels

    # Fallback to warm_glow
    return [encode_rgbw(*base_warm)] * num_leds
