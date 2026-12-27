import argparse
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from src.app import app


PROJECT_ROOT = Path(__file__).resolve().parent
REQUESTS_PATH = PROJECT_ROOT / "data" / "benchmark_requests.json"
RESULTS_PATH = PROJECT_ROOT / "outputs" / "results.json"
REPORT_PATH = PROJECT_ROOT / "outputs" / "eval_report.md"
RATE_LIMIT_DELAY_SECONDS = 5


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def run_benchmark() -> dict[str, Any]:
    benchmark_requests = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    results: dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "health": None,
        "requests": [],
        "metrics": None,
    }
    valid_request_count = 0

    with TestClient(app) as client:
        health_response = client.get("/health")
        results["health"] = {
            "status_code": health_response.status_code,
            "body": health_response.json(),
        }

        for case in benchmark_requests:
            if case["expected_valid"]:
                if valid_request_count:
                    time.sleep(RATE_LIMIT_DELAY_SECONDS)
                valid_request_count += 1

            started_at = time.perf_counter()
            response = client.post("/v1/triage", json=case["payload"])
            latency_ms = (time.perf_counter() - started_at) * 1000
            try:
                body: Any = response.json()
            except ValueError:
                body = response.text
            results["requests"].append(
                {
                    "name": case["name"],
                    "expected_valid": case["expected_valid"],
                    "payload": case["payload"],
                    "status_code": response.status_code,
                    "request_id": response.headers.get("X-Request-ID"),
                    "latency_ms": round(latency_ms, 3),
                    "response": body,
                }
            )

        metrics_response = client.get("/v1/metrics")
        results["metrics"] = {
            "status_code": metrics_response.status_code,
            "body": metrics_response.json(),
        }

    results["finished_at"] = datetime.now(timezone.utc).isoformat()
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    generate_report(results)
    return results


def generate_report(results: dict[str, Any]) -> str:
    requests = results["requests"]
    successful = sum(200 <= item["status_code"] < 300 for item in requests)
    invalid_requests = [item for item in requests if not item["expected_valid"]]
    rejected_invalid = sum(
        400 <= item["status_code"] < 500 for item in invalid_requests
    )
    latencies = [float(item["latency_ms"]) for item in requests]
    success_rate = successful / len(requests) if requests else 0.0
    guardrail_rate = (
        rejected_invalid / len(invalid_requests) if invalid_requests else 0.0
    )
    metrics = results.get("metrics", {}).get("body", {})
    total_tokens = metrics.get("total_tokens", 0)

    lines = [
        "# Benchmark Evaluation Report",
        "",
        f"- **Success Rate:** {success_rate:.1%} ({successful}/{len(requests)})",
        (
            "- **Guardrail Rejection Rate:** "
            f"{guardrail_rate:.1%} ({rejected_invalid}/{len(invalid_requests)} "
            "invalid requests rejected)"
        ),
        f"- **p50 Latency:** {_percentile(latencies, 0.50):.2f} ms",
        f"- **p95 Latency:** {_percentile(latencies, 0.95):.2f} ms",
        (
            f"- **Avg Latency:** "
            f"{statistics.mean(latencies) if latencies else 0.0:.2f} ms"
        ),
        f"- **Total Tokens:** {total_tokens}",
        "",
        "| Request | Expected | Status | Latency (ms) | Outcome |",
        "|---|---|---:|---:|---|",
    ]
    for item in requests:
        expected = "valid" if item["expected_valid"] else "invalid"
        outcome = "accepted" if 200 <= item["status_code"] < 300 else "rejected/error"
        lines.append(
            f"| {item['name']} | {expected} | {item['status_code']} | "
            f"{item['latency_ms']:.2f} | {outcome} |"
        )

    report = "\n".join(lines) + "\n"
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(report, encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run or report the AI API benchmark.")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--run", action="store_true", help="Run all benchmark cases.")
    actions.add_argument(
        "--report", action="store_true", help="Regenerate report from saved results."
    )
    args = parser.parse_args()

    if args.run:
        results = run_benchmark()
        print(
            f"Benchmark complete: {len(results['requests'])} cases. "
            f"Results: {RESULTS_PATH}; report: {REPORT_PATH}"
        )
    else:
        results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        generate_report(results)
        print(f"Report generated: {REPORT_PATH}")


if __name__ == "__main__":
    main()
