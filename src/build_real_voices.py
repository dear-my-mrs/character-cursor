import io
import math
import os
import struct
import subprocess
import wave
import imageio_ffmpeg
import numpy as np

SCRATCH = r"C:\Users\허희진\.gemini\antigravity\brain\495fa7e1-7ed4-4c8c-a444-b36a59f081ee\scratch"
RAW_DIR = os.path.join(SCRATCH, "vocal_only")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SR = 22050

# (voice_key, source_filename, start_sec, end_sec, target_rms, label)
CLIPS = [
    # === KUROMI (Authentic Anime Voice — CV. Junko Takeuchi) ===
    ("kuromi:meow",   "yt_JccV1azK5CI.mp3", 19.95, 21.25, 0.125, "Kuromi meow1: 아토와~?"),
    ("kuromi:meow",   "yt_R-S9tNZr9CQ.mp3",  8.82, 10.12, 0.125, "Kuromi meow2: 호라~"),
    ("kuromi:meow",   "yt_N7ChHKedwAE.mp3", 19.92, 21.25, 0.125, "Kuromi meow3: 호호~라!"),
    ("kuromi:mew",    "yt_JccV1azK5CI.mp3", 10.10, 10.72, 0.120, "Kuromi mew1: 냐하~"),
    ("kuromi:mew",    "yt_RbD5RSsovkU.mp3", 24.42, 25.42, 0.120, "Kuromi mew2: 우에?!"),
    ("kuromi:please", "yt_dCGimdBS5wI.mp3", 24.00, 25.48, 0.125, "Kuromi please: 데키타~!"),
    ("kuromi:iyada",  "yt_R-S9tNZr9CQ.mp3", 18.28, 19.65, 0.125, "Kuromi iyada: 흥~!"),
    ("kuromi:dance",  "yt_JccV1azK5CI.mp3",  1.42,  3.32, 0.125, "Kuromi dance: 라랄라~♪"),
    ("kuromi:yawn",   "yt_R-S9tNZr9CQ.mp3", 17.18, 18.25, 0.105, "Kuromi yawn: 후우…"),
    ("kuromi:sneeze", "yt_N7ChHKedwAE.mp3", 12.32, 13.30, 0.120, "Kuromi sneeze: 응앗!"),
    ("kuromi:cry",    "kuromi-onegai-my-melody-crying-sound-effect_bGZJ5n8.mp3", 0.12, 2.05, 0.105, "Kuromi cry: 우에에~"),

    # === MY MELODY (Authentic Anime Voice — CV. Rei Sakuma) ===
    ("mymelody:meow",   "yt_N7ChHKedwAE.mp3", 18.25, 19.85, 0.125, "MyMelody meow1: 스키~♡"),
    ("mymelody:meow",   "yt_R-S9tNZr9CQ.mp3", 15.18, 16.45, 0.125, "MyMelody meow2: 아리가토네~"),
    ("mymelody:meow",   "yt_RbD5RSsovkU.mp3", 18.55, 20.15, 0.125, "MyMelody meow3: 우레시이나~"),
    ("mymelody:mew",    "yt_dCGimdBS5wI.mp3", 36.25, 37.40, 0.120, "MyMelody mew1: 우응~?"),
    ("mymelody:mew",    "my-melody-yan.mp3",   0.00,  0.95, 0.115, "MyMelody mew2: 얀~!"),
    ("mymelody:please", "yt_RbD5RSsovkU.mp3", 23.12, 24.12, 0.125, "MyMelody please: 앗타리~♡"),
    ("mymelody:dance",  "yt_RbD5RSsovkU.mp3",  6.02,  9.15, 0.120, "MyMelody dance: 에헤헤 나제데쇼~♪"),
    ("mymelody:yawn",   "yt_R-S9tNZr9CQ.mp3", 12.95, 14.30, 0.105, "MyMelody yawn: 후우…"),
    ("mymelody:sneeze", "my-melody-yaaan.mp3", 0.00,  1.28, 0.115, "MyMelody sneeze: 야앙~!"),
    ("mymelody:cry",    "yt_R-S9tNZr9CQ.mp3",  0.95,  3.45, 0.110, "MyMelody cry: 훌쩍훌쩍…"),
]


def extract_pcm(src_path, t0, t1, target_rms):
    dur = max(0.2, t1 - t0)
    cmd = [
        FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-ss", f"{t0:.3f}", "-t", f"{dur:.3f}",
        "-i", src_path,
        "-ac", "1", "-ar", str(SR),
        "-af", "highpass=f=95,lowpass=f=9500",
        "-f", "s16le", "-"
    ]
    raw = subprocess.check_output(cmd)
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if len(samples) < 400:
        raise RuntimeError(f"Empty slice from {src_path} [{t0}..{t1}]")

    # Trim leading/trailing near-silence smoothly while keeping natural breath
    win = int(0.015 * SR)
    env = np.convolve(np.abs(samples), np.ones(win) / win, mode="same")
    peak_env = float(np.max(env))
    thr = max(0.008, peak_env * 0.06)
    active = np.where(env >= thr)[0]
    if len(active) > 100:
        i0 = max(0, int(active[0]) - int(0.035 * SR))
        i1 = min(len(samples), int(active[-1]) + int(0.055 * SR))
        samples = samples[i0:i1]

    # Smooth cosine fade-in (22ms) & fade-out (38ms) to eliminate clicks/pops
    fi = min(int(0.022 * SR), len(samples) // 4)
    fo = min(int(0.038 * SR), len(samples) // 4)
    if fi > 1:
        samples[:fi] *= 0.5 * (1.0 - np.cos(np.linspace(0, math.pi, fi)))
    if fo > 1:
        samples[-fo:] *= 0.5 * (1.0 + np.cos(np.linspace(0, math.pi, fo)))

    # RMS normalization + soft tanh limiter so loud peaks never clip or startle
    rms = float(np.sqrt(np.mean(samples * samples)))
    if rms > 1e-5:
        gain = min(4.5, target_rms / rms)
        samples = samples * gain
    samples = np.tanh(samples * 1.15) / 1.15
    pcm16 = np.clip(np.round(samples * 32767.0), -32767, 32767).astype(np.int16)
    return pcm16


def pcm_to_wav_bytes(pcm16):
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())
    return bio.getvalue()


def main():
    entries = []
    preview_chunks = []
    gap = np.zeros(int(0.35 * SR), dtype=np.int16)

    for key, fname, t0, t1, rms, label in CLIPS:
        src = os.path.join(RAW_DIR, os.path.splitext(fname)[0] + ".wav")
        pcm = extract_pcm(src, t0, t1, rms)
        wav_bytes = pcm_to_wav_bytes(pcm)
        entries.append((key, wav_bytes))
        preview_chunks.append(pcm)
        preview_chunks.append(gap)
        print(f"  {key:16s} | {len(pcm)/SR:4.2f}s | {len(wav_bytes):6,d} B | {label}")

    # Write voices.bin
    out_bin = os.path.join(SCRATCH, "voices.bin")
    buf = bytearray()
    buf.extend(struct.pack("<H", len(entries)))
    for key, wav_bytes in entries:
        kb = key.encode("ascii")
        buf.append(len(kb))
        buf.extend(kb)
        buf.extend(struct.pack("<i", len(wav_bytes)))
        buf.extend(wav_bytes)
    open(out_bin, "wb").write(buf)
    print(f"Wrote voices.bin: {len(entries)} real anime clips, {len(buf):,} bytes")

    # Write combined verification sheet WAV so we can audition every single clip!
    verify_pcm = np.concatenate(preview_chunks)
    verify_wav = os.path.join(SCRATCH, "verify_all_voices.wav")
    open(verify_wav, "wb").write(pcm_to_wav_bytes(verify_pcm))
    print(f"Wrote verify_all_voices.wav ({len(verify_pcm)/SR:.1f}s)")


if __name__ == "__main__":
    main()
