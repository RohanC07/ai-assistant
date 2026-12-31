import json
import sys
import threading
import unittest
from pathlib import Path

import anthropic

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]
import app as assistant
from fake_claude import FakeClaude, make_server


class ChatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server()
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        assistant._client = anthropic.Anthropic(
            api_key="test", base_url=f"http://127.0.0.1:{cls.server.server_port}", max_retries=0)
        assistant.app.logger.disabled = True

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeClaude.requests.clear()
        assistant.conversations.clear()
        self.http = assistant.app.test_client()

    def ask(self, text):
        response = self.http.post("/api/chat", json={"message": text, "conversation_id": "a"})
        self.assertEqual(response.status_code, 200)
        return [json.loads(line) for line in response.text.splitlines()]

    def history(self):
        return assistant.conversations["a"].messages

    def test_streams_and_remembers(self):
        events = self.ask("hello")
        self.assertGreater(sum(e["type"] == "text" for e in events), 1)
        self.assertEqual(events[-1], {"type": "done", "truncated": False})
        self.ask("again")
        self.assertEqual([m["role"] for m in FakeClaude.requests[-1]["messages"]], ["user", "assistant", "user"])

    def test_search_resumes_and_lists_sources(self):
        events = self.ask("search")
        self.assertEqual([e["type"] for e in events], ["status", "text", "sources", "done"])
        self.assertEqual(events[2]["items"], [{"url": "https://example.com/news", "title": "Example News"}])
        self.assertEqual(len(FakeClaude.requests), 2)

    def test_failed_turns_are_not_remembered(self):
        cases = [("refuse", "declined"), ("fail", "credentials"), ("broke", "out of API credits"),
                 ("invalid", "the request: Bad setting.")]
        for text, expected in cases:
            with self.subTest(text):
                events = self.ask(text)
                self.assertEqual(events[-1]["type"], "error")
                self.assertIn(expected, events[-1]["text"])
                self.assertNotIn("{", events[-1]["text"])
                self.assertEqual(self.history(), [])

    def test_rejects_bad_requests(self):
        for body in [{}, [], {"message": " ", "conversation_id": "a"}, {"message": "x", "conversation_id": 1}]:
            self.assertEqual(self.http.post("/api/chat", json=body).status_code, 400)
        self.assertEqual(self.http.post("/api/chat", data="{}").status_code, 415)
        self.assertEqual(self.http.get("/", headers={"Host": "evil.example"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
