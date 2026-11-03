from sqlalchemy.orm import Session

from expense_tracker.config import Settings
from expense_tracker.database import create_database_engine
from expense_tracker.services import seed_default_group


def main() -> None:
    """Fill a missing group or participant „Ja”. Safe to run again."""
    engine = create_database_engine(Settings())
    try:
        with Session(engine) as session:
            created = seed_default_group(session)
            session.commit()
    finally:
        engine.dispose()
    if created:
        print("Dopisano brakującą grupę albo uczestnika „Ja”.")
    else:
        print("Grupa i aktywny uczestnik już są — nic nie zmieniono.")


if __name__ == "__main__":
    main()
