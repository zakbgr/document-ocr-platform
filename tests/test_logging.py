import importlib
import json
import logging

import pytest


@pytest.mark.parametrize("module", ["app.logging_config", "ocr_worker.logging_config"])
def test_log_lines_are_json(module):
    formatter = importlib.import_module(module).JsonFormatter()
    record = logging.LogRecord("demo", logging.WARNING, __file__, 1, "hello %s", ("world",), None)
    record.document_id = "abc"
    data = json.loads(formatter.format(record))
    assert data["level"] == "WARNING"
    assert data["message"] == "hello world"
    assert data["document_id"] == "abc"
    assert "time" in data


@pytest.mark.parametrize("module", ["app.logging_config", "ocr_worker.logging_config"])
def test_exceptions_are_included(module):
    formatter = importlib.import_module(module).JsonFormatter()
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = logging.LogRecord("demo", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    assert "ValueError: boom" in json.loads(formatter.format(record))["exception"]