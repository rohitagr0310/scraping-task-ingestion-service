from utility.logging_utils import get_logger
from utility.time_utils import time_operation, wait
import pytest


def test_logger_creates_run_directory(
    tmp_path: pytest.fixture, monkeypatch: pytest.fixture
):
    """Test that get_logger creates the appropriate run directory and log file."""

    # Use a temp logs dir to avoid polluting repo
    log_root = tmp_path / "logs"
    monkeypatch.setenv("PYTEST_TMP_LOG_DIR", str(log_root))

    # Patch get_logger to use temp dir
    def fake_get_logger(
        name: str = __name__,
        log_dir: str = str(log_root),
        level=None,
        run_id: str = "run-123",
    ):
        return get_logger(
            name=name, log_dir=str(log_root), level=level or 20, run_id=run_id
        )

    logger = fake_get_logger(name="test.module", run_id="run-123")
    logger.info("hello")

    # Assert directory and file exist
    run_dir = log_root / "run-123"
    assert run_dir.exists()
    log_file = run_dir / "test.module.log"
    assert log_file.exists()
    assert log_file.stat().st_size > 0


def test_time_operation_sets_positive_duration(monkeypatch):
    # Time a small wait and ensure duration_ms > 0
    with time_operation("unit-op", run_id="run-xyz") as timer:
        wait(0.01)
    assert timer.duration_ms is not None
    assert timer.duration_ms > 0
