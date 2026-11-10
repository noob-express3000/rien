"""Delete data for sessions past their retention window (DynamoDB TTL is the backstop).

    python scripts/purge_expired.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import Settings  # noqa: E402
from app.engine import Engine  # noqa: E402
from app.main import build_provider, build_store  # noqa: E402


def main() -> int:
    s = Settings.from_env()
    removed = Engine(s, build_store(s), build_provider(s)).purge_expired()
    print(f"purged {len(removed)} expired session(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
