# AI Assistant

A small web chat assistant powered by [Claude](https://platform.claude.com/docs). It runs on your own computer, streams replies as they are written, remembers the conversation, and can search the web and list its sources.

## Setup

You need Python 3.10 or newer and a Claude Console account. API usage and web searches are billed to that account.

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python app.py
```

Then open http://localhost:8000. Never commit an API key.

## Customize

- Edit `system_prompt.txt` to change the assistant's personality and instructions, then restart.
- Set these environment variables to change its behaviour:

| Variable | Default | Purpose |
|---|---|---|
| `ASSISTANT_MODEL` | `claude-opus-5-6` | Claude model to use |
| `ASSISTANT_EFFORT` | `medium` | How hard Claude thinks: `low` to `max` |
| `PORT` | `8000` | Local port |

The default model requires 30-day data retention. If a safety check declines a request, the API may answer with a different Claude model.

## Limits

Conversations are kept in memory and disappear when the server restarts. There are no user accounts, so the server accepts connections only from your own computer. Add authentication and a production server before hosting it publicly.

## Tests

The tests use a local fake API, so they need no key and cost nothing:

```bash
python -m unittest discover -s tests
```
