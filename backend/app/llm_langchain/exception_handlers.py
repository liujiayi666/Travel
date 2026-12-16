import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.agents.errors import get_agent_run_error_metadata
from app.llm_langchain.errors import (
    LangChainInvalidRequestError,
    LangChainNotConfiguredError,
    LangChainProviderError,
    LangChainTimeoutError,
)

logger = logging.getLogger(__name__)


def install_langchain_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(LangChainInvalidRequestError)
    async def invalid_request_handler(
        request: Request,
        exc: LangChainInvalidRequestError,
    ) -> JSONResponse:
        logger.error(
            "Invalid internal LangChain request",
            extra={
                "error_code": "internal_error",
                "path": request.url.path,
            },
            exc_info=exc,
        )
        run_id_fields, run_id_headers = get_agent_run_error_metadata(exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "code": "internal_error",
                "detail": "Internal server error",
                **run_id_fields,
            },
            headers=run_id_headers,
        )

    @app.exception_handler(LangChainTimeoutError)
    async def timeout_handler(
        request: Request,
        exc: LangChainTimeoutError,
    ) -> JSONResponse:
        logger.warning(
            "LangChain request timed out",
            extra={
                "error_code": "llm_timeout",
                "path": request.url.path,
            },
            exc_info=exc,
        )
        run_id_fields, run_id_headers = get_agent_run_error_metadata(exc)
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={
                "code": "llm_timeout",
                "detail": "Language model request timed out",
                **run_id_fields,
            },
            headers=run_id_headers,
        )

    @app.exception_handler(LangChainProviderError)
    async def provider_error_handler(
        request: Request,
        exc: LangChainProviderError,
    ) -> JSONResponse:
        logger.error(
            "LangChain provider request failed",
            extra={
                "error_code": "llm_provider_error",
                "path": request.url.path,
            },
            exc_info=exc,
        )
        run_id_fields, run_id_headers = get_agent_run_error_metadata(exc)
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "code": "llm_provider_error",
                "detail": "Language model request failed",
                **run_id_fields,
            },
            headers=run_id_headers,
        )

    @app.exception_handler(LangChainNotConfiguredError)
    async def not_configured_handler(
        request: Request,
        exc: LangChainNotConfiguredError,
    ) -> JSONResponse:
        logger.error(
            "LangChain runtime is not configured",
            extra={
                "error_code": "llm_not_configured",
                "path": request.url.path,
            },
            exc_info=exc,
        )
        run_id_fields, run_id_headers = get_agent_run_error_metadata(exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "code": "llm_not_configured",
                "detail": "Language model is not configured",
                **run_id_fields,
            },
            headers=run_id_headers,
        )
