import hashlib
import json
import shutil
from pathlib import Path

import pytest

from src.cms_parser import parse_crosswalk_from_html


@pytest.fixture(scope="session")
def baseline_checksum() -> str:
    """Checksum of the canonical JSON generated from the baseline HTML."""
    baseline_html = Path("tests/fixtures/baseline_2027.html")
    parsed = parse_crosswalk_from_html(str(baseline_html))
    normalized = json.dumps(parsed, sort_keys=True).encode()
    return hashlib.sha256(normalized).hexdigest()


def test_cms_crosswalk_regression(baseline_checksum: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Fail the build if the parser output deviates from the baseline checksum."""
    baseline_html = Path("tests/fixtures/baseline_2027.html").resolve()
    monkeypatch.chdir(tmp_path)
    current_html = Path("cms_crosswalk.html")
    shutil.copyfile(baseline_html, current_html)
    assert current_html.is_file(), "Fetch step must produce cms_crosswalk.html first"

    parsed = parse_crosswalk_from_html(str(current_html))
    normalized = json.dumps(parsed, sort_keys=True).encode()
    current_checksum = hashlib.sha256(normalized).hexdigest()

    assert (
        current_checksum == baseline_checksum
    ), f"CMS parser output changed (got {current_checksum}, expected {baseline_checksum})"
