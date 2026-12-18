"""Interactive one-time administrator bootstrap command."""

from __future__ import annotations

import getpass

from app.bootstrap import create_initial_admin
from app.config import get_settings
from app.db.session import create_database_engine, create_session_factory


def main() -> int:
    settings = get_settings()
    username = input("Initial administrator username: ").strip()
    password = getpass.getpass("Initial administrator password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")

    engine = create_database_engine(settings.database_url)
    factory = create_session_factory(engine)
    try:
        with factory() as session:
            user = create_initial_admin(session, username=username, password=password)
            session.commit()
            print(f"Created initial administrator {user.username!r} ({user.id}).")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
