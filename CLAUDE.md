# Advisor Tool Demo

A demo app showing Anthropic's Advisor Tool. Customer support agent with two modes:
- Sonnet Solo (baseline)
- Haiku executor + Opus advisor (cost savings mode)

## Stack
- Python 3.10+, FastAPI, Anthropic SDK
- Single-page frontend (static/index.html)
- No database, no build step

## Key Files
- `app.py` -- Backend with agentic tool loop and both modes
- `static/index.html` -- Chat UI + model activity dashboard
- `knowledge_base.json` -- Sample FAQ data
- `.env` -- API key (never commit)

## Running
```
python app.py
# Opens on http://localhost:8000
```

## API Details
- Advisor tool is beta: requires `betas=["advisor-tool-2026-03-01"]`
- Use `client.beta.messages.create()` not `client.messages.create()`
- Advisor tool type is `"advisor_20260301"`
- Parse `usage.iterations[]` for per-model token tracking
- Advisor responses include `server_tool_use` and `advisor_tool_result` blocks in assistant content
- Regular tool calls return `tool_use` blocks that need local execution + `tool_result` response
- If removing advisor mid-conversation, strip `advisor_tool_result` blocks from history

## Design Rules
- Keep it simple -- this is a demo for a screen recording
- No unnecessary abstractions
- The dashboard visual is the most important part -- make model calls obvious and color-coded
