"""Send one real recording to the Node and Python servers and compare the replies.

    node server/index.js                      (port 8787)
    python -m uvicorn backend.app:app --port 8788
    python -m backend.parity recording.wav
"""
import sys

import httpx


def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    return type(value).__name__


def main(path, node="http://127.0.0.1:8787", python="http://127.0.0.1:8788"):
    with open(path, "rb") as handle:
        audio = handle.read()
    for route in ("/transcribe?provider=sarvam", "/reconcile"):
        replies = [httpx.post(base + route, content=audio, headers={"content-type": "audio/wav"}, timeout=180)
                   for base in (node, python)]
        print(f"\n{route}: node {replies[0].status_code}, python {replies[1].status_code}")
        if all(r.is_success for r in replies):
            a, b = (r.json() for r in replies)
            print("  same fields:", sorted(shape(a)) == sorted(shape(b)))
            for field in ("text", "raw_sarvam_transcript", "raw_whisper_transcript", "reconciled_transcript"):
                if field in a:
                    print(f"  {field}\n    node:   {a[field]}\n    python: {b.get(field)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
