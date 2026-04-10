# Advisor Tool Demo

A demo app showcasing Anthropic's [Advisor Tool](https://docs.anthropic.com/en/docs/build-with-claude/advisor) (beta). A customer support agent for a fictional company "TechFlow" that compares cost and quality tradeoffs across different model configurations.

## What It Does

The app runs a customer support chatbot with an agentic tool loop. It has four modes you can switch between:

| Mode | Executor | Advisor | Use Case |
|------|----------|---------|----------|
| **Haiku + Opus Advisor** | Haiku 4.5 | Opus 4.6 | Cheap executor, smart advisor on complex queries |
| **Sonnet Solo** | Sonnet 4.6 | None | Baseline — one model does everything |
| **Sonnet + Opus Advisor** | Sonnet 4.6 | Opus 4.6 | Mid-tier executor with advisor backup |
| **Opus Solo** | Opus 4.6 | None | Maximum quality, highest cost |

The real-time dashboard on the right side of the screen shows every model call, token counts, and cost breakdowns — color-coded by model.

## Setup

**Prerequisites:** Python 3.10+ and an [Anthropic API key](https://console.anthropic.com/).

```bash
# Clone the repo
git clone https://github.com/nateh/advisor-tool-demo.git
cd advisor-tool-demo

# Create a virtual environment
python -m venv venv
source venv/bin/activate        # macOS/Linux
# venv\Scripts\activate          # Windows

# Install dependencies
pip install -r requirements.txt

# Add your API key
cp .env.example .env
# Edit .env and paste your Anthropic API key

# Run
python app.py
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

## How It Works

The backend (`app.py`) runs an agentic loop:

1. Sends the user message to Claude with tools (knowledge base search, ticket creation, escalation)
2. In advisor modes, also includes the advisor tool — backed by Opus 4.6
3. Executes any tool calls locally, sends results back
4. Advisor calls are handled server-side by the API (no local execution needed)
5. Loops until the model is done responding
6. Returns the response plus a full trace of every model call with token/cost data

The frontend (`static/index.html`) is a single HTML file with embedded CSS and JS — no build step needed.

## Project Structure

```
├── app.py                 # FastAPI backend — single /chat endpoint
├── knowledge_base.json    # 15 sample FAQ entries for TechFlow
├── requirements.txt       # Python dependencies
├── .env.example           # Template for your API key
└── static/
    └── index.html         # Chat UI + model activity dashboard
```

## Cost Reference

| Model | Input (per 1M tokens) | Output (per 1M tokens) |
|-------|----------------------|------------------------|
| Haiku 4.5 | $0.80 | $4.00 |
| Sonnet 4.6 | $3.00 | $15.00 |
| Opus 4.6 | $15.00 | $75.00 |

## Notes

- The advisor tool requires the beta header `advisor-tool-2026-03-01` — this is handled in the code
- The advisor doesn't stream, so expect a brief pause when it's called
- This is a demo app, not production code — there's no database, auth, or error handling
