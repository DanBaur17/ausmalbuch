"""FastAPI-Server: Oberfläche, Geschichte in Stufen, Bücher."""
import base64
import hmac
from pathlib import Path

from fastapi import Body, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from .books import BookService
from .catalog import CATALOG
from .config import DEFAULT_AGE, MAX_AGE, MIN_AGE, Config
from .errors import DomainError
from .limits import DailyLimits
from .provider import Provider
from .story import story_step

STATIC = Path(__file__).parent / "static"


def create_app(cfg: Config, provider: Provider, background: bool = True) -> FastAPI:
    app = FastAPI(title="Ausmalbuch")
    svc = BookService(cfg, provider, background=background)
    app.state.service = svc
    limits = DailyLimits(cfg.books_dir / "_limits.json", cfg.max_books_per_day, cfg.max_steps_per_day)

    if cfg.app_password:
        @app.middleware("http")
        async def password_gate(request: Request, call_next):
            auth = request.headers.get("authorization", "")
            ok = False
            if auth.lower().startswith("basic "):
                try:
                    given = base64.b64decode(auth[6:]).decode("utf-8", "replace").partition(":")[2]
                    ok = hmac.compare_digest(given.encode(), cfg.app_password.encode())
                except ValueError:
                    ok = False
            if not ok:
                return JSONResponse({"error": "Passwort nötig"}, status_code=401, headers={"WWW-Authenticate": 'Basic realm="Ausmalbuch"'})
            return await call_next(request)

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, e: DomainError):
        return JSONResponse({"error": str(e)}, status_code=409)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})    # sonst läuft auf dem Handy nach einem Update noch die alte Seite

    @app.get("/api/config")
    def config():
        return {"fake": cfg.fake, "catalog": CATALOG, "textModel": cfg.text_model, "imageModel": cfg.image_model,
                "maxCalls": cfg.max_calls, "rerollPerPage": cfg.reroll_per_page,
                "age": {"min": MIN_AGE, "max": MAX_AGE, "default": DEFAULT_AGE},
                "donateText": cfg.donate_text, "donateUrl": cfg.donate_url}

    @app.post("/api/step")
    def step(state: dict = Body(...)):
        limits.hit("steps")
        return story_step(provider, state)

    @app.post("/api/books")
    def create_book(data: dict = Body(...)):
        limits.hit("books")
        return svc.create(data["kids"], data["story"], data.get("textUsage"))

    @app.get("/api/books/{bid}")
    def book(bid: str):
        return svc.view(bid)

    @app.post("/api/books/{bid}/figuren/{i}/malen")
    def paint_figure(bid: str, i: int, data: dict | None = Body(None)):
        data = data or {}
        return svc.paint_figure(bid, i, desc=data.get("beschreibung"), exact=bool(data.get("exakt")))

    @app.post("/api/books/{bid}/figuren/freigeben")
    def approve(bid: str):
        return svc.approve_figures(bid)

    @app.post("/api/books/{bid}/seiten/malen")
    def paint_pages(bid: str):
        return svc.paint_pages(bid)

    @app.post("/api/books/{bid}/seiten/{i}/neu")
    def reroll(bid: str, i: int):
        return svc.reroll_page(bid, i)

    @app.post("/api/books/{bid}/pdf")
    def pdf(bid: str):
        return svc.make_pdf(bid)

    @app.get("/files/{bid}/{name}")
    def files(bid: str, name: str):
        d = svc._dir(bid)
        f = (d / name).resolve()
        if d not in f.parents or not f.is_file():
            return JSONResponse({"error": "nicht gefunden"}, status_code=404)
        return FileResponse(f)

    return app
