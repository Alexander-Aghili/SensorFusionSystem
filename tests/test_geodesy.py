import math

import numpy as np
import pytest

from stonesoup.sensor.radar.physics.geodesy import (
    MEAN_EARTH_RADIUS_M, WGS84_FLATTENING, WGS84_SEMI_MAJOR_M,
    destination_point, enu_to_polar, geodetic_to_ecef, geodetic_to_enu)

WGS84_SEMI_MINOR_M = WGS84_SEMI_MAJOR_M * (1 - WGS84_FLATTENING)
ONE_DEGREE_ARC_M = math.pi / 180 * MEAN_EARTH_RADIUS_M


def test_ecef_at_equator_prime_meridian():
    assert geodetic_to_ecef(0.0, 0.0, 0.0) == pytest.approx(
        [WGS84_SEMI_MAJOR_M, 0.0, 0.0], abs=1e-6)


def test_ecef_at_north_pole():
    assert geodetic_to_ecef(90.0, 0.0, 0.0) == pytest.approx(
        [0.0, 0.0, WGS84_SEMI_MINOR_M], abs=1e-6)


def test_ecef_altitude_is_radial():
    surface = geodetic_to_ecef(0.0, 90.0, 0.0)
    raised = geodetic_to_ecef(0.0, 90.0, 1000.0)
    assert np.linalg.norm(raised - surface) == pytest.approx(1000.0)


def test_enu_of_reference_is_origin():
    assert geodetic_to_enu(37.0, -122.0, 100.0, 37.0, -122.0, 100.0) \
        == pytest.approx([0.0, 0.0, 0.0], abs=1e-9)


def test_enu_small_northward_displacement():
    east, north, up = geodetic_to_enu(
        37.01, -122.0, 0.0, 37.0, -122.0, 0.0)
    assert east == pytest.approx(0.0, abs=1e-6)
    assert north == pytest.approx(0.01 * ONE_DEGREE_ARC_M, rel=0.01)
    assert abs(up) < 1.0


def test_enu_to_polar_cardinal_directions():
    east_az, east_el, east_range = enu_to_polar([1000.0, 0.0, 0.0])
    assert east_az == pytest.approx(math.pi / 2)
    assert east_el == pytest.approx(0.0)
    assert east_range == pytest.approx(1000.0)

    south_az, _, _ = enu_to_polar([0.0, -1000.0, 0.0])
    assert south_az == pytest.approx(math.pi)

    _, up_el, _ = enu_to_polar([0.0, 0.0, 500.0])
    assert up_el == pytest.approx(math.pi / 2)


def test_enu_to_polar_45_degree_elevation():
    _, elevation, slant = enu_to_polar([0.0, 1000.0, 1000.0])
    assert elevation == pytest.approx(math.pi / 4)
    assert slant == pytest.approx(1000.0 * math.sqrt(2))


def test_destination_point_due_north():
    lat, lon = destination_point(37.0, -122.0, 0.0, ONE_DEGREE_ARC_M)
    assert lat == pytest.approx(38.0, abs=1e-6)
    assert lon == pytest.approx(-122.0, abs=1e-6)


def test_destination_point_due_east_longitude_scales_with_latitude():
    lat, lon = destination_point(
        37.0, -122.0, math.pi / 2, ONE_DEGREE_ARC_M)
    assert lat == pytest.approx(37.0, abs=0.05)
    assert lon - (-122.0) == pytest.approx(
        1.0 / math.cos(math.radians(37.0)), rel=0.01)


def test_destination_point_accepts_arrays():
    lats, lons = destination_point(
        37.0, -122.0, 0.0, np.array([1000.0, 2000.0]))
    assert lats.shape == (2,)
    assert lats[1] > lats[0] > 37.0
