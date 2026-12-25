# fake_speech_server.py - stands in for llama.cpp's server: same options, same two addresses
#
# It speaks a tone whose length follows the text. "crash" in the text ends it, as long as the file
# named by FAKE_SPEECH_CRASHED doesn't exist yet; "refuse" answers with an error.

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np

RATE = 44100


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._answer(200, "application/json", b"{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        crashed = os.environ["FAKE_SPEECH_CRASHED"]
        if self.headers["Authorization"] != f"Bearer {os.environ['LLAMA_API_KEY']}":
            self._answer(401, "application/json", b"wrong key")
        elif "crash" in body["input"] and not os.path.exists(crashed):
            open(crashed, "w").close()
            print("out of luck", flush=True)
            os._exit(3)
        elif "refuse" in body["input"]:
            self._answer(400, "application/json", b"no such voice")
        else:
            samples = np.full(RATE * len(body["input"]) // 10, 0.5, dtype="<f4")
            self._answer(200, f"audio/pcm;rate={RATE}", samples.tobytes())

    def log_message(self, *args):
        pass

    def _answer(self, status, kind, data):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    if "broken" in sys.argv[sys.argv.index("-m") + 1]:
        print("this model is broken")
        sys.exit(1)
    HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), _Handler).serve_forever()
