"""Create invite codes. Only HMAC hashes are stored; the raw codes are printed ONCE.

    STORAGE=aws INVITE_PEPPER_SECRET_ARN=... SESSION_TABLE_NAME=... REPORT_BUCKET_NAME=... \
        python scripts/create_invites.py 10            # ten single-use codes
        python scripts/create_invites.py 5 --uses 3    # five codes, each good for three sessions (for "New chat")
"""

from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import Settings  # noqa: E402
from app.main import build_store  # noqa: E402
from app.store import hash_code  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("count", type=int, nargs="?", default=5)
    ap.add_argument("--uses", type=int, default=1, help="sessions each code can start (default 1)")
    a = ap.parse_args()
    settings = Settings.from_env()
    store = build_store(settings)
    for _ in range(a.count):
        code = secrets.token_urlsafe(9)
        store.add_invite(hash_code(code, settings.invite_pepper), uses=a.uses)
        print(code)
    print(f"# {a.count} invite codes created, {a.uses} use(s) each; they are not stored anywhere in raw form.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
