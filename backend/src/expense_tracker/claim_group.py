"""Assign a legacy group to an explicitly chosen account."""

import argparse
from uuid import UUID

from sqlalchemy.orm import Session

from expense_tracker.config import Settings
from expense_tracker.database import create_database_engine
from expense_tracker.errors import Conflict, NotFound
from expense_tracker.services import claim_legacy_group


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group_id", type=UUID)
    parser.add_argument("email")
    args = parser.parse_args()
    engine = create_database_engine(Settings())
    try:
        with Session(engine) as session, session.begin():
            claim_legacy_group(session, args.group_id, args.email)
    except (Conflict, NotFound) as error:
        parser.exit(1, f"{error.message}\n")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
