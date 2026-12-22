"""Contract tests: what the services agreed on.

These tests are also used to demonstrate the Jenkins pipeline. To show a FAILED pipeline
(and that nothing is deployed), change one value on purpose, for example remove "FAILED"
from AGREED_STATUSES, commit and push. Put it back to return to a green pipeline.
"""
import importlib

from app.models import DocumentStatus as ApiStatus
from app.services.queue_service import TASK_PATH
from ocr_worker.models import DocumentStatus as WorkerStatus

AGREED_STATUSES = {"UPLOADED", "QUEUED", "PROCESSING", "COMPLETED", "FAILED"}


def test_api_uses_the_agreed_status_words():
    assert {s.value for s in ApiStatus} == AGREED_STATUSES


def test_worker_uses_the_agreed_status_words():
    assert {s.value for s in WorkerStatus} == AGREED_STATUSES


def test_task_path_sent_by_the_api_exists_in_the_worker():
    module_name, function_name = TASK_PATH.rsplit(".", 1)
    assert callable(getattr(importlib.import_module(module_name), function_name))