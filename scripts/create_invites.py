"""Create or switch off invite codes. Only peppered hashes are stored; the raw codes are printed ONCE.

    export STORAGE=aws INVITE_PEPPER_SECRET_ARN=... SESSION_TABLE_NAME=... REPORT_BUCKET_NAME=... AWS_REGION=eu-north-1
    python scripts/create_invites.py 20                 # twenty tester codes: reusable, never expire, daily quotas
    python scripts/create_invites.py 1 --kind master    # one master code: no limits
    python scripts/create_invites.py --revoke RIEN-7KQ3-M9XD
    python scripts/create_invites.py 5 --kind once --uses 3   # the older kind: each starts three chats, nothing else

Tester quotas (per code per UTC day) are Settings.invite_quota; the stack can override them with INVITE_QUOTA.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import invites  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import build_store  # noqa: E402
from app.store import hash_code  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("count", type=int, nargs="?", default=0)
    ap.add_argument("--kind", choices=["pass", "master", "once"], default="pass")
    ap.add_argument("--uses", type=int, default=1, help="--kind once only: chats each code can start")
    ap.add_argument("--revoke", metavar="CODE", help="switch a code off (it stops at once, in open sessions too)")
    a = ap.parse_args()
    settings = Settings.from_env()
    store = build_store(settings)
    if a.revoke:
        ok = store.revoke_invite(hash_code(invites.canonical(a.revoke), settings.invite_pepper))
        print("switched off" if ok else "no such code (only master and tester codes can be switched off)")
        return 0 if ok else 1
    if a.count < 1:
        ap.error("give a count, or --revoke CODE")
    for _ in range(a.count):
        code = invites.new_code()
        h = hash_code(code, settings.invite_pepper)
        if a.kind == "once":
            store.add_invite(h, uses=a.uses)
        else:
            store.add_pass(h, a.kind)
        print(code)
    print(f"# {a.count} {a.kind} code(s) created; they are not stored anywhere in raw form.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
