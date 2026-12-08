"""Find the Poppler command-line tools (pdftotext, pdfinfo) that the WER parsers need.

Looks in this order: the LW_POPPLER_BIN folder, the PATH, then the usual Windows install
places (winget, Chocolatey, Scoop, conda, a zip unpacked under Program Files or the user folder).
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from functools import lru_cache

INSTALL_HELP = """
The WER parser needs Poppler's `pdftotext` and `pdfinfo`, and they were not found.

Install one of these ways, then open a NEW terminal and re-run the same command:
  Windows:  winget install oschwartz10612.Poppler
            (or: choco install poppler   |   conda install -c conda-forge poppler)
            If it still is not found, set the folder that holds pdftotext.exe, e.g.
            set LW_POPPLER_BIN=C:\\path\\to\\poppler\\Library\\bin
  macOS:    brew install poppler
  Linux:    sudo apt-get install -y poppler-utils
Check with:  pdftotext -v
""".strip()


def _windows_candidates(exe):
    roots = [os.environ.get(k, '') for k in ('LOCALAPPDATA', 'ProgramFiles', 'ProgramFiles(x86)',
                                              'ProgramData', 'USERPROFILE', 'CONDA_PREFIX')]
    pats = [
        r'Microsoft\WinGet\Links\{exe}',
        r'Microsoft\WinGet\Packages\*oppler*\**\bin\{exe}',
        r'chocolatey\bin\{exe}',
        r'chocolatey\lib\poppler\**\bin\{exe}',
        r'scoop\shims\{exe}',
        r'poppler*\**\bin\{exe}',
        r'Downloads\poppler*\**\bin\{exe}',
        r'Library\bin\{exe}',
    ]
    for r in filter(None, roots):
        for p in pats:
            yield from glob.glob(os.path.join(r, p.format(exe=exe)), recursive=True)


@lru_cache(maxsize=None)
def tool(name: str) -> str | None:
    """Full path of a Poppler program, or None."""
    exe = name + ('.exe' if sys.platform == 'win32' else '')
    env_bin = os.environ.get('LW_POPPLER_BIN')
    if env_bin and os.path.isfile(os.path.join(env_bin, exe)):
        return os.path.join(env_bin, exe)
    found = shutil.which(name)
    if found:
        return found
    if sys.platform == 'win32':
        for c in _windows_candidates(exe):
            if os.path.isfile(c):
                return c
    return None


def require() -> dict:
    """Exit with install instructions unless both tools exist and run."""
    paths = {n: tool(n) for n in ('pdftotext', 'pdfinfo')}
    if not all(paths.values()):
        raise SystemExit(INSTALL_HELP)
    try:
        subprocess.run([paths['pdftotext'], '-v'], capture_output=True, timeout=30)
    except OSError as e:
        raise SystemExit(f'pdftotext was found at {paths["pdftotext"]} but would not start ({e}).\n\n' + INSTALL_HELP)
    return paths


if __name__ == '__main__':
    print(require())
