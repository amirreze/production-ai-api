# Production Structured AI API

A production-minded SaaS support-ticket triage API built with **FastAPI**, **Pydantic**, and **Google Gemini**. It validates requests and structured model responses, handles upstream failures, and records request-level telemetry for operational metrics.

## Features

- Structured ticket classification with Gemini (`gemini-3.5-flash-lite`)
- Strict Pydantic request and response validation
- Request IDs, upstream error status codes, latency, and token usage telemetry
- Local JSONL telemetry and a live metrics endpoint
- TestClient benchmark runner with rate-limit spacing and Markdown reports

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Returns service status and configured model name. |
| `POST` | `/v1/triage` | Validates and triages a support ticket; returns `X-Request-ID`. |
| `GET` | `/v1/metrics` | Returns summary metrics calculated from recorded telemetry. |

Example request:

```json
{
  "ticket_text": "Our team was charged twice for the annual subscription.",
  "customer_tier": "pro"
}
```

The triage response contains a category, priority, summary, suggested action, and confidence score. Invalid request payloads are rejected with `422`; blank or safety-blocked input returns `400`, and upstream failures return `502` or `503`.

## Telemetry

Each API request is appended as one JSON object per line to `outputs/telemetry.jsonl`. Records include the request ID, endpoint, HTTP status, latency, customer tier, token counts, and error identifier. `GET /v1/metrics` reads this log to calculate request totals, success and error rates, latency percentiles and average, and total tokens. Metrics cover the recorded service history in that file.

## Benchmark results

Results below are from the 10-request run in [`outputs/eval_report.md`](outputs/eval_report.md). The eight valid tickets returned `200`; both invalid payloads were rejected with `422`.

| Metric | Result |
|---|---:|
| Success rate | 80.0% (8/10 requests) |
| Guardrail rejection rate | 100.0% (2/2 invalid requests) |
| p50 latency | 2626.57 ms |
| p95 latency | 3727.63 ms |
| Average latency | 2225.38 ms |
| Total tokens | 1421 |

| Request | Expected | Status | Latency (ms) | Outcome |
|---|---|---:|---:|---|
| duplicate annual subscription charge | valid | 200 | 3856.56 | accepted |
| checkout outage | valid | 200 | 3570.05 | accepted |
| locked out after MFA reset | valid | 200 | 1594.46 | accepted |
| request for audit export | valid | 200 | 3184.19 | accepted |
| intermittent API timeouts | valid | 200 | 1843.17 | accepted |
| invoice tax exemption | valid | 200 | 2874.01 | accepted |
| invitation email not received | valid | 200 | 2379.12 | accepted |
| team role customization | valid | 200 | 2939.18 | accepted |
| too-short ticket text | invalid | 422 | 7.74 | rejected |
| unsupported customer tier | invalid | 422 | 5.34 | rejected |

## Engineering takeaways

- Strict Pydantic validation rejected both malformed benchmark payloads with `422` in **5.34–7.74 ms**, without making an upstream model request.
- Gemini rejected the generated Pydantic schema because its API does not accept `additional_properties` in `response_schema`. The service now removes that unsupported schema keyword before the call and still validates the returned JSON locally with the strict `TriageResponse` model.
- Telemetry records upstream status codes (for example, `upstream_error_400`) to make provider failures easier to diagnose without exposing raw provider messages.

## Setup

From the project folder in PowerShell:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set your Gemini API key in `.env`:

```dotenv
GEMINI_API_KEY=your_key_here
```

Replace `your_key_here` with your key. Keep `.env` private; it is excluded by `.gitignore`.

## Run

Run the benchmark with FastAPI's `TestClient`; it does not require a separate server terminal. The runner spaces valid Gemini requests by five seconds and writes `outputs/results.json` and `outputs/eval_report.md`.

```powershell
.\venv\Scripts\python.exe run_benchmark.py --run
```

To serve the API locally:

```powershell
.\venv\Scripts\python.exe -m uvicorn src.app:app --reload
```

The interactive API documentation is available at `http://127.0.0.1:8000/docs`.
