"""FastAPI application of the /v1 service.

    uvicorn service.main:app --host 0.0.0.0 --port 8000

The old development UI (fastapi/main.py, pipeline_ui.html) is separate and not part of the contract.
"""

import logging
from typing import Optional

from fastapi import FastAPI

from lo_pipeline.config import get_settings as get_pipeline_settings
from lo_pipeline.contract.options import OptionDefaults

from service.backend import JobBackend
from service.errors import install_error_handlers
from service.mock import MockBackend
from service.routes import VERSION, public, v1
from service.settings import ServiceSettings

logger = logging.getLogger(__name__)


def make_backend(settings: ServiceSettings) -> JobBackend:
    if settings.backend == "mock":
        return MockBackend(duration_s=settings.mock_duration_s, max_active_jobs=settings.max_active_jobs)
    if settings.backend == "redis":
        # imported here, so the mock runs without redis/rq (connections open on first use)
        from service.jobqueue import enqueue_job, make_queue
        from service.redis_backend import RedisBackend
        from service.worker import store_from_settings

        queue = make_queue(settings.redis_url)
        return RedisBackend(store_from_settings(settings),
                            lambda job_id: enqueue_job(queue, job_id, settings.job_timeout_s),
                            max_active_jobs=settings.max_active_jobs,
                            option_defaults=option_defaults(settings))
    raise ValueError(f"LOGEN_BACKEND={settings.backend!r} is unknown (use 'mock' or 'redis')")


def option_defaults(settings: ServiceSettings) -> OptionDefaults:
    """Defaults for options a job does not send. OCR only where Tesseract is installed (/v1/info ocr_available)."""
    from lo_pipeline.extraction import ocr
    return OptionDefaults(ocr=bool(settings.ocr_by_default and ocr.ocr_available()))


def create_app(settings: Optional[ServiceSettings] = None, backend: Optional[JobBackend] = None) -> FastAPI:
    settings = settings or ServiceSettings.from_env()
    get_pipeline_settings()  # a wrong LLM setup (e.g. LOGEN_LLM_PROFILE=fiit without its key) stops the start
    docs = settings.docs_enabled
    app = FastAPI(
        title="LO-Generator (Mlynček B)",
        version=VERSION,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.state.settings = settings
    app.state.backend = backend or make_backend(settings)
    install_error_handlers(app)
    app.include_router(public)
    app.include_router(v1)
    if not settings.api_keys:
        logger.warning("LOGEN_API_KEYS is empty: the API accepts requests without a key")
    return app


app = create_app()
