"""Tests for structured logging middleware."""

import json
import logging

import pytest


class LogCapture(logging.Handler):
    """Simple handler that collects log records for testing."""

    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture()
def log_capture():
    """Attach a capture handler to skvil-kedavra.access logger for the test."""
    logger = logging.getLogger("skvil-kedavra.access")
    handler = LogCapture()
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)


def test_response_has_request_id(client):
    """Every response should include X-Request-ID header."""
    resp = client.get("/health")
    assert resp.status_code == 200
    request_id = resp.headers.get("X-Request-ID")
    assert request_id is not None
    assert len(request_id) == 16


def test_request_ids_are_unique(client):
    """Each request gets a unique request_id."""
    resp1 = client.get("/health")
    resp2 = client.get("/health")
    assert resp1.headers["X-Request-ID"] != resp2.headers["X-Request-ID"]


def test_request_id_on_error(client):
    """Error responses also get X-Request-ID."""
    resp = client.post("/scan", json={})
    assert resp.headers.get("X-Request-ID") is not None


def test_request_id_on_404(client):
    """404 responses also get X-Request-ID."""
    resp = client.get("/nonexistent")
    assert resp.headers.get("X-Request-ID") is not None


def test_log_output_on_success(client, log_capture):
    """Successful request logs JSON with correct fields."""
    resp = client.get("/health")
    assert len(log_capture.records) >= 1
    entry = json.loads(log_capture.records[-1].message)
    assert entry["method"] == "GET"
    assert entry["path"] == "/health"
    assert entry["status"] == 200
    assert entry["latency_ms"] >= 0
    assert entry["request_id"] == resp.headers["X-Request-ID"]


def test_log_output_on_client_error(client, log_capture):
    """4xx response logs at WARNING level."""
    client.post("/scan", json={})
    assert len(log_capture.records) >= 1
    record = log_capture.records[-1]
    assert record.levelno == logging.WARNING
    entry = json.loads(record.message)
    assert entry["status"] >= 400
    assert entry["method"] == "POST"
    assert entry["path"] == "/scan"


def test_log_no_sensitive_data(client, log_capture):
    """Logs should not contain API keys or request bodies."""
    client.post(
        "/scan",
        json={"name": "test"},
        headers={"X-API-Key": "sk_secret_key_value"},
    )
    assert len(log_capture.records) >= 1
    log_text = log_capture.records[-1].message
    assert "sk_secret_key_value" not in log_text
