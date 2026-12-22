from app.services.queue_service import TASK_PATH, QueueError, QueueService


class StubQueue:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def enqueue(self, *args, **kwargs):
        if self.fail:
            raise ConnectionError("redis down")
        self.calls.append((args, kwargs))


def test_job_carries_only_the_id_and_a_retry_policy():
    queue = StubQueue()
    QueueService(queue, job_timeout=600, job_retries=3).enqueue_document("abc")
    (args, kwargs), = queue.calls
    assert args == (TASK_PATH, "abc")
    assert kwargs["job_timeout"] == 600
    assert kwargs["retry"].max == 3


def test_no_retry_policy_when_retries_are_disabled():
    queue = StubQueue()
    QueueService(queue, job_timeout=600, job_retries=0).enqueue_document("abc")
    assert queue.calls[0][1]["retry"] is None


def test_redis_failure_becomes_a_queue_error():
    import pytest

    with pytest.raises(QueueError):
        QueueService(StubQueue(fail=True), 600, 3).enqueue_document("abc")