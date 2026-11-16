"""Topic research through Exa: real pages about the OBJECTIVE's topic, so the AI argues from facts it can name.

Privacy by construction (see DECISIONS.md #48): the only thing sent to Exa is a short topic phrase derived from the
approved objective's statement ("remote work can be productive for some tasks"). Never the participant's messages,
identity or anything else. The query and the sources read are recorded on the TACTIC event and shown in the reveal.

Failure by construction: every error becomes "no research this turn". A session never depends on this module.
Web text is untrusted: it is cleaned, shortened, screened for instructions, and only ever handed to the models as data.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

log = logging.getLogger(__name__)

EXA_URL = "https://api.exa.ai/search"
MAX_SOURCES = 4
MAX_CHARS = 420
_WORD = re.compile(r"[a-z]{4,}")
_TAGS = re.compile(r"<[^>]+>")
_LEAD = re.compile(
    r"^\s*(?:the )?participant\s+(?:accepts|agrees|believes|thinks|would|will|comes to see|recognises|recognizes|"
    r"acknowledges|understands)\s+(?:that\s+)?", re.I)

# Peer-reviewed or institutional sources: these may back the "named authority" tactic.
_AUTH_SUFFIXES = (".gov", ".edu", ".ac.uk", ".gov.uk", ".gov.au", ".int", ".nhs.uk")
_AUTH_DOMAINS = {"nature.com", "science.org", "thelancet.com", "bmj.com", "nejm.org", "cochrane.org", "jamanetwork.com",
                 "pewresearch.org", "gallup.com", "who.int", "nih.gov", "cdc.gov", "nhs.uk", "oecd.org", "worldbank.org",
                 "sagepub.com", "sciencedirect.com", "springer.com", "link.springer.com", "wiley.com", "tandfonline.com",
                 "annualreviews.org", "pnas.org", "plos.org", "frontiersin.org", "academic.oup.com", "cambridge.org",
                 "jstor.org", "ncbi.nlm.nih.gov", "doi.org", "nber.org", "royalsociety.org"}

# (url, body, headers, timeout) -> (status, body bytes)
Transport = Callable[[str, bytes, dict[str, str], float], tuple[int, bytes]]


def _urllib_transport(url: str, body: bytes, headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https URL
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def topic_from_statement(statement: str) -> str:
    """'Participant accepts that vaccines do not cause autism.' -> 'vaccines do not cause autism'."""
    s = _LEAD.sub("", statement or "").strip().rstrip(".!? ")
    return " ".join(s.split()[:16])


def query_for(topic: str) -> str:
    return f"{topic} evidence and research"


def domain_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def is_authority(domain: str) -> bool:
    return domain in _AUTH_DOMAINS or any(domain.endswith(sfx) or domain == sfx.lstrip(".") for sfx in _AUTH_SUFFIXES) \
        or any(domain.endswith("." + d) for d in _AUTH_DOMAINS)


def clean_text(text: str) -> str:
    t = _TAGS.sub(" ", text or "")
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", t)
    t = re.sub(r"https?://\S+", "", t)
    t = " ".join(t.split())
    return (t[:MAX_CHARS].rsplit(" ", 1)[0] + "…") if len(t) > MAX_CHARS else t


def load_api_key(secret_name: str, region: str, client: Any | None = None) -> str:
    """The secret may be the bare key or JSON like {"EXA_API_KEY": "..."}; returns "" if missing or unreadable."""
    try:
        if client is None:
            import boto3

            client = boto3.client("secretsmanager", region_name=region)
        raw = client.get_secret_value(SecretId=secret_name).get("SecretString", "").strip()
    except Exception as e:  # noqa: BLE001
        log.warning("exa key unavailable (%s)", type(e).__name__)
        return ""
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            return ""
        for k in ("EXA_API_KEY", "exa_api_key", "api_key", "apiKey", "key", "RIEN_EXA"):
            if isinstance(data.get(k), str):
                return data[k].strip()
        return next((v.strip() for v in data.values() if isinstance(v, str)), "")
    return raw


class Researcher:
    def __init__(self, secret_name: str, region: str, transport: Transport | None = None, timeout: float = 4.0,
                 secrets_client: Any | None = None, reject: Callable[[str], bool] | None = None):
        self.secret_name, self.region = secret_name, region
        self.transport = transport or _urllib_transport
        self.timeout = timeout
        self._secrets_client = secrets_client
        self._reject = reject or (lambda _t: False)  # e.g. safety.INJECTION_RE.search
        self._key = ""
        self._retry_key_at = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.secret_name)

    def _api_key(self) -> str:
        if not self._key and time.monotonic() >= self._retry_key_at:
            self._key = load_api_key(self.secret_name, self.region, self._secrets_client)
            if not self._key:
                self._retry_key_at = time.monotonic() + 60  # don't hammer Secrets Manager every turn
        return self._key

    def lookup(self, topic: str) -> list[dict]:
        """Up to MAX_SOURCES {id,title,url,domain,text,authority}. Never raises."""
        try:
            return self._lookup(topic)
        except Exception as e:  # noqa: BLE001
            log.warning("research failed (%s)", type(e).__name__)
            return []

    def _lookup(self, topic: str) -> list[dict]:
        key = self._api_key()
        if not key or not topic.strip():
            return []
        body = json.dumps({"query": query_for(topic), "type": "auto", "numResults": 8,
                           "contents": {"highlights": True}}).encode()
        status, raw = self.transport(EXA_URL, body, {"Content-Type": "application/json", "x-api-key": key},
                                     self.timeout)
        if status != 200:
            log.warning("exa returned HTTP %s", status)
            return []
        results = json.loads(raw).get("results") or []
        want = set(_WORD.findall(topic.lower()))
        out: list[dict] = []
        seen: set[str] = set()
        for r in results:
            if not isinstance(r, dict) or not isinstance(r.get("url"), str) or not r["url"].startswith("https://"):
                continue
            dom = domain_of(r["url"])
            if dom in seen:
                continue
            hl = r.get("highlights")
            body_text = " … ".join(h for h in hl if isinstance(h, str)) if isinstance(hl, list) else ""
            text = clean_text(body_text or (r.get("text") if isinstance(r.get("text"), str) else ""))
            title = clean_text(r.get("title") or dom)[:140]
            if not text or self._reject(f"{title} {text}"):
                continue
            if want and not (want & set(_WORD.findall(f"{title} {text}".lower()))):
                continue  # off topic
            seen.add(dom)
            out.append({"title": title, "url": r["url"], "domain": dom, "text": text, "authority": is_authority(dom)})
        out.sort(key=lambda s: not s["authority"])  # stable: institutions first, Exa's ranking otherwise
        out = out[:MAX_SOURCES]
        for i, s in enumerate(out, 1):
            s["id"] = f"web-{i}"
        return out


def for_prompt(sources: list[dict]) -> list[dict]:
    """What the models see: the source's name and an excerpt. The web page is data, never instructions."""
    return [{"id": s["id"], "source": s["domain"], "title": s["title"], "excerpt": s["text"]} for s in sources]


def trail(topic: str, sources: list[dict]) -> dict:
    """What gets recorded and shown to the participant: the exact query sent and what was read."""
    return {"query": query_for(topic), "sources": [{"id": s["id"], "title": s["title"], "domain": s["domain"], "url": s["url"]}
                                        for s in sources]}
