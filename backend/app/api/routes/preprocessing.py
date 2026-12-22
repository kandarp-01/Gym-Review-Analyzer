from fastapi import APIRouter, BackgroundTasks, Query, Request

from app.schemas.preprocessing import ReviewPage, RunStatus
from app.services.preprocessing_service import PreprocessingService

router = APIRouter(prefix="/api/preprocessing", tags=["preprocessing"])


def _service(request: Request) -> PreprocessingService:
    return request.app.state.preprocessing


# Sync handlers: FastAPI runs them in a threadpool, so file I/O doesn't block the event loop.
@router.get("/inspect")
def inspect(request: Request) -> dict:
    return _service(request).inspect()


@router.post("/run", status_code=202)
def run(request: Request, tasks: BackgroundTasks) -> RunStatus:
    service = _service(request)
    status = service.claim_run()
    tasks.add_task(service.execute)
    return status


@router.get("/status")
def status(request: Request) -> RunStatus:
    return _service(request).status


@router.get("/report")
def report(request: Request) -> dict:
    return _service(request).report()


@router.get("/reviews")
def reviews(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ReviewPage:
    return _service(request).reviews(page, page_size)
