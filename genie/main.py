import asyncio
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, field_validator

from . import agent, db
from . import commerce as shop
from .catalogue import CUISINES
from .db import ROOT, Problem
from .models import CITIES, TAGS, Change, Place, Profile, Search, Strict, QueryFilters
from .protocol import endpoint, mcp

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("mcp").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app):
    db.initialize()
    async with mcp.session_manager.run():
        yield


class LimitApiBody:
    """Read a bounded payload, including requests using chunked encoding."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or not scope["path"].startswith("/api/")
            or scope["method"] not in {"POST", "PUT", "PATCH"}
        ):
            return await self.app(scope, receive, send)
        buf = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            if len(event["body"]) + len(buf) > 65536:
                return await JSONResponse({"message": "Request too large."}, 413)(
                    scope, receive, send
                )
            buf.extend(event["body"])
            if not event.get("more_body", False):
                break
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(buf), "more_body": False}

        await self.app(scope, replay, send)


app = FastAPI(title="Twiggy Commerce & Genie", version="1.0", lifespan=lifespan)
app.add_middleware(LimitApiBody)
limits = defaultdict(deque)


@app.middleware("http")
async def web_headers(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        bucket = (
            "auth"
            if path.startswith("/api/auth/")
            else ("token" if path == "/api/eval/token" else "api")
        )
        now = time.monotonic()
        key = (request.client.host if request.client else "", bucket)
        q = limits[key]
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= {"auth": 30, "token": 200, "api": 2500}[bucket]:
            return JSONResponse({"message": "Please wait a minute and retry."}, 429)
        q.append(now)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if path.startswith(("/api", "/mcp")):
        response.headers["Cache-Control"] = "no-store"
    if path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; connect-src 'self'; img-src 'self' data:"
        )
    return response


@app.exception_handler(Problem)
async def problem(request, exc):
    return JSONResponse(
        {"ok": False, "code": exc.code, "message": exc.message},
        exc.status,
        headers={"WWW-Authenticate": "Bearer"} if exc.status == 401 else None,
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    error = exc.errors()[0]
    return JSONResponse(
        {
            "ok": False,
            "code": "INVALID",
            "message": f"{error['loc'][-1]} – {error['msg']}",
        },
        422,
    )


class Credentials(Strict):
    model_config = {"extra": "forbid", "str_strip_whitespace": False}
    email: str = Field(
        min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    password: str = Field(min_length=10, max_length=150)

    @field_validator("email")
    @classmethod
    def normalize(cls, v):
        return v.casefold()


class Registration(Credentials):
    profile: Profile = Field(default_factory=Profile)


class Chat(Strict):
    text: str = Field(min_length=1, max_length=800)
    review_id: str | None = Field(default=None, max_length=100)


class Group(Strict):
    invite: str = Field(min_length=30, max_length=100)
    change: Change | None = None


def account(request: Request):
    return db.identity(request.headers.get("authorization"))


def user(a=Depends(account)):
    return a[0]


def loopback(request):
    # Never derive the destination of a bearer token from Host or X-Forwarded-Host.
    return f"http://127.0.0.1:{request.scope['server'][1]}"


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config():
    import os

    return {
        "cities": CITIES,
        "allergens": TAGS,
        "cuisines": CUISINES,
        "model": os.getenv("GEMINI_MODEL")
        if (os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_MODEL"))
        else None,
    }


@app.post("/api/eval/token")
def token(p: Profile):
    return {"token": db.register(p)}


@app.post("/api/auth/signup")
def signup(x: Registration):
    return {"token": db.register(x.profile, x.email, x.password)}


@app.post("/api/auth/login")
def login(x: Credentials):
    return {"token": db.login(x.email, x.password)}


@app.post("/api/auth/logout")
def logout(a=Depends(account)):
    with db.connection(True) as c:
        c.execute("DELETE FROM sessions WHERE digest=?", (db.digest(a[1]),))
    return {"ok": True}


@app.get("/api/profile")
def info(u=Depends(user)):
    return shop.info(u)


@app.put("/api/profile")
def settings(p: Profile, clear_cart: bool = False, u=Depends(user)):
    return shop.change_profile(u, p, clear_cart)


@app.get("/api/restaurants")
def restaurants(s: Annotated[QueryFilters, Query()], u=Depends(user)):
    return shop.find(u, s)


@app.post("/api/search")
def search(s: Search, u=Depends(user)):
    return shop.find(u, s)


@app.get("/api/restaurants/{rid}/menu")
def menu(
    rid: str, s: Annotated[QueryFilters, Query()], request: Request, u=Depends(user)
):
    if s.restaurant_id and s.restaurant_id.upper() != rid.upper():
        raise Problem("INVALID", "Use the restaurant in the path.", 422)
    limit = s.limit if "limit" in request.query_params else 25
    return shop.find(
        u, s.model_copy(update={"restaurant_id": rid, "limit": limit}), True
    )


@app.get("/api/cart")
def cart(u=Depends(user)):
    return shop.view(u)


@app.post("/api/cart")
def edit(x: Change, u=Depends(user)):
    return shop.modify(u, x)


@app.post("/api/orders/preview")
def preview(u=Depends(user)):
    return shop.preview(u)


@app.post("/api/orders")
def place(x: Place, u=Depends(user)):
    return shop.place(u, x.confirmation_id)


@app.get("/api/orders")
def orders(u=Depends(user)):
    return shop.history(u)


@app.get("/api/orders/{oid}")
def track(oid: str, u=Depends(user)):
    return shop.track(u, oid)


@app.post("/api/orders/{oid}/cancel")
def cancel(oid: str, u=Depends(user)):
    return shop.track(u, oid, True)


@app.post("/api/groups")
def create_group(u=Depends(user)):
    return shop.invite(u)


@app.delete("/api/groups")
def close_group(u=Depends(user)):
    return shop.invite(u, True)


@app.post("/api/groups/join")
def join(x: Group, u=Depends(user)):
    return shop.contribute(u, x.invite, x.change)


STREAM_HEADERS = {"X-Accel-Buffering": "no", "Cache-Control": "no-store"}


@app.get("/api/orders/{oid}/events")
async def events(oid: str, request: Request, a=Depends(account)):
    shop.track(a[0], oid)

    async def watcher():
        last = None
        while not await request.is_disconnected():
            try:
                db.identity("Bearer " + a[1])
                order = shop.track(a[0], oid).order
            except Problem:
                return
            if order.status != last:
                last = order.status
                yield "event: order\ndata: " + order.model_dump_json() + "\n\n"
                if last in ["CANCELLED", "DELIVERED"]:
                    return
            await asyncio.sleep(min(1, shop.STEP / 3))

    return StreamingResponse(
        watcher(), media_type="text/event-stream", headers=STREAM_HEADERS
    )


@app.post("/api/chat")
async def chat(x: Chat, request: Request, a=Depends(account)):
    return StreamingResponse(
        agent.stream(a[0], a[1], x.text, x.review_id, loopback(request)),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )


@app.get("/")
def index():
    return FileResponse(
        ROOT / "public/index.html", headers={"Cache-Control": "no-cache"}
    )


@app.get("/app.js")
def script():
    return FileResponse(
        ROOT / "public/app.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/app.css")
def css():
    return FileResponse(
        ROOT / "public/app.css",
        media_type="text/css",
        headers={"Cache-Control": "no-cache"},
    )


app.mount("/assets", StaticFiles(directory=ROOT / "public/assets"))
app.mount("/", endpoint)
