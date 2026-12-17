"""Time and compare model sizes on your own recording.

    python whisper_service/benchmark.py recording.wav small medium
"""
import sys
import time

from engine import load_env, settings, transcribe


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    load_env()
    from faster_whisper import WhisperModel

    with open(sys.argv[1], "rb") as handle:
        audio = handle.read()
    for name in sys.argv[2:] or ["small"]:
        config = {**settings(), "model": name}
        started = time.perf_counter()
        model = WhisperModel(name, device=config["device"], compute_type=config["compute_type"])
        loaded = time.perf_counter()
        result = transcribe(model, audio, config)
        done = time.perf_counter()
        print(f"\n{name}: load {loaded - started:.1f}s, transcribe {done - loaded:.1f}s, language {result['language']}")
        print(result["text"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Devanagari on Windows terminals
    main()
