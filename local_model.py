"""Chat with a free model running on this computer through Ollama."""

import json
import urllib.error
import urllib.request

# Ollama is local, so never send its traffic through a system proxy.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class LocalModelError(Exception):
    """An error whose message is safe to show in the chat."""


def stream_chat(base_url, model, messages, context_tokens):
    """Yield Ollama's reply chunks as dictionaries."""
    body = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": False,  # Hidden reasoning can delay a local reply by a minute or more.
        "options": {"num_ctx": context_tokens},
    }
    request = urllib.request.Request(
        f"{base_url}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        # The first reply can be slow while the model loads into memory.
        with _opener.open(request, timeout=300) as response:
            for line in response:
                chunk = json.loads(line)
                if chunk.get("error"):
                    raise LocalModelError(f"Ollama reported a problem: {chunk['error']}")
                yield chunk
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 404:
            raise LocalModelError(f"The model '{model}' isn't installed. Run: ollama pull {model}") from error
        raise LocalModelError(f"Ollama couldn't process the request (error {error.code}).") from error
    except TimeoutError as error:
        raise LocalModelError("The local model took too long to respond. Try a smaller model.") from error
    except OSError as error:
        raise LocalModelError("Couldn't reach Ollama. Make sure the Ollama app is running.") from error
