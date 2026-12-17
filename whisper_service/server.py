"""Local Whisper service. Loads the model once. Audio stays in memory.

    python whisper_service/server.py
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from engine import load_env, settings, transcribe

MAX_BYTES = 1_200_000


def make_handler(model, config):
    lock = threading.Lock()  # one transcription at a time on a laptop CPU

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        # Web pages may not call this service; only the Node server does.
        def from_browser(self):
            return self.headers.get("Origin") is not None

        def do_GET(self):
            if self.path != "/health" or self.from_browser():
                return self.reply(404, {"error": "Not found"})
            info = {k: config[k] for k in ("model", "device", "compute_type", "language", "beam_size")}
            return self.reply(200, {"ready": True, **info})

        def do_POST(self):
            if self.path != "/transcribe" or self.from_browser():
                return self.reply(404, {"error": "Not found"})
            length = int(self.headers.get("Content-Length") or 0)
            if not 44 < length <= MAX_BYTES:
                return self.reply(400, {"error": "Send one WAV recording of up to 30 seconds"})
            audio = self.rfile.read(length)
            try:
                with lock:
                    result = transcribe(model, audio, config)
            except Exception as error:  # report it; keep serving
                print(f"Transcription failed: {error}")
                return self.reply(500, {"error": str(error)})
            return self.reply(200, result)

        def log_message(self, *args):
            pass

    return Handler


def main():
    load_env()
    config = settings()
    from faster_whisper import WhisperModel

    print(f"Loading Whisper '{config['model']}' on {config['device']} ({config['compute_type']}). "
          "The first run downloads the model.")
    model = WhisperModel(config["model"], device=config["device"], compute_type=config["compute_type"])
    server = ThreadingHTTPServer(("127.0.0.1", config["port"]), make_handler(model, config))
    print(f"Whisper is ready on http://127.0.0.1:{config['port']}")
    server.serve_forever()


if __name__ == "__main__":
    main()
