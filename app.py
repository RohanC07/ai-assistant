"""A small web chat assistant powered by Claude."""

import json
import os
import threading
from pathlib import Path

import anthropic
from flask import Flask, Response, abort, request

MODEL = os.environ.get("ASSISTANT_MODEL", "claude-opus-5-6")
EFFORT = os.environ.get("ASSISTANT_EFFORT", "medium")
PORT = int(os.environ.get("PORT", "8000"))
SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.txt").read_text(encoding="utf-8")
TOOLS = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 5}]
MAX_MESSAGE_CHARS = 50_000
MAX_RESUMES = 5

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 1_000_000


class Conversation:
    def __init__(self):
        self.messages = []
        self.lock = threading.Lock()


# Conversations live in memory only, so restarting the server clears them.
conversations: dict[str, Conversation] = {}
conversations_lock = threading.Lock()
_client = None


def get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def describe_error(error):
    """Turn an API error into something useful to the person chatting."""
    if isinstance(error, anthropic.AuthenticationError):
        return "Claude rejected your credentials. Check your API key or sign in again."
    if isinstance(error, anthropic.PermissionDeniedError):
        return "Your credentials don't have access to this model or feature."
    if isinstance(error, anthropic.NotFoundError):
        return f"The model '{MODEL}' was not found. Check ASSISTANT_MODEL."
    if isinstance(error, anthropic.RateLimitError):
        return "You've hit a rate limit. Wait a moment and try again."
    if isinstance(error, anthropic.APIStatusError):
        if error.status_code >= 500:
            return "Claude is temporarily unavailable. Try again shortly."
        body = error.body if isinstance(error.body, dict) else {}
        detail = (body.get("error") or {}).get("message") or f"error {error.status_code}"
        if "credit balance is too low" in detail:
            return "Your Claude Console account is out of API credits. Add some under Billing in the Console."
        return f"Claude couldn't process the request: {detail}"
    if isinstance(error, anthropic.APIConnectionError):
        return "Couldn't reach Claude. Check your internet connection."
    return "Something went wrong. Check that your Claude credentials are set, then see the server log."


def run_turn(conversation, text):
    """Yield UI events for one turn. History is saved only if the turn succeeds."""
    pending = [{"role": "user", "content": text}]
    sources = {}
    extra = {}

    for _ in range(MAX_RESUMES):
        with get_client().beta.messages.stream(
            model=MODEL,
            max_tokens=64000,
            system=SYSTEM_PROMPT,
            messages=conversation.messages + pending,
            tools=TOOLS,
            output_config={"effort": EFFORT},
            cache_control={"type": "ephemeral"},
            # If a safety check declines a request, let the API retry it on another model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            **extra,
        ) as stream:
            for event in stream:
                if event.type == "content_block_start":
                    if event.content_block.type == "server_tool_use":
                        yield {"type": "status", "text": "Searching the web…"}
                elif event.type == "content_block_delta" and event.delta.type == "text_delta":
                    yield {"type": "text", "text": event.delta.text}
            message = stream.get_final_message()

        pending.append({"role": "assistant", "content": message.content})
        for block in message.content:
            for citation in getattr(block, "citations", None) or []:
                url = getattr(citation, "url", None)
                if url:
                    sources[url] = getattr(citation, "title", None) or url

        if message.stop_reason != "pause_turn":
            break
        if message.container:
            extra["container"] = message.container.id
    else:
        yield {"type": "error", "text": "That took too many steps. Try a narrower question."}
        return

    if message.stop_reason == "refusal":
        yield {"type": "error", "text": "Claude declined to answer that. Try rephrasing."}
        return
    if not message.content or message.content[-1].type != "text":
        yield {"type": "error", "text": "The reply was cut off. Try again."}
        return

    conversation.messages.extend(pending)
    if sources:
        yield {"type": "sources", "items": [{"url": u, "title": t} for u, t in sources.items()]}
    yield {"type": "done", "truncated": message.stop_reason == "max_tokens"}


@app.before_request
def local_requests_only():
    # Stops other websites from reaching this server through DNS rebinding.
    if request.host.rsplit(":", 1)[0] not in {"localhost", "127.0.0.1"}:
        abort(403)


@app.after_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.post("/api/chat")
def chat():
    # get_json requires a JSON content type, which browsers won't send cross-site unasked.
    body = request.get_json()
    if not isinstance(body, dict):
        abort(400)
    text, conversation_id = body.get("message"), body.get("conversation_id")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_CHARS:
        abort(400)
    if not isinstance(conversation_id, str) or not 1 <= len(conversation_id) <= 100:
        abort(400)

    with conversations_lock:
        conversation = conversations.setdefault(conversation_id, Conversation())

    def generate():
        with conversation.lock:
            try:
                for event in run_turn(conversation, text):
                    yield json.dumps(event) + "\n"
            except Exception as error:
                app.logger.exception("Chat request failed")
                yield json.dumps({"type": "error", "text": describe_error(error)}) + "\n"

    return Response(generate(), mimetype="application/x-ndjson", headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}")
    app.run(host="127.0.0.1", port=PORT, threaded=True)
