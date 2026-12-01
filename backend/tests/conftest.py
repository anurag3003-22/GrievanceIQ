"""Test configuration: always use a disposable SQLite database and force the
deterministic fallback engine so tests are fast, offline, and never touch the
demo database bundled with the project.
"""

import os
import shutil
import tempfile
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="grievanceiq_tests_"))
_DB_PATH = _TMP_DIR / "test.db"

os.environ["DATABASE_URL"] = "sqlite:///" + _DB_PATH.as_posix()
os.environ["GROQ_API_KEY"] = ""
os.environ["GROQ_FALLBACK_MODELS"] = ""


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP_DIR, ignore_errors=True)
