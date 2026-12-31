"""A local stand-in for the Claude API, so tests need no key and cost nothing.

The last user message picks the behaviour: "search", "refuse", "fail", "broke", "invalid", "slow" or anything else.
"""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPLY = "## Hello\n\nThis is **bold**, `code` and <img src=x onerror=alert(1)>.\n\n- one\n- two\n\n```python\nprint('hi')\n```"


class FakeClaude(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def emit(self, kind, **data):
        self.wfile.write(f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode())
        self.wfile.flush()

    def block(self, index, block, deltas):
        self.emit("content_block_start", index=index, content_block=block)
        for delta in deltas:
            self.emit("content_block_delta", index=index, delta=delta)
        self.emit("content_block_stop", index=index)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(body)
        last = body["messages"][-1]
        resumed = last["role"] == "assistant"
        text = "" if resumed else last["content"]

        errors = {
            "fail": (401, "authentication_error", "bad key"),
            "broke": (400, "invalid_request_error", "Your credit balance is too low to access the Anthropic API."),
            "invalid": (400, "invalid_request_error", "Bad setting."),
        }
        if text in errors:
            status, kind, message = errors[text]
            error = {"type": "error", "error": {"type": kind, "message": message}}
            data = json.dumps(error).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.emit("message_start", message={
            "id": "msg_test", "type": "message", "role": "assistant", "model": body["model"],
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })
        stop, blank = "end_turn", {"type": "text", "text": ""}
        if text == "search":
            self.block(0, {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {}},
                       [{"type": "input_json_delta", "partial_json": '{"query": "news"}'}])
            stop = "pause_turn"
        elif resumed:
            citation = {"type": "web_search_result_location", "url": "https://example.com/news",
                        "title": "Example News", "cited_text": "News.", "encrypted_index": "x"}
            self.block(0, {**blank, "citations": []},
                       [{"type": "text_delta", "text": "Found it."},
                        {"type": "citations_delta", "citation": citation}])
        elif text == "refuse":
            self.block(0, blank, [{"type": "text_delta", "text": "Partial"}])
            stop = "refusal"
        else:
            words = (REPLY if text != "slow" else "word " * 100).split(" ")
            self.emit("content_block_start", index=0, content_block=blank)
            for word in words:
                self.emit("content_block_delta", index=0, delta={"type": "text_delta", "text": word + " "})
                if text == "slow":
                    time.sleep(0.1)
            self.emit("content_block_stop", index=0)
        self.emit("message_delta", delta={"stop_reason": stop, "stop_sequence": None}, usage={"output_tokens": 5})
        self.emit("message_stop")


def make_server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), FakeClaude)
