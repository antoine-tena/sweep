import io
import json

import pytest

from sweep.cli import main
from sweep.host_status import HostStatus
from sweep.windows_host import parse_host_answer
from sweep.wsl_memory import LinuxMemorySplit, WslMemory, build_wsl_memory, parse_meminfo
from tests.factories import GIB, NOW, FakeMachine

MEMINFO = """MemTotal:       18415252 kB
MemFree:         1000784 kB
MemAvailable:   11959848 kB
Buffers:         2980468 kB
Cached:          6409588 kB
SReclaimable:    1951776 kB
"""
SPLIT = LinuxMemorySplit(6 * GIB, 9 * GIB, 2 * GIB)


def _host(vmmem_bytes: int | None) -> HostStatus:
    return HostStatus(22 * GIB, 1 * GIB, None, "12GB", vmmem_bytes=vmmem_bytes)


def test_meminfo_is_split_into_programs_cache_and_slab() -> None:
    split = parse_meminfo(MEMINFO)

    assert split == LinuxMemorySplit(
        used_bytes=(18415252 - 11959848) * 1024,
        page_cache_bytes=(6409588 + 2980468) * 1024,
        reclaimable_slab_bytes=1951776 * 1024,
    )


@pytest.mark.parametrize(
    "text", ["", "MemTotal: 10 kB\n", MEMINFO.replace("Cached:          6409588", "Cached: x")]
)
def test_incomplete_meminfo_is_rejected(text: str) -> None:
    assert parse_meminfo(text) is None


def test_rest_is_what_the_split_does_not_explain() -> None:
    assert WslMemory(vmmem_bytes=16 * GIB, linux=SPLIT).rest_bytes == -1 * GIB
    assert WslMemory(vmmem_bytes=19 * GIB, linux=SPLIT).rest_bytes == 2 * GIB


def test_no_split_without_vmmem_or_linux() -> None:
    assert build_wsl_memory(_host(None), SPLIT) is None
    assert build_wsl_memory(_host(15 * GIB), None) is None
    assert build_wsl_memory(None, SPLIT) is None


def test_powershell_answer_carries_vmmem_when_valid() -> None:
    base = {"total_kib": 1, "free_kib": 1, "profile": r"Z:\none"}

    with_vmmem = parse_host_answer(json.dumps({**base, "vmmem_bytes": 15 * GIB}))
    absent = parse_host_answer(json.dumps({**base, "vmmem_bytes": None}))

    assert with_vmmem is not None
    assert with_vmmem.vmmem_bytes == 15 * GIB
    assert absent is not None
    assert absent.vmmem_bytes is None


@pytest.mark.parametrize("vmmem_bytes", ["15", -1, 1.5, []])
def test_invalid_vmmem_rejects_the_answer(vmmem_bytes: object) -> None:
    answer = {"total_kib": 1, "free_kib": 1, "profile": r"Z:\none", "vmmem_bytes": vmmem_bytes}

    assert parse_host_answer(json.dumps(answer)) is None


def _run(arguments: list[str], machine: FakeMachine) -> str:
    out = io.StringIO()
    main(arguments, out, machine, clock=lambda: NOW)
    return out.getvalue()


def test_report_shows_the_wsl_line() -> None:
    machine = FakeMachine([], host=_host(19 * GIB), linux_memory=SPLIT)

    report = _run([], machine)

    assert "WSL : vmmem 19,0 Go = programmes 6,0 + cache 9,0 + slab 2,0 (reste +2,0 Go)" in report


def test_report_omits_the_line_without_vmmem() -> None:
    assert "vmmem" not in _run([], FakeMachine([], host=_host(None), linux_memory=SPLIT))


def test_json_report_carries_the_split() -> None:
    machine = FakeMachine([], host=_host(19 * GIB), linux_memory=SPLIT)

    document = json.loads(_run(["--json"], machine))

    assert document["wsl_memory"]["rest_bytes"] == 2 * GIB
    assert json.loads(_run(["--json"], FakeMachine([])))["wsl_memory"] is None
