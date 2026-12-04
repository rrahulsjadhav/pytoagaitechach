import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pandas as pd
from cost_control_demo import (
    Budget,
    BudgetExceeded,
    TicketSummaryCostDemo,
)


class FakeCompletions:
    def __init__(self) -> None:
        self.calls = 0

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls += 1
        user_message = str(kwargs["messages"][-1]["content"])
        summary = f"Summary of {user_message}"
        return SimpleNamespace(
            model="fake",
            choices=[SimpleNamespace(message=SimpleNamespace(content=summary))],
            usage=SimpleNamespace(
                prompt_tokens=20,
                completion_tokens=8,
            ),
        )


class FakeClient:
    def __init__(self) -> None:
        self.completions = FakeCompletions()
        self.chat = SimpleNamespace(completions=self.completions)


class TicketSummaryCostDemoTests(unittest.TestCase):
    def test_second_run_uses_cache_and_cost_log_stays_at_ten_calls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "calls.jsonl"
            client = FakeClient()
            demo = TicketSummaryCostDemo(
                client,
                model="fake",
                log_path=log_path,
            )
            tickets = [f"Ticket {number}" for number in range(10)]

            first_run = demo.summarize(tickets)
            cost_before_cached_run = demo.budget.spent_usd
            second_run = demo.summarize(tickets)
            frame = demo.cost_report()
            entries = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
            ]

        self.assertEqual(len(first_run), 10)
        self.assertEqual(first_run, second_run)
        self.assertEqual(client.completions.calls, 10)
        self.assertEqual(len(entries), 10)
        self.assertEqual(len(frame), 10)
        self.assertAlmostEqual(frame["cost_usd"].sum(), cost_before_cached_run)
        self.assertEqual(demo.budget.spent_usd, cost_before_cached_run)
        self.assertAlmostEqual(
            frame.iloc[0]["cost_usd"],
            (20 * 0.15 + 8 * 0.60) / 1_000_000,
        )

    def test_tiny_budget_refuses_before_calling_llm(self) -> None:
        client = FakeClient()
        demo = TicketSummaryCostDemo(
            client,
            model="fake",
            budget=Budget(cap_usd=0.0001),
        )

        with self.assertRaises(BudgetExceeded):
            demo.cached_complete(
                [{"role": "user", "content": "Summarize this ticket"}],
                max_tokens=400,
            )

        self.assertEqual(client.completions.calls, 0)

    def test_nonzero_temperature_is_not_cached(self) -> None:
        demo = TicketSummaryCostDemo(FakeClient(), model="fake")

        with self.assertRaisesRegex(ValueError, "temperature=0"):
            demo.cached_complete(
                [{"role": "user", "content": "Summarize this"}],
                temperature=0.5,
            )

    def test_cost_report_sums_with_pandas(self) -> None:
        frame = pd.DataFrame({"cost_usd": [0.1, 0.2]})

        self.assertAlmostEqual(frame["cost_usd"].sum(), 0.3)


if __name__ == "__main__":
    unittest.main()
