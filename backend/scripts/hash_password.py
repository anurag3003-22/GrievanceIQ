"""Generate an ``AUTH_USERS`` entry with a PBKDF2 password hash.

Usage (from the backend directory):

    python scripts/hash_password.py --username admin --role admin
    python scripts/hash_password.py --username officer --role officer --password

Copy the printed ``username:role:hash`` value into ``AUTH_USERS`` (separate
multiple entries with semicolons). Never commit real credentials; keep them in
the deployment dashboard or an untracked ``.env`` file.
"""

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security import ROLES, hash_password  # noqa: E402

MIN_PASSWORD_LENGTH = 12


def prompt_password() -> str:
    password = getpass.getpass("Password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True, help="login name")
    parser.add_argument("--role", choices=ROLES, default="officer", help="RBAC role")
    parser.add_argument(
        "--password",
        action="store_true",
        help="prompt for the password instead of reading GRIEVANCEIQ_NEW_PASSWORD",
    )
    args = parser.parse_args()

    username = args.username.strip().lower()
    if not username or ":" in username or ";" in username:
        raise SystemExit("Username must be non-empty and cannot contain ':' or ';'.")

    password = prompt_password() if args.password else os.environ.get("GRIEVANCEIQ_NEW_PASSWORD", "")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")

    entry = f"{username}:{args.role}:{hash_password(password)}"
    print("\nAUTH_USERS entry (store it as a secret, not in git):\n")
    print(entry)
    print(
        "\nMultiple accounts: join entries with ';' or newlines, e.g.\n"
        "  AUTH_USERS=admin:admin:<hash>;officer:officer:<hash>"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
