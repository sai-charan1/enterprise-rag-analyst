"""A local stand-in for an OpenAI-compatible streaming endpoint. No real model is called in tests."""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def start(port: int = 0, delay: float = 0.0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.seen.append((body, self.headers.get("Authorization")))
            user = json.loads(body["messages"][1]["content"])
            reply = server.reply(user) if callable(server.reply) else server.reply
            self.send_response(server.status)
            self.end_headers()
            for i in range(0, len(reply), 7):
                self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": reply[i : i + 7]}}]}).encode() + b"\n\n")
                self.wfile.flush()
                time.sleep(delay)
            if server.finish:
                self.wfile.write(b"data: [DONE]\n\n")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.seen, server.reply, server.status, server.finish = [], "", 200, True
    server.url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
    return server


def demo_reply(user: dict) -> str:
    """Quote the passage sentence that shares most words with the question, or refuse."""
    words = {w for w in user["question"].lower().strip("?").split() if len(w) > 3}
    if "dental" in words:
        return "NOT_FOUND"
    sentences = [(s.rstrip("."), p["id"]) for p in user["passages"] for s in p["text"].split(". ")]
    best, number = max(sentences, key=lambda s: (len(words & set(s[0].lower().split())), -len(s[0])))
    return f"{best}. [{number}]"


if __name__ == "__main__":
    s = start(int(sys.argv[1]), delay=0.03)
    s.reply = demo_reply
    s.serve_forever()
