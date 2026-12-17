"""WAV handling, FFmpeg validation and Silero voice activity detection."""
import io
import shutil
import subprocess
import wave

import numpy as np

RATE = 16000
LOUD = 500
_vad = None


class AudioError(ValueError):
    pass


def to_wav(samples):
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(np.asarray(samples, dtype="<i2").tobytes())
    return out.getvalue()


def _read_pcm16(data):
    """Samples from a 16kHz mono PCM16 WAV, or None if it is something else."""
    try:
        with wave.open(io.BytesIO(data)) as handle:
            if (handle.getnchannels(), handle.getsampwidth(), handle.getframerate()) != (1, 2, RATE):
                return None
            return np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
    except (wave.Error, EOFError):
        return None


def decode(data):
    """Validate any audio and return 16kHz mono samples. The timeline is never trimmed."""
    samples = _read_pcm16(data)
    if samples is None:
        if not shutil.which("ffmpeg"):
            raise AudioError("Not a 16kHz mono WAV, and FFmpeg is not installed to convert it")
        run = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", str(RATE), "pipe:1"],
            input=data, capture_output=True, timeout=60)
        if run.returncode or not run.stdout:
            raise AudioError("The audio file is damaged or not supported")
        samples = np.frombuffer(run.stdout[: len(run.stdout) // 2 * 2], dtype="<i2")
    if samples.size == 0:
        raise AudioError("The audio file is empty")
    return samples


def duration_ms(data):
    return round(decode(data).size / RATE * 1000)


def has_sound(samples, start_ms, end_ms):
    """True or False, or None when the interval is unknown."""
    if start_ms is None or end_ms is None:
        return None
    part = samples[max(0, int(start_ms)) * 16: max(0, int(end_ms)) * 16]
    return bool(part.size and np.abs(part.astype(np.int32)).max() > LOUD)


def clip(data, start_ms, end_ms):
    return to_wav(decode(data)[int(start_ms) * 16: int(end_ms) * 16])


def speech_intervals(samples, thresholds):
    """Silero VAD speech intervals in seconds on the original timeline."""
    global _vad
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad
    if _vad is None:
        _vad = load_silero_vad()
    found = get_speech_timestamps(
        torch.from_numpy(samples.astype(np.float32) / 32768.0), _vad, sampling_rate=RATE,
        threshold=thresholds["vad_threshold"], min_silence_duration_ms=thresholds["vad_min_silence_ms"],
        speech_pad_ms=thresholds["vad_speech_pad_ms"])
    return [(s["start"] / RATE, s["end"] / RATE) for s in found]
