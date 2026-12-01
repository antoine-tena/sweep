"""Rendu d'un passage : texte pour un humain, JSON stable pour un script ([MACHINE-OUTPUT])."""

import json

from sweep.candidate import Candidate
from sweep.memory_status import MemoryStatus
from sweep.scan_result import ScanResult
from sweep.sizes import BYTES_PER_GIB, format_size
from sweep.wsl_memory import WslMemory

LABEL_WIDTH = 70
JSON_INDENT = 2
NOTHING_FOUND = "Rien à tuer : aucun reste détecté."
CERTAIN_TITLE = "Sûrs, arrêtés par `sweep --kill` :"
UNCERTAIN_TITLE = (
    "À vérifier, peut-être encore utilisés (arrêter un seul : `sweep --kill --pid N`) :"
)


def render_text(result: ScanResult) -> str:
    lines = [_memory_line(result.memory)]
    if result.host is not None:
        lines.append(
            f"Windows : {format_size(result.host.available_bytes)} libres sur "
            f"{format_size(result.host.total_bytes)}"
        )
    if result.wsl_memory is not None:
        lines.append(_wsl_memory_line(result.wsl_memory))
    if not result.candidates:
        lines += ["", NOTHING_FOUND]
    if result.certain:
        lines += ["", CERTAIN_TITLE, *_candidate_lines(result.certain)]
        lines.append(f"  Total récupérable : environ {format_size(result.reclaimable_bytes)}.")
    if result.uncertain:
        lines += ["", UNCERTAIN_TITLE, *_candidate_lines(result.uncertain)]
    lines += ["", "Plus gros process :"]
    lines += [
        f"  {format_size(process.rss_bytes):>8}  pid {process.pid:<8} "
        f"{_shorten(process.command_text)}"
        for process in result.heaviest
    ]
    if result.advice:
        lines += ["", "Conseils :", *(f"  - {advice}" for advice in result.advice)]
    return "\n".join(lines) + "\n"


def render_json(result: ScanResult) -> str:
    document = {
        "platform": str(result.platform),
        "memory": vars(result.memory),
        "host": vars(result.host) if result.host is not None else None,
        "wsl_memory": _wsl_memory_document(result.wsl_memory),
        "candidates": [vars(candidate) for candidate in result.candidates],
        "reclaimable_bytes": result.reclaimable_bytes,
        "advice": list(result.advice),
    }
    return json.dumps(document, ensure_ascii=False, indent=JSON_INDENT) + "\n"


def _candidate_lines(candidates: tuple[Candidate, ...]) -> list[str]:
    lines = []
    for candidate in candidates:
        lines.append(
            f"  {format_size(candidate.rss_bytes):>8}  pid {candidate.main_pid:<8} "
            f"{candidate.reason}"
        )
        lines.append(f"            {_shorten(candidate.label)}")
    return lines


def _memory_line(memory: MemoryStatus) -> str:
    return (
        f"RAM : {format_size(memory.available_bytes)} libres sur "
        f"{format_size(memory.total_bytes)} · swap : {format_size(memory.swap_used_bytes)} "
        f"sur {format_size(memory.swap_total_bytes)} ({memory.swap_percent:.0f} %)"
    )


def _wsl_memory_line(wsl: WslMemory) -> str:
    """`WSL : vmmem 15,0 Go = programmes 6,2 + cache 9,0 + slab 1,9 (reste -1,0 Go)`."""
    rest = wsl.rest_bytes
    sign = "+" if rest >= 0 else "-"
    return (
        f"WSL : vmmem {format_size(wsl.vmmem_bytes)} = "
        f"programmes {_gib(wsl.linux.used_bytes)} + cache {_gib(wsl.linux.page_cache_bytes)} "
        f"+ slab {_gib(wsl.linux.reclaimable_slab_bytes)} (reste {sign}{_gib(abs(rest))} Go)"
    )


def _wsl_memory_document(wsl: WslMemory | None) -> dict[str, int] | None:
    if wsl is None:
        return None
    return {
        "vmmem_bytes": wsl.vmmem_bytes,
        "linux_used_bytes": wsl.linux.used_bytes,
        "page_cache_bytes": wsl.linux.page_cache_bytes,
        "reclaimable_slab_bytes": wsl.linux.reclaimable_slab_bytes,
        "rest_bytes": wsl.rest_bytes,
    }


def _gib(size_bytes: int) -> str:
    return f"{size_bytes / BYTES_PER_GIB:.1f}".replace(".", ",")


def _shorten(text: str) -> str:
    return text if len(text) <= LABEL_WIDTH else text[: LABEL_WIDTH - 1] + "…"
