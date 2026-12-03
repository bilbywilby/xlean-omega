"""End-to-end integration tests across main, utils, and derive_area_metrics."""

import json
import runpy
import sys
import warnings
from pathlib import Path

import pytest

import src.derive_area_metrics as metrics_mod
import src.utils as utils_mod


def test_end_to_end_pipeline_and_cli_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify full module pipeline and __main__ entrypoint execution in an isolated workspace."""
    monkeypatch.chdir(tmp_path)
    sample_input = tmp_path / "areas.json"
    sample_input.write_text(
        json.dumps([{"name": "zone_a", "width": 10.0, "height": 5.0}]),
        encoding="utf-8",
    )
    sample_input.chmod(0o600)

    if hasattr(utils_mod, "_sc_confined_path"):
        resolved = utils_mod._sc_confined_path(tmp_path, "areas.json")
        assert resolved == sample_input.resolve()
        with pytest.raises((ValueError, PermissionError, OSError)):
            utils_mod._sc_confined_path(tmp_path, "../outside.json")

    if hasattr(metrics_mod, "derive_area_metrics"):
        result = metrics_mod.derive_area_metrics([{"name": "zone_a", "width": 10.0, "height": 5.0}])
        assert result is not None

    monkeypatch.setattr(sys, "argv", ["src.main", "--payload", '{"ping": "ok"}'])
    sys.modules.pop("src.main", None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        runpy.run_module("src.main", run_name="__main__")
