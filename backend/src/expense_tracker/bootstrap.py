from sqlalchemy.orm import Session

from expense_tracker.config import Settings
from expense_tracker.database import create_database_engine
from expense_tracker.services import seed_default_group


def main() -> None:
    """Create the default group once. Safe to run again; it will not duplicate."""
    engine = create_database_engine(Settings())
    try:
        with Session(engine) as session:
            created = seed_default_group(session)
            session.commit()
    finally:
        engine.dispose()
    if created:
        print("Utworzono grupę „Nasze gospodarstwo” i uczestnika „Ja”.")
    else:
        print("Grupa już istnieje — nic nie zmieniono.")


if __name__ == "__main__":
    main()
