import socket
import struct

import asterix
import pytest

from stonesoup.writer.asterix import Cat048Report, Cat048MulticastWriter
from stonesoup.writer.asterix.pcap import udp_frame

GROUP = "239.192.48.240"
PORT = 15048


@pytest.fixture
def receiver():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((GROUP, PORT))
    sock.setsockopt(
        socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
        socket.inet_aton(GROUP) + socket.inet_aton("127.0.0.1"))
    sock.settimeout(5)
    yield sock
    sock.close()


def make_report(**overrides):
    fields = {
        "sac": 25, "sic": 9, "time_of_day": 43200.0,
        "report_type": 2, "range_nm": 40.0, "azimuth_deg": 90.0,
        "mode_3a": "4271", "flight_level": 350.0,
    }
    fields.update(overrides)
    return Cat048Report(**fields)


def test_multicast_writer_delivers_decodable_block(receiver, tmp_path):
    pcap_path = tmp_path / "cat048.pcap"
    with Cat048MulticastWriter(
            sac=25, sic=9, group=GROUP, port=PORT,
            pcap_path=str(pcap_path)) as writer:
        sent = writer.write_reports([make_report()], 43200.0)

    received, _ = receiver.recvfrom(65535)
    assert received == sent

    decoded, = asterix.parse(received)
    assert decoded["I010"]["SIC"]["val"] == 9
    assert decoded["I040"]["RHO"]["val"] == pytest.approx(40.0)

    magic, _, _, _, _, snaplen, linktype = struct.unpack(
        "<IHHiIII", pcap_path.read_bytes()[:24])
    assert magic == 0xA1B2C3D4
    assert linktype == 1

    body = pcap_path.read_bytes()[24:]
    ts_sec, ts_usec, incl_len, orig_len = struct.unpack("<IIII", body[:16])
    assert (ts_sec, ts_usec) == (43200, 0)
    assert incl_len == orig_len == len(body[16:])
    frame = body[16:]
    assert frame[42:] == sent
    assert frame[:3] == b"\x01\x00\x5e"
    assert frame[12:14] == b"\x08\x00"
    assert frame[23] == 17


def test_udp_frame_ip_checksum_is_valid():
    frame = udp_frame(b"payload", ("127.0.0.1", 4000), (GROUP, PORT))
    ip_header = frame[14:34]
    words = struct.unpack(">10H", ip_header)
    total = sum(words)
    total = (total & 0xFFFF) + (total >> 16)
    total = (total & 0xFFFF) + (total >> 16)
    assert total == 0xFFFF


def test_one_group_per_sensor_streams_do_not_cross(receiver):
    other_group = "239.192.48.241"
    with Cat048MulticastWriter(
            sac=25, sic=1, group=other_group, port=PORT) as other, \
         Cat048MulticastWriter(
            sac=25, sic=9, group=GROUP, port=PORT) as ours:
        other.write_reports([make_report(sic=1)], 100.0)
        expected = ours.write_reports([make_report()], 200.0)

    received, _ = receiver.recvfrom(65535)
    assert received == expected
    with pytest.raises(socket.timeout):
        receiver.settimeout(0.2)
        receiver.recvfrom(65535)
