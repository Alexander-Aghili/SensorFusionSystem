import math

import numpy as np
import pytest

from stonesoup.sensor.radar.physics import (
    BearingSectorClutter, ClutterSector, ConstantPd, EffectiveEarthHorizon,
    ElevationGrid, HardMdv, InverseFourthPowerPd, InverseSquarePd, NoClutter,
    NoMdv, TargetGeometry, TerrainShadowHorizon, UniformPoissonClutter)

NM_TO_M = 1852.0


def geometry(slant_range_m, azimuth_deg=0.0, altitude_m=0.0,
             ground_range_m=None, elevation_rad=0.0, radial_speed=None):
    return TargetGeometry(
        azimuth_rad=math.radians(azimuth_deg),
        elevation_rad=elevation_rad,
        slant_range_m=slant_range_m,
        ground_range_m=(ground_range_m if ground_range_m is not None
                        else slant_range_m),
        target_altitude_m=altitude_m,
        radial_speed_mps=radial_speed)


class TestEffectiveEarthHorizon:
    def test_horizon_range_matches_analytic_formula(self):
        horizon = EffectiveEarthHorizon(antenna_height_m=30.0)
        expected = (math.sqrt(2 * horizon.effective_radius_m * 30.0)
                    + math.sqrt(2 * horizon.effective_radius_m * 10000.0))
        assert horizon.horizon_range_m(10000.0) == pytest.approx(expected)

    def test_high_target_visible_low_target_hidden(self):
        horizon = EffectiveEarthHorizon(antenna_height_m=30.0)
        assert horizon.visible(geometry(400_000.0, altitude_m=10000.0))
        assert not horizon.visible(geometry(440_000.0, altitude_m=10000.0))
        assert not horizon.visible(geometry(100_000.0, altitude_m=0.0))

    def test_larger_k_factor_extends_horizon(self):
        near = EffectiveEarthHorizon(antenna_height_m=30.0, k_factor=1.0)
        far = EffectiveEarthHorizon(antenna_height_m=30.0, k_factor=4 / 3)
        assert far.horizon_range_m(0.0) > near.horizon_range_m(0.0)


@pytest.fixture(scope="module")
def ridge_horizon():
    lats = np.arange(36.0, 38.001, 0.01)
    lons = np.arange(-123.0, -120.999, 0.01)
    elevations = np.zeros((len(lats), len(lons)))
    ridge = (lats >= 37.15) & (lats <= 37.25)
    elevations[ridge, :] = 2000.0
    grid = ElevationGrid(lats, lons, elevations)
    return TerrainShadowHorizon(
        site_latitude_deg=37.0, site_longitude_deg=-122.0,
        antenna_height_m=10.0, elevation_grid=grid,
        azimuth_sectors=360, range_step_m=1000.0, max_range_m=100_000.0)


class TestTerrainShadowHorizon:
    def test_ridge_shadows_low_northern_target(self, ridge_horizon):
        assert not ridge_horizon.visible(
            geometry(40_000.0, azimuth_deg=0.0, altitude_m=1000.0))

    def test_high_target_clears_ridge(self, ridge_horizon):
        assert ridge_horizon.visible(
            geometry(40_000.0, azimuth_deg=0.0, altitude_m=6000.0))

    def test_unshadowed_azimuth_sees_low_target(self, ridge_horizon):
        assert ridge_horizon.visible(
            geometry(40_000.0, azimuth_deg=90.0, altitude_m=1000.0))


class TestPdModels:
    def test_constant(self):
        assert ConstantPd(0.85).probability(geometry(1.0)) == 0.85

    def test_inverse_fourth_power_at_reference(self):
        model = InverseFourthPowerPd(
            reference_range_m=100_000.0, reference_pd=0.9)
        assert model.probability(geometry(100_000.0)) == pytest.approx(0.9)

    def test_inverse_fourth_power_monotonic_in_range(self):
        model = InverseFourthPowerPd(
            reference_range_m=100_000.0, reference_pd=0.9)
        near = model.probability(geometry(50_000.0))
        far = model.probability(geometry(200_000.0))
        assert near > 0.9 > far
        assert far == pytest.approx(0.9 ** 16)

    def test_inverse_fourth_power_rcs_scaling(self):
        model = InverseFourthPowerPd(
            reference_range_m=100_000.0, reference_pd=0.9,
            reference_rcs_m2=10.0)
        big = model.probability(geometry(150_000.0), rcs_m2=100.0)
        small = model.probability(geometry(150_000.0), rcs_m2=1.0)
        assert big > small

    def test_inverse_square_plateau_and_cliff(self):
        model = InverseSquarePd(max_range_m=100_000.0, plateau_pd=0.99)
        assert model.probability(geometry(50_000.0)) \
            == pytest.approx(0.99, abs=1e-3)
        assert model.probability(geometry(100_000.0)) \
            == pytest.approx(0.99 / 2)
        assert model.probability(geometry(150_000.0)) < 0.01


class TestClutter:
    def test_no_clutter(self):
        assert NoClutter().false_plots(np.random.default_rng(0)) == []

    def test_uniform_poisson_bounds_and_rate(self):
        model = UniformPoissonClutter(
            mean_plots_per_scan=20.0, max_range_m=50_000.0,
            min_range_m=5_000.0)
        rng = np.random.default_rng(1)
        counts = []
        for _ in range(200):
            plots = model.false_plots(rng)
            counts.append(len(plots))
            for slant_range, azimuth in plots:
                assert 5_000.0 <= slant_range <= 50_000.0
                assert 0.0 <= azimuth < 2 * math.pi
        assert np.mean(counts) == pytest.approx(20.0, rel=0.1)

    def test_bearing_sector_wraparound(self):
        model = BearingSectorClutter([ClutterSector(
            azimuth_start_deg=350.0, azimuth_end_deg=10.0,
            min_range_m=1_000.0, max_range_m=2_000.0,
            mean_plots_per_scan=100.0)])
        rng = np.random.default_rng(2)
        for slant_range, azimuth in model.false_plots(rng):
            azimuth_deg = math.degrees(azimuth)
            assert azimuth_deg >= 350.0 or azimuth_deg < 10.0
            assert 1_000.0 <= slant_range <= 2_000.0

    def test_sector_full_circle_when_start_equals_end(self):
        sector = ClutterSector(0.0, 0.0, 0.0, 1.0, 1.0)
        assert sector.width_deg == 360.0


class TestMdv:
    def test_no_mdv_always_detectable(self):
        assert NoMdv().detection_factor(0.0) == 1.0

    def test_hard_mdv_blind_below_threshold(self):
        model = HardMdv(mdv_mps=25.0)
        assert model.detection_factor(10.0) == 0.0
        assert model.detection_factor(-10.0) == 0.0
        assert model.detection_factor(30.0) == 1.0
        assert model.detection_factor(None) == 1.0

    def test_residual_blind_factor(self):
        model = HardMdv(mdv_mps=25.0, blind_detection_factor=0.3)
        assert model.detection_factor(5.0) == 0.3
