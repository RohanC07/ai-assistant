# AI Assistant

A small web chat assistant that runs on your own computer. It streams replies as they are written and remembers the conversation. Choose what powers it:

- **A free local model** through [Ollama](https://ollama.com). There are no API fees, and chats stay on your computer. It can't search the web.
- **[Claude](https://platform.claude.com/docs)** through the paid API. Answers are stronger, and it can search the web and list its sources.

## Setup

You need Python 3.10 or newer. On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run with a free local model

Install and open Ollama. The default model is a download of about 7.6 GB:

```bash
ollama pull gemma4:12b
ASSISTANT_PROVIDER=ollama python app.py
```

On a computer with less memory, use a smaller model: pull `llama3.2:3b` (about 2 GB) and also set `ASSISTANT_MODEL=llama3.2:3b`.

### Run with Claude

You need a Claude Console account with API credits. Usage and web searches are billed to it. Claude Pro does not include API credits.

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python app.py
```

Never commit an API key. Claude mode has been tested only against a fake API so far.

Then open http://localhost:8000.

## Customize

- Edit `system_prompt.txt` to change the assistant's personality and instructions, then restart.
- Set these environment variables to change its behaviour:

| Variable | Default | Purpose |
|---|---|---|
| `ASSISTANT_PROVIDER` | `claude` | `claude` or `ollama` |
| `ASSISTANT_MODEL` | `claude-opus-5-6` or `gemma4:12b` | Model to use |
| `ASSISTANT_EFFORT` | `medium` | Claude only. How hard it thinks: `low` to `max` |
| `OLLAMA_CONTEXT` | `16384` | Ollama only. Conversation size in tokens; larger needs more memory |
| `PORT` | `8000` | Local port |

The default Claude model requires 30-day data retention. If a safety check declines a request, the API may answer with a different Claude model.

## Limits

Conversations are kept in memory and disappear when the server restarts. There are no user accounts, so the server accepts connections only from your own computer. Add authentication and a production server before hosting it publicly.

## Tests

The tests use local fake servers, so they need no key or model and cost nothing:

```bash
python -m unittest discover -s tests
```
