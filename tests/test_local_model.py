import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import app as assistant


class FakeOllama(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(body)
        text = body["messages"][-1]["content"]
        self.send_response(404 if text == "missing" else 200)
        self.end_headers()
        if text == "missing":
            return
        chunks = [{"message": {"content": "", "thinking": "Hmm"}, "done": False},
                  {"message": {"content": "Hi "}, "done": False}, {"message": {"content": "there"}, "done": False}]
        if text == "broken":
            chunks.append({"error": "out of memory"})
        elif text != "cut off":
            chunks.append({"message": {"content": ""}, "done": True, "done_reason": "stop"})
        for chunk in chunks:
            self.wfile.write(json.dumps(chunk).encode() + b"\n")


class LocalModelTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.stop_server)
        patch = mock.patch.multiple(assistant, PROVIDER="ollama", MODEL="test-model",
                                    OLLAMA_URL=f"http://127.0.0.1:{self.server.server_port}")
        patch.start()
        self.addCleanup(patch.stop)
        assistant.app.logger.disabled = True
        assistant.conversations.clear()
        FakeOllama.requests.clear()

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()

    def ask(self, text):
        response = assistant.app.test_client().post("/api/chat", json={"message": text, "conversation_id": "a"})
        return [json.loads(line) for line in response.text.splitlines()]

    def test_streams_and_remembers(self):
        events = self.ask("hello")
        self.assertEqual(events, [{"type": "text", "text": "Hi "}, {"type": "text", "text": "there"},
                                  {"type": "done", "truncated": False}])
        self.ask("again")
        self.assertEqual([m["role"] for m in FakeOllama.requests[-1]["messages"]],
                         ["system", "user", "assistant", "user"])

    def test_failed_turns_are_not_remembered(self):
        for text, expected in [("missing", "ollama pull test-model"), ("broken", "out of memory"),
                               ("cut off", "cut off")]:
            with self.subTest(text):
                events = self.ask(text)
                self.assertEqual(events[-1]["type"], "error")
                self.assertIn(expected, events[-1]["text"])
                self.assertEqual(assistant.conversations["a"].messages, [])

    def test_explains_when_ollama_is_not_running(self):
        with mock.patch.object(assistant, "OLLAMA_URL", "http://127.0.0.1:1"):
            self.assertIn("Ollama app is running", self.ask("hello")[-1]["text"])


if __name__ == "__main__":
    unittest.main()
