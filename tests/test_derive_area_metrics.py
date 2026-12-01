import json
from pathlib import Path

from src.derive_area_metrics import build_area_metrics


def test_build_area_metrics_67_counties(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    counties = [f"County{i}" for i in range(1, 68)]
    dataset = {
        "areas": {"1": counties[:34], "2": counties[34:]},
        "individual": [
            {"share26": 0.5, "app27": 12.0, "req27": 14.0, "app26": 15.0, "counties": "ALL", "on_pennie": True},
            {"share26": 0.5, "app27": 18.0, "req27": 20.0, "app26": 22.0, "counties": [counties[0]], "on_pennie": False},
        ],
        "individual_2026_only": {"x": {"share26": 0.2, "app27": 10.0, "req27": 11.0, "app26": 12.0, "counties": []}},
        "small_group": [{"share26": 1.0, "app27": 9.0, "req27": 10.0, "app26": 11.0, "counties": "ALL"}],
        "terminations_oe2026": {"top20_pct": {counties[0]: 5.5}},
    }
    (data_dir / "pa_ra_dataset.json").write_text(json.dumps(dataset), encoding="utf-8")
    out = build_area_metrics(tmp_path, write_output=True)
    assert (data_dir / "derived_area_metrics.json").is_file()
    assert out["1"]["n_counties"] == 34
    assert out["2"]["n_counties"] == 33
    assert "_checks" in out
