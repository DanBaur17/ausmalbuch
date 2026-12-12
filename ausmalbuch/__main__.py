"""python -m ausmalbuch [serve|models] [--fake] [--port 8000]"""
import argparse

import uvicorn

from .config import Config
from .fake import FakeProvider
from .provider import GeminiProvider
from .server import create_app


def main() -> None:
    ap = argparse.ArgumentParser(prog="ausmalbuch")
    ap.add_argument("cmd", nargs="?", default="serve", choices=["serve", "models"])
    ap.add_argument("--fake", action="store_true", help="Platzhalter statt KI, keine Kosten (auch ohne GEMINI_API_KEY)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    cfg = Config.from_env(force_fake=a.fake)
    if a.cmd == "models":
        if cfg.fake:
            raise SystemExit("GEMINI_API_KEY fehlt.")
        print("\n".join(GeminiProvider(cfg).list_models()))
        return
    provider = FakeProvider() if cfg.fake else GeminiProvider(cfg)
    print(f"http://{a.host}:{a.port}  ({'FAKE-Modus, keine Kosten' if cfg.fake else f'ECHT: {cfg.text_model} / {cfg.image_model}, max {cfg.max_calls} Bildaufrufe pro Buch'})")
    uvicorn.run(create_app(cfg, provider), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
