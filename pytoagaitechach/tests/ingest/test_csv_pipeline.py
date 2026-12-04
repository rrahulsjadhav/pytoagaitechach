import pandas as pd

from atlas.ingest.csv_pipeline import clean_csv


def make_ticket(ticket_id, **overrides):
    ticket = {
        "id": str(ticket_id),
        "title": "VPN disconnects",
        "priority": " HIGH ",
        "category": "Network",
        "created_at": "2026-11-20 09:00:00",
        "closed_at": "",
        "customer_id": "C-001",
        "tags": " VPN; WIFI ",
    }
    return ticket | overrides


def test_clean_csv_normalizes_and_audits_rows(tmp_path):
    data_dir = tmp_path / "data"
    output_dir = data_dir / "clean"
    data_dir.mkdir()
    pd.DataFrame(
        [
            make_ticket(1),
            make_ticket("2a"),
            make_ticket(3, title="ok"),
            make_ticket(4, customer_id="C-999"),
            make_ticket(5, created_at="not a date"),
            make_ticket(
                6,
                created_at="2026-11-20 09:00:00",
                closed_at="2026-11-19 09:00:00",
            ),
            make_ticket(8, priority="urgent"),
            make_ticket(8, priority="low"),
        ]
    ).to_csv(data_dir / "tickets.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(
        [
            {
                "customer_id": "C-001",
                "customer_name": "Customer One",
                "plan": "PRO",
            }
        ]
    ).to_csv(data_dir / "customers.csv", index=False)

    report = clean_csv(
        data_dir / "tickets.csv",
        data_dir / "customers.csv",
        output_dir,
    )

    assert report == {
        "input_rows": 8,
        "accepted_before_deduplication": 3,
        "rejected_rows": 5,
        "duplicates_removed": 1,
        "output_rows": 2,
        "rejected_by_reason": {
            "closed_before_created": 1,
            "invalid_created_at": 1,
            "invalid_id": 1,
            "title_too_short": 1,
            "unknown_customer": 1,
        },
    }
    clean = pd.read_parquet(output_dir / "tickets.parquet")
    assert clean["id"].tolist() == [1, 8]
    assert clean["priority"].tolist() == ["high", "low"]
    assert clean["tags"].iloc[0] == "vpn; wifi"
    assert clean["customer_name"].tolist() == ["Customer One", "Customer One"]
    assert (output_dir / "ticket_rejects.csv").is_file()
    assert (output_dir / "duplicate_tickets.csv").is_file()
    assert (output_dir / "quality_report.json").is_file()
