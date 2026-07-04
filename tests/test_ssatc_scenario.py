import datetime
import json
import pathlib

import pytest

from stonesoup.sensor.radar.physics import (
    BearingSectorClutter, EffectiveEarthHorizon, NoClutter,
    TerrainShadowHorizon)
from stonesoup.ssatc import load_scenario, run
from stonesoup.ssatc.loader import SCENARIO_DIR, SITE_SEED_STRIDE, \
    available_scenarios
from stonesoup.types.groundtruth import GroundTruthPath, GroundTruthState
from stonesoup.writer.asterix.primitives import NM_TO_M

T0 = datetime.datetime(2026, 7, 4, 12, 0, 0)
EXPECTED_SITES = 12


@pytest.fixture(scope="module")
def bay_area():
    return load_scenario("bay_area")


@pytest.fixture
def no_terrain_scenario(tmp_path):
    yaml_text = (SCENARIO_DIR / "bay_area.yaml").read_text()
    config_lines = []
    in_terrain = False
    for line in yaml_text.splitlines():
        if line.startswith("terrain:"):
            in_terrain = True
            continue
        if in_terrain and line.startswith(" "):
            continue
        in_terrain = False
        if line.startswith(("sites_file:", "clutter_file:", "rcs_file:")):
            key, value = line.split(":", 1)
            resolved = (SCENARIO_DIR / value.strip()).resolve()
            config_lines.append(f"{key}: {resolved}")
        elif line.startswith("  port:"):
            config_lines.append("  port: 15053")
        else:
            config_lines.append(line)
    path = tmp_path / "no_terrain.yaml"
    path.write_text("\n".join(config_lines) + "\n")
    return load_scenario(path)


def make_snapshot(timestamp, count=3):
    paths = set()
    for i in range(count):
        metadata = {
            "icao24": f"a0{i:04x}", "callsign": f"TST{i:03d}",
            "squawk": f"{2000 + i:04o}"[-4:], "gs_mps": 220.0,
            "track_deg": 45.0, "aircraft_type": "B738",
        }
        state = GroundTruthState(
            [[-122.375 + 0.05 * i], [37.6189 + 0.08 * i], [10668.0]],
            timestamp=timestamp, metadata=metadata)
        paths.add(GroundTruthPath([state], id=metadata["icao24"]))
    return timestamp, paths


class StubReader:
    def __init__(self, snapshots):
        self.snapshots = snapshots

    def groundtruth_paths_gen(self):
        yield from self.snapshots


def test_scenario_is_listed():
    assert "bay_area" in available_scenarios()


def test_twelve_sites_with_unique_sics_and_groups(bay_area):
    assert len(bay_area.stations) == EXPECTED_SITES
    sics = [station.sic for station in bay_area.stations]
    assert sorted(sics) == list(range(1, EXPECTED_SITES + 1))
    for station in bay_area.stations:
        assert station.group == f"239.192.48.{station.sic}"
        assert station.port == 15048


def test_template_merge_and_per_site_override(bay_area):
    by_sic = {station.sic: station for station in bay_area.stations}
    assert by_sic[1].sensor.psr.max_range_m == pytest.approx(60 * NM_TO_M)
    assert by_sic[7].sensor.psr.max_range_m == pytest.approx(55 * NM_TO_M)
    assert by_sic[7].sensor.ssr.max_range_m == pytest.approx(100 * NM_TO_M)
    assert by_sic[8].sensor.psr.max_range_m == pytest.approx(250 * NM_TO_M)


def test_clutter_wired_only_where_mapped(bay_area):
    clutter_map = json.loads(
        (SCENARIO_DIR / "bay_area_clutter.json").read_text())
    for station in bay_area.stations:
        model = station.sensor.psr.clutter_model
        if str(station.sic) in clutter_map:
            assert isinstance(model, BearingSectorClutter)
            assert len(model.sectors) == len(clutter_map[str(station.sic)])
        else:
            assert isinstance(model, NoClutter)


def test_rcs_table_and_seeds(bay_area):
    for station in bay_area.stations:
        assert station.sensor.rcs_table["B738"] == 30.0
        assert station.sensor.seed \
            == bay_area.seed * SITE_SEED_STRIDE + station.sic
    seeds = {station.sensor.seed for station in bay_area.stations}
    assert len(seeds) == EXPECTED_SITES


def test_horizon_model_matches_terrain_availability(bay_area):
    expected = (TerrainShadowHorizon if bay_area.terrain_active
                else EffectiveEarthHorizon)
    for station in bay_area.stations:
        assert isinstance(station.sensor.horizon_model, expected)


def test_no_terrain_falls_back_to_effective_earth(no_terrain_scenario):
    assert not no_terrain_scenario.terrain_active
    for station in no_terrain_scenario.stations:
        assert isinstance(station.sensor.horizon_model,
                          EffectiveEarthHorizon)


def test_runner_with_stub_reader(no_terrain_scenario, tmp_path):
    reader = StubReader([
        make_snapshot(T0),
        make_snapshot(T0 + datetime.timedelta(seconds=5)),
    ])
    pcap_dir = tmp_path / "pcaps"
    stats = run(no_terrain_scenario, scans=2, pcap_dir=pcap_dir,
                reader=reader, log=lambda *_: None)
    assert set(stats) == set(range(1, EXPECTED_SITES + 1))
    assert all(site["scans"] == 2 for site in stats.values())
    assert sum(site["reports"] for site in stats.values()) > 0
    pcaps = sorted(pcap_dir.glob("cat048_sic*.pcap"))
    assert len(pcaps) == EXPECTED_SITES
    assert all(p.stat().st_size >= 24 for p in pcaps)


def test_runner_is_deterministic(tmp_path, no_terrain_scenario):
    def one_run(scenario):
        reader = StubReader([
            make_snapshot(T0),
            make_snapshot(T0 + datetime.timedelta(seconds=5)),
        ])
        return run(scenario, scans=2, reader=reader, log=lambda *_: None)

    yaml_path = pathlib.Path(no_terrain_scenario.base_dir) \
        / "no_terrain.yaml"
    first = one_run(no_terrain_scenario)
    second = one_run(load_scenario(yaml_path))
    assert first == second
