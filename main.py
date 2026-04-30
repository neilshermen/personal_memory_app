from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, configure_logging, load_config
from app.routes import memory_routes
from app.services.memory_service import MemoryService


def create_app() -> FastAPI:
    config = load_config()
    configure_logging(config)

    app = FastAPI(title=config.get("app", "title", fallback="Personal Memory App"))
    app.state.config = config
    app.state.base_dir = BASE_DIR
    app.state.memory_service = MemoryService.from_config(config, BASE_DIR)

    static_dir = BASE_DIR / "app" / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    app.include_router(memory_routes.router)

    logging.getLogger(__name__).info("Personal Memory App started")
    return app


app = create_app()
