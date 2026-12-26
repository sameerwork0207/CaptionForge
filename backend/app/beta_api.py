"""Beta-only routes and request gate, outside FastAPI's multipart parser."""
from __future__ import annotations

import asyncio
import time
from collections import deque

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.datastructures import MutableHeaders

from app.beta import COOKIE, digest

router = APIRouter(prefix="/api/beta")


class Login(BaseModel):
    code: str = Field(min_length=1, max_length=128)


class Feedback(BaseModel):
    usability: int = Field(ge=1, le=5, strict=True)
    accuracy: int = Field(ge=1, le=5, strict=True)
    bugs: str = Field(default="", max_length=500)
    wishes: str = Field(default="", max_length=500)


@router.post("/login", status_code=204)
def login(body: Login, request: Request, response: Response):
    token, seconds = request.app.state.store.login(body.code)
    response.set_cookie(COOKIE, token, max_age=seconds, httponly=True, secure=True,
                        samesite="strict", path="/")


@router.get("/session")
def session(request: Request):
    return {"daily_jobs": request.app.state.settings.daily_jobs}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    with request.app.state.store.connection() as db:
        db.execute("DELETE FROM sessions WHERE hash=?", (digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")


@router.post("/feedback", status_code=204)
def feedback(body: Feedback, request: Request):
    with request.app.state.store.connection() as db:
        db.execute("INSERT INTO feedback VALUES (?,?,?,?,?)",
                   (int(time.time()) + 7 * 86400, body.usability, body.accuracy, body.bugs, body.wishes))


class BetaGate:
    def __init__(self, app, settings):
        self.app = app
        self.cfg = settings
        self.windows = {}
        self.uploads = asyncio.Semaphore(2)

    def allowed(self, key, limit):
        now = time.monotonic()
        window = self.windows.setdefault(key, deque())
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= limit:
            return False
        window.append(now)
        return True

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope)
        path, method = scope["path"], scope["method"]

        async def private_send(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        async def reject(status, code, message):
            headers = {"Retry-After": "60"} if code == "rate_limit" else {}
            response = JSONResponse({"detail": message, "code": code}, status, headers)
            await response(scope, receive, private_send)

        if path == "/api/health" and method == "GET":
            return await self.app(scope, receive, private_send)
        if method not in {"GET", "HEAD"} and request.headers.getlist("origin") != [self.cfg.beta_origin]:
            return await reject(403, "origin", "Use the secure beta website.")
        login_request = path == "/api/beta/login" and method == "POST"
        if login_request:
            # A global cap is intentional for this small deployment. No forwarded IP trust.
            allowed = self.allowed("login", self.cfg.login_rate)
        else:
            token = request.cookies.get(COOKIE, "")
            owner = request.app.state.store.owner(token) if len(token) == 43 else None
            if not owner:
                return await reject(401, "session", "Sign in with a valid invitation.")
            request.state.owner = owner
            allowed = self.allowed(owner, self.cfg.request_rate)
            if path == "/api/transcribe":
                allowed = allowed and self.allowed("upload:" + owner, 6)
            if path == "/api/beta/feedback":
                allowed = allowed and self.allowed("feedback:" + owner, 3)
        if not allowed:
            return await reject(429, "rate_limit", "Too many requests. Wait one minute.")

        upload = path == "/api/transcribe" and method == "POST"
        if method in {"POST", "PUT", "PATCH"}:
            lengths = request.headers.getlist("content-length")
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 12:
                return await reject(411, "length_required", "A Content-Length header is required.")
            maximum = self.cfg.max_upload_bytes + 1048576 if upload else (524288 if method == "PUT" else 8192)
            if int(lengths[0]) > maximum:
                return await reject(413, "file_too_large", "Request exceeds the beta size limit.")
        if not upload:
            return await self.app(scope, receive, private_send)
        if request.app.state.store.exhausted(request.state.owner, self.cfg.daily_jobs):
            return await reject(429, "daily_limit", "Daily limit reached. Try again after midnight UTC.")
        if self.uploads.locked():
            return await reject(503, "busy", "Two uploads are in progress. Please try again soon.")
        async with self.uploads:
            await self.app(scope, receive, private_send)
