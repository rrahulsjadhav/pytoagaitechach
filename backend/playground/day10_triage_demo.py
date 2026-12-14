"""Run the Day 10 versioned-Jinja ticket-triage exercise."""

import argparse
import csv
import hashlib
import json
import random
import time
from pathlib import Path
from typing import Literal

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from llm_settings import LLMSettings
from openai import OpenAI
from pydantic import BaseModel, Field

PLAYGROUND_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = PLAYGROUND_DIR.parents[1]
DEFAULT_TICKETS = REPOSITORY_ROOT / "data" / "tickets_export.csv"
DEFAULT_CONTEXT = PLAYGROUND_DIR / "triage_context.json"
TEMPLATES_DIR = PLAYGROUND_DIR / "templates"


class Ticket(BaseModel):
    id: str
    title: str
    priority: str
    category: str

    def as_prompt_text(self) -> str:
        return (
            f"id: {self.id}\n"
            f"title: {self.title}\n"
            f"priority: {self.priority}\n"
            f"category: {self.category}"
        )


class TriageContext(BaseModel):
    company: str
    severity_levels: list[dict[str, str]]
    teams: list[dict[str, str]]


class TriageResult(BaseModel):
    severity: Literal["low", "medium", "high", "urgent"]
    team: Literal["network", "identity", "hardware", "software"] | None
    summary: str = Field(max_length=120)


def load_context(path: Path = DEFAULT_CONTEXT) -> TriageContext:
    """Load the definitions rendered into each versioned triage prompt."""
    try:
        context = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Could not load triage context from {path}: {error}") from error
    return TriageContext.model_validate(context)


def load_sample(
    path: Path = DEFAULT_TICKETS,
    *,
    pool_size: int = 30_000,
    sample_size: int = 5,
    seed: int = 10,
) -> tuple[list[Ticket], int]:
    """Select a repeatable sample from the first pool_size CSV data rows."""
    if pool_size < 1:
        raise ValueError("pool_size must be at least 1")
    if sample_size < 1:
        raise ValueError("sample_size must be at least 1")

    pool: list[Ticket] = []
    columns = {"id": 0, "title": 1, "priority": 2, "category": 3}
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.reader(file):
                if not pool and row and row[0].strip().lower() == "id":
                    normalized = [column.strip().lower() for column in row]
                    missing = set(columns) - set(normalized)
                    if missing:
                        raise ValueError(
                            f"Ticket CSV header in {path} is missing: "
                            f"{', '.join(sorted(missing))}."
                        )
                    columns = {name: normalized.index(name) for name in columns}
                    continue
                if len(pool) == pool_size:
                    break
                if len(row) <= max(columns.values()):
                    raise ValueError(
                        f"Ticket row in {path} has {len(row)} columns; "
                        f"expected at least {max(columns.values()) + 1}."
                    )
                try:
                    pool.append(
                        Ticket(
                            id=row[columns["id"]].strip(),
                            title=row[columns["title"]],
                            priority=row[columns["priority"]],
                            category=row[columns["category"]],
                        )
                    )
                except (ValueError, TypeError) as error:
                    raise ValueError(f"Invalid ticket row in {path}: {row!r}") from error
    except OSError as error:
        raise FileNotFoundError(f"Could not read ticket CSV {path}: {error}") from error

    if sample_size > len(pool):
        raise ValueError(
            f"Requested {sample_size} tickets, but only {len(pool)} were loaded "
            f"from the first {pool_size} rows."
        )
    return random.Random(seed).sample(pool, sample_size), len(pool)


def render_prompt(
    version: str, ticket: Ticket, context: TriageContext
) -> tuple[str, str]:
    """Render a strict Jinja template and return its traceable prompt id."""
    variables = {
        "company": context.company,
        "severity_levels": context.severity_levels,
        "teams": context.teams,
        "ticket": ticket.as_prompt_text(),
    }
    return render_template(version, **variables)


def render_template(version: str, **variables: object) -> tuple[str, str]:
    """Render a strict prompt version and compute its source-based ID."""
    if version not in {"v2", "v3"}:
        raise ValueError(f"Unsupported prompt version {version!r}; choose v2 or v3.")

    environment = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    template_name = f"triage/{version}.j2"
    source, _, _ = environment.loader.get_source(environment, template_name)
    prompt_id = f"triage@{version}#{hashlib.sha256(source.encode()).hexdigest()[:8]}"
    template = environment.get_template(template_name)
    rendered = template.render(**variables)
    return rendered, prompt_id


def call_llm(
    client: OpenAI, model: str, prompt: str
) -> tuple[TriageResult, dict[str, int | None], int]:
    """Call the configured chat model, validate its JSON, and return usage."""
    started = time.perf_counter()
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=160,
        response_format={"type": "json_object"},
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("LLM response contained no message content.")
    result = TriageResult.model_validate_json(content)
    usage = response.usage
    token_usage = {
        "input_tokens": usage.prompt_tokens if usage is not None else None,
        "output_tokens": usage.completion_tokens if usage is not None else None,
    }
    return result, token_usage, latency_ms


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_TICKETS)
    parser.add_argument("--context", type=Path, default=DEFAULT_CONTEXT)
    parser.add_argument("--pool-size", type=int, default=30_000)
    parser.add_argument("--sample-size", type=int, default=5)
    parser.add_argument("--seed", type=int, default=10)
    parser.add_argument("--version", choices=("v2", "v3"), default="v3")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Render prompts and IDs without making LLM requests.",
    )
    args = parser.parse_args(argv)

    context = load_context(args.context)
    tickets, pool_count = load_sample(
        args.csv,
        pool_size=args.pool_size,
        sample_size=args.sample_size,
        seed=args.seed,
    )
    settings = LLMSettings()
    client = None if args.dry_run else settings.create_client()

    print(
        f"Source: {args.csv} | sampled {len(tickets)} of first "
        f"{pool_count:,} available rows | seed={args.seed}"
    )
    print(f"Prompt: triage@{args.version} | model: {settings.llm_model}")
    total_tokens = {"input_tokens": 0, "output_tokens": 0}
    total_latency_ms = 0

    for ticket in tickets:
        prompt, prompt_id = render_prompt(args.version, ticket, context)
        if args.dry_run:
            print(json.dumps({"ticket_id": ticket.id, "prompt_id": prompt_id, "prompt": prompt}))
            continue
        result, usage, latency_ms = call_llm(client, settings.llm_model, prompt)
        for token_name, token_count in usage.items():
            if token_count is not None:
                total_tokens[token_name] += token_count
        total_latency_ms += latency_ms
        print(
            json.dumps(
                {
                    "ticket_id": ticket.id,
                    "prompt_id": prompt_id,
                    "result": result.model_dump(),
                    **usage,
                    "latency_ms": latency_ms,
                },
                ensure_ascii=False,
            )
        )

    if not args.dry_run:
        print(
            json.dumps(
                {
                    "calls": len(tickets),
                    **total_tokens,
                    "total_latency_ms": total_latency_ms,
                    "average_latency_ms": round(total_latency_ms / len(tickets)),
                }
            )
        )


if __name__ == "__main__":
    main()
