from datetime import timedelta

import psutil
import pytest

from sweep.terminate import terminate_processes
from tests.factories import make_process

DENIED_PID = 4242
GONE_PID = 4343


def _open(pid: int) -> psutil.Process:
    if pid == DENIED_PID:
        raise psutil.AccessDenied(pid)
    raise psutil.NoSuchProcess(pid)


def test_process_refused_at_opening_is_reported_as_not_stopped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(psutil, "Process", _open)
    targets = [
        make_process(DENIED_PID, "agy", age=timedelta(hours=9)),
        make_process(GONE_PID, "agy"),
    ]

    assert terminate_processes(targets) == [DENIED_PID]
