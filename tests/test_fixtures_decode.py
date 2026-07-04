import json
import pathlib

import asterix
import pytest

FIXTURE_DIR = pathlib.Path(__file__).parent / "asterix_fixtures"
MANIFEST = json.loads((FIXTURE_DIR / "manifest.json").read_text())


@pytest.mark.parametrize(
    "fixture", MANIFEST, ids=[f["file"] for f in MANIFEST])
def test_fixture_decodes_to_expected_values(fixture):
    raw = (FIXTURE_DIR / fixture["file"]).read_bytes()
    parsed = asterix.parse(raw)
    assert parsed is not None
    assert len(parsed) == len(fixture["decoded"])
    for record, expected in zip(parsed, fixture["decoded"]):
        assert record["category"] == fixture["category"]
        for item, fields in expected.items():
            assert item in record, f"{item} missing from decoded record"
            for field, value in fields.items():
                actual = record[item][field]["val"]
                if isinstance(value, float):
                    assert actual == pytest.approx(value, abs=1e-9), \
                        f"{item}.{field}"
                else:
                    assert actual == value, f"{item}.{field}"


def test_manifest_covers_all_fixture_files():
    on_disk = {p.name for p in FIXTURE_DIR.glob("*.bin")}
    in_manifest = {f["file"] for f in MANIFEST}
    assert on_disk == in_manifest


def test_fixture_counts():
    by_cat = {}
    for f in MANIFEST:
        by_cat.setdefault(f["category"], []).append(f)
    assert len(by_cat[48]) >= 10
    assert len(by_cat[62]) >= 10
