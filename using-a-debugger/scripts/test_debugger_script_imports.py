"""Every shipped script must import on the oldest supported Python, 3.9.

3.9.6 is the stock macOS ``python3``. CI runs this suite on 3.9, where an
annotation or alias evaluated at run time with a newer form raises on import.
"""

import importlib
import importlib.util
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parent
_MODULE_ROOT = _SCRIPTS / "dbgsession"
_SHIPPED = sorted(
    path for path in _SCRIPTS.rglob("*.py") if not path.name.startswith(("test_", "conftest"))
)


@pytest.mark.parametrize("path", _SHIPPED, ids=lambda path: path.relative_to(_SCRIPTS).as_posix())
def test_shipped_script_imports(path, monkeypatch):
    monkeypatch.syspath_prepend(str(_MODULE_ROOT))
    if "-" in path.stem or path.name == "__init__.py":
        spec = importlib.util.spec_from_file_location("shipped_script", path)
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
    else:
        importlib.import_module(".".join(path.relative_to(_MODULE_ROOT).with_suffix("").parts))
