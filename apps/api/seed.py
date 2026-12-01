"""Create the reviewer login (preloaded with a persona) and a demo user.

    python -m apps.api.seed

Credentials come ONLY from the environment (REVIEWER_EMAIL / REVIEWER_PASSWORD); give them to
the grader privately (Google Classroom comment), never in the repo. Safe to re-run."""
from __future__ import annotations

import os

from apps.api import db
from apps.api.auth.security import create_user


def ensure(email: str, password: str, persona: str) -> str:
    row = db.one("select id from users where email=?", (email.lower(),))
    if row:
        return f"exists: {email}"
    create_user(email, password, persona)
    return f"created: {email} ({persona})"


def main():
    db.connect()
    email, pw = os.getenv("REVIEWER_EMAIL"), os.getenv("REVIEWER_PASSWORD")
    if not email or not pw:
        if os.getenv("APP_ENV", "development") == "production":
            raise SystemExit("set REVIEWER_EMAIL and REVIEWER_PASSWORD")
        email, pw = "reviewer@gigbid.test", "reviewer-dev-only"  # local development only
    print(ensure(email, pw, os.getenv("REVIEWER_PERSONA", "fullstack_dev")))


if __name__ == "__main__":
    main()
