#!/usr/bin/env python3
"""Generate derived_area_metrics.json for wiki generator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_BASE: Path = Path("./tmp_onepagers/pa_ra_onepagers")


def mix(filers: List[Dict[str, Any]]) -> Optional[float]:
    w: float = sum(f["share26"] for f in filers)
    return sum(f["share26"] * f["app27"] for f in filers) / w if w > 0 else None


def area_filers(
    filers: List[Dict[str, Any]],
    areas: Dict[str, List[str]],
    area: str,
) -> List[Dict[str, Any]]:
    cs: set[str] = set(areas[area])
    hits: List[Dict[str, Any]] = []
    for f in filers:
        if f.get("app27") is None:
            continue
        fcs = f["counties"]
        if fcs == "ALL" or (isinstance(fcs, list) and set(fcs) & cs):
            hits.append(f)
    return hits


def state_mix(rows: List[Dict[str, Any]], key: str) -> float:
    valid_rows = [r for r in rows if r.get(key) is not None]
    total_weight = sum(r["share26"] for r in valid_rows)
    valid_sum = sum(r["share26"] * r[key] for r in valid_rows)
    return valid_sum / total_weight if total_weight > 0 else 0.0


def build_area_metrics(base_dir: Path = DEFAULT_BASE, write_output: bool = True) -> Dict[str, Any]:
    ds: Dict[str, Any] = json.loads((base_dir / "data/pa_ra_dataset.json").read_text(encoding="utf-8"))

    ind: List[Dict[str, Any]] = ds["individual"]
    raw_2026 = ds.get("individual_2026_only", [])
    ind_2026_only: List[Dict[str, Any]] = (
        list(raw_2026.values()) if isinstance(raw_2026, dict) else raw_2026
    )
    ind_full: List[Dict[str, Any]] = ind + ind_2026_only

    sg: List[Dict[str, Any]] = ds["small_group"]
    areas: Dict[str, List[str]] = ds["areas"]

    county_to_area: Dict[str, str] = {c: a for a, cs in areas.items() for c in cs}
    assert len(county_to_area) == 67, f"Expected 67 counties, got {len(county_to_area)}"

    term: Dict[str, float] = ds.get("terminations_oe2026", {}).get("top20_pct", {})
    metrics: Dict[str, Any] = {}

    for a in sorted(areas, key=int):
        fil = area_filers(ind, areas, a)
        onpennie = [f for f in fil if f.get("on_pennie")]
        thin = [
            c
            for c in areas[a]
            if sum(1 for f in onpennie if f["counties"] == "ALL" or c in f["counties"]) <= 2
        ]
        sgfil = area_filers(sg, areas, a)
        metrics[a] = {
            "counties": areas[a],
            "n_counties": len(areas[a]),
            "individual_filers": fil,
            "n_listed": len(fil),
            "n_on_pennie": len(onpennie),
            "mix_approved": mix(fil),
            "thin_counties": thin,
            "terminations_top20": {c: term[c] for c in areas[a] if c in term},
            "sg_filers": sgfil,
            "sg_mix_approved": mix(sgfil),
        }

    ranked = sorted(metrics, key=lambda a: -(metrics[a]["mix_approved"] or 0))
    for i, a in enumerate(ranked, 1):
        metrics[a]["rank_mix_1_is_highest"] = i

    chk = {
        "ind27": state_mix(ind_full, "app27"),
        "sg27": state_mix(sg, "app27"),
        "ind27req": state_mix(ind_full, "req27"),
        "ind26": state_mix(ind_full, "app26"),
    }
    metrics["_checks"] = chk

    if write_output:
        out = base_dir / "data/derived_area_metrics.json"
        out.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    return metrics


def build_cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compute derived PA area metrics")
    parser.add_argument(
        "--base-dir",
        type=Path,
        default=DEFAULT_BASE,
        help="Base directory containing data/pa_ra_dataset.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute metrics and print summary without writing derived_area_metrics.json",
    )
    return parser


def main() -> None:
    args = build_cli().parse_args()
    res = build_area_metrics(args.base_dir, write_output=not args.dry_run)
    chk_vals = res["_checks"]
    print("CHECKS:", {k: round(v, 2) for k, v in chk_vals.items()})
    print("TARGETS: ind27=15.97  sg27=10.28  ind27req=17.14  ind26=21.5")


if __name__ == "__main__":
    main()
