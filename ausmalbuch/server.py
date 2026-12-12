"""FastAPI-Server: Oberfläche, Geschichte in Stufen, Bücher."""
from pathlib import Path

from fastapi import Body, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from .books import BookService
from .catalog import CATALOG
from .config import Config
from .errors import DomainError
from .provider import Provider
from .story import story_step

STATIC = Path(__file__).parent / "static"


def create_app(cfg: Config, provider: Provider, background: bool = True) -> FastAPI:
    app = FastAPI(title="Ausmalbuch")
    svc = BookService(cfg, provider, background=background)
    app.state.service = svc

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, e: DomainError):
        return JSONResponse({"error": str(e)}, status_code=409)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/config")
    def config():
        return {"fake": cfg.fake, "catalog": CATALOG, "textModel": cfg.text_model, "imageModel": cfg.image_model,
                "maxCalls": cfg.max_calls, "rerollPerPage": cfg.reroll_per_page}

    @app.post("/api/step")
    def step(state: dict = Body(...)):
        return story_step(provider, state)

    @app.get("/api/books")
    def books():
        return svc.list_books()

    @app.post("/api/books")
    def create_book(data: dict = Body(...)):
        return svc.create(data["kids"], data["story"])

    @app.get("/api/books/{bid}")
    def book(bid: str):
        return svc.view(bid)

    @app.post("/api/books/{bid}/figuren/{i}/malen")
    def paint_figure(bid: str, i: int):
        return svc.paint_figure(bid, i)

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
