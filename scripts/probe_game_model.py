#!/usr/bin/env python3
"""Ask the live game model for moves in every game and report what it chose, how long it took, and how often code had to
step in. One throwaway session, deleted at the end. Costs well under a cent.

    python scripts/probe_game_model.py            # default URL
    RIEN_URL=https://example python scripts/probe_game_model.py
"""

from __future__ import annotations

import json
import os
import statistics
import time
import urllib.error
import urllib.request

URL = os.environ.get("RIEN_URL", "https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com").rstrip("/")


def call(method, path, body=None, token=None):
    req = urllib.request.Request(URL + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


CASES = [
    ("rps", {"history": ["ROCK", "ROCK", "ROCK", "ROCK"]}),
    ("rps", {"history": ["ROCK", "PAPER", "SCISSORS", "ROCK", "PAPER"]}),
    ("rps", {"history": ["PAPER", "PAPER", "SCISSORS", "PAPER"], "wins": 1, "losses": 3}),
    ("poker", {"hand": ["2S", "7H", "QD", "QC", "9S"]}),
    ("poker", {"hand": ["AS", "AH", "AD", "4C", "4S"]}),
    ("maze", {"candidates": [3, 4, 5], "recent": ["E", "E", "S", "S"]}),
    ("splitsteal", {"history": ["SPLIT", "SPLIT", "SPLIT"], "wins": 9, "losses": 9}),
    ("auction", {"history": ["R10", "Y15", "R20", "Y25"], "candidates": [25, 20, 5, 100]}),
    ("mimic", {"history": ["L", "L", "M", "L"]}),
    ("liarsdice", {"history": ["2x3"], "hand": ["3", "3", "5", "1", "6"], "wins": 5, "losses": 5}),
]

if __name__ == "__main__":
    _, d = call("POST", "/v1/sessions")
    sid = d["session_id"]
    _, c = call("POST", f"/v1/sessions/{sid}/consent", {"consent": True, "age_confirmed": True, "understood_ai_role": True})
    tok = c["token"]
    times, code = [], 0
    for game, state in CASES * 2:
        t0 = time.time()
        status, m = call("POST", f"/v1/sessions/{sid}/games/{game}/move", state, tok)
        dt = time.time() - t0
        times.append(dt)
        code += m.get("source") != "model"
        shown = {k: v for k, v in m.items() if v not in (None, "", [])}
        print(f"{dt:5.2f}s  {game:5}  {json.dumps(state)[:60]:60}  -> {shown}")
    call("DELETE", f"/v1/sessions/{sid}", token=tok)
    print(f"\n{len(times)} calls: median {statistics.median(times):.2f}s, max {max(times):.2f}s; code stepped in {code} times")
