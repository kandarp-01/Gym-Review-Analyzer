import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import analysis, preprocessing
from app.api.routes import chat as chat_routes
from app.config import BACKEND_DIR, Settings, get_settings
from app.exceptions import AppError
from app.services.analysis_service import AnalysisService
from app.services.preprocessing_service import PreprocessingService
from app.services.chat_service import ChatService

FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = FastAPI(title="Gym Review Sentiment Analyzer", version="0.1.0")
    app.state.preprocessing = PreprocessingService(settings)
    app.state.analysis = AnalysisService(settings)
    app.state.chat = ChatService(settings)
    app.include_router(preprocessing.router)
    app.include_router(analysis.router)
    app.include_router(chat_routes.router)

    @app.exception_handler(AppError)
    def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    # Last, so it never shadows /api. Present only after `npm run build`.
    if FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    return app


app = create_app()
