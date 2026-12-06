"""Make the research package (packages/leptowatch/src) importable from the API."""
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
for _p in (REPO_ROOT / "packages" / "leptowatch" / "src", REPO_ROOT / "code" / "leptowatch" / "src"):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# keep the research pipeline's working files inside the repository's data folder
os.environ.setdefault("LW_DATA_ROOT", str(REPO_ROOT / "data" / "pipeline"))
