"""Return freed heap memory to the operating system (Linux/glibc only; a no-op elsewhere)."""
from __future__ import annotations

import asyncio
import ctypes
import gc
import sys
import threading

_lock = threading.Lock()
_libc = None
if sys.platform.startswith("linux"):
    try:
        _libc = ctypes.CDLL("libc.so.6")
    except OSError:
        _libc = None


def trim() -> None:
    from app.config import low_memory
    if _libc is None or not low_memory() or not _lock.acquire(blocking=False):
        return
    try:
        gc.collect()
        _libc.malloc_trim(0)
    except Exception:  # noqa: BLE001
        pass
    finally:
        _lock.release()


def rss_mb() -> float | None:
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        return None
    return None


_sem: asyncio.Semaphore | None = None


def gate():
    """In low-memory mode, an async lock that lets one data request run at a time; otherwise a no-op."""
    global _sem
    from app.config import low_memory
    if not low_memory():
        return _Null()
    if _sem is None:
        _sem = asyncio.Semaphore(1)
    return _sem


class _Null:
    async def __aenter__(self):
        return None

    async def __aexit__(self, *a):
        return False


def configure_low_memory() -> None:
    """Called before the heavy libraries load: one OpenMP thread for LightGBM and at most two malloc arenas.
    Both cut resident memory on small hosts; Render's 0.15 CPU cannot use more threads anyway."""
    import os
    from app.config import low_memory
    if not low_memory():
        return
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    if _libc is not None:
        try:
            _libc.mallopt(-8, int(os.environ.get("MALLOC_ARENA_MAX", "2")))   # M_ARENA_MAX
        except Exception:  # noqa: BLE001
            pass
