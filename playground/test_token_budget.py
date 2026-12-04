import csv
import tempfile
import unittest
from pathlib import Path

from token_budget import TicketTokenBudget


class TicketTokenBudgetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.counter = TicketTokenBudget()

    def test_examples_have_token_and_character_counts(self) -> None:
        for text in (
            "A sample ticket",
            '{"severity":"high"}',
            "Das ist ein Beispielsatz.",
        ):
            with self.subTest(text=text):
                result = self.counter.count(text)
                self.assertEqual(result.characters, len(text))
                self.assertGreater(result.tokens, 0)
                self.assertGreater(result.tokens_per_character, 0)

    def test_ticket_csv_uses_text_column_and_respects_reserved_budget(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "tickets.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=["id", "text"])
                writer.writeheader()
                writer.writerows(
                    [
                        {"id": 1, "text": "Short ticket"},
                        {"id": 2, "text": "Another ticket"},
                    ]
                )

            result = self.counter.count_ticket_csv(
                csv_path,
                budget_tokens=20,
                reserved_reply_tokens=5,
            )

        expected = [
            len(self.counter.encoding.encode("Short ticket")),
            len(self.counter.encoding.encode("Another ticket")),
        ]
        self.assertEqual(result.ticket_count, 2)
        self.assertEqual(result.mean_tokens_per_ticket, sum(expected) / 2)
        self.assertEqual(result.available_input_tokens, 15)
        self.assertEqual(result.tickets_that_fit, 15 // (sum(expected) / 2))

    def test_ticket_csv_serializes_full_rows_without_text_column(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "tickets.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=["id", "title"])
                writer.writeheader()
                writer.writerow({"id": 1, "title": "Login issue"})

            result = self.counter.count_ticket_csv(csv_path)

        expected_text = '{"id":"1","title":"Login issue"}'
        self.assertEqual(
            result.mean_tokens_per_ticket,
            len(self.counter.encoding.encode(expected_text)),
        )


if __name__ == "__main__":
    unittest.main()
