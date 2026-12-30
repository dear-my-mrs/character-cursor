import os
import subprocess
import wave
import imageio_ffmpeg
import numpy as np
import onnxruntime as ort

SCRATCH = r"C:\Users\허희진\.gemini\antigravity\brain\495fa7e1-7ed4-4c8c-a444-b36a59f081ee\scratch"
RAW_DIR = os.path.join(SCRATCH, "raw_audio")
VOC_DIR = os.path.join(SCRATCH, "vocal_only")
os.makedirs(VOC_DIR, exist_ok=True)

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
MODEL_PATH = os.path.join(RAW_DIR, "Kim_Vocal_2.onnx")

N_FFT = 6144
HOP = 1024
DIM_F = 3072
DIM_T = 256
CHUNK = HOP * (DIM_T - 1)  # 261120 samples @ 44.1 kHz
SR44 = 44100

WIN = np.hanning(N_FFT + 1)[:-1].astype(np.float32)
WIN_SQ = WIN * WIN


def load_stereo_44k(path):
    cmd = [
        FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", path, "-ac", "2", "-ar", str(SR44), "-f", "f32le", "-"
    ]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.copy()  # (2, N)
    return arr


def mdx_stft_chunk(chunk_2xN):
    # Reflect pad N_FFT // 2 = 3072 on each side (matches torch.stft center=True)
    pad = N_FFT // 2
    x_pad = np.pad(chunk_2xN, ((0, 0), (pad, pad)), mode="reflect")
    # Frame into (2, DIM_T, N_FFT)
    shape = (2, DIM_T, N_FFT)
    strides = (x_pad.strides[0], HOP * x_pad.strides[1], x_pad.strides[1])
    frames = np.lib.stride_tricks.as_strided(x_pad, shape=shape, strides=strides)
    windowed = frames * WIN[None, None, :]
    spec = np.fft.rfft(windowed, n=N_FFT, axis=-1)[:, :, :DIM_F]  # (2, DIM_T, DIM_F)
    spec = np.transpose(spec, (0, 2, 1))  # (2, DIM_F, DIM_T)
    inp = np.stack([
        spec[0].real, spec[0].imag,
        spec[1].real, spec[1].imag
    ], axis=0).astype(np.float32)[None, ...]  # (1, 4, 3072, 256)
    return inp


def mdx_istft_chunk(out_1x4xFxT):
    o = out_1x4xFxT[0]
    L = o[0] + 1j * o[1]
    R = o[2] + 1j * o[3]
    spec = np.stack([L, R], axis=0)  # (2, 3072, 256)
    spec_full = np.zeros((2, N_FFT // 2 + 1, DIM_T), dtype=np.complex64)
    spec_full[:, :DIM_F, :] = spec
    spec_t = np.transpose(spec_full, (0, 2, 1))  # (2, 256, 3073)
    frames = np.fft.irfft(spec_t, n=N_FFT, axis=-1).astype(np.float32) * WIN[None, None, :]

    pad = N_FFT // 2
    out_len = CHUNK + N_FFT
    y = np.zeros((2, out_len), dtype=np.float32)
    wsum = np.zeros(out_len, dtype=np.float32)
    for t in range(DIM_T):
        s = t * HOP
        y[:, s : s + N_FFT] += frames[:, t, :]
        wsum[s : s + N_FFT] += WIN_SQ
    y /= np.maximum(wsum, 1e-8)[None, :]
    return y[:, pad : pad + CHUNK]


def separate_vocals(sess, in_name, audio_2xN):
    orig_len = audio_2xN.shape[1]
    step = CHUNK // 2  # 50% overlap crossfade
    margin = HOP * 8
    padded = np.pad(audio_2xN, ((0, 0), (margin, margin + CHUNK)), mode="constant")
    total_len = padded.shape[1]

    acc = np.zeros_like(padded)
    weight = np.zeros(total_len, dtype=np.float32)
    fade = np.bartlett(CHUNK).astype(np.float32)
    fade = np.maximum(fade, 1e-3)

    pos = 0
    while pos + CHUNK <= total_len:
        seg = padded[:, pos : pos + CHUNK]
        inp = mdx_stft_chunk(seg)
        out = sess.run(None, {in_name: inp})[0]
        rec = mdx_istft_chunk(out)
        acc[:, pos : pos + CHUNK] += rec * fade[None, :]
        weight[pos : pos + CHUNK] += fade
        pos += step

    acc /= np.maximum(weight, 1e-6)[None, :]
    voc = acc[:, margin : margin + orig_len]
    mono = 0.5 * (voc[0] + voc[1])
    return mono


def save_wav(path, mono_f32):
    pcm16 = np.clip(np.round(mono_f32 * 32767.0), -32767, 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR44)
        wf.writeframes(pcm16.tobytes())


def main():
    sess = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name

    sources = [
        "yt_JccV1azK5CI.mp3",
        "yt_R-S9tNZr9CQ.mp3",
        "yt_N7ChHKedwAE.mp3",
        "yt_RbD5RSsovkU.mp3",
        "yt_dCGimdBS5wI.mp3",
        "kuromi-onegai-my-melody-crying-sound-effect_bGZJ5n8.mp3",
        "my-melody-yan.mp3",
        "my-melody-yaaan.mp3",
    ]

    for fn in sources:
        src = os.path.join(RAW_DIR, fn)
        out_wav = os.path.join(VOC_DIR, os.path.splitext(fn)[0] + ".wav")
        audio = load_stereo_44k(src)
        mono_voc = separate_vocals(sess, in_name, audio)
        save_wav(out_wav, mono_voc)
        print(f"Separated pure vocals: {fn} ({audio.shape[1]/SR44:.1f}s) -> {os.path.basename(out_wav)}")


if __name__ == "__main__":
    main()
