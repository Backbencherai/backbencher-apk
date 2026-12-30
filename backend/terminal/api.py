
import asyncio
import functools
import inspect
import json
import logging
import re
import threading
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from fastapi import (
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import __version__
from .auth import Auth
from .compact import COMPACT
from .config import Settings, get_settings
from .engines import derivatives as dv
from .engines import technicals as ta_
from .instruments import reference as ref
from .market_calendar import india_holidays_known_until
from .services import Services
from .streaming import Client
from .util import MPL_LOCK, InvalidInput, NotPermitted, TerminalError, clean

log = logging.getLogger(__name__)
COOKIE = "bb_session"
SYMBOL = re.compile(r"^[A-Z0-9^&.=\-:_]{1,40}$")
MAX_UPLOAD = 60_000_000


def sym(symbol: str) -> str:
    s = symbol.strip().upper()
    if not SYMBOL.match(s):
        raise InvalidInput("That is not a valid symbol")
    return s


Sym = Annotated[str, Depends(sym)]


class Json(JSONResponse):
    def render(self, content: Any) -> bytes:
        return json.dumps(clean(content), allow_nan=False, separators=(",", ":")).encode()


class CleanRoute(APIRoute):
    """Engines return NumPy types and NaN. Convert them before FastAPI's own encoder, which rejects both."""

    def __init__(self, path, endpoint, **kw):
        tidy = lambda r: r if isinstance(r, Response) else clean(r)
        if inspect.iscoroutinefunction(endpoint):
            @functools.wraps(endpoint)
            async def f(*a, **k):
                return tidy(await endpoint(*a, **k))
        else:
            @functools.wraps(endpoint)
            def f(*a, **k):
                return tidy(endpoint(*a, **k))
        super().__init__(path, f, **kw)


class Login(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class Position(BaseModel):
    symbol: str
    quantity: float = Field(allow_inf_nan=False)
    avg_price: float = Field(gt=0, allow_inf_nan=False)
    _s = field_validator("symbol")(lambda v: sym(v))


def holdings(v: list[Position] | None) -> list[Position] | None:
    if v and len({p.symbol for p in v}) != len(v):
        raise ValueError("each security may appear once")
    return v


class PortfolioReq(BaseModel):
    symbols: list[str] = Field(min_length=2, max_length=25)
    capital: float = Field(gt=0, le=1e13, allow_inf_nan=False)
    basis: Literal["preferred", "normal", "with_sentiment"] = "preferred"
    max_weight: float = Field(0.4, gt=0, le=1)
    use_positions: bool = False
    positions: list[Position] | None = Field(None, max_length=60)  # compact hosting: holdings stay in the browser
    _p = field_validator("positions")(holdings)
    _s = field_validator("symbols")(lambda v: [sym(x) for x in v])


class RecReq(BaseModel):
    capital: float = Field(gt=0, le=1e13, allow_inf_nan=False)
    horizon: Literal["auto", "short", "long"] = "auto"
    positions: list[Position] | None = Field(None, max_length=60)
    _p = field_validator("positions")(holdings)


class Drawing(BaseModel):
    """A recommendation to draw on the chart, sent back by the browser in compact hosting."""
    entry: float | None = Field(None, gt=0, allow_inf_nan=False)
    stop: float | None = Field(None, gt=0, allow_inf_nan=False)
    target: float | None = Field(None, gt=0, allow_inf_nan=False)
    dates: list[date] = Field([], max_length=130)
    hi: list[float] = Field([], max_length=130)
    lo: list[float] = Field([], max_length=130)


class Leg(BaseModel):
    type: Literal["CE", "PE", "FUT", "EQ"]
    strike: float | None = Field(None, ge=0, allow_inf_nan=False)
    premium: float = Field(ge=0, allow_inf_nan=False)
    quantity: float = Field(allow_inf_nan=False)


class PayoffReq(BaseModel):
    legs: list[Leg] = Field(min_length=1, max_length=20)
    spot: float | None = Field(None, gt=0, allow_inf_nan=False)


class OptionReq(BaseModel):
    spot: float = Field(gt=0)
    strike: float = Field(gt=0)
    days: int = Field(gt=0, le=3650)
    vol: float = Field(gt=0, le=5)
    kind: Literal["CE", "PE"]
    rate: float | None = Field(None, ge=-0.05, le=0.5)


class TrainReq(BaseModel):
    engine: Literal["technical", "fundamental"]
    upload_ids: list[int] = Field(min_length=1, max_length=100)


class Decision(BaseModel):
    approve: bool


async def read_limited(f: UploadFile, limit: int) -> bytes:
    data = await f.read(limit + 1)
    if len(data) > limit:
        raise InvalidInput(f"The file is larger than {limit // 1_000_000} MB")
    return data


def create_app(settings: Settings | None = None, provider=None) -> FastAPI:
    s = settings or get_settings()
    sv = Services(s, provider)

    started = threading.Event()

    def first_request() -> None:
        """Compact hosts import the app while building and freeze it between requests, so there are no background loops."""
        if not started.is_set():
            started.set()
            sv.bg.submit(sv.warm)
            sv.bg.submit(sv.update_reference)

    async def news_loop() -> None:
        while True:
            await asyncio.sleep(s.news_refresh_s)
            for x in {c.news_symbol for c in sv.hub.clients if c.news_symbol}:
                try:
                    r = await asyncio.to_thread(sv.news.refresh, x)
                    v = await asyncio.to_thread(sv.news.verdict, x, None)
                    sv.hub.publish_news(x, {"new": r["new"], "health": v})
                except Exception:
                    log.exception("news refresh failed for %s", x)

    async def nightly_loop() -> None:
        while True:
            try:
                await asyncio.to_thread(sv.nightly)
            except Exception:
                log.exception("maintenance failed")
            await asyncio.sleep(6 * 3600)

    async def reference_loop() -> None:
        while True:
            try:
                await asyncio.to_thread(sv.update_reference)
            except Exception:
                log.exception("reference update failed")
            await asyncio.sleep(3600)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if COMPACT:
            yield
            return
        loop = asyncio.get_running_loop()
        sv.on_event = lambda x, p: loop.call_soon_threadsafe(sv.hub.publish_news, x, p)
        sv.hub.start()
        tasks = [asyncio.create_task(news_loop()), asyncio.create_task(nightly_loop()), asyncio.create_task(reference_loop())]
        sv.bg.submit(sv.warm)
        yield
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await sv.hub.stop()
        sv.bg.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="Backbencher Terminal", version=__version__, lifespan=lifespan, default_response_class=Json, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.services = sv
    app.router.route_class = CleanRoute

    def server_only() -> None:
        if COMPACT:
            raise NotPermitted("This needs the full server version")
    Full = Depends(server_only)

    def origin_ok(origin: str | None, host: str | None) -> bool:
        return origin is None or urlsplit(origin).netloc == host or origin in [o.strip() for o in s.allowed_origins.split(",") if o.strip()]

    @app.middleware("http")
    async def guard(req: Request, call_next):
        if COMPACT:
            first_request()
        if req.method not in ("GET", "HEAD") and not origin_ok(req.headers.get("origin"), req.headers.get("host")):
            return Json({"error": {"code": "bad_origin", "message": "Cross-site request refused"}}, 403)
        r = await call_next(req)
        h = r.headers
        h.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' ws: wss:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        h["X-Content-Type-Options"], h["Referrer-Policy"], h["X-Frame-Options"] = "nosniff", "no-referrer", "DENY"
        if req.url.path.startswith("/api"):
            h["Cache-Control"] = "no-store"
        if s.cookie_secure:
            h["Strict-Transport-Security"] = "max-age=31536000"
        return r

    @app.exception_handler(TerminalError)
    async def known(_: Request, e: TerminalError):
        return Json({"error": {"code": e.code, "message": e.message, "detail": e.detail}}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        # The submitted value is left out: it may be a password, and it may be a number JSON cannot hold.
        first = e.errors()[0]
        where = ".".join(str(x) for x in first["loc"][1:]) or "request"
        return Json({"error": {"code": "invalid_input", "message": f"{where}: {first['msg']}", "detail": {}}}, 422)

    @app.exception_handler(Exception)
    async def unknown(req: Request, e: Exception):
        log.exception("unhandled error on %s", req.url.path, exc_info=e)
        return Json({"error": {"code": "internal", "message": "Something failed on the server. It has been logged."}}, 500)

    def user(req: Request) -> dict:
        return sv.auth.resolve(req.cookies.get(COOKIE))

    def role(r: str):
        def dep(u: Annotated[dict, Depends(user)]) -> dict:
            Auth.require(u, r)
            return u
        return dep
    User, Trainer, Admin = Annotated[dict, Depends(user)], Annotated[dict, Depends(role("trainer"))], Annotated[dict, Depends(role("admin"))]

    # ---- session ------------------------------------------------------------------------------------------
    @app.get("/api/health")
    def health():
        sv.db.one("SELECT 1")
        return {"ok": True, "version": __version__, "hosted": COMPACT}

    @app.post("/api/login")
    def login(b: Login, res: Response):
        tok, u = sv.auth.login(b.username, b.password)
        res.set_cookie(COOKIE, tok, max_age=s.session_hours * 3600, httponly=True, secure=s.cookie_secure, samesite="strict", path="/")
        return u

    @app.post("/api/logout")
    def logout(req: Request, res: Response):
        sv.auth.logout(req.cookies.get(COOKIE))
        res.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @app.get("/api/me")
    def me(u: User):
        return u | {"simulated": sv.p.simulated, "hosted": COMPACT, "password": bool(COMPACT and s.password)}

    @app.get("/api/status")
    def status(u: User):
        f = sv.db.one("SELECT MAX(trade_date) d, COUNT(*) n FROM contracts")
        b = sv.db.one("SELECT MAX(price_date) d, COUNT(*) n FROM bonds")
        return {"feed": sv.hub.status(), "models": sv.nlp.status(), "instruments": len(sv.master.companies), "holidays_known_until": str(india_holidays_known_until()), "derivatives": f, "bonds": b, "version": __version__}

    # ---- command bar and instruments ----------------------------------------------------------------------
    @app.get("/api/search")
    def search(u: User, q: Annotated[str, Query(max_length=64)], remote: bool = False):
        return sv.master.search(q, remote)

    @app.get("/api/instrument/{symbol}")
    def instrument(symbol: Sym, u: User):
        return sv.instrument(symbol)

    def many(symbols: Annotated[str, Query(max_length=1500)]) -> list[str]:
        out = list(dict.fromkeys(sym(x) for x in symbols.split(",") if x.strip()))
        if not 1 <= len(out) <= 40:
            raise InvalidInput("Give between 1 and 40 symbols")
        return out

    @app.get("/api/quotes")
    def quotes(u: User, symbols: Annotated[list[str], Depends(many)]):
        return sv.quotes(symbols)

    @app.get("/api/market")
    def market(u: User, symbols: Annotated[list[str], Depends(many)]):
        return sv.market(symbols)

    @app.get("/api/history/{symbol}")
    def history(symbol: Sym, u: User, period: Literal["1d", "5d", "1mo", "6mo", "1y", "5y", "10y", "max"] = "1y"):
        iv = {"1d": "1m", "5d": "5m", "1mo": "30m"}.get(period, "1d")
        df = sv.cache.get(("hist", symbol, period), 30 if iv != "1d" else 600, lambda: sv.p.history(symbol, period, iv))
        return {"symbol": symbol, "interval": iv, "t": [x.isoformat() for x in df.index], "close": df.Close.tolist(), "volume": df.Volume.tolist()}

    # ---- engines ------------------------------------------------------------------------------------------
    @app.get("/api/news/{symbol}")
    def news(symbol: Sym, u: User):
        return sv.feed(symbol)

    @app.get("/api/sentiment/{symbol}")
    def sentiment(symbol: Sym, u: User, history: bool = False):
        return sv.sentiment(symbol, quick=not history)

    @app.get("/api/fundamentals/{symbol}")
    def fundamentals(symbol: Sym, u: User):
        return sv.fundamentals(symbol)

    @app.get("/api/volatility/{symbol}")
    def volatility(symbol: Sym, u: User, history: bool = False):
        return sv.volatility(symbol, quick=not history)

    @app.get("/api/scorecard")
    def scorecard(u: User, symbol: str | None = None):
        return sv.vol.scorecard(sym(symbol) if symbol else None)

    @app.get("/api/technicals/{symbol}")
    def technicals(symbol: Sym, u: User, bars: Annotated[int, Query(ge=40, le=1250)] = 252, overlays: Annotated[str, Query(max_length=100)] = "sma50,sma200,bands,levels,signals", strategy: bool = True, drawing: Annotated[str | None, Query(max_length=6000)] = None):
        ov = tuple(o for o in overlays.split(",") if o in ("ema20", "sma50", "sma200", "bands", "levels", "signals"))
        drawn = None
        if COMPACT and drawing:
            try:
                d = Drawing.model_validate_json(drawing)
            except ValueError as e:
                raise InvalidInput("The drawing is not valid") from e
            drawn = {"strategy": {"entry": d.entry, "stop": d.stop, "target": d.target}, "cone": {"dates": d.dates, "hi": d.hi, "lo": d.lo} if d.dates and len(d.dates) == len(d.hi) == len(d.lo) else None}
        return sv.technicals(symbol) | {"figure": sv.chart(symbol, bars, ov, u["id"], strategy, drawn)}

    @app.get("/api/technicals/{symbol}/chart.png", dependencies=[Full])
    def chart_png(symbol: Sym, u: User):
        with sv.heavy(), MPL_LOCK:
            return Response(sv.cache.get(("png", symbol), 600, lambda: ta_.png(sv.fund.prices(symbol)[0], f"{symbol}{'  SIMULATED DATA' if sv.p.simulated else ''}")), media_type="image/png")

    @app.post("/api/payoff")
    def payoff(b: PayoffReq, u: User):
        return dv.payoff([g.model_dump() for g in b.legs], b.spot)

    @app.post("/api/option-price")
    def option_price(b: OptionReq, u: User):
        return dv.option_price(b.spot, b.strike, b.days, s.risk_free_rate if b.rate is None else b.rate, b.vol, b.kind)

    @app.post("/api/positions/value")
    def value_positions(b: Annotated[list[Position], Field(max_length=60)], u: User):
        return sv.value([p.model_dump() for p in b])

    @app.get("/api/positions", dependencies=[Full])
    def positions(u: User):
        return sv.positions(u["id"])

    @app.put("/api/positions", dependencies=[Full])
    def put_positions(b: list[Position], u: User):
        if len(b) > 200 or len({p.symbol for p in b}) != len(b):
            raise InvalidInput("Each security may appear once, up to 200 in total")
        with sv.db.tx() as c:
            c.execute("DELETE FROM positions WHERE user_id=?", (u["id"],))
            c.executemany("INSERT INTO positions VALUES(?,?,?,?)", [(u["id"], p.symbol, p.quantity, p.avg_price) for p in b if p.quantity])
        sv.db.audit(u["username"], "positions.save", count=len(b))
        return sv.positions(u["id"])

    @app.post("/api/portfolio")
    def portfolio(b: PortfolioReq, u: User):
        cur = None
        if b.use_positions:
            cur = {p["symbol"]: p["value"] for p in (sv.value([x.model_dump() for x in b.positions or []]) if COMPACT else sv.positions(u["id"])) if p["value"] and p["value"] > 0}
        return sv._run(("port", tuple(b.symbols), b.capital, b.basis, b.max_weight, tuple(sorted((cur or {}).items()))), 900, lambda: sv.port.analyse(b.symbols, b.capital, b.basis, b.max_weight, cur)) | {"simulated": sv.p.simulated}

    @app.get("/api/portfolio/report", dependencies=[Full])
    def report(u: User, symbols: Annotated[str, Query(max_length=1000)], weights: Annotated[str, Query(max_length=1000)]):
        ss = [sym(x) for x in symbols.split(",")]
        try:
            ws = [float(x) for x in weights.split(",")]
        except ValueError as e:
            raise InvalidInput("Weights must be numbers") from e
        if len(ss) != len(ws) or not 1 <= len(ss) <= 25 or abs(sum(ws) - 1) > 0.02:
            raise InvalidInput("Give one weight per security, adding up to 1")
        with sv.heavy(), MPL_LOCK:
            h = sv.port.tearsheet(ss, dict(zip(ss, ws, strict=True)))
        return HTMLResponse(h, headers={"Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"})

    @app.post("/api/recommend/{symbol}")
    def recommend(symbol: Sym, b: RecReq, u: User):
        return sv.recommend(symbol, b.capital, b.horizon, u, [p.model_dump() for p in b.positions or []] if COMPACT else None)

    @app.get("/api/recommendations", dependencies=[Full])
    def recommendations(u: User):
        return [r | {"payload": json.loads(r["payload"])} for r in sv.db.all("SELECT * FROM recommendations WHERE simulated=? ORDER BY id DESC LIMIT 50", (int(sv.p.simulated),))]

    # ---- training -----------------------------------------------------------------------------------------
    @app.post("/api/training/uploads")
    async def upload(u: Trainer, file: Annotated[UploadFile, File()]):
        data = await read_limited(file, 15_000_000)
        return await asyncio.to_thread(sv.training.upload, data, file.filename or "upload.xlsx", u["username"])

    @app.get("/api/training", dependencies=[Full])
    def training(u: User):
        from .market_calendar import session_state
        return {"uploads": sv.training.uploads(), "models": sv.training.models(), "market_open": session_state("X.NS")["open"], "second_approver": s.require_second_approver}

    @app.post("/api/training/train")
    def train(b: TrainReq, u: Trainer):
        with sv.heavy():
            return sv.training.train(b.engine, b.upload_ids, u["username"])

    @app.post("/api/training/models/{model_id}/decision")
    def decide(model_id: int, b: Decision, u: Admin):
        return sv.training.decide(model_id, b.approve, u["username"])

    @app.post("/api/training/rollback/{engine}")
    def rollback(engine: Literal["technical", "fundamental"], u: Admin):
        return sv.training.rollback(engine, u["username"])

    # ---- administration -----------------------------------------------------------------------------------
    @app.post("/api/reference/{kind}")
    async def reference(kind: Literal["bhavcopy", "bonds", "master"], u: Trainer, file: Annotated[UploadFile, File()]):
        data = await read_limited(file, MAX_UPLOAD)
        fn = {"bhavcopy": lambda: ref.import_bhavcopy(sv.db, data), "bonds": lambda: ref.import_bonds(sv.db, data, (file.filename or "upload")[:80]), "master": lambda: {"equities": ref.import_nse_master(sv.db, data)}}[kind]
        try:
            out = await asyncio.to_thread(fn)
        except ValueError as e:
            raise InvalidInput(f"The file has a value that could not be read: {e}") from e
        sv.db.audit(u["username"], f"reference.{kind}", filename=file.filename, **out)
        if kind == "master":
            sv.master.reload()
        return out

    @app.get("/api/audit")
    def audit(u: Admin):
        return sv.db.all("SELECT * FROM audit_log ORDER BY id DESC LIMIT 500")

    @app.post("/api/models/retry")
    def retry_models(u: Admin):
        sv.nlp.retry()
        sv.cache.drop("sent")
        return sv.nlp.status()

    # ---- live stream --------------------------------------------------------------------------------------
    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        if COMPACT or not origin_ok(sock.headers.get("origin"), sock.headers.get("host")):
            return await sock.close(4403)
        token = sock.cookies.get(COOKIE)
        try:
            sv.auth.resolve(token)
        except TerminalError:
            return await sock.close(4401)
        await sock.accept()
        c = Client()
        sv.hub.clients.add(c)
        fetches: set[asyncio.Task] = set()

        async def reader():
            while True:
                try:
                    m = json.loads(await sock.receive_text())
                    want = {sym(x) for x in m.get("symbols", [])[: s.max_symbols_per_client]}
                    c.news_symbol = sym(m["news"]) if m.get("news") else None
                except (ValueError, TypeError, AttributeError, TerminalError):
                    c.event({"type": "error", "message": "Message not understood"})
                    continue
                new, c.symbols = want - c.symbols, want
                need = set()
                for x in new:
                    if q := sv.hub.filter.last.get(x):
                        c.quote(sv.hub.describe(q))
                    else:
                        need.add(x)
                if need:  # show a price at once instead of waiting for the first trade
                    t = asyncio.create_task(sv.hub.poll_once(need))
                    fetches.add(t)
                    t.add_done_callback(fetches.discard)

        async def writer():
            n = 0
            while True:
                for m in await c.drain(15) or [{"type": "ping"}]:
                    await sock.send_text(json.dumps(clean(m), allow_nan=False))
                await asyncio.sleep(0.1)  # at most ten frames a second per client
                n += 1
                if n % 100 == 0:
                    sv.auth.resolve(token)  # a revoked session loses its stream
        tasks = [asyncio.create_task(reader()), asyncio.create_task(writer())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                e = t.exception()
                if e and not isinstance(e, (WebSocketDisconnect, RuntimeError, TerminalError)):
                    log.error("websocket failed", exc_info=e)
        finally:
            sv.hub.clients.discard(c)
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await sock.close()
            except (RuntimeError, WebSocketDisconnect):  # already gone
                pass

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
    def no_route(path: str):
        raise HTTPException(404)

    if s.static_dir and (s.static_dir / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=s.static_dir / "assets"), name="assets")

        @app.get("/icon.svg", include_in_schema=False)
        def icon():
            return FileResponse(s.static_dir / "icon.svg")

        @app.get("/{path:path}", include_in_schema=False)
        def index(path: str):
            return FileResponse(s.static_dir / "index.html", headers={"Cache-Control": "no-cache"})
    return app
