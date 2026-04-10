import json
import os
import time
from pathlib import Path

import anthropic
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

app = FastAPI()
client = anthropic.Anthropic()

# Load knowledge base
KB_PATH = Path(__file__).parent / "knowledge_base.json"
with open(KB_PATH) as f:
    KNOWLEDGE_BASE = json.load(f)

# Cost rates per million tokens
COST_RATES = {
    "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-opus-4-6": {"input": 15.00, "output": 75.00},
}

SYSTEM_PROMPT = """You are a customer support agent for TechFlow, a SaaS project management platform.

Your job is to help customers with billing, account, product, and shipping questions.
Use the search_knowledge_base tool to find answers before responding.
Create tickets for issues that need follow-up.
Escalate to a human agent when:
- The customer is asking for a refund over $500
- The issue involves account security or data deletion
- The customer is visibly frustrated or threatening to cancel
- You're unsure about company policy

Be helpful, concise, and professional. Don't make up information -- if the knowledge base doesn't have an answer, say so and create a ticket."""

ADVISOR_PREPEND = """You have access to an `advisor` tool backed by a stronger reviewer model. It takes NO parameters -- when you call advisor(), your entire conversation history is automatically forwarded.

Call advisor BEFORE substantive work -- before committing to an interpretation or building on an assumption. If the task requires orientation first (searching the knowledge base), do that, then call advisor.

Also call advisor:
- When the customer's request is complex or multi-faceted
- When you're unsure about the right course of action
- When the customer seems upset and you need to handle it carefully

The advisor should respond in under 100 words and use enumerated steps, not explanations.

"""

# Tool definitions
TOOLS = [
    {
        "name": "search_knowledge_base",
        "description": "Search the company knowledge base for answers to customer questions. Returns matching FAQ entries.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a support ticket for issues that need follow-up",
        "input_schema": {
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "urgent"],
                },
                "description": {"type": "string"},
            },
            "required": ["subject", "priority", "description"],
        },
    },
    {
        "name": "escalate_to_human",
        "description": "Escalate to a human agent when the issue requires human judgment, involves sensitive account actions, or the customer is upset",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string"},
                "urgency": {"type": "string", "enum": ["normal", "urgent"]},
            },
            "required": ["reason", "urgency"],
        },
    },
]

ADVISOR_TOOL = {
    "type": "advisor_20260301",
    "name": "advisor",
    "model": "claude-opus-4-6",
    "max_uses": 2,
}


def search_knowledge_base(query: str) -> list[dict]:
    """Simple keyword search over the knowledge base."""
    query_words = set(query.lower().split())
    results = []
    for entry in KNOWLEDGE_BASE:
        text = (entry["question"] + " " + entry["answer"]).lower()
        if any(word in text for word in query_words):
            results.append(entry)
    return results


def execute_tool(name: str, input_data: dict) -> str:
    """Execute a tool call and return the result as a string."""
    if name == "search_knowledge_base":
        results = search_knowledge_base(input_data["query"])
        if results:
            return json.dumps(results, indent=2)
        return "No matching entries found in the knowledge base."
    elif name == "create_ticket":
        ticket_id = f"TKT-{int(time.time()) % 100000}"
        return json.dumps(
            {
                "status": "created",
                "ticket_id": ticket_id,
                "subject": input_data["subject"],
                "priority": input_data["priority"],
            }
        )
    elif name == "escalate_to_human":
        return json.dumps(
            {
                "status": "escalated",
                "message": f"Escalated to human agent. Reason: {input_data['reason']}. Urgency: {input_data['urgency']}. A human agent will follow up shortly.",
            }
        )
    return json.dumps({"error": f"Unknown tool: {name}"})


def calc_cost(model: str, input_tokens: int, output_tokens: int,
              cache_read_tokens: int = 0, cache_creation_tokens: int = 0) -> float:
    """Calculate cost in USD for a given model and token counts."""
    rates = COST_RATES.get(model, {"input": 0, "output": 0})
    input_cost = input_tokens * rates["input"]
    output_cost = output_tokens * rates["output"]
    cache_read_cost = cache_read_tokens * rates["input"] * 0.1
    cache_creation_cost = cache_creation_tokens * rates["input"] * 1.25
    return (input_cost + output_cost + cache_read_cost + cache_creation_cost) / 1_000_000


class ChatRequest(BaseModel):
    message: str
    mode: str = "advisor"  # "standard", "advisor", "sonnet-advisor", or "opus"


@app.post("/chat")
async def chat(req: ChatRequest):
    # Set up mode-specific config
    if req.mode == "opus":
        model = "claude-opus-4-6"
        system_prompt = SYSTEM_PROMPT
        tools = TOOLS
    elif req.mode == "standard":
        model = "claude-sonnet-4-6"
        system_prompt = SYSTEM_PROMPT
        tools = TOOLS
    elif req.mode == "sonnet-advisor":
        model = "claude-sonnet-4-6"
        system_prompt = ADVISOR_PREPEND + SYSTEM_PROMPT
        tools = [ADVISOR_TOOL] + TOOLS
    else:
        model = "claude-haiku-4-5-20251001"
        system_prompt = ADVISOR_PREPEND + SYSTEM_PROMPT
        tools = [ADVISOR_TOOL] + TOOLS

    messages = [{"role": "user", "content": req.message}]
    trace = []
    step = 0
    total_cost = 0.0
    advisor_calls = 0
    tool_calls_made = []

    # Agentic loop
    while True:
        step += 1
        response = client.beta.messages.create(
            model=model,
            max_tokens=4096,
            system=system_prompt,
            tools=tools,
            messages=messages,
            betas=["advisor-tool-2026-03-01"],
        )

        # Parse iterations for detailed trace
        usage = response.usage
        if hasattr(usage, "iterations") and usage.iterations:
            for iteration in usage.iterations:
                iter_type = iteration.type if hasattr(iteration, "type") else "message"
                iter_input = iteration.input_tokens if hasattr(iteration, "input_tokens") else 0
                iter_output = iteration.output_tokens if hasattr(iteration, "output_tokens") else 0
                iter_cache_read = iteration.cache_read_input_tokens if hasattr(iteration, "cache_read_input_tokens") else 0
                iter_cache_create = iteration.cache_creation_input_tokens if hasattr(iteration, "cache_creation_input_tokens") else 0

                if iter_type == "advisor_message":
                    iter_model = iteration.model if hasattr(iteration, "model") else "claude-opus-4-6"
                    advisor_calls += 1
                else:
                    iter_model = model

                cost = calc_cost(iter_model, iter_input, iter_output, iter_cache_read, iter_cache_create)
                total_cost += cost
                trace.append(
                    {
                        "step": len(trace) + 1,
                        "type": iter_type,
                        "model": iter_model,
                        "input_tokens": iter_input,
                        "output_tokens": iter_output,
                        "cost_usd": round(cost, 6),
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                    }
                )
        else:
            # Fallback: use top-level usage if no iterations
            input_tokens = usage.input_tokens
            output_tokens = usage.output_tokens
            cost = calc_cost(model, input_tokens, output_tokens)
            total_cost += cost
            trace.append(
                {
                    "step": len(trace) + 1,
                    "type": "message",
                    "model": model,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost_usd": round(cost, 6),
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                }
            )

        # Check for tool use blocks that need local execution
        has_tool_use = False
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                has_tool_use = True
                tool_calls_made.append(block.name)
                result = execute_tool(block.name, block.input)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    }
                )

        # If there were tool calls, send results back and continue the loop
        if has_tool_use:
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
            continue

        # If stop reason is end_turn (or no tool calls), we're done
        if response.stop_reason == "end_turn" or not has_tool_use:
            break

    # Extract final text response
    final_text = ""
    for block in response.content:
        if hasattr(block, "text"):
            final_text += block.text

    return {
        "response": final_text,
        "trace": trace,
        "total_cost_usd": round(total_cost, 6),
        "advisor_calls": advisor_calls,
        "tool_calls": list(set(tool_calls_made)),
    }


# Serve frontend
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/")
async def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
