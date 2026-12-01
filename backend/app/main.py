"""FastAPI app factory + AWS Lambda handler (Mangum)."""

from __future__ import annotations

import gzip
import json
import logging
import mimetypes
import os
import re
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from mangum import Mangum

from . import invites
from .config import Settings
from .engine import EngineError
from .engine_v2 import EngineV2
from .providers import FakeProvider, Provider
from .routes import router
from .store import InMemoryStore, Store, hash_code

log = logging.getLogger("rien")

# Security headers on every response (2026-11-18). The page loads only its own script, stylesheet, fonts, sound files and the
# optional intro video; nothing inline, no eval, no other origin. `data:` is the empty favicon and `blob:` the share-card download.
# HSTS is honoured over HTTPS only (the deployed site); local http is unaffected.
# frame-src (2026-12-01): a few Study lessons now embed a real YouTube video (owner: "YouTube can't possibly be collecting that
# much data... we just do it"), disclosed in THE VIDEOS (consent 2026-12-01.1). youtube-nocookie.com only, not youtube.com: it
# defers setting a tracking cookie until the video is actually played, the smallest version of this data flow that still works
# as a native, playable-in-page embed. frame-ancestors stays 'none': this app is never embedded BY another page, only embeds
# one video player itself.
APP_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'self'; "
           "connect-src 'self'; media-src 'self'; manifest-src 'self'; frame-src https://www.youtube-nocookie.com; "
           "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'")
API_CSP = "default-src 'none'; frame-ancestors 'none'"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def build_store(s: Settings) -> Store:
    if s.storage == "aws":
        from .aws_store import DynamoS3Store

        return DynamoS3Store(s)
    store = InMemoryStore()
    # Local demo only: pre-seed reusable tester codes, e.g. DEV_INVITE_CODES=demo-1,demo-2
    for code in filter(None, os.environ.get("DEV_INVITE_CODES", "").split(",")):
        store.add_pass(hash_code(invites.canonical(code), s.invite_pepper), "pass")
    return store


def build_provider(s: Settings) -> Provider:
    if s.provider == "mantle":
        from .mantle_client import MantleProvider

        return MantleProvider(s)
    if s.provider == "bedrock":
        from .bedrock_client import BedrockProvider

        return BedrockProvider(s)
    return FakeProvider()


def build_invoker(s: Settings, engine: EngineV2):
    """How a background turn is started: another invocation of this same Lambda in AWS, a thread everywhere else."""
    fn_name = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    if s.storage == "aws" and fn_name:
        import boto3

        client = boto3.client("lambda", region_name=s.aws_region)

        def invoke(session_id: str, turn_id: str, text: str) -> None:
            client.invoke(FunctionName=fn_name, InvocationType="Event",  # asynchronous: returns at once
                          Payload=json.dumps({"rien_worker": "turn", "session_id": session_id, "turn_id": turn_id, "text": text}).encode())

        return invoke
    import threading

    def run_in_thread(session_id: str, turn_id: str, text: str) -> None:
        threading.Thread(target=engine.run_turn_job, args=(session_id, turn_id, text), daemon=True).start()

    return run_in_thread


# Python does not know these (a bare Lambda has no mime.types), so the font went out as application/octet-stream
mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("audio/ogg", ".ogg")
mimetypes.add_type("audio/mpeg", ".mp3")

# Sent gzip-compressed when the browser accepts it (owner, 2026-11-22: the site was slow on a desktop; the script, styles and font
# went out uncompressed, about 260 KB where 80 KB would do). Never video or images: they are compressed already, and the video is
# served in ranges.
COMPRESSIBLE = ("text/", "application/javascript", "application/json", "image/svg+xml", "font/ttf")
MIN_COMPRESS = 1024


async def compressed(request: Request, resp):
    """The same response, gzip-compressed if that is allowed and worth it; otherwise unchanged."""
    ctype = resp.headers.get("content-type", "")
    if (resp.status_code != 200 or "gzip" not in request.headers.get("accept-encoding", "").lower()
            or "content-encoding" in resp.headers or not ctype.startswith(COMPRESSIBLE)):
        return resp
    body = b"".join([chunk async for chunk in resp.body_iterator])  # the middleware hands over a stream
    headers = {k: v for k, v in resp.headers.items() if k != "content-length"}
    headers["vary"] = "Accept-Encoding"
    if len(body) < MIN_COMPRESS:
        return Response(body, status_code=resp.status_code, headers=headers)
    if "etag" in headers and not headers["etag"].startswith("W/"):
        headers["etag"] = "W/" + headers["etag"]  # the compressed bytes are a different representation of the same file
    headers["content-encoding"] = "gzip"
    return Response(gzip.compress(body, 6), status_code=resp.status_code, headers=headers)


def build_analyse_invoker(s: Settings):
    """How an analysis is started: another invocation of this Lambda in AWS (it may take a minute), a thread everywhere else.
    The chat goes in the invocation itself, compressed (200,000 characters fit far under the size limit), so it is never stored."""
    fn_name = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    if s.storage == "aws" and fn_name:
        import base64
        import zlib

        import boto3

        client = boto3.client("lambda", region_name=s.aws_region)

        def invoke(session_id: str, job_id: str, text: str) -> None:
            z = base64.b64encode(zlib.compress(text.encode(), 9)).decode()
            client.invoke(FunctionName=fn_name, InvocationType="Event",
                          Payload=json.dumps({"rien_worker": "analyse", "session_id": session_id, "job_id": job_id, "z": z}).encode())

        return invoke
    return None  # the engine runs it in a thread


def create_app(
    settings: Settings | None = None, store: Store | None = None, provider: Provider | None = None
) -> FastAPI:
    s = settings or Settings.from_env()
    app = FastAPI(title="rien", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = EngineV2(s, store or build_store(s), provider or build_provider(s))
    if s.async_turns:
        app.state.engine.invoker = build_invoker(s, app.state.engine)
    app.state.engine.analyse_invoker = build_analyse_invoker(s)

    if s.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(s.allowed_origins),
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.exception_handler(EngineError)
    async def _engine_error(_: Request, exc: EngineError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message}}
        )

    @app.middleware("http")
    async def _headers(request: Request, call_next):
        path = request.url.path
        page = not path.startswith(("/v1/", "/assets/")) and (path == "/" or path.endswith(".html"))
        if page:
            # The page must never be served from a browser's cache. Its ETag comes from the file's time and size, and the Lambda
            # zip stamps every file 1980 while every build's index.html is the same size: the tag never changed, so "reload" got a
            # 304 and the old page forever. Drop the browser's conditional headers and send the page fresh (it is about 0.5 KB).
            request.scope["headers"] = [(k, v) for k, v in request.scope["headers"]
                                        if k not in (b"if-none-match", b"if-modified-since")]
        resp = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            resp.headers.setdefault(k, v)
        # the page may load only its own files; the API answers JSON and may load nothing. A response that sets its own policy
        # (the case-file report) keeps it: setdefault never overwrites.
        resp.headers.setdefault("Content-Security-Policy", API_CSP if path.startswith("/v1/") else APP_CSP)
        if path.startswith("/v1/"):
            resp.headers.setdefault("Cache-Control", "no-store")
            if build:  # the page compares this with its own script name and offers a reload after a deploy (api.ts)
                resp.headers.setdefault("X-Rien-Build", build)
        elif path.startswith("/assets/"):  # Vite names these by content hash, so they never change
            resp.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        elif page:
            resp.headers["Cache-Control"] = "no-store"
            for h in ("etag", "last-modified"):
                if h in resp.headers:
                    del resp.headers[h]
        else:  # fonts, sound files, the intro video: revalidate (they change size when they change)
            resp.headers.setdefault("Cache-Control", "no-cache")
        return await compressed(request, resp)

    app.include_router(router)

    here = Path(__file__).resolve()
    candidates = [Path(os.environ["FRONTEND_DIR"])] if os.environ.get("FRONTEND_DIR") else [
        here.parents[2] / "frontend" / "dist",  # repo layout: backend/app/main.py
        here.parents[1] / "frontend" / "dist",  # Lambda bundle layout: app/main.py
    ]
    dist = next((c for c in candidates if c.is_dir()), candidates[0])
    index = dist / "index.html"
    found = re.search(r"assets/(index-[\w-]+\.js)", index.read_text()) if index.is_file() else None
    build = found.group(1) if found else ""  # the hashed name of the page's script: it changes with every frontend build
    intro = dist / "intro.mp4"  # optional: the owner's Dr. Nefarious intro, dropped into frontend/public/

    @app.get("/v1/intro")
    def _intro() -> dict:
        """Whether an intro video was shipped, and its size, so the browser never probes for a file that is not there."""
        ok = intro.is_file()
        return {"available": ok, "bytes": intro.stat().st_size if ok else 0}

    if dist.is_dir():  # local convenience: serve the built frontend from the same origin
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app


def _lambda_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app()


try:  # the Lambda entry point; harmless when imported by tests
    app = _lambda_app() if os.environ.get("RIEN_EAGER_APP") else None
except Exception:  # pragma: no cover
    log.exception("failed to start")
    raise

_handler: Mangum | None = None


def _is_scheduled_purge(event) -> bool:
    return isinstance(event, dict) and event.get("source") == "aws.events" and \
        event.get("detail-type") == "Scheduled Event"


def handler(event, context):  # AWS Lambda entry point: app.main.handler
    global _handler, app
    if _handler is None:
        app = app or _lambda_app()
        _handler = Mangum(app, lifespan="off")
    if isinstance(event, dict) and event.get("rien_worker") == "turn":  # a background turn started by the API function
        app.state.engine.run_turn_job(event["session_id"], event["turn_id"], event["text"])
        return {"worker": "done"}
    if isinstance(event, dict) and event.get("rien_worker") == "analyse":  # a long Analyse started by the API function
        import base64
        import zlib

        text = zlib.decompress(base64.b64decode(event["z"])).decode()
        app.state.engine.run_analysis_job(event["session_id"], event["job_id"], text)
        return {"worker": "done"}
    if _is_scheduled_purge(event):
        from datetime import timedelta

        engine: EngineV2 = app.state.engine
        removed = engine.purge_expired(lead=timedelta(minutes=engine.s.purge_interval_minutes))
        log.info("scheduled purge removed %d session(s)", len(removed))  # ids only, no content
        return {"purged": len(removed)}
    return _handler(event, context)
