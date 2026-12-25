"""Assemble the self-contained runtime shipped inside the Tauri NSIS bundle.

Produces `src-tauri/resources/`:
  python/   portable CPython runtime + the backend's site-packages (yt-dlp, uvicorn, ...)
  bin/      ffmpeg.exe (static build, no DLLs)
  backend/  the FastAPI backend source (app/, requirements.txt)

The bundled Python is NOT a venv (a venv is a machine-specific stub that only
works next to its base install). Instead we ship a faithful copy of the base
CPython install (its stdlib `Lib/` + interpreter DLLs) plus the venv's
site-packages, so `python.exe -m uvicorn` runs on a clean PC with no Python
installed. The Tauri sidecar sets PYTHONHOME to this dir, which makes CPython
use `Lib/` here as its stdlib and `Lib/site-packages` for third-party packages.
yt-dlp stays pip-updatable in place because pip + site-packages travel with it
(and the NSIS install is user-writable).

Idempotent: each target dir is wiped before it is repopulated.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # repo root
RES = ROOT / "src-tauri"                            # resources live next to tauri.conf.json
VENV = ROOT / "backend" / "venv"
RES_DIRS = ("python", "backend", "bin")             # what tauri.conf.json bundle.resources lists

# Python stdlib pieces that are dev-only / bloat; safe to drop for a runtime.
LIB_SKIP_DIRS = {
    "test", "idlelib", "lib2to3", "tkinter", "turtledemo",
    "ensurepip", "unittest", "pydoc_data", "tcl", "tk",
}


def _base_python_dir() -> Path:
    """Locate the base CPython install from the venv's pyvenv.cfg."""
    cfg = VENV / "pyvenv.cfg"
    text = cfg.read_text(encoding="utf-8")
    m = re.search(r"^executable\s*=\s*(.+)$", text, re.MULTILINE)
    if m:
        exe = Path(m.group(1).strip())
        if exe.exists():
            return exe.parent
    # Fallback: `python` on PATH is the base interpreter when running the venv.
    raise SystemExit(
        f"Cannot find base Python install (looked in {cfg}). "
        "Run this with the venv present, or edit _base_python_dir()."
    )


def _copy_runtime(base: Path, dst: Path) -> None:
    print(f"[runtime] base CPython: {base}")
    dst.mkdir(parents=True, exist_ok=True)

    # Interpreter + its core DLLs (python3.dll, python3NN.dll, VC runtime).
    for name in ("python.exe", "pythonw.exe"):
        src = base / name
        if src.exists():
            shutil.copy2(src, dst / name)
    for p in base.glob("python3*.dll"):
        shutil.copy2(p, dst / p.name)
    for name in ("vcruntime140.dll", "vcruntime140_1.dll"):
        src = base / name
        if src.exists():
            shutil.copy2(src, dst / name)

    # C extension modules (_socket, _ssl, libcrypto/libssl, ...).
    dlls_dir = base / "DLLs"
    if dlls_dir.exists():
        shutil.copytree(dlls_dir, dst / "DLLs", dirs_exist_ok=True)

    # Standard library. A real CPython install keeps it in <base>/Lib; MSYS2
    # keeps it in <parent>/lib/pythonX.Y. Handle both, then place it in dst/Lib
    # (the layout a portable CPython copy uses, resolved via PYTHONHOME).
    lib_src = base / "Lib"
    if not lib_src.exists():
        lib_src = base.parent / "lib" / "python3.12"
    lib_dst = dst / "Lib"
    lib_dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for item in lib_src.iterdir():
        if item.name in LIB_SKIP_DIRS or item.name.endswith(".pyc"):
            continue
        target = lib_dst / item.name
        if item.name == "site-packages":
            continue  # supplied from the venv below
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)
        copied += 1
    print(f"[runtime] copied {copied} stdlib entries to Lib/")

    # Overlay the venv's site-packages onto the portable runtime.
    sp = lib_dst / "site-packages"
    if sp.exists():
        shutil.rmtree(sp)
    shutil.copytree(VENV / "Lib" / "site-packages", sp)
    # Drop test/tooling packages that are not needed at runtime.
    for item in sp.iterdir():
        if item.name in {"pytest", "pygments", "pip"} or item.name.startswith("_pytest"):
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
    print(f"[runtime] site-packages -> {sp}")

    # Drop __pycache__ / .pyc to save space (regenerated on import).
    for pyc in list(dst.rglob("__pycache__")):
        shutil.rmtree(pyc, ignore_errors=True)
    for pyc in dst.rglob("*.pyc"):
        pyc.unlink(missing_ok=True)

    # Also clean __pycache__ / .pyc from backend source to avoid stale bytecode
    backend_dst = dst / "backend"
    if backend_dst.exists():
        for pyc in list(backend_dst.rglob("__pycache__")):
            shutil.rmtree(pyc, ignore_errors=True)
        for pyc in backend_dst.rglob("*.pyc"):
            pyc.unlink(missing_ok=True)


def _copy_backend(dst: Path) -> None:
    print("[backend] copying app source")
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "backend" / "app", dst / "app", dirs_exist_ok=True)
    shutil.copy2(ROOT / "backend" / "requirements.txt", dst / "requirements.txt")


def _copy_ffmpeg(dst: Path) -> None:
    print("[ffmpeg] locating ffmpeg")
    exe = shutil.which("ffmpeg") or str(Path("C:/ffmpeg/bin/ffmpeg.exe"))
    p = Path(exe)
    if not p.exists():
        raise SystemExit(f"ffmpeg not found ({exe}); set it on PATH or install to C:\\ffmpeg\\bin")
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, dst / "ffmpeg.exe")
    # ffprobe is NOT used by the backend; ship only ffmpeg to stay lean.


def main() -> None:
    # Wipe only the generated resource subdirs (never the whole src-tauri).
    for name in RES_DIRS:
        d = RES / name
        if d.exists():
            shutil.rmtree(d)
    print(f"[build] resources -> {RES}")

    _copy_runtime(_base_python_dir(), RES / "python")
    _copy_backend(RES / "backend")
    _copy_ffmpeg(RES / "bin")

    size = sum(f.stat().st_size for f in RES.rglob("*") if f.is_file())
    print(f"[done] {RES}  ({size / 1e6:.0f} MB total)")


if __name__ == "__main__":
    main()
