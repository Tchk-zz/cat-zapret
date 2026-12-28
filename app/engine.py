"""Executable and runtime files for the two upstream engine generations."""
from pathlib import Path

LEGACY_ENGINE = "winws.exe"
LUA_ENGINE = "winws2.exe"
ENGINE_NAMES = (LUA_ENGINE, LEGACY_ENGINE)
VERSION_MARKER = ".zapret_gui_version"

LUA_RUNTIME_FILES = (
    "bin/cygwin1.dll",
    "lua/blobs.lua",
    "lua/zapret-lib.lua",
    "lua/zapret-antidpi.lua",
    "lua/quic-upgrade.lua",
    "lua/wssize-compensate.lua",
    "lua/wssize-retry.lua",
    "lists/list-google.txt",
    "lists/ipset-exclude.txt",
)


def engine_for_version(version: str) -> str:
    major = version.strip().lstrip("vV").split(".", 1)[0]
    return LUA_ENGINE if major == "2" else LEGACY_ENGINE


def engine_path(directory: Path) -> Path:
    root = Path(directory)
    # A recorded major version disambiguates directories containing both cores
    # (for example after migration from an older, untracked installation).
    for marker in (root / VERSION_MARKER, root / ".service" / "version.txt"):
        try:
            version = marker.read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeError):
            continue
        if version.lstrip("vV").split(".", 1)[0].isdigit():
            return root / "bin" / engine_for_version(version)
    for name in ENGINE_NAMES:
        path = root / "bin" / name
        if path.is_file():
            return path
    return root / "bin" / LEGACY_ENGINE
