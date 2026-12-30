import os
import io
import math
import struct
import numpy as np
from PIL import Image, ImageDraw

SCRATCH = r'C:\Users\허희진\.gemini\antigravity\brain\495fa7e1-7ed4-4c8c-a444-b36a59f081ee\scratch'


# ==============================================================================
# 1. KUROMI MULTI-RESOLUTION APP ICON (kuromi.ico + kuromi_badge.png)
# ==============================================================================
def render_kuromi_icon_master(S=1024):
    """Draw a super-crisp 1024x1024 vector-antialiased Kuromi macOS Sequoia squircle icon, then downsample cleanly."""
    img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 1. macOS Sequoia rounded squircle background with pastel pink-lavender vertical gradient
    pad = int(S * 0.055)
    rad = int(S * 0.225)
    grad = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    gpx = np.zeros((S, S, 4), dtype=np.uint8)
    ys = np.linspace(0.0, 1.0, S)[:, None]
    # Top #FFE6F2 -> Bottom #E5C8F5 soft pastel gradient
    gpx[:, :, 0] = np.clip(255 * (1 - ys) + 229 * ys, 0, 255).astype(np.uint8)
    gpx[:, :, 1] = np.clip(230 * (1 - ys) + 196 * ys, 0, 255).astype(np.uint8)
    gpx[:, :, 2] = np.clip(243 * (1 - ys) + 245 * ys, 0, 255).astype(np.uint8)
    gpx[:, :, 3] = 255
    grad = Image.fromarray(gpx, 'RGBA')

    mask = Image.new('L', (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    # Subtle macOS squircle inner highlight & border
    d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, outline=(255, 255, 255, 190), width=int(S * 0.014))
    d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, outline=(55, 34, 48, 48), width=int(S * 0.006))

    HOOD = (42, 34, 50, 255)       # #2A2232 Kuromi goth charcoal-plum
    INK = (29, 22, 34, 255)        # #1D1622 crisp dark ink
    WHITE = (255, 252, 249, 255)   # #FFFCF9 warm Sanrio ivory-white
    PINK = (247, 150, 192, 255)    # #F796C0 Kuromi skull & nose pink
    BLUSH = (252, 196, 210, 255)   # #FCC4D2 soft blush

    cx = S * 0.50
    hy = S * 0.585
    ow = int(S * 0.018)

    # 2. White sticker halo behind Kuromi for super crisp legibility at 16px/32px tray sizes!
    halo = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hw = int(S * 0.036)
    for side in (-1, 1):
        # Jester ear cones
        ear_poly = [
            (cx + side * S * 0.14, hy - S * 0.18),
            (cx + side * S * 0.34, hy - S * 0.43),
            (cx + side * S * 0.38, hy - S * 0.39),
            (cx + side * S * 0.28, hy - S * 0.08),
        ]
        hd.polygon(ear_poly, fill=(255, 255, 255, 245))
        # Pom-poms
        px, py, pr = cx + side * S * 0.372, hy - S * 0.422, S * 0.072 + hw * 0.7
        hd.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(255, 255, 255, 245))
    # Head halo + collar halo
    hrx, hry = S * 0.335 + hw, S * 0.270 + hw
    hd.ellipse([cx - hrx, hy - hry, cx + hrx, hy + hry], fill=(255, 255, 255, 245))
    img = Image.alpha_composite(img, halo)
    d = ImageDraw.Draw(img)

    # 3. Pointed Jester Collar + Pink Pearls under chin
    for side in (-1, 1):
        c_poly = [
            (cx + side * S * 0.04, hy + S * 0.21),
            (cx + side * S * 0.21, hy + S * 0.18),
            (cx + side * S * 0.16, hy + S * 0.315),
        ]
        d.polygon(c_poly, fill=HOOD, outline=INK)
        bx, by, br = cx + side * S * 0.168, hy + S * 0.322, S * 0.028
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=PINK, outline=INK, width=int(ow * 0.65))

    # 4. Jester Ear Cones + Pom-Pom Balls
    for side in (-1, 1):
        ear_poly = [
            (cx + side * S * 0.11, hy - S * 0.18),
            (cx + side * S * 0.355, hy - S * 0.415),
            (cx + side * S * 0.382, hy - S * 0.385),
            (cx + side * S * 0.275, hy - S * 0.06),
        ]
        d.polygon(ear_poly, fill=HOOD, outline=INK)
        px, py, pr = cx + side * S * 0.375, hy - S * 0.418, S * 0.068
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=HOOD, outline=INK, width=ow)

    # 5. Main Black Jester Hood Oval
    hrx, hry = S * 0.330, S * 0.264
    d.ellipse([cx - hrx, hy - hry, cx + hrx, hy + hry], fill=HOOD, outline=INK, width=ow)

    # 6. White Face Opening with signature V-shaped Jester Widow's-Peak!
    face_pts = []
    for i in range(120):
        th = 2.0 * math.pi * i / 120.0
        ct, st = math.cos(th), math.sin(th)
        fx = cx + S * 0.232 * ct
        if st < 0:  # upper arch (screen Y goes down, so negative st = top!)
            up = -st
            base_y = (hy + S * 0.055) - S * 0.150 * (up ** 0.80)
            vdip = S * 0.078 * (max(0.0, 1.0 - abs(ct) / 0.42) ** 1.35) * (up ** 1.4)
            fy = base_y + vdip
        else:
            fy = (hy + S * 0.055) + S * 0.158 * (st ** 0.86)
        face_pts.append((fx, fy))
    d.polygon(face_pts, fill=WHITE, outline=INK)

    # 7. Pink Forehead Skull Emblem!
    sk_y = hy - S * 0.132
    srx, sry = S * 0.062, S * 0.050
    d.ellipse([cx - srx, sk_y - sry, cx + srx, sk_y + sry], fill=PINK)
    jrx, jry = S * 0.032, S * 0.025
    d.rounded_rectangle([cx - jrx, sk_y + S * 0.024, cx + jrx, sk_y + S * 0.066], radius=int(S * 0.012), fill=PINK)
    # Skull teeth
    for tx in (-S * 0.011, S * 0.011):
        d.line([(cx + tx, sk_y + S * 0.045), (cx + tx, sk_y + S * 0.064)], fill=HOOD, width=int(S * 0.008))
    # Cheeky angled skull eyes
    for side in (-1, 1):
        ex, ey = cx + side * S * 0.024, sk_y + S * 0.004
        erx, ery = S * 0.013, S * 0.017
        d.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=HOOD)

    # 8. Blush, Pink Oval Nose, Cheeky Kuromi Eyes + Winged Lashes, & Cute Smirk!
    for side in (-1, 1):
        # Blush
        bx, by = cx + side * S * 0.170, hy + S * 0.118
        d.ellipse([bx - S * 0.034, by - S * 0.018, bx + S * 0.034, by + S * 0.018], fill=BLUSH)

        # Eye oval
        ex, ey = cx + side * S * 0.112, hy + S * 0.068
        erx, ery = S * 0.028, S * 0.040
        d.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=INK)
        # Slanted cheeky white brow mask + bold slanted upper eyelash & outer wing flick!
        lash = [
            (cx + side * S * 0.080, hy + S * 0.046),
            (cx + side * S * 0.115, hy + S * 0.030),
            (cx + side * S * 0.156, hy + S * 0.010),
        ]
        d.line(lash, fill=INK, width=int(S * 0.017))
        d.line([(cx + side * S * 0.138, hy + S * 0.052), (cx + side * S * 0.160, hy + S * 0.038)], fill=INK, width=int(S * 0.013))
        # Eye catchlight
        hlx, hly, hlr = cx + side * S * 0.103, hy + S * 0.056, S * 0.010
        d.ellipse([hlx - hlr, hly - hlr, hlx + hlr, hly + hlr], fill=(255, 255, 255, 255))

    # Pink oval nose
    nx, ny = cx, hy + S * 0.105
    d.ellipse([nx - S * 0.021, ny - S * 0.014, nx + S * 0.021, ny + S * 0.014], fill=PINK, outline=INK, width=int(S * 0.005))

    # Cheeky smirk smile
    smirk = [
        (cx - S * 0.032, hy + S * 0.148),
        (cx - S * 0.008, hy + S * 0.160),
        (cx + S * 0.020, hy + S * 0.155),
        (cx + S * 0.040, hy + S * 0.138),
    ]
    d.line(smirk, fill=INK, width=int(S * 0.013), joint='curve')
    return img


def write_multi_ico(master, ico_path, badge_path):
    badge = master.resize((128, 128), Image.Resampling.LANCZOS)
    badge.save(badge_path, format='PNG')

    sizes = [256, 64, 48, 32, 16]
    png_blobs = []
    for sz in sizes:
        im = master.resize((sz, sz), Image.Resampling.LANCZOS)
        bio = io.BytesIO()
        im.save(bio, format='PNG')
        png_blobs.append((sz, bio.getvalue()))

    # Standard Win32 ICO container with PNG frames (supported cleanly on Windows Vista..11!)
    out = bytearray()
    out.extend(struct.pack('<HHH', 0, 1, len(png_blobs)))
    offset = 6 + 16 * len(png_blobs)
    for sz, blob in png_blobs:
        w_byte = 0 if sz == 256 else sz
        out.extend(struct.pack('<BBBBHHII', w_byte, w_byte, 0, 0, 1, 32, len(blob), offset))
        offset += len(blob)
    for _, blob in png_blobs:
        out.extend(blob)
    with open(ico_path, 'wb') as f:
        f.write(out)
    print(f"Wrote kuromi.ico ({len(out):,} B, sizes={sizes}) and kuromi_badge.png")


# ==============================================================================
# 2. SYNTHESIZE ADORABLE EXPRESSIVE VOICE CLIPS FOR KUROMI & MY MELODY (voices.bin)
# ==============================================================================
SR = 22050


def make_wav_bytes(samples_f64):
    peak = max(1e-6, float(np.max(np.abs(samples_f64))))
    normed = np.clip(samples_f64 / max(1.0, peak) * 0.86, -0.98, 0.98)
    pcm = (normed * 32767.0).astype('<i2').tobytes()
    header = struct.pack(
        '<4sI4s4sIHHIIHH4sI',
        b'RIFF', 36 + len(pcm), b'WAVE',
        b'fmt ', 16, 1, 1, SR, SR * 2, 2, 16,
        b'data', len(pcm)
    )
    return header + pcm


def vocal_syllable(dur, f_points, formant_hz=1650.0, vib_hz=6.2, vib_depth=0.014, breath=0.03, bell_mix=0.18):
    """
    Synthesizes a warm, cute anime mascot vocal syllable using harmonic glottal source + formant resonance + soft bell!
    f_points: list of (t_norm, freq_hz)
    """
    n = max(1, int(SR * dur))
    t = np.linspace(0.0, dur, n, endpoint=False)
    tn = np.linspace(0.0, 1.0, n, endpoint=False)

    xp = [p[0] for p in f_points]
    fp = [p[1] for p in f_points]
    f0 = np.interp(tn, xp, fp) * (1.0 + vib_depth * np.sin(2.0 * math.pi * vib_hz * t))
    phase = 2.0 * math.pi * np.cumsum(f0) / SR

    # Soft vocal harmonics shaped by a Gaussian vowel formant envelope around formant_hz
    sig = np.zeros(n, dtype=np.float64)
    for h in range(1, 7):
        hf = f0 * h
        # Roll off high harmonics gently + boost vowel formant region ("nya" / "myu" / "kuro" / "melo")
        formant_gain = np.exp(-0.5 * ((hf - formant_hz) / 620.0) ** 2) * 0.85 + (1.0 / (h ** 1.35))
        sig += formant_gain * np.sin(h * phase)

    # Optional cute music-box bell shimmer
    if bell_mix > 0.0:
        bell_env = np.exp(-t / max(0.06, dur * 0.55))
        sig += bell_mix * bell_env * (np.sin(2.0 * phase) + 0.35 * np.sin(3.0 * phase))

    if breath > 0.0:
        rng = np.random.RandomState(int(f_points[0][1] * 10) % 9999)
        noise = rng.randn(n)
        # Smooth noise
        kernel = np.ones(9) / 9.0
        noise = np.convolve(noise, kernel, mode='same')
        sig += breath * noise * np.exp(-tn * 3.0)

    # Smooth attack & release envelope (zero clicks!)
    att = np.minimum(1.0, t / min(0.018, dur * 0.18))
    rel = np.minimum(1.0, (dur - t) / min(0.055, dur * 0.32))
    env = (np.sin(att * 0.5 * math.pi) ** 1.2) * (rel ** 1.35)
    return sig * env


def concat_parts(parts):
    out = []
    for p in parts:
        if isinstance(p, (float, int)):
            out.append(np.zeros(max(1, int(SR * float(p))), dtype=np.float64))
        else:
            out.append(p)
    return make_wav_bytes(np.concatenate(out))


def build_voices_pack(out_path):
    entries = []  # list of (key, wav_bytes)

    # --- KUROMI VOICES (cheeky, perky, playful mid-high anime mascot chirps!) ---
    # kuromi:meow (3 variations: "ku-ro~♪", "nya-ha~♪", "mya-un♪")
    entries.append(('kuromi:meow', concat_parts([
        vocal_syllable(0.11, [(0.0, 560), (1.0, 650)], formant_hz=1550, bell_mix=0.16),
        0.025,
        vocal_syllable(0.22, [(0.0, 690), (0.45, 790), (1.0, 720)], formant_hz=1750, vib_depth=0.022, bell_mix=0.22),
    ])))
    entries.append(('kuromi:meow', concat_parts([
        vocal_syllable(0.10, [(0.0, 620), (1.0, 700)], formant_hz=1800, bell_mix=0.18),
        0.022,
        vocal_syllable(0.11, [(0.0, 740), (1.0, 820)], formant_hz=1850, bell_mix=0.20),
        0.018,
        vocal_syllable(0.16, [(0.0, 860), (1.0, 760)], formant_hz=1750, vib_depth=0.020, bell_mix=0.22),
    ])))
    entries.append(('kuromi:meow', concat_parts([
        vocal_syllable(0.24, [(0.0, 520), (0.35, 730), (0.75, 780), (1.0, 680)], formant_hz=1680, vib_depth=0.022, bell_mix=0.20),
    ])))

    # kuromi:mew (2 variations: short cheeky tap/poke chirps!)
    entries.append(('kuromi:mew', concat_parts([
        vocal_syllable(0.14, [(0.0, 610), (0.5, 840), (1.0, 790)], formant_hz=1820, bell_mix=0.24),
    ])))
    entries.append(('kuromi:mew', concat_parts([
        vocal_syllable(0.08, [(0.0, 680), (1.0, 740)], formant_hz=1750, bell_mix=0.20),
        0.018,
        vocal_syllable(0.11, [(0.0, 810), (1.0, 890)], formant_hz=1900, bell_mix=0.25),
    ])))

    # kuromi:yawn ("fu-waaa~...")
    entries.append(('kuromi:yawn', concat_parts([
        vocal_syllable(0.46, [(0.0, 620), (0.25, 690), (0.7, 520), (1.0, 410)], formant_hz=1350, vib_depth=0.016, breath=0.06, bell_mix=0.06),
    ])))

    # kuromi:sneeze ("ha... kchu!")
    entries.append(('kuromi:sneeze', concat_parts([
        vocal_syllable(0.09, [(0.0, 580), (1.0, 720)], formant_hz=1600, breath=0.05, bell_mix=0.05),
        0.045,
        vocal_syllable(0.11, [(0.0, 960), (0.3, 1080), (1.0, 660)], formant_hz=2100, breath=0.18, bell_mix=0.15),
    ])))

    # kuromi:iyada ("ya-da ya-da~♪")
    entries.append(('kuromi:iyada', concat_parts([
        vocal_syllable(0.11, [(0.0, 700), (1.0, 780)], formant_hz=1850, bell_mix=0.20),
        0.025,
        vocal_syllable(0.12, [(0.0, 620), (1.0, 590)], formant_hz=1700, bell_mix=0.18),
        0.045,
        vocal_syllable(0.11, [(0.0, 740), (1.0, 830)], formant_hz=1900, bell_mix=0.22),
        0.025,
        vocal_syllable(0.18, [(0.0, 660), (0.5, 760), (1.0, 680)], formant_hz=1800, vib_depth=0.022, bell_mix=0.22),
    ])))

    # kuromi:please & kuromi:dance & kuromi:cry
    entries.append(('kuromi:please', concat_parts([
        vocal_syllable(0.11, [(0.0, 659), (1.0, 659)], formant_hz=1850, bell_mix=0.35),
        0.02,
        vocal_syllable(0.11, [(0.0, 784), (1.0, 784)], formant_hz=1950, bell_mix=0.35),
        0.02,
        vocal_syllable(0.22, [(0.0, 988), (0.6, 1046), (1.0, 960)], formant_hz=2050, vib_depth=0.022, bell_mix=0.38),
    ])))
    entries.append(('kuromi:dance', concat_parts([
        vocal_syllable(0.11, [(0.0, 659), (1.0, 698)], formant_hz=1850, bell_mix=0.36),
        0.025,
        vocal_syllable(0.11, [(0.0, 784), (1.0, 830)], formant_hz=1950, bell_mix=0.36),
        0.025,
        vocal_syllable(0.11, [(0.0, 659), (1.0, 698)], formant_hz=1850, bell_mix=0.36),
        0.025,
        vocal_syllable(0.24, [(0.0, 988), (0.5, 1046), (1.0, 880)], formant_hz=2050, vib_depth=0.024, bell_mix=0.40),
    ])))
    entries.append(('kuromi:cry', concat_parts([
        vocal_syllable(0.18, [(0.0, 680), (0.5, 620), (1.0, 560)], formant_hz=1650, vib_hz=8.5, vib_depth=0.032, bell_mix=0.08),
        0.03,
        vocal_syllable(0.24, [(0.0, 640), (0.5, 560), (1.0, 480)], formant_hz=1550, vib_hz=8.5, vib_depth=0.035, bell_mix=0.08),
    ])))

    # --- MY MELODY VOICES (sweet, gentle, airy pastel bell-like coos!) ---
    # mymelody:meow (3 variations: "me-lo~♡", "myu~♡", "pyon~♪")
    entries.append(('mymelody:meow', concat_parts([
        vocal_syllable(0.12, [(0.0, 660), (1.0, 740)], formant_hz=1950, bell_mix=0.32),
        0.025,
        vocal_syllable(0.24, [(0.0, 784), (0.5, 920), (1.0, 880)], formant_hz=2100, vib_depth=0.018, bell_mix=0.36),
    ])))
    entries.append(('mymelody:meow', concat_parts([
        vocal_syllable(0.25, [(0.0, 640), (0.4, 860), (1.0, 820)], formant_hz=2050, vib_depth=0.018, bell_mix=0.35),
    ])))
    entries.append(('mymelody:meow', concat_parts([
        vocal_syllable(0.10, [(0.0, 740), (1.0, 830)], formant_hz=2050, bell_mix=0.34),
        0.02,
        vocal_syllable(0.18, [(0.0, 880), (0.6, 988), (1.0, 940)], formant_hz=2150, vib_depth=0.018, bell_mix=0.38),
    ])))

    # mymelody:mew (2 variations)
    entries.append(('mymelody:mew', concat_parts([
        vocal_syllable(0.14, [(0.0, 720), (0.6, 960), (1.0, 920)], formant_hz=2100, bell_mix=0.38),
    ])))
    entries.append(('mymelody:mew', concat_parts([
        vocal_syllable(0.12, [(0.0, 784), (1.0, 1046)], formant_hz=2200, bell_mix=0.40),
    ])))

    # mymelody:yawn
    entries.append(('mymelody:yawn', concat_parts([
        vocal_syllable(0.45, [(0.0, 720), (0.25, 790), (0.75, 600), (1.0, 510)], formant_hz=1650, vib_depth=0.014, breath=0.05, bell_mix=0.14),
    ])))

    # mymelody:sneeze ("pi-chu♡")
    entries.append(('mymelody:sneeze', concat_parts([
        vocal_syllable(0.08, [(0.0, 700), (1.0, 840)], formant_hz=1900, breath=0.04, bell_mix=0.14),
        0.035,
        vocal_syllable(0.10, [(0.0, 1120), (1.0, 820)], formant_hz=2300, breath=0.14, bell_mix=0.25),
    ])))

    # mymelody:please, mymelody:dance, mymelody:cry
    entries.append(('mymelody:please', concat_parts([
        vocal_syllable(0.11, [(0.0, 784), (1.0, 784)], formant_hz=2100, bell_mix=0.44),
        0.02,
        vocal_syllable(0.11, [(0.0, 988), (1.0, 988)], formant_hz=2200, bell_mix=0.44),
        0.02,
        vocal_syllable(0.22, [(0.0, 1175), (1.0, 1140)], formant_hz=2300, vib_depth=0.018, bell_mix=0.48),
    ])))
    entries.append(('mymelody:dance', concat_parts([
        vocal_syllable(0.11, [(0.0, 784), (1.0, 830)], formant_hz=2100, bell_mix=0.45),
        0.025,
        vocal_syllable(0.11, [(0.0, 988), (1.0, 1046)], formant_hz=2200, bell_mix=0.45),
        0.025,
        vocal_syllable(0.11, [(0.0, 880), (1.0, 932)], formant_hz=2150, bell_mix=0.45),
        0.025,
        vocal_syllable(0.24, [(0.0, 1175), (0.6, 1318), (1.0, 1175)], formant_hz=2300, vib_depth=0.020, bell_mix=0.50),
    ])))
    entries.append(('mymelody:cry', concat_parts([
        vocal_syllable(0.18, [(0.0, 780), (1.0, 660)], formant_hz=1850, vib_hz=8.0, vib_depth=0.028, bell_mix=0.16),
        0.03,
        vocal_syllable(0.24, [(0.0, 720), (1.0, 580)], formant_hz=1750, vib_hz=8.0, vib_depth=0.030, bell_mix=0.16),
    ])))

    # Pack into compact binary: uint16 count, then [uint8 keyLen, keyASCII, int32 wavLen, wavBytes]
    buf = bytearray()
    buf.extend(struct.pack('<H', len(entries)))
    for k, wb in entries:
        kb = k.encode('ascii')
        buf.append(len(kb))
        buf.extend(kb)
        buf.extend(struct.pack('<I', len(wb)))
        buf.extend(wb)
    with open(out_path, 'wb') as f:
        f.write(buf)
    print(f"Wrote voices.bin: {len(entries)} clips, {len(buf):,} B")


if __name__ == '__main__':
    master = render_kuromi_icon_master(1024)
    write_multi_ico(master, os.path.join(SCRATCH, 'kuromi.ico'), os.path.join(SCRATCH, 'kuromi_badge.png'))
    build_voices_pack(os.path.join(SCRATCH, 'voices.bin'))
