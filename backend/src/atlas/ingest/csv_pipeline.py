"""Clean the local ticket CSV and write an auditable normalized dataset."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
TICKET_COLUMNS = {
    "id",
    "title",
    "priority",
    "category",
    "created_at",
    "closed_at",
    "customer_id",
    "tags",
}
CUSTOMER_COLUMNS = {"customer_id", "customer_name", "plan"}
VALID_PRIORITIES = {"low", "medium", "high"}
VALID_CATEGORIES = {"network", "identity", "hardware", "billing", "software"}
PRIORITY_ALIASES = {
    "hi": "high",
    "urgent": "high",
    "med": "medium",
    "lo": "low",
}


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"{label} is missing required columns: {', '.join(missing)}")

def clean_csv(
    tickets_path: Path,
    customers_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    """Normalize tickets, separate rejects/duplicates, and write CSV + Parquet."""
    source_tickets = pd.read_csv(
        tickets_path,
        encoding="utf-8-sig",
        dtype="string",
        keep_default_na=False,
    ).reset_index(drop=True)
    source_customers = pd.read_csv(
        customers_path,
        encoding="utf-8-sig",
        dtype="string",
        keep_default_na=False,
    )
    _require_columns(source_tickets, TICKET_COLUMNS, "Tickets CSV")
    _require_columns(source_customers, CUSTOMER_COLUMNS, "Customers CSV")

    tickets = source_tickets.copy()
    tickets.insert(0, "source_row", range(2, len(tickets) + 2))
    for column in TICKET_COLUMNS:
        tickets[column] = tickets[column].astype("string").str.strip()

    tickets["customer_id"] = tickets["customer_id"].str.upper()
    tickets["category"] = tickets["category"].str.lower()
    tickets["priority"] = tickets["priority"].str.lower().replace(PRIORITY_ALIASES)
    tickets["tags"] = tickets["tags"].map(
        lambda value: "; ".join(
            tag.strip().lower() for tag in value.split(";") if tag.strip()
        )
    )

    customers = source_customers.copy()
    for column in CUSTOMER_COLUMNS:
        customers[column] = customers[column].astype("string").str.strip()
    customers["customer_id"] = customers["customer_id"].str.upper()
    customers["plan"] = customers["plan"].str.lower()
    if customers["customer_id"].duplicated().any():
        raise ValueError("Customers CSV contains duplicate customer_id values")

    numeric_ids = pd.to_numeric(tickets["id"], errors="coerce")
    valid_id = tickets["id"].str.fullmatch(r"\d+", na=False)
    created_at = pd.to_datetime(
        tickets["created_at"], format="mixed", errors="coerce", utc=True
    )
    closed_at = pd.to_datetime(
        tickets["closed_at"].mask(tickets["closed_at"].eq("")),
        format="mixed",
        errors="coerce",
        utc=True,
    )

    conditions = [
        ("missing_title", tickets["title"].eq("")),
        (
            "title_too_short",
            tickets["title"].ne("") & tickets["title"].str.len().lt(3),
        ),
        ("invalid_id", ~valid_id),
        ("invalid_priority", ~tickets["priority"].isin(VALID_PRIORITIES)),
        ("invalid_category", ~tickets["category"].isin(VALID_CATEGORIES)),
        ("invalid_created_at", created_at.isna()),
        (
            "invalid_closed_at",
            tickets["closed_at"].ne("") & closed_at.isna(),
        ),
        (
            "closed_before_created",
            closed_at.notna() & created_at.notna() & closed_at.lt(created_at),
        ),
        (
            "unknown_customer",
            ~tickets["customer_id"].isin(customers["customer_id"]),
        ),
    ]
    reject_reasons = pd.Series("", index=tickets.index, dtype="string")
    for reason, invalid_rows in conditions:
        invalid_rows = invalid_rows.fillna(False)
        for row_index in tickets.index[invalid_rows]:
            existing = reject_reasons.at[row_index]
            reject_reasons.at[row_index] = (
                f"{existing};{reason}" if existing else reason
            )

    rejected_mask = reject_reasons.ne("")
    rejects = source_tickets.loc[rejected_mask].copy()
    rejects.insert(0, "source_row", tickets.loc[rejected_mask, "source_row"])
    rejects["reject_reasons"] = reject_reasons.loc[rejected_mask]

    accepted = tickets.loc[~rejected_mask].copy()
    accepted["id"] = numeric_ids.loc[~rejected_mask].astype("int64")
    accepted["created_at"] = created_at.loc[~rejected_mask]
    accepted["closed_at"] = closed_at.loc[~rejected_mask]

    duplicate_mask = accepted.duplicated("id", keep="last")
    duplicates = accepted.loc[duplicate_mask].copy()
    clean = accepted.loc[~duplicate_mask].copy()
    clean = clean.merge(
        customers[["customer_id", "customer_name", "plan"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    clean = clean[
        [
            "id",
            "title",
            "priority",
            "category",
            "created_at",
            "closed_at",
            "customer_id",
            "customer_name",
            "plan",
            "tags",
        ]
    ].sort_values("id", kind="stable")

    output_dir.mkdir(parents=True, exist_ok=True)
    clean.to_csv(
        output_dir / "tickets.csv", index=False, date_format="%Y-%m-%dT%H:%M:%SZ"
    )
    clean.to_parquet(output_dir / "tickets.parquet", index=False)
    rejects.to_csv(output_dir / "ticket_rejects.csv", index=False)
    duplicates.to_csv(output_dir / "duplicate_tickets.csv", index=False)
    customers.to_csv(output_dir / "customers.csv", index=False)

    rejected_by_reason: Counter[str] = Counter()
    for reasons in reject_reasons.loc[rejected_mask]:
        rejected_by_reason.update(reasons.split(";"))
    report = {
        "input_rows": len(source_tickets),
        "accepted_before_deduplication": len(accepted),
        "rejected_rows": len(rejects),
        "duplicates_removed": len(duplicates),
        "output_rows": len(clean),
        "rejected_by_reason": dict(sorted(rejected_by_reason.items())),
    }
    (output_dir / "quality_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Clean Atlas ticket CSV data")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)

    output_dir = args.output_dir or args.data_dir / "clean"
    report = clean_csv(
        args.data_dir / "tickets.csv",
        args.data_dir / "customers.csv",
        output_dir,
    )
    print(json.dumps(report, indent=2))
    print(f"\nCleaned files written to: {output_dir.resolve()}")
