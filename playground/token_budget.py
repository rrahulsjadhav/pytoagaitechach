"""Count ticket tokens locally and estimate tickets that fit a context budget."""

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tiktoken


@dataclass(frozen=True)
class TokenCount:
    text: str
    characters: int
    tokens: int

    @property
    def tokens_per_character(self) -> float:
        return self.tokens / self.characters if self.characters else 0.0


@dataclass(frozen=True)
class TicketBudget:
    ticket_count: int
    mean_tokens_per_ticket: float
    available_input_tokens: int
    tickets_that_fit: int


class TicketTokenBudget:
    """Encode text and estimate how many CSV tickets fit an LLM input budget."""

    def __init__(self, encoding_name: str = "o200k_base") -> None:
        self.encoding = tiktoken.get_encoding(encoding_name)

    def count(self, text: str) -> TokenCount:
        """Return the token and character counts for one string."""
        return TokenCount(
            text=text,
            characters=len(text),
            tokens=len(self.encoding.encode(text)),
        )

    def count_ticket_csv(
        self,
        csv_path: Path,
        *,
        budget_tokens: int = 8_000,
        reserved_reply_tokens: int = 500,
    ) -> TicketBudget:
        """Average tokens per row and whole tickets fitting the remaining budget.

        If the CSV has a `text` column, its value is the ticket text. Otherwise,
        each complete row is serialized to compact JSON before tokenization.
        """
        if budget_tokens < 0:
            raise ValueError("budget_tokens must be non-negative")
        if reserved_reply_tokens < 0:
            raise ValueError("reserved_reply_tokens must be non-negative")
        if reserved_reply_tokens > budget_tokens:
            raise ValueError("reserved_reply_tokens cannot exceed budget_tokens")

        with csv_path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames is None:
                raise ValueError(f"{csv_path} is missing a CSV header")
            token_counts = [
                len(self.encoding.encode(self._ticket_text(row))) for row in reader
            ]

        if not token_counts:
            raise ValueError(f"{csv_path} contains no ticket rows")

        mean_tokens = sum(token_counts) / len(token_counts)
        input_budget = budget_tokens - reserved_reply_tokens
        return TicketBudget(
            ticket_count=len(token_counts),
            mean_tokens_per_ticket=mean_tokens,
            available_input_tokens=input_budget,
            tickets_that_fit=int(input_budget // mean_tokens) if mean_tokens else 0,
        )

    @staticmethod
    def _ticket_text(row: dict[str, Any]) -> str:
        if "text" in row:
            return row["text"] or ""
        return json.dumps(row, ensure_ascii=False, separators=(",", ":"))

    def report(
        self,
        csv_path: Path,
        *,
        budget_tokens: int = 8_000,
        reserved_reply_tokens: int = 500,
    ) -> TicketBudget:
        """Print sample token ratios and the CSV capacity estimate."""
        examples = (
            (
                "Ticket",
                (
                    "VPN drops every 10 minutes since the 2.4 update. "
                    "Priya in Finance can't finish month-end close."
                ),
            ),
            ("JSON line", '{"severity":"high","category":"network"}'),
            ("Non-English", "Das VPN bricht alle zehn Minuten ab."),
        )
        for label, text in examples:
            result = self.count(text)
            print(
                f"{label}: {result.tokens} tokens / {result.characters} characters "
                f"= {result.tokens_per_character:.3f} tokens/character"
            )
            print(f"  {text}")

        budget = self.count_ticket_csv(
            csv_path,
            budget_tokens=budget_tokens,
            reserved_reply_tokens=reserved_reply_tokens,
        )
        print(
            f"CSV tickets: {budget.ticket_count}; "
            f"mean: {budget.mean_tokens_per_ticket:.2f} tokens/ticket"
        )
        print(
            f"Input budget: {budget.available_input_tokens:,} of {budget_tokens:,} "
            f"tokens ({reserved_reply_tokens:,} reserved); "
            f"estimated capacity: {budget.tickets_that_fit} whole tickets"
        )
        return budget


def main() -> None:
    default_csv = (
        Path(__file__).resolve().parent.parent
        / "pytoagaitechach"
        / "data"
        / "tickets.csv"
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=default_csv)
    parser.add_argument("--budget", type=int, default=8_000)
    parser.add_argument("--reserve", type=int, default=500)
    args = parser.parse_args()

    TicketTokenBudget().report(
        args.csv,
        budget_tokens=args.budget,
        reserved_reply_tokens=args.reserve,
    )


if __name__ == "__main__":
    main()
