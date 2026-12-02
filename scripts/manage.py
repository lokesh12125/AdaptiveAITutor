"""
scripts/manage.py
-----------------
Command-line account management (works with auth on or off).

    python -m scripts.manage list-users
    python -m scripts.manage create-user ms.rao --role teacher --name "Ms Rao"
    python -m scripts.manage set-password admin
    python -m scripts.manage deactivate old.account
    python -m scripts.manage migrate            # apply database migrations
    python -m scripts.manage seed-questions     # load the sample placement question bank

Passwords are asked for interactively (never passed on the command line).
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _ask_password() -> str:
    from app.auth import password_problem

    while True:
        password = getpass.getpass("New password: ")
        problem = password_problem(password)
        if problem:
            print(problem)
            continue
        if getpass.getpass("Repeat password: ") != password:
            print("Passwords do not match.")
            continue
        return password


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Manage ExplainGrade-AI accounts and database.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-users")
    create = sub.add_parser("create-user")
    create.add_argument("username")
    create.add_argument("--role", choices=["student", "teacher", "admin"], default="teacher")
    create.add_argument("--name", default=None, help="Display name (default: the username)")
    create.add_argument("--email", default=None)
    setpw = sub.add_parser("set-password")
    setpw.add_argument("username")
    deactivate = sub.add_parser("deactivate")
    deactivate.add_argument("username")
    sub.add_parser("migrate")
    seed = sub.add_parser("seed-questions")
    seed.add_argument("--file", default=str(ROOT / "data" / "question_bank.json"))
    seed.add_argument("--not-practice", action="store_true", help="Do not open them for student practice")
    args = parser.parse_args(argv)

    from database.session import init_db

    init_db()
    if args.command == "migrate":
        print("Database is at the latest schema.")
        return 0
    if args.command == "seed-questions":
        import json

        from app.assessments import create_question, list_questions

        existing = {q["text"] for q in list_questions(include_archived=True)}
        added = 0
        for item in json.loads(Path(args.file).read_text(encoding="utf-8")):
            if item["text"] in existing:
                continue
            create_question({**item, "is_practice": not args.not_practice}, created_by=None)
            added += 1
        print(f"Added {added} question(s); {len(existing)} already existed.")
        return 0

    from app.auth import hash_password
    from database.repository import Repository

    if args.command == "list-users":
        for user in Repository.get_all_users():
            state = "active" if user.is_active else "disabled"
            print(f"{user.username:<20} {user.role:<8} {state:<8} {user.display_name}")
        return 0

    if args.command == "create-user":
        if Repository.get_user_by_username(args.username):
            print(f"User '{args.username}' already exists.")
            return 1
        Repository.create_user(args.username, hash_password(_ask_password()),
                               args.name or args.username, args.role, args.email)
        print(f"Created {args.role} '{args.username}'.")
        return 0

    user = Repository.get_user_by_username(args.username)
    if user is None:
        print(f"No user '{args.username}'.")
        return 1
    if args.command == "set-password":
        Repository.update_user(user.id, password_hash=hash_password(_ask_password()), is_active=True)
        print(f"Password updated for '{args.username}'. Existing sessions were signed out.")
    elif args.command == "deactivate":
        Repository.update_user(user.id, is_active=False)
        print(f"Deactivated '{args.username}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
