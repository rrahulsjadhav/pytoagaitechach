"""A small OpenAI-SDK agent showing a model-call budget stop and fallback."""

import argparse
import ast
import json
import logging
import math
import operator
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PLAYGROUND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = PLAYGROUND_DIR.parents[1]
DEFAULT_LOG_PATH = REPOSITORY_ROOT / "data" / "day14_agent_runs.jsonl"
DEFAULT_GOAL = (
    "For ticket T-1042, find the VPN fix in the knowledge base and calculate "
    "how many SLA minutes remain from the ticket's 200 minutes open and its "
    "8-hour SLA."
)
MODEL_CALL_BUDGET = 1

KB = [
    {
        "id": "vpn-ike-rekey",
        "title": "VPN drops every 10 minutes",
        "text": (
            "The IKE rekey runs every 10 minutes and fails when the home router "
            "blocks it. Allow UDP 500 and 4500 on the home router."
        ),
    },
    {
        "id": "vpn-mtu",
        "title": "VPN slow or freezing on home Wi-Fi",
        "text": "Lower the VPN adapter MTU to 1400. If pages still freeze, try 1380.",
    },
    {
        "id": "sla-policy",
        "title": "Support SLA targets",
        "text": (
            "Resolution SLA from the time a ticket is opened: P1 4 hours, "
            "P2 8 hours, P3 24 hours. The clock pauses while a ticket is "
            "waiting-on-customer."
        ),
    },
]
TICKETS = {
    "T-1042": {
        "status": "open",
        "priority": "P2",
        "title": "VPN drops every 10 minutes",
        "opened_min_ago": 200,
        "sla_h": 8,
    }
}
STOP_WORDS = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "to",
    "for",
    "of",
    "on",
    "in",
    "my",
    "and",
    "or",
    "how",
    "what",
    "why",
    "do",
    "does",
    "i",
    "it",
    "with",
    "by",
    "at",
    "be",
    "can",
}
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
LOGGER = logging.getLogger(__name__)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Evaluate a basic arithmetic expression.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_kb",
            "description": "Find how-to or policy information in the local knowledge base.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_tickets",
            "description": "Look up a support ticket by its ID.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "ticket_id": {
                        "type": "string",
                        "pattern": "^T-\\d{3,6}$",
                    }
                },
                "required": ["ticket_id"],
                "additionalProperties": False,
            },
        },
    },
]


def safe_calculate(expression: str) -> int | float:
    """Evaluate only bounded numeric arithmetic; never execute Python code."""
    if not expression.strip() or len(expression) > 100:
        raise ValueError("Expression must contain 1-100 characters.")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Use numbers and +, -, *, /, %, ** only.") from exc

    def evaluate(node: ast.AST) -> int | float:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](evaluate(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left = evaluate(node.left)
            right = evaluate(node.right)
            if isinstance(node.op, ast.Pow) and (
                abs(right) > 100 or abs(left) > 1_000_000
            ):
                raise ValueError("Exponent is too large.")
            if isinstance(node.op, (ast.Div, ast.Mod)) and right == 0:
                raise ValueError("Division by zero.")
            result = OPERATORS[type(node.op)](left, right)
            if not math.isfinite(result) or abs(result) > 1e15:
                raise ValueError("Result is out of range.")
            return result
        raise ValueError("Only basic numeric arithmetic is allowed.")

    result = evaluate(tree)
    return int(result) if float(result).is_integer() else round(result, 6)


def calculator(expression: str) -> str:
    return str(safe_calculate(expression))


def search_kb(query: str) -> str:
    words = {
        word
        for word in re.findall(r"[a-z0-9-]+", query.lower())
        if word not in STOP_WORDS
    }
    matches = []
    for article in KB:
        title_words = set(re.findall(r"[a-z0-9-]+", article["title"].lower()))
        body_words = set(re.findall(r"[a-z0-9-]+", article["text"].lower()))
        score = 2 * len(words & title_words) + len(words & body_words)
        if score:
            matches.append((score, article))
    matches.sort(key=lambda result: result[0], reverse=True)
    if not matches:
        return "No matching knowledge-base articles."
    return "\n".join(
        f"[{article['id']}] {article['title']}: {article['text']}"
        for _, article in matches[:3]
    )


def lookup_tickets(ticket_id: str) -> str:
    if not re.fullmatch(r"T-\d{3,6}", ticket_id):
        raise ValueError("Ticket IDs must look like T-1042.")
    ticket = TICKETS.get(ticket_id)
    if ticket is None:
        return f"No ticket found with ID {ticket_id}."
    return f"{ticket_id}: " + json.dumps(ticket, sort_keys=True)


def execute_tool(name: str, arguments_json: str) -> str:
    """Validate a tool request and return its observation as text."""
    handlers = {
        "calculator": calculator,
        "search_kb": search_kb,
        "lookup_tickets": lookup_tickets,
    }
    handler = handlers.get(name)
    if handler is None:
        return f"Tool error: unknown tool {name!r}."
    try:
        arguments = json.loads(arguments_json)
    except json.JSONDecodeError:
        return "Tool error: arguments were not valid JSON."
    if not isinstance(arguments, dict):
        return "Tool error: arguments must be a JSON object."
    try:
        return handler(**arguments)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        return f"Tool error: {exc}"


def append_run_log(path: Path, run: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(run, ensure_ascii=False) + "\n")


def fallback_answer(tool_results: list[tuple[str, str]], budget: int) -> str:
    partial_results = "\n".join(f"- {name}: {result}" for name, result in tool_results)
    if not partial_results:
        partial_results = "- No tool results were available."
    return (
        f"I reached the model-call budget ({budget}) before I could synthesize "
        "a complete answer. Here is what I found so far:\n"
        f"{partial_results}\n"
        "Run again with a higher --max-model-calls value to let me finish."
    )


def run_agent(
    client: Any,
    *,
    model: str,
    goal: str,
    max_model_calls: int = MODEL_CALL_BUDGET,
) -> dict[str, Any]:
    if max_model_calls < 1:
        raise ValueError("max_model_calls must be at least 1.")

    messages = [
        {
            "role": "system",
            "content": (
                "You are Atlas, an IT help-desk agent. Use lookup_tickets for "
                "ticket facts, search_kb for support guidance, and calculator "
                "for arithmetic. Never guess ticket data. When you have enough "
                "evidence, answer concisely and cite KB article IDs."
            ),
        },
        {"role": "user", "content": goal},
    ]
    tool_results: list[tuple[str, str]] = []
    tools_used: list[str] = []
    model_calls = 0

    while model_calls < max_model_calls:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS,
            tool_choice="required" if model_calls == 0 else "auto",
            temperature=0,
            max_tokens=300,
        )
        model_calls += 1
        message = response.choices[0].message
        calls = message.tool_calls or []
        if not calls:
            return {
                "timestamp": datetime.now(UTC).isoformat(),
                "stop_reason": "final",
                "reason": "The model returned a final answer.",
                "answer": message.content or "",
                "model": model,
                "model_calls": model_calls,
                "tools_used": tools_used,
                "tool_results": tool_results,
            }

        messages.append(
            {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in calls
                ],
            }
        )
        for call in calls:
            name = call.function.name
            observation = execute_tool(name, call.function.arguments)
            tools_used.append(name)
            tool_results.append((name, observation))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": observation,
                }
            )
            print(f"tool {name}: {observation}")

    reason = (
        f"Model-call budget exceeded: used {model_calls} of "
        f"{max_model_calls} allowed calls; another call was needed to produce "
        "a final answer."
    )
    LOGGER.warning("stop_reason=budget_exceeded | %s", reason)
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "stop_reason": "budget_exceeded",
        "reason": reason,
        "answer": fallback_answer(tool_results, max_model_calls),
        "model": model,
        "model_calls": model_calls,
        "tools_used": tools_used,
        "tool_results": tool_results,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("goal", nargs="?", default=DEFAULT_GOAL)
    parser.add_argument(
        "--max-model-calls",
        type=int,
        default=MODEL_CALL_BUDGET,
        help="Model-call budget; the default of 1 demonstrates the fallback.",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_PATH)
    args = parser.parse_args(argv)
    if args.max_model_calls < 1:
        parser.error("--max-model-calls must be at least 1.")

    load_dotenv(PLAYGROUND_DIR / ".env", override=False)
    load_dotenv(PLAYGROUND_DIR.parent / ".env", override=False)
    from llm_settings import LLMSettings

    settings = LLMSettings(_env_file=None)
    client = settings.create_client()
    model = args.model or settings.llm_model

    run = run_agent(
        client,
        model=model,
        goal=args.goal,
        max_model_calls=args.max_model_calls,
    )
    append_run_log(args.log_file, run)
    print(f"\nstop_reason={run['stop_reason']}")
    print(f"reason={run['reason']}")
    print(f"\nAnswer:\n{run['answer']}")
    print(f"\nRun log: {args.log_file}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    main()
