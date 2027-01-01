"""Creates the sample company Fernhill Instruments: people, documents and trips."""

from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import session
from app.library import add_document
from app.models import Expense, Trip, User
from app.security import hash_password

SAMPLES = Path(__file__).parents[1] / "samples"
PASSWORD = "marginalia-demo"

# id, name, title, groups besides everyone, manager
PEOPLE = [
    ("ines", "Ines Almeida", "Chief operating officer", ["managers", "leadership"], None),
    ("arjun", "Arjun Rao", "Head of sales", ["managers"], "ines"),
    ("sunita", "Sunita Kapoor", "HR lead and librarian", ["managers", "hr"], "ines"),
    ("lin", "Lin Zhou", "Finance controller", ["managers", "finance"], "ines"),
    ("meera", "Meera Nair", "Sales engineer", [], "arjun"),
    ("tomas", "Tomas Weber", "Platform engineer", ["engineering", "it"], "ines"),
]

# kind, days after the start, description, amount, receipt, nights
MUMBAI = [
    ("train", 0, "Train to the airport", 320, False, 0),
    ("taxi", 0, "Taxi from the airport", 780, True, 0),
    ("meal", 0, "Dinner", 1_120, True, 0),
    ("meal", 1, "Lunch", 640, True, 0),
    ("meal", 1, "Dinner", 1_240, True, 0),
    ("alcohol", 1, "Two beers at dinner", 560, True, 0),
    ("taxi", 2, "Taxi to the customer and back", 940, False, 0),
    ("meal", 2, "Lunch", 480, True, 0),
    ("hotel", 3, "Hotel Seaview, three nights", 25_200, True, 3),
    ("taxi", 3, "Taxi to the airport", 810, True, 0),
]
JAIPUR = [
    ("train", 0, "Train to Jaipur, AC 2 tier", 2_460, True, 0),
    ("hotel", 2, "Hotel Amber, two nights", 9_400, True, 2),
    ("meal", 1, "Meals", 870, True, 0),
]
DELHI = [
    ("hotel", 8, "Hotel Lodhi, eight nights", 59_600, True, 8),
    ("taxi", 0, "Taxi from the airport", 650, True, 0),
    ("meal", 2, "Dinner", 1_380, True, 0),
]
# id, person, city, purpose, ended this many days ago, length in days, expenses
TRIPS = [
    ("T-1041", "meera", "Jaipur", "trade fair", 71, 2, JAIPUR),
    ("T-1067", "meera", "Mumbai", "gas analyser demo", 9, 3, MUMBAI),
    ("T-1070", "arjun", "Delhi", "contract talks", 12, 8, DELHI),
]


def about(name: str) -> dict[str, str]:
    """The notes at the top of a sample's source: series, version, format and groups."""
    head = (SAMPLES / "source" / f"{name}.md").read_text(encoding="utf-8").split("---\n")[1]
    return dict(line.split(": ", 1) for line in head.strip().splitlines())


def add_people(db: Session) -> None:
    password = hash_password(PASSWORD)
    for person, name, title, groups, manager in PEOPLE:
        db.add(
            User(
                id=person,
                email=f"{person}@fernhill.example",
                name=name,
                title=title,
                password_hash=password,
                groups=["everyone", *groups],
                manager_id=manager,
                librarian=person == "sunita",
            )
        )
        db.flush()


def add_documents(db: Session) -> None:
    notes = {path.stem: about(path.stem) for path in (SAMPLES / "source").glob("*.md")}
    for name, note in sorted(
        notes.items(), key=lambda item: (item[1]["series"], item[1]["version"])
    ):
        file = SAMPLES / f"{name}.{note['format']}"
        groups = note["groups"].split(", ")
        add_document(db, file.read_bytes(), file.name, groups, "Sunita Kapoor", note["series"])


def add_trips(db: Session) -> None:
    for number, person, city, purpose, ended, length, expenses in TRIPS:
        end = date.today() - timedelta(days=ended)
        start = end - timedelta(days=length)
        db.add(
            Trip(
                id=number, user_id=person, city=city, purpose=purpose, starts_on=start, ends_on=end
            )
        )
        db.flush()
        for kind, day, text, amount, receipt, nights in expenses:
            db.add(
                Expense(
                    trip_id=number,
                    spent_on=start + timedelta(days=day),
                    kind=kind,
                    description=text,
                    amount=amount,
                    receipt=receipt,
                    nights=nights,
                )
            )


def main() -> None:
    with session() as db:
        if db.scalar(select(User.id).limit(1)):
            print("The database already has data, nothing to do")
            return
        add_people(db)
        add_documents(db)
        add_trips(db)
        db.commit()
    print(f"Ready. Sign in as meera@fernhill.example with the password {PASSWORD}")


if __name__ == "__main__":
    main()
