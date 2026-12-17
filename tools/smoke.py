"""Offline local HTTP integration smoke test, without ML weights."""
import subprocess
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
raise SystemExit(subprocess.call([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_local_server.py", "-v"], cwd=root))
