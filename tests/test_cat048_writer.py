import datetime
import json
import math
import pathlib

import asterix
import pytest

from stonesoup.types.detection import Detection
from stonesoup.writer.asterix import (
    Cat048Report, ReportType, encode_block, report_from_detection)
from stonesoup.writer.asterix.primitives import NM_TO_M

FIXTURE_DIR = pathlib.Path(__file__).parent / "asterix_fixtures"
MANIFEST = [
    fixture
    for fixture in json.loads((FIXTURE_DIR / "manifest.json").read_text())
    if fixture["category"] == 48
]


@pytest.mark.parametrize(
    "fixture", MANIFEST, ids=[f["file"] for f in MANIFEST])
def test_writer_output_is_byte_identical_to_fixture(fixture):
    reports = [Cat048Report(sac=25, **build) for build in fixture["build"]]
    expected = (FIXTURE_DIR / fixture["file"]).read_bytes()
    assert encode_block(reports) == expected


def test_report_from_detection_round_trips_through_decoder():
    timestamp = datetime.datetime(2026, 7, 4, 12, 0, 0, 500000)
    detection = Detection(
        [[math.radians(123.046875)], [54.25 * NM_TO_M]],
        timestamp=timestamp,
        metadata={
            "icao24": "3c660c",
            "callsign": "DLH65A",
            "squawk": "4271",
            "flight_level": 350.0,
        },
    )
    report = report_from_detection(detection, sac=25, sic=7)
    assert report.report_type == ReportType.MODE_S_ROLL_CALL

    decoded, = asterix.parse(encode_block([report]))
    assert decoded["I010"]["SAC"]["val"] == 25
    assert decoded["I010"]["SIC"]["val"] == 7
    assert decoded["I140"]["ToD"]["val"] == pytest.approx(43200.5)
    assert decoded["I020"]["TYP"]["val"] == 5
    assert decoded["I040"]["RHO"]["val"] == pytest.approx(54.25)
    assert decoded["I040"]["THETA"]["val"] == pytest.approx(
        123.046875, abs=360 / 2**16)
    assert decoded["I070"]["Mode3A"]["val"] == "4271"
    assert decoded["I090"]["FL"]["val"] == pytest.approx(350.0)
    assert decoded["I220"]["ACAddr"]["val"] == "3C660C"
    assert decoded["I240"]["TId"]["val"] == "DLH65A  "


def test_report_from_detection_psr_carries_no_ssr_items():
    detection = Detection(
        [[math.radians(45.0)], [20.0 * NM_TO_M]],
        timestamp=datetime.datetime(2026, 7, 4, 6, 30, 0),
        metadata={"report_type": ReportType.PSR, "squawk": "1200"},
    )
    report = report_from_detection(detection, sac=25, sic=3)
    assert report.mode_3a is None
    assert report.flight_level is None
    assert report.aircraft_address is None

    decoded, = asterix.parse(encode_block([report]))
    assert decoded["I020"]["TYP"]["val"] == 1
    assert "I070" not in decoded
    assert "I090" not in decoded


def test_default_report_type_inference():
    base = {
        "state_vector": [[0.0], [1852.0]],
        "timestamp": datetime.datetime(2026, 7, 4),
    }
    ssr = report_from_detection(
        Detection(**base, metadata={"squawk": "2000"}), 25, 1)
    psr = report_from_detection(Detection(**base, metadata={}), 25, 1)
    assert ssr.report_type == ReportType.SSR
    assert psr.report_type == ReportType.PSR
