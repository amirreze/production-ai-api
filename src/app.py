import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from src.schemas import TelemetryRecord, TriageRequest, TriageResponse
from src.service import (
    MODEL_NAME,
    BlockedInputError,
    UpstreamError,
    UpstreamUnavailableError,
    triage_ticket,
)
from src.telemetry import append_record, get_metrics


app = FastAPI(title="Production Structured AI API", version="1.0.0")


@app.middleware("http")
async def record_telemetry(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    request.state.customer_tier = None
    request.state.prompt_tokens = 0
    request.state.output_tokens = 0
    request.state.total_tokens = 0
    request.state.error = None
    started_at = time.perf_counter()
    status = 500

    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        if status >= 400 and request.state.error is None:
            request.state.error = f"http_{status}"
        return response
    except Exception as error:
        request.state.error = type(error).__name__
        raise
    finally:
        append_record(
            TelemetryRecord(
                request_id=request_id,
                timestamp=datetime.now(timezone.utc),
                endpoint=request.url.path,
                status=status,
                latency_ms=(time.perf_counter() - started_at) * 1000,
                customer_tier=request.state.customer_tier,
                prompt_tokens=request.state.prompt_tokens,
                output_tokens=request.state.output_tokens,
                total_tokens=request.state.total_tokens,
                error=request.state.error,
            )
        )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "model": MODEL_NAME}


@app.post("/v1/triage", response_model=TriageResponse)
async def triage(request: Request, payload: TriageRequest) -> TriageResponse:
    request.state.customer_tier = payload.customer_tier
    if not payload.ticket_text.strip():
        request.state.error = "empty_input"
        raise HTTPException(status_code=400, detail="Ticket text cannot be empty.")

    try:
        result = await run_in_threadpool(
            triage_ticket, payload.ticket_text, payload.customer_tier
        )
    except BlockedInputError as error:
        request.state.error = "blocked_input"
        raise HTTPException(status_code=400, detail=str(error)) from error
    except UpstreamUnavailableError as error:
        request.state.error = "upstream_unavailable"
        raise HTTPException(status_code=503, detail=str(error)) from error
    except UpstreamError as error:
        request.state.error = (
            f"upstream_error_{error.upstream_code}"
            if error.upstream_code is not None
            else "upstream_error"
        )
        raise HTTPException(status_code=502, detail=str(error)) from error

    request.state.prompt_tokens = result.prompt_tokens
    request.state.output_tokens = result.output_tokens
    request.state.total_tokens = result.total_tokens
    return result.triage


@app.get("/v1/metrics")
async def metrics() -> dict[str, int | float]:
    return get_metrics()
