import argparse
import datetime
import pathlib

from stonesoup.reader.adsblol import AdsbLolGroundTruthReader
from stonesoup.sensor.radar.physics import (
    HardMdv, InverseFourthPowerPd, InverseSquarePd, UniformPoissonClutter)
from stonesoup.sensor.radar.psr_ssr import PsrChannel, PsrSsrSensor, \
    SsrChannel
from stonesoup.writer.asterix import Cat048MulticastWriter
from stonesoup.writer.asterix.primitives import NM_TO_M

SAC = 25
MULTICAST_PORT = 15048
MULTICAST_GROUP_PREFIX = "239.192.48."
SFO_LAT = 37.6189
SFO_LON = -122.375
DEFAULT_RADIUS_NM = 150.0
DEFAULT_SEED = 20260704

PD_REFERENCE_FRACTION = 0.8
PSR_REFERENCE_PD = 0.9
MDV_MPS = 15.0
CLUTTER_MEAN_PER_SCAN = 3.0
CLUTTER_MAX_RANGE_NM = 30.0

SITES = [
    {
        "name": "Oakland ASR (NCT)",
        "sic": 1,
        "latitude_deg": 37.7191,
        "longitude_deg": -122.2205,
        "antenna_height_m": 30.0,
        "rotation_period_s": 4.7,
        "psr_max_range_nm": 60.0,
        "ssr_max_range_nm": 100.0,
    },
    {
        "name": "Mill Valley ARSR (Mt Tamalpais)",
        "sic": 2,
        "latitude_deg": 37.9308,
        "longitude_deg": -122.5972,
        "antenna_height_m": 784.0,
        "rotation_period_s": 12.0,
        "psr_max_range_nm": 250.0,
        "ssr_max_range_nm": 250.0,
    },
]


def build_sensor(site, seed):
    psr_max_m = site["psr_max_range_nm"] * NM_TO_M
    ssr_max_m = site["ssr_max_range_nm"] * NM_TO_M
    return PsrSsrSensor(
        latitude_deg=site["latitude_deg"],
        longitude_deg=site["longitude_deg"],
        antenna_height_m=site["antenna_height_m"],
        rotation_period=datetime.timedelta(
            seconds=site["rotation_period_s"]),
        psr=PsrChannel(
            pd_model=InverseFourthPowerPd(
                reference_range_m=PD_REFERENCE_FRACTION * psr_max_m,
                reference_pd=PSR_REFERENCE_PD),
            max_range_m=psr_max_m,
            mdv_model=HardMdv(mdv_mps=MDV_MPS),
            clutter_model=UniformPoissonClutter(
                mean_plots_per_scan=CLUTTER_MEAN_PER_SCAN,
                max_range_m=CLUTTER_MAX_RANGE_NM * NM_TO_M)),
        ssr=SsrChannel(
            pd_model=InverseSquarePd(max_range_m=ssr_max_m),
            max_range_m=ssr_max_m),
        seed=seed + site["sic"])


def build_writer(site, pcap_dir):
    pcap_path = None
    if pcap_dir is not None:
        pcap_dir = pathlib.Path(pcap_dir)
        pcap_dir.mkdir(parents=True, exist_ok=True)
        pcap_path = str(pcap_dir / f"cat048_sic{site['sic']}.pcap")
    return Cat048MulticastWriter(
        sac=SAC, sic=site["sic"],
        group=f"{MULTICAST_GROUP_PREFIX}{site['sic']}",
        port=MULTICAST_PORT, pcap_path=pcap_path)


def run(scans, radius_nm, pcap_dir, seed):
    stations = [(site, build_sensor(site, seed), build_writer(site, pcap_dir))
                for site in SITES]
    for site, _, writer in stations:
        print(f"{site['name']}: SAC/SIC {SAC}/{site['sic']} -> "
              f"{writer.group}:{writer.port}")
    reader = AdsbLolGroundTruthReader(
        center_lat=SFO_LAT, center_lon=SFO_LON, radius_nm=radius_nm)
    completed = 0
    try:
        for timestamp, paths in reader.groundtruth_paths_gen():
            for site, sensor, writer in stations:
                detections = sensor.measure(paths, timestamp=timestamp)
                block = writer.write(detections) if detections else b""
                print(f"  {timestamp:%H:%M:%S} {site['name']}: "
                      f"{len(detections):3d} plots, {len(block):5d} bytes")
            completed += 1
            if scans is not None and completed >= scans:
                break
    finally:
        for _, _, writer in stations:
            writer.close()


def main():
    parser = argparse.ArgumentParser(
        description="Live adsb.lol -> PsrSsrSensor -> ASTERIX Cat 048 "
                    "multicast")
    parser.add_argument("--scans", type=int, default=None)
    parser.add_argument("--radius-nm", type=float, default=DEFAULT_RADIUS_NM)
    parser.add_argument("--pcap-dir", default=None)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    run(args.scans, args.radius_nm, args.pcap_dir, args.seed)


if __name__ == "__main__":
    main()
