import json
from pathlib import Path
from typing import Any

from src.schemas import TelemetryRecord


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TELEMETRY_PATH = PROJECT_ROOT / "outputs" / "telemetry.jsonl"


def append_record(record: TelemetryRecord) -> None:
    TELEMETRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TELEMETRY_PATH.open("a", encoding="utf-8") as telemetry_file:
        telemetry_file.write(record.model_dump_json() + "\n")


def _read_records() -> list[TelemetryRecord]:
    if not TELEMETRY_PATH.exists():
        return []

    records: list[TelemetryRecord] = []
    with TELEMETRY_PATH.open("r", encoding="utf-8") as telemetry_file:
        for line in telemetry_file:
            if line.strip():
                records.append(TelemetryRecord.model_validate_json(line))
    return records


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def get_metrics() -> dict[str, Any]:
    records = _read_records()
    total_requests = len(records)
    successful_requests = sum(200 <= record.status < 400 for record in records)
    latencies = [record.latency_ms for record in records]

    success_rate = successful_requests / total_requests if total_requests else 0.0
    return {
        "total_requests": total_requests,
        "success_rate": success_rate,
        "error_rate": 1.0 - success_rate if total_requests else 0.0,
        "p50_latency_ms": _percentile(latencies, 0.50),
        "p95_latency_ms": _percentile(latencies, 0.95),
        "avg_latency_ms": sum(latencies) / len(latencies) if latencies else 0.0,
        "total_tokens": sum(record.total_tokens for record in records),
    }
