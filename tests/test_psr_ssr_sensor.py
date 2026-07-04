import datetime
import math

import pytest

from stonesoup.sensor.radar.physics import ConstantPd, HardMdv, \
    UniformPoissonClutter
from stonesoup.sensor.radar.psr_ssr import PsrChannel, PsrSsrSensor, \
    SsrChannel
from stonesoup.types.detection import Clutter, TrueDetection
from stonesoup.types.groundtruth import GroundTruthPath, GroundTruthState
from stonesoup.writer.asterix import ReportType, encode_block, \
    report_from_detection
from stonesoup.writer.asterix.primitives import NM_TO_M

SITE_LAT = 37.0
SITE_LON = -122.0
SITE_ALT = 100.0
T0 = datetime.datetime(2026, 7, 4, 12, 0, 0)
ONE_DEGREE_ARC_M = math.pi / 180 * 6371008.8
LONG_RANGE_M = 250 * NM_TO_M


def make_sensor(**overrides):
    config = {
        "latitude_deg": SITE_LAT,
        "longitude_deg": SITE_LON,
        "antenna_height_m": SITE_ALT,
        "psr": PsrChannel(pd_model=ConstantPd(1.0), max_range_m=LONG_RANGE_M),
        "ssr": SsrChannel(pd_model=ConstantPd(1.0), max_range_m=LONG_RANGE_M),
        "seed": 12345,
    }
    config.update(overrides)
    return PsrSsrSensor(**config)


def make_truth(lat=37.3, lon=SITE_LON, alt_m=10000.0, truth_id="abc123",
               **metadata):
    state = GroundTruthState(
        [[lon], [lat], [alt_m]], timestamp=T0, metadata=metadata)
    return GroundTruthPath([state], id=truth_id)


def mode_s_metadata(**extra):
    metadata = {"icao24": "abc123", "callsign": "UAL123", "squawk": "4271",
                "gs_mps": 200.0, "track_deg": 90.0}
    metadata.update(extra)
    return metadata


def sole(detections):
    assert len(detections) == 1
    return next(iter(detections))


def test_measured_polar_matches_geometry():
    sensor = make_sensor()
    truth = make_truth(lat=SITE_LAT + 0.3, **mode_s_metadata())
    detection = sole(sensor.measure({truth}, noise=False))
    azimuth = float(detection.state_vector[0, 0])
    slant_range = float(detection.state_vector[1, 0])
    azimuth_deg = math.degrees(azimuth)
    assert min(azimuth_deg, 360.0 - azimuth_deg) == pytest.approx(
        0.0, abs=0.05)
    expected_ground = 0.3 * ONE_DEGREE_ARC_M
    expected_slant = math.hypot(expected_ground, 10000.0 - SITE_ALT)
    assert slant_range == pytest.approx(expected_slant, rel=0.01)
    assert detection.metadata["report_type"] \
        == ReportType.MODE_S_ROLL_CALL_PSR


def test_ssr_requires_transponder():
    sensor = make_sensor()
    truth = make_truth(gs_mps=200.0, track_deg=90.0)
    detection = sole(sensor.measure({truth}, noise=False))
    assert detection.metadata["report_type"] == ReportType.PSR
    assert "squawk" not in detection.metadata


def test_mode_c_only_reports_ssr_type():
    sensor = make_sensor()
    truth = make_truth(squawk="1200")
    detection = sole(sensor.measure({truth}, noise=False))
    assert detection.metadata["report_type"] == ReportType.SSR_PSR
    assert detection.metadata["squawk"] == "1200"
    assert detection.metadata.get("icao24") is None


def test_mdv_drops_tangential_target_but_ssr_survives():
    sensor = make_sensor(
        psr=PsrChannel(pd_model=ConstantPd(1.0), max_range_m=LONG_RANGE_M,
                       mdv_model=HardMdv(mdv_mps=25.0)))
    tangential = make_truth(**mode_s_metadata(gs_mps=200.0, track_deg=90.0))
    detection = sole(sensor.measure({tangential}, noise=False))
    assert detection.metadata["report_type"] == ReportType.MODE_S_ROLL_CALL

    radial = make_truth(**mode_s_metadata(gs_mps=200.0, track_deg=180.0))
    detection = sole(sensor.measure({radial}, noise=False))
    assert detection.metadata["report_type"] \
        == ReportType.MODE_S_ROLL_CALL_PSR


def test_horizon_hides_distant_low_target():
    sensor = make_sensor()
    below_horizon = make_truth(lat=SITE_LAT + 3.0, alt_m=100.0,
                               **mode_s_metadata())
    assert sensor.measure({below_horizon}) == set()


def test_cone_of_silence():
    sensor = make_sensor()
    overhead = make_truth(lat=SITE_LAT + 0.001, alt_m=10000.0,
                          **mode_s_metadata())
    assert sensor.measure({overhead}) == set()


def test_range_gate():
    sensor = make_sensor(
        psr=None,
        ssr=SsrChannel(pd_model=ConstantPd(1.0), max_range_m=30 * NM_TO_M))
    outside = make_truth(lat=SITE_LAT + 1.0, **mode_s_metadata())
    assert sensor.measure({outside}) == set()


def test_clutter_plots_flagged_and_bounded():
    sensor = make_sensor(
        psr=PsrChannel(
            pd_model=ConstantPd(1.0), max_range_m=LONG_RANGE_M,
            clutter_model=UniformPoissonClutter(
                mean_plots_per_scan=30.0, max_range_m=50 * NM_TO_M)))
    detections = sensor.measure(set(), timestamp=T0)
    assert detections
    for detection in detections:
        assert isinstance(detection, Clutter)
        assert detection.metadata["report_type"] == ReportType.PSR
        assert detection.metadata["clutter"] is True


def test_detection_probability_statistics():
    sensor = make_sensor(
        psr=None,
        ssr=SsrChannel(pd_model=ConstantPd(0.7), max_range_m=LONG_RANGE_M))
    truth = make_truth(**mode_s_metadata())
    hits = sum(bool(sensor.measure({truth})) for _ in range(2000))
    assert hits / 2000 == pytest.approx(0.7, abs=0.05)


def test_scan_time_stamping():
    east = make_truth(lat=SITE_LAT, lon=SITE_LON + 0.5, **mode_s_metadata())
    stamped = sole(make_sensor().measure({east}, noise=False))
    offset = (stamped.timestamp - T0).total_seconds()
    period = 12.0
    assert offset == pytest.approx(period / 4, abs=0.1)

    unstamped = sole(make_sensor(stamp_scan_time=False).measure(
        {east}, noise=False))
    assert unstamped.timestamp == T0


def test_flight_level_quantization():
    mode_c = sole(make_sensor().measure(
        {make_truth(alt_m=3000.0, squawk="1200")}, noise=False))
    assert mode_c.metadata["flight_level"] == round(3000.0 / 30.48)

    mode_s = sole(make_sensor().measure(
        {make_truth(alt_m=3000.0, **mode_s_metadata())}, noise=False))
    assert mode_s.metadata["flight_level"] \
        == round(3000.0 / 30.48 / 0.25) * 0.25


def test_tisb_pseudo_address_is_not_mode_s():
    truth = make_truth(icao24="~2b18cc", squawk="3421", gs_mps=100.0,
                       track_deg=0.0)
    detection = sole(make_sensor().measure({truth}, noise=False))
    assert detection.metadata["report_type"] == ReportType.SSR_PSR
    assert detection.metadata["icao24"] is None
    report = report_from_detection(detection, 25, 1)
    assert report.aircraft_address is None
    assert report.mode_3a == "3421"
    encode_block([report])


def test_invalid_squawk_dropped():
    truth = make_truth(squawk="8X21")
    detection = sole(make_sensor().measure({truth}, noise=False))
    assert detection.metadata["squawk"] is None


def test_callsign_sanitized_to_ia5():
    detection = sole(make_sensor().measure(
        {make_truth(**mode_s_metadata(callsign="ua-l123?"))}, noise=False))
    assert detection.metadata["callsign"] == "UAL123"


def test_same_seed_produces_identical_cat048_bytes():
    def run(seed):
        sensor = make_sensor(
            seed=seed,
            psr=PsrChannel(
                pd_model=ConstantPd(0.8), max_range_m=LONG_RANGE_M,
                clutter_model=UniformPoissonClutter(
                    mean_plots_per_scan=5.0, max_range_m=50 * NM_TO_M)))
        truths = {
            make_truth(lat=SITE_LAT + 0.2 + 0.05 * i,
                       truth_id=f"ac{i:04x}",
                       **mode_s_metadata(icao24=f"ac{i:04x}"))
            for i in range(8)
        }
        detections = sensor.measure(truths)
        reports = sorted(
            (report_from_detection(d, 25, 1) for d in detections),
            key=lambda r: (r.time_of_day, r.azimuth_deg, r.range_nm))
        return encode_block(reports)

    assert run(7) == run(7)
    assert run(7) != run(8)


def test_detections_are_true_detections_with_truth_link():
    truth = make_truth(**mode_s_metadata())
    detection = sole(make_sensor().measure({truth}))
    assert isinstance(detection, TrueDetection)
    assert detection.groundtruth_path is truth
    assert detection.metadata["truth_id"] == "abc123"
