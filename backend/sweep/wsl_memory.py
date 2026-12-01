"""Pourquoi `vmmemWSL` pèse plus que les programmes : le cache de Linux gonfle la VM."""

from dataclasses import dataclass

from sweep.host_status import HostStatus

BYTES_PER_KIB = 1024
MEMINFO_KEYS = ("MemTotal", "MemAvailable", "Cached", "Buffers", "SReclaimable")


@dataclass(frozen=True)
class LinuxMemorySplit:
    """Ce que Linux dit de sa mémoire, en octets (`/proc/meminfo`)."""

    used_bytes: int
    page_cache_bytes: int
    reclaimable_slab_bytes: int


@dataclass(frozen=True)
class WslMemory:
    """La mémoire que Windows prête à la VM (`vmmemWSL`), et ce que Linux en fait."""

    vmmem_bytes: int
    linux: LinuxMemorySplit

    @property
    def rest_bytes(self) -> int:

        linux = self.linux
        counted = linux.used_bytes + linux.page_cache_bytes + linux.reclaimable_slab_bytes
        return self.vmmem_bytes - counted


def parse_meminfo(text: str) -> LinuxMemorySplit | None:
    """Valide `/proc/meminfo` ([VALIDATE-AT-BOUNDARIES]) : None si une clé manque."""
    values_kib: dict[str, int] = {}
    for line in text.splitlines():
        name, separator, rest = line.partition(":")
        fields = rest.split()
        if name in MEMINFO_KEYS and separator and fields and fields[0].isdigit():
            values_kib[name] = int(fields[0])
    if len(values_kib) != len(MEMINFO_KEYS):
        return None
    return LinuxMemorySplit(
        used_bytes=max(values_kib["MemTotal"] - values_kib["MemAvailable"], 0) * BYTES_PER_KIB,
        page_cache_bytes=(values_kib["Cached"] + values_kib["Buffers"]) * BYTES_PER_KIB,
        reclaimable_slab_bytes=values_kib["SReclaimable"] * BYTES_PER_KIB,
    )


def build_wsl_memory(host: HostStatus | None, linux: LinuxMemorySplit | None) -> WslMemory | None:
    """None si Windows ne donne pas le poids de `vmmemWSL` ou si Linux ne répond pas."""
    if host is None or host.vmmem_bytes is None or linux is None:
        return None
    return WslMemory(vmmem_bytes=host.vmmem_bytes, linux=linux)
