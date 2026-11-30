"""Make project helpers importable without writing into the source checkout."""
from pathlib import Path
import sys


sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


import pytest


@pytest.fixture(autouse=True)
def isolate_synthetic_login_attempts():
    """Each test starts a new synthetic client budget; production limits remain.

    Some modules import a shared client fixture without importing test_api's
    module-local autouse fixture. Do not import app/db during source-only tests.
    A single test's repeated-login security assertions are deliberately intact.
    """
    module=sys.modules.get('app.security')
    if module is not None:module.login_attempts.clear()
    yield
    module=sys.modules.get('app.security')
    if module is not None:module.login_attempts.clear()
