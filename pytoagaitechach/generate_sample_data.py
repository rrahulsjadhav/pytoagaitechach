"""Generate the Day 3 sample data under the project-level data directory."""

import csv
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
SEED = 7
AS_OF = datetime(2026, 11, 27, tzinfo=UTC)

ARTICLES = {
    "vpn-setup": (
        "it-ops",
        ["vpn", "network"],
        ["Before you start", "Install the client", "Troubleshooting"],
    ),
    "password-reset": (
        "service-desk",
        ["identity", "sso"],
        ["Self-service reset", "Locked accounts"],
    ),
    "expense-claims": (
        "finance",
        ["expenses"],
        ["What you can claim", "Deadlines", "Receipts"],
    ),
}
PRIORITY_VARIANTS = [
    "high",
    "High",
    " HIGH ",
    "hi",
    "urgent",
    "medium",
    "Medium",
    "med",
    "low",
    "Low",
    " low",
]
CATEGORIES = ["network", "identity", "hardware", "billing", "software"]
TAGS = [
    "vpn",
    "wifi",
    "sso",
    "mfa",
    "laptop",
    "printer",
    "invoice",
    "refund",
    "outlook",
    "teams",
]
TITLES = [
    "VPN drops every hour",
    "Cannot reset password",
    "Laptop fan noise",
    "Invoice mismatch",
    "Teams crashes on start",
    "Printer offline",
    "MFA code not arriving",
    "Refund not received",
]
FIELDS = [
    "id",
    "title",
    "priority",
    "category",
    "created_at",
    "closed_at",
    "customer_id",
    "tags",
]


def format_date(value: datetime, rng: random.Random) -> str:
    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M",
    )
    return value.strftime(rng.choice(formats))


def write_articles(data_dir: Path, rng: random.Random) -> None:
    article_dir = data_dir / "kb"
    article_dir.mkdir(parents=True, exist_ok=True)

    for slug, (owner, tags, headings) in ARTICLES.items():
        title = slug.replace("-", " ")
        sections = "\n\n".join(
            f"## {heading}\n{heading} for {title}: follow the steps in order "
            f"and contact {owner} if stuck."
            for heading in headings
        )
        text = (
            f"---\nowner: {owner}\ntags: {tags}\n"
            f"updated: 2026-11-{rng.randint(1, 20):02d}\n---\n"
            f"# {title.title()}\n\n{sections}\n"
        )
        (article_dir / f"{slug}.md").write_text(text, encoding="utf-8")


def make_ticket_rows(rng: random.Random) -> list[dict[str, str]]:
    rows = []
    for index in range(1, 1181):
        created = AS_OF - timedelta(days=rng.randint(2, 330), hours=rng.randint(0, 23))
        closed = (
            created + timedelta(days=rng.randint(0, 9)) if rng.random() < 0.6 else None
        )
        rows.append(
            {
                "id": str(1000 + index),
                "title": rng.choice(TITLES),
                "priority": rng.choice(PRIORITY_VARIANTS),
                "category": rng.choice(CATEGORIES),
                "created_at": format_date(created, rng),
                "closed_at": closed.strftime("%Y-%m-%d %H:%M:%S") if closed else "",
                "customer_id": f"C-{rng.randint(1, 60):03d}",
                "tags": "; ".join(rng.sample(TAGS, rng.randint(1, 3))),
            }
        )

    for row in rng.sample(rows, 12):
        row["title"] = ""
    for row in rng.sample(rows, 6):
        row["title"] = "ok"
    for row in rng.sample(rows, 5):
        row["id"] += "a"
    for row in rng.sample(rows, 8):
        row["created_at"] = rng.choice(["not a date", "31/02/2026", ""])
    for row in rng.sample(rows, 4):
        row["closed_at"] = "2020-01-01 00:00:00"
    for row in rng.sample(rows, 7):
        row["customer_id"] = "C-999"

    rows.extend(dict(row, priority="high") for row in rng.sample(rows, 24))
    rng.shuffle(rows)
    return rows


def write_csv_files(data_dir: Path, rng: random.Random) -> None:
    rows = make_ticket_rows(rng)
    with (data_dir / "tickets.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    with (data_dir / "customers.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["customer_id", "customer_name", "plan"])
        for customer_number in range(1, 61):
            writer.writerow(
                [
                    f"C-{customer_number:03d}",
                    f"Customer {customer_number}",
                    rng.choice(["basic", "pro", "enterprise"]),
                ]
            )


def write_format_examples(data_dir: Path, rng: random.Random) -> None:
    articles = [
        {
            "slug": slug,
            "owner": owner,
            "views": rng.randint(50, 5000),
            "published": True,
            "reviewed_by": None,
        }
        for slug, (owner, _, _) in ARTICLES.items()
    ]
    (data_dir / "articles.json").write_text(
        json.dumps(articles, indent=2), encoding="utf-8"
    )

    events = [json.dumps({"event": "login", "user": f"u{index}"}) for index in range(5)]
    events.insert(3, '{"event": "logout", "user": ')
    (data_dir / "events.jsonl").write_text("\n".join(events) + "\n", encoding="utf-8")

    (data_dir / "legacy_titles.txt").write_bytes(b"Caf\xe9 wifi down\nPrinter jam\n")
    (data_dir / "sources.yaml").write_text(
        "markdown:\n  path: data/kb\n"
        "csv:\n  path: data/tickets.csv\n  encoding: utf-8-sig\n"
        "api:\n  page_size: 20\nregion: NO\n",
        encoding="utf-8",
    )

    with (data_dir / "tickets_export.csv").open(
        "w", encoding="utf-8", newline=""
    ) as file:
        for index in range(200_000):
            file.write(f"{index},Ticket {index},medium,network\n")


def generate_sample_data(data_dir: Path = DATA_DIR) -> list[Path]:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "clean").mkdir(exist_ok=True)
    rng = random.Random(SEED)

    write_articles(data_dir, rng)
    write_csv_files(data_dir, rng)
    write_format_examples(data_dir, rng)

    return sorted(
        [
            *((data_dir / "kb").glob("*.md")),
            data_dir / "tickets.csv",
            data_dir / "customers.csv",
            data_dir / "articles.json",
            data_dir / "events.jsonl",
            data_dir / "legacy_titles.txt",
            data_dir / "sources.yaml",
            data_dir / "tickets_export.csv",
        ]
    )


def main() -> None:
    files = generate_sample_data()
    print(f"Created {len(files)} sample files under {DATA_DIR}:")
    for file in files:
        print(f"  {file.relative_to(DATA_DIR).as_posix()}")


if __name__ == "__main__":
    main()
