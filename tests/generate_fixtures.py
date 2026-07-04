import json
import pathlib
import struct

FIXTURE_DIR = pathlib.Path(__file__).parent / "asterix_fixtures"

SAC = 25
SDPS_SIC = 100

TOD_COUNTS_PER_S = 128
RHO_COUNTS_PER_NM = 256
THETA_COUNTS_PER_REV = 65536
DEG_PER_REV = 360
FL_COUNTS_PER_FL = 4
FEET_PER_FL = 100
WGS84_COUNTS_PER_DEG = 2**25 / 180
CARTESIAN_LSB_M = 0.5
VELOCITY_LSB_MPS = 0.25
ROCD_LSB_FPM = 6.25


def u8(value):
    return struct.pack(">B", value)


def u16(value):
    return struct.pack(">H", value)


def u24(value):
    return struct.pack(">I", value)[1:]


def s16(value):
    return struct.pack(">H", value & 0xFFFF)


def s24(value):
    return struct.pack(">I", value & 0xFFFFFF)[1:]


def s32(value):
    return struct.pack(">I", value & 0xFFFFFFFF)


def fspec(frns):
    n_octets = (max(frns) + 6) // 7
    octets = bytearray(n_octets)
    for frn in frns:
        octet_index = (frn - 1) // 7
        bit = 7 - ((frn - 1) % 7)
        octets[octet_index] |= 1 << bit
    for i in range(n_octets - 1):
        octets[i] |= 1
    return bytes(octets)


def data_block(category, records):
    body = b"".join(records)
    return u8(category) + u16(3 + len(body)) + body


def ia5_pack(callsign):
    padded = f"{callsign:<8}"[:8]
    packed = 0
    for char in padded:
        if "A" <= char <= "Z":
            code = ord(char) - 64
        elif "0" <= char <= "9":
            code = ord(char)
        elif char == " ":
            code = 0x20
        else:
            raise ValueError(f"character {char!r} not encodable")
        packed = (packed << 6) | code
    return packed.to_bytes(6, "big"), padded


def tod_counts(seconds):
    return round(seconds * TOD_COUNTS_PER_S)


def encode_cat048_record(b):
    frns = [1, 2, 3, 4]
    items = []

    items.append(u8(SAC) + u8(b["sic"]))

    tod = tod_counts(b["time_of_day"])
    items.append(u24(tod))

    descriptor = (
        (b["report_type"] << 5)
        | (b.get("simulated", False) << 4)
        | (b.get("spi", False) << 2)
        | (b.get("fixed_transponder", False) << 1)
    )
    items.append(u8(descriptor))

    rho = round(b["range_nm"] * RHO_COUNTS_PER_NM)
    theta = round(b["azimuth_deg"] * THETA_COUNTS_PER_REV
                  / DEG_PER_REV) % THETA_COUNTS_PER_REV
    items.append(u16(rho) + u16(theta))

    if b.get("mode_3a") is not None:
        frns.append(5)
        word = (
            ((not b.get("mode_3a_validated", True)) << 15)
            | (b.get("mode_3a_garbled", False) << 14)
            | (b.get("mode_3a_smoothed", False) << 13)
            | int(b["mode_3a"], 8)
        )
        items.append(u16(word))

    if b.get("flight_level") is not None:
        frns.append(6)
        fl = round(b["flight_level"] * FL_COUNTS_PER_FL)
        word = (
            ((not b.get("flight_level_validated", True)) << 15)
            | (b.get("flight_level_garbled", False) << 14)
            | (fl & 0x3FFF)
        )
        items.append(u16(word))

    if b.get("aircraft_address") is not None:
        frns.append(8)
        items.append(u24(int(b["aircraft_address"], 16)))

    callsign_padded = None
    if b.get("callsign") is not None:
        frns.append(9)
        packed, callsign_padded = ia5_pack(b["callsign"])
        items.append(packed)

    record = fspec(frns) + b"".join(items)

    decoded = {
        "I010": {"SAC": SAC, "SIC": b["sic"]},
        "I140": {"ToD": tod / TOD_COUNTS_PER_S},
        "I020": {
            "TYP": b["report_type"],
            "SIM": int(b.get("simulated", False)),
            "SPI": int(b.get("spi", False)),
            "RAB": int(b.get("fixed_transponder", False)),
        },
        "I040": {"RHO": rho / RHO_COUNTS_PER_NM,
                 "THETA": theta * DEG_PER_REV / THETA_COUNTS_PER_REV},
    }
    if b.get("mode_3a") is not None:
        decoded["I070"] = {
            "V": int(not b.get("mode_3a_validated", True)),
            "G": int(b.get("mode_3a_garbled", False)),
            "L": int(b.get("mode_3a_smoothed", False)),
            "Mode3A": b["mode_3a"],
        }
    if b.get("flight_level") is not None:
        decoded["I090"] = {
            "V": int(not b.get("flight_level_validated", True)),
            "G": int(b.get("flight_level_garbled", False)),
            "FL": fl / FL_COUNTS_PER_FL,
        }
    if b.get("aircraft_address") is not None:
        decoded["I220"] = {"ACAddr": b["aircraft_address"].upper()}
    if callsign_padded is not None:
        decoded["I240"] = {"TId": callsign_padded}

    return record, decoded


def encode_cat062_record(b):
    frns = [1, 3, 4, 5, 6, 7, 12, 13]
    lat = round(b["latitude"] * WGS84_COUNTS_PER_DEG)
    lon = round(b["longitude"] * WGS84_COUNTS_PER_DEG)
    x = round(b["x"] / CARTESIAN_LSB_M)
    y = round(b["y"] / CARTESIAN_LSB_M)
    vx = round(b["vx"] / VELOCITY_LSB_MPS)
    vy = round(b["vy"] / VELOCITY_LSB_MPS)
    tod = tod_counts(b["time_of_day"])

    by_frn = {
        1: u8(SAC) + u8(SDPS_SIC),
        3: u8(b["service_id"]),
        4: u24(tod),
        5: s32(lat) + s32(lon),
        6: s24(x) + s24(y),
        7: s16(vx) + s16(vy),
        12: u16(b["track_number"]),
        13: u8(
            (b.get("monosensor", False) << 7)
            | (b.get("spi", False) << 6)
            | (b.get("geometric_altitude_more_reliable", False) << 5)
            | (b.get("altitude_source", 0) << 2)
            | ((not b.get("confirmed", True)) << 1)
        ),
    }

    decoded = {
        "I010": {"SAC": SAC, "SIC": SDPS_SIC},
        "I015": {"SID": b["service_id"]},
        "I070": {"ToT": tod / TOD_COUNTS_PER_S},
        "I105": {"Lat": lat / WGS84_COUNTS_PER_DEG,
                 "Lon": lon / WGS84_COUNTS_PER_DEG},
        "I100": {"X": x * CARTESIAN_LSB_M, "Y": y * CARTESIAN_LSB_M},
        "I185": {"Vx": vx * VELOCITY_LSB_MPS, "Vy": vy * VELOCITY_LSB_MPS},
        "I040": {"TrkN": b["track_number"]},
        "I080": {
            "MON": int(b.get("monosensor", False)),
            "SPI": int(b.get("spi", False)),
            "MRH": int(b.get("geometric_altitude_more_reliable", False)),
            "SRC": b.get("altitude_source", 0),
            "CNF": int(not b.get("confirmed", True)),
        },
    }

    if b.get("mode_3a") is not None:
        frns.append(9)
        by_frn[9] = u16(
            ((not b.get("mode_3a_validated", True)) << 15)
            | (b.get("mode_3a_garbled", False) << 14)
            | (b.get("mode_3a_changed", False) << 13)
            | int(b["mode_3a"], 8)
        )
        decoded["I060"] = {
            "V": int(not b.get("mode_3a_validated", True)),
            "G": int(b.get("mode_3a_garbled", False)),
            "CH": int(b.get("mode_3a_changed", False)),
            "Mode3A": b["mode_3a"],
        }

    if b.get("callsign") is not None:
        frns.append(10)
        packed, padded = ia5_pack(b["callsign"])
        by_frn[10] = u8(b.get("callsign_source", 0) << 6) + packed
        decoded["I245"] = {"STI": b.get("callsign_source", 0), "TId": padded}

    if b.get("measured_flight_level") is not None:
        frns.append(17)
        mfl = round(b["measured_flight_level"] * FL_COUNTS_PER_FL)
        by_frn[17] = s16(mfl)
        decoded["I136"] = {"MFL": mfl / FL_COUNTS_PER_FL * FEET_PER_FL}

    if b.get("barometric_altitude_fl") is not None:
        frns.append(19)
        cba = round(b["barometric_altitude_fl"] * FL_COUNTS_PER_FL)
        by_frn[19] = u16((b.get("qnh_corrected", False) << 15) | (cba & 0x7FFF))
        decoded["I135"] = {
            "QNH": int(b.get("qnh_corrected", False)),
            "CTBA": cba / FL_COUNTS_PER_FL * FEET_PER_FL,
        }

    if b.get("rocd_fpm") is not None:
        frns.append(20)
        rocd = round(b["rocd_fpm"] / ROCD_LSB_FPM)
        by_frn[20] = s16(rocd)
        decoded["I220"] = {"RoC": rocd * ROCD_LSB_FPM}

    record = fspec(frns) + b"".join(by_frn[frn] for frn in sorted(by_frn))
    return record, decoded


CAT048_FIXTURES = [
    ("cat048_ssr_typical", [{
        "sic": 1, "time_of_day": 43200.0, "report_type": 2,
        "range_nm": 54.25, "azimuth_deg": 123.046875,
        "mode_3a": "4271", "flight_level": 350.0,
    }]),
    ("cat048_psr_only", [{
        "sic": 2, "time_of_day": 30612.5, "report_type": 1,
        "range_nm": 12.5, "azimuth_deg": 270.0,
    }]),
    ("cat048_combined_ssr_psr", [{
        "sic": 3, "time_of_day": 60000.25, "report_type": 3,
        "range_nm": 88.00390625, "azimuth_deg": 45.0,
        "mode_3a": "2000", "flight_level": 105.25,
    }]),
    ("cat048_modes_rollcall", [{
        "sic": 4, "time_of_day": 27354.6015625, "report_type": 5,
        "range_nm": 197.68359375, "azimuth_deg": 340.13671875,
        "mode_3a": "1000", "flight_level": 330.0,
        "aircraft_address": "3C660C", "callsign": "DLH65A",
    }]),
    ("cat048_modes_rollcall_psr", [{
        "sic": 5, "time_of_day": 71999.9921875, "report_type": 7,
        "range_nm": 30.125, "azimuth_deg": 9.99755859375,
        "mode_3a": "6543", "flight_level": 41.75,
        "aircraft_address": "A1B2C3", "callsign": "UAL123",
    }]),
    ("cat048_min_range_north", [{
        "sic": 6, "time_of_day": 1.0, "report_type": 1,
        "range_nm": 0.0, "azimuth_deg": 0.0,
    }]),
    ("cat048_max_range_max_azimuth", [{
        "sic": 7, "time_of_day": 2.0, "report_type": 1,
        "range_nm": 255.99609375, "azimuth_deg": 359.9945068359375,
    }]),
    ("cat048_negative_flight_level", [{
        "sic": 8, "time_of_day": 3.5, "report_type": 2,
        "range_nm": 5.0, "azimuth_deg": 180.0,
        "mode_3a": "0400", "flight_level": -4.0,
    }]),
    ("cat048_mode3a_0000", [{
        "sic": 9, "time_of_day": 4.0, "report_type": 2,
        "range_nm": 10.0, "azimuth_deg": 90.0,
        "mode_3a": "0000", "flight_level": 50.0,
    }]),
    ("cat048_mode3a_7777_garbled", [{
        "sic": 10, "time_of_day": 5.0, "report_type": 2,
        "range_nm": 20.0, "azimuth_deg": 135.0,
        "mode_3a": "7777", "mode_3a_garbled": True,
        "mode_3a_validated": False, "flight_level": 60.0,
    }]),
    ("cat048_spi", [{
        "sic": 11, "time_of_day": 6.0, "report_type": 3, "spi": True,
        "range_nm": 42.0, "azimuth_deg": 315.0,
        "mode_3a": "7700", "flight_level": 250.0,
    }]),
    ("cat048_simulated_fixed_transponder", [{
        "sic": 12, "time_of_day": 7.0, "report_type": 2,
        "simulated": True, "fixed_transponder": True,
        "range_nm": 0.5, "azimuth_deg": 22.5,
        "mode_3a": "1200", "flight_level": 0.0,
    }]),
    ("cat048_midnight", [{
        "sic": 1, "time_of_day": 0.0, "report_type": 2,
        "range_nm": 100.0, "azimuth_deg": 200.0,
        "mode_3a": "3421", "flight_level": 390.0,
    }]),
    ("cat048_tod_max", [{
        "sic": 2, "time_of_day": 86399.9921875, "report_type": 2,
        "range_nm": 150.00390625, "azimuth_deg": 359.0,
        "mode_3a": "5601", "flight_level": 410.0,
    }]),
    ("cat048_callsign_alphanumeric", [{
        "sic": 3, "time_of_day": 50000.0, "report_type": 5,
        "range_nm": 75.25, "azimuth_deg": 60.001611328125,
        "mode_3a": "2345", "flight_level": 180.0,
        "aircraft_address": "AD86E1", "callsign": "N123AB",
    }]),
    ("cat048_quarter_flight_level", [{
        "sic": 4, "time_of_day": 12345.6796875, "report_type": 3,
        "range_nm": 33.33203125, "azimuth_deg": 300.0,
        "mode_3a": "4444", "flight_level": 100.25,
    }]),
    ("cat048_multi_record_block", [
        {
            "sic": 5, "time_of_day": 40000.0, "report_type": 1,
            "range_nm": 15.0, "azimuth_deg": 10.0009765625,
        },
        {
            "sic": 5, "time_of_day": 40000.0078125, "report_type": 2,
            "range_nm": 95.5, "azimuth_deg": 190.001220703125,
            "mode_3a": "1357", "flight_level": 240.0,
        },
    ]),
]

CAT062_FIXTURES = [
    ("cat062_typical", [{
        "service_id": 1, "track_number": 1234, "time_of_day": 43200.0,
        "latitude": 37.61888885498047, "longitude": -122.375,
        "x": 12345.5, "y": -6789.0, "vx": 200.25, "vy": -145.5,
        "mode_3a": "4271", "callsign": "UAL123",
        "measured_flight_level": 350.0, "barometric_altitude_fl": 350.0,
        "rocd_fpm": 0.0,
    }]),
    ("cat062_southwest_hemisphere", [{
        "service_id": 1, "track_number": 42, "time_of_day": 100.0,
        "latitude": -33.86249542236328, "longitude": -151.20001220703125,
        "x": -250000.0, "y": -100000.5, "vx": -50.0, "vy": -75.25,
        "mode_3a": "3000", "callsign": "QFA1",
        "measured_flight_level": 120.0, "barometric_altitude_fl": 120.0,
        "rocd_fpm": 1600.0,
    }]),
    ("cat062_origin", [{
        "service_id": 2, "track_number": 0, "time_of_day": 0.0,
        "latitude": 0.0, "longitude": 0.0,
        "x": 0.0, "y": 0.0, "vx": 0.0, "vy": 0.0,
    }]),
    ("cat062_climb", [{
        "service_id": 1, "track_number": 77, "time_of_day": 3661.5,
        "latitude": 38.5, "longitude": -121.4998626708984,
        "x": 55000.0, "y": 82000.5, "vx": 120.75, "vy": 95.0,
        "mode_3a": "2101", "measured_flight_level": 183.25,
        "barometric_altitude_fl": 183.25, "rocd_fpm": 2500.0,
    }]),
    ("cat062_descent", [{
        "service_id": 1, "track_number": 78, "time_of_day": 3662.0,
        "latitude": 37.0001068115234, "longitude": -120.9999084472656,
        "x": -15000.5, "y": 30000.0, "vx": -90.25, "vy": 10.5,
        "mode_3a": "2102", "measured_flight_level": 90.0,
        "barometric_altitude_fl": 90.0, "rocd_fpm": -800.0,
    }]),
    ("cat062_track_number_max_tentative", [{
        "service_id": 1, "track_number": 65535, "time_of_day": 500.0,
        "latitude": 36.5, "longitude": -122.0, "confirmed": False,
        "x": 90000.0, "y": -90000.0, "vx": 250.0, "vy": 250.0,
    }]),
    ("cat062_negative_flight_level", [{
        "service_id": 1, "track_number": 300, "time_of_day": 600.0,
        "latitude": 36.0, "longitude": -121.5,
        "x": 1000.0, "y": 2000.0, "vx": 45.5, "vy": -45.5,
        "mode_3a": "0207", "measured_flight_level": -10.0,
        "barometric_altitude_fl": -10.0, "qnh_corrected": True,
        "rocd_fpm": -500.0,
    }]),
    ("cat062_garbled_changed_mode3a", [{
        "service_id": 1, "track_number": 301, "time_of_day": 700.0,
        "latitude": 38.0, "longitude": -122.5,
        "x": -40000.0, "y": 60000.0, "vx": 10.0, "vy": 20.0,
        "mode_3a": "7600", "mode_3a_validated": False,
        "mode_3a_garbled": True, "mode_3a_changed": True,
    }]),
    ("cat062_midnight", [{
        "service_id": 3, "track_number": 500, "time_of_day": 0.0,
        "latitude": 39.0, "longitude": -123.0,
        "x": 150000.0, "y": 150000.0, "vx": -200.0, "vy": 200.0,
        "mode_3a": "1200", "callsign": "N9876Q",
        "measured_flight_level": 45.0, "barometric_altitude_fl": 45.0,
        "rocd_fpm": 0.0,
    }]),
    ("cat062_coasting_primary_only", [{
        "service_id": 1, "track_number": 999, "time_of_day": 800.0,
        "latitude": 37.25, "longitude": -122.25, "monosensor": True,
        "x": 5000.0, "y": -5000.0, "vx": 60.0, "vy": 60.0,
    }]),
    ("cat062_max_velocity", [{
        "service_id": 1, "track_number": 1000, "time_of_day": 900.0,
        "latitude": 40.0, "longitude": -124.0,
        "x": 300000.0, "y": 300000.0, "vx": 8191.75, "vy": -8192.0,
        "measured_flight_level": 600.0, "barometric_altitude_fl": 600.0,
    }]),
    ("cat062_multi_record_block", [
        {
            "service_id": 1, "track_number": 11, "time_of_day": 1000.0,
            "latitude": 37.5, "longitude": -122.1,
            "x": 100.0, "y": 200.0, "vx": 150.0, "vy": -150.0,
            "mode_3a": "6001", "measured_flight_level": 280.0,
            "barometric_altitude_fl": 280.0, "rocd_fpm": 100.0,
        },
        {
            "service_id": 1, "track_number": 12, "time_of_day": 1000.0078125,
            "latitude": 37.6, "longitude": -122.2,
            "x": 300.0, "y": 400.0, "vx": -150.0, "vy": 150.0,
            "callsign": "SWA2020", "measured_flight_level": 310.0,
            "barometric_altitude_fl": 310.0, "rocd_fpm": -100.0,
        },
    ]),
]


def build_all():
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    for category, encoder, fixtures in (
        (48, encode_cat048_record, CAT048_FIXTURES),
        (62, encode_cat062_record, CAT062_FIXTURES),
    ):
        for name, builds in fixtures:
            records, decodeds = zip(*(encoder(b) for b in builds))
            block = data_block(category, records)
            filename = f"{name}.bin"
            (FIXTURE_DIR / filename).write_bytes(block)
            manifest.append({
                "file": filename,
                "category": category,
                "build": list(builds),
                "decoded": list(decodeds),
            })
    manifest_path = FIXTURE_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


if __name__ == "__main__":
    manifest = build_all()
    print(f"{len(manifest)} fixtures written to {FIXTURE_DIR}")
