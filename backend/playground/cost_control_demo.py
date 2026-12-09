"""Summarize ten sample tickets with caching, cost logging, and a spend cap."""

import argparse
import hashlib
import json
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import tiktoken
from llm_settings import LLMSettings

PRICES_PER_MILLION: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4o": (2.50, 10.00),
    "fake": (0.15, 0.60),
}

SAMPLE_TICKETS = (
    "VPN drops every 10 minutes since the 2.4 update. Priya in Finance can't finish month-end close.",
    "Payroll system shows the wrong bank account for 40 employees after yesterday's migration. Salaries run Friday.",
    "Printer on floor 3 (HP LaserJet M507) jams on every double-sided job.",
    "Customer Acme Ltd was charged twice for invoice INV-2207. They want a refund today.",
    "Outlook crashes when opening attachments larger than 10 MB. Happens to Rahul and two others.",
    "Das VPN bricht alle zehn Minuten ab, seit dem Update auf Version 2.4.",
    "New joiner Meera has no access to Jira or Confluence. Start date was Monday.",
    "The checkout page returns HTTP 500 for all users in the EU region. Revenue impact is ongoing.",
    "Teams calls freeze after 20 minutes on the Wi-Fi in building B.",
    "Please reset MFA for Arjun; he lost his phone.",
)
DEFAULT_LOG_PATH = Path(__file__).resolve().parents[2] / "data" / "calls.jsonl"


class BudgetExceeded(RuntimeError):
    """Raised when a call's worst-case cost would exceed the configured cap."""


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Calculate cost from actual token usage and the configured price table."""
    matching_models = [name for name in PRICES_PER_MILLION if model.startswith(name)]
    if not matching_models:
        raise KeyError(f"No token pricing configured for model {model!r}")
    input_price, output_price = PRICES_PER_MILLION[max(matching_models, key=len)]
    return (input_tokens * input_price + output_tokens * output_price) / 1_000_000


class Budget:
    """Reserve worst-case call cost before sending a request."""

    def __init__(self, cap_usd: float) -> None:
        if cap_usd < 0:
            raise ValueError("cap_usd must be non-negative")
        self.cap_usd = cap_usd
        self.spent_usd = 0.0

    def reserve(self, model: str, input_tokens: int, max_output_tokens: int) -> float:
        worst_case = cost_usd(model, input_tokens, max_output_tokens)
        if self.spent_usd + worst_case > self.cap_usd:
            raise BudgetExceeded(
                f"Budget cap ${self.cap_usd:.6f} would be exceeded: "
                f"${self.spent_usd:.6f} spent, next call could cost "
                f"${worst_case:.6f}."
            )
        return worst_case

    def charge(self, actual_cost_usd: float) -> None:
        if actual_cost_usd < 0:
            raise ValueError("actual_cost_usd must be non-negative")
        self.spent_usd += actual_cost_usd


@dataclass(frozen=True)
class CallRecord:
    ts: str
    purpose: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int
    ok: bool


class TicketSummaryCostDemo:
    """Create summaries and report paid-call cost; cache is process-local."""

    def __init__(
        self,
        client: Any,
        *,
        model: str = "gpt-4o-mini",
        log_path: Path = DEFAULT_LOG_PATH,
        budget: Budget | None = None,
        encoding_name: str = "o200k_base",
    ) -> None:
        self.client = client
        self.model = model
        self.log_path = log_path
        self.budget = budget if budget is not None else Budget(cap_usd=0.05)
        self.encoding = tiktoken.get_encoding(encoding_name)
        self._cache: dict[str, str] = {}

    def cached_complete(
        self,
        messages: list[dict[str, str]],
        *,
        purpose: str = "ticket-summary",
        temperature: float = 0.0,
        max_tokens: int = 60,
    ) -> str:
        """Return an exact-match cached reply or make and log a paid call."""
        if temperature != 0:
            raise ValueError("Only temperature=0 completions can be cached.")
        if max_tokens < 1:
            raise ValueError("max_tokens must be at least 1")

        cache_key = self._cache_key(messages, temperature, max_tokens)
        if cache_key in self._cache:
            return self._cache[cache_key]

        serialized_messages = json.dumps(messages, sort_keys=True, ensure_ascii=False)
        input_tokens = len(self.encoding.encode(serialized_messages)) + 8 * len(
            messages
        )
        self.budget.reserve(self.model, input_tokens, max_tokens)

        started = time.perf_counter()
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        usage = response.usage
        if usage is None:
            raise RuntimeError("LLM response omitted token usage; cannot record cost.")

        actual_cost = cost_usd(
            response.model,
            usage.prompt_tokens,
            usage.completion_tokens,
        )
        record = CallRecord(
            ts=datetime.now(UTC).isoformat(),
            purpose=purpose,
            model=response.model,
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            cost_usd=actual_cost,
            latency_ms=latency_ms,
            ok=True,
        )
        self._append_log(record)
        self.budget.charge(actual_cost)

        summary = response.choices[0].message.content
        if not summary:
            raise RuntimeError("LLM response returned an empty summary.")
        self._cache[cache_key] = summary
        return summary

    def summarize(self, tickets: tuple[str, ...] | list[str]) -> list[str]:
        """Summarize tickets through the cache-enabled completion path."""
        summaries = []
        for ticket in tickets:
            messages = [
                {
                    "role": "system",
                    "content": (
                        "Write a concise one-sentence ticket summary. Preserve "
                        "important facts and urgency; do not invent details."
                    ),
                },
                {"role": "user", "content": ticket},
            ]
            summaries.append(self.cached_complete(messages))
        return summaries

    def cost_report(self) -> pd.DataFrame:
        """Print each logged call and total cost, returning the pandas frame."""
        if not self.log_path.is_file():
            raise FileNotFoundError(f"Cost log does not exist: {self.log_path}")

        frame = pd.read_json(self.log_path, lines=True)
        if frame.empty:
            raise ValueError(f"Cost log contains no calls: {self.log_path}")
        print("Per-call cost:")
        print(
            frame[
                ["purpose", "model", "input_tokens", "output_tokens", "cost_usd"]
            ].to_string(index=False)
        )
        print(f"Total logged cost: ${frame['cost_usd'].sum():.8f}")
        return frame

    @staticmethod
    def _cache_key(
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> str:
        cache_input = json.dumps(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(cache_input.encode("utf-8")).hexdigest()

    def _append_log(self, record: CallRecord) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8", newline="\n") as log_file:
            log_file.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG_PATH)
    args = parser.parse_args()

    settings = LLMSettings()
    demo = TicketSummaryCostDemo(
        settings.create_client(),
        model=settings.llm_model,
        log_path=args.log,
        budget=Budget(cap_usd=0.05),
    )

    for run_number in (1, 2):
        before = len(pd.read_json(args.log, lines=True)) if args.log.is_file() else 0
        summaries = demo.summarize(list(SAMPLE_TICKETS))
        after = len(pd.read_json(args.log, lines=True))
        print(
            f"Run {run_number}: {len(summaries)} summaries; "
            f"{after - before} new paid calls."
        )
        if run_number == 1:
            for index, summary in enumerate(summaries, start=1):
                print(f"{index:2}. {summary}")

    demo.cost_report()

    tiny_budget = Budget(cap_usd=0.0001)
    estimated_input = (
        len(
            demo.encoding.encode(
                json.dumps([{"role": "user", "content": SAMPLE_TICKETS[0]}])
            )
        )
        + 8
    )
    try:
        tiny_budget.reserve(demo.model, estimated_input, max_output_tokens=400)
    except BudgetExceeded as error:
        print(f"Expected refusal: {error}")
    else:
        raise RuntimeError("Budget(cap_usd=0.0001) unexpectedly allowed the call.")


if __name__ == "__main__":
    main()
