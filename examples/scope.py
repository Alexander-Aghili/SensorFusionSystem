import argparse
import math
import socket
import time

import asterix
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

DEFAULT_GROUPS = ["239.192.48.1", "239.192.48.2"]
DEFAULT_PORT = 15048
DEFAULT_MAX_RANGE_NM = 150.0
INTERFACE = "127.0.0.1"
RECV_BUFFER = 65535
TRAIL_SECONDS = 60.0
REFRESH_MS = 500
SITE_COLORS = ["#00ff66", "#66ccff", "#ffcc00", "#ff6699"]
PSR_ONLY_TYP = 1
LABEL_OFFSET_NM = 3.0


def open_receiver(group, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((group, port))
    sock.setsockopt(
        socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
        socket.inet_aton(group) + socket.inet_aton(INTERFACE))
    sock.setblocking(False)
    return sock


def drain(sock):
    while True:
        try:
            payload, _ = sock.recvfrom(RECV_BUFFER)
        except BlockingIOError:
            return
        try:
            records = asterix.parse(payload) or []
        except Exception:
            continue
        yield from records


def plot_from_record(record, received_at):
    try:
        return {
            "time": received_at,
            "sic": record["I010"]["SIC"]["val"],
            "range_nm": record["I040"]["RHO"]["val"],
            "azimuth_rad": math.radians(record["I040"]["THETA"]["val"]),
            "typ": record["I020"]["TYP"]["val"],
            "callsign": (record.get("I240", {})
                         .get("TId", {}).get("val", "").strip()),
        }
    except KeyError:
        return None


class Scope:
    def __init__(self, groups, port, max_range_nm):
        self.sockets = [open_receiver(group, port) for group in groups]
        self.max_range_nm = max_range_nm
        self.plots = []
        plt.style.use("dark_background")
        self.figure, self.axes = plt.subplots(
            subplot_kw={"projection": "polar"}, figsize=(9, 9))
        self.axes.set_theta_zero_location("N")
        self.axes.set_theta_direction(-1)
        self.axes.set_rlim(0, max_range_nm)
        self.axes.set_title("ssatc Cat 048 scope (range in NM)")
        self.scatter = self.axes.scatter([], [], s=12)
        self.labels = []

    def update(self, _frame):
        now = time.monotonic()
        for sock in self.sockets:
            for record in drain(sock):
                plot = plot_from_record(record, now)
                if plot is not None:
                    self.plots.append(plot)
        self.plots = [p for p in self.plots
                      if now - p["time"] <= TRAIL_SECONDS]
        self.redraw(now)
        return [self.scatter]

    def redraw(self, now):
        angles = [p["azimuth_rad"] for p in self.plots]
        ranges = [p["range_nm"] for p in self.plots]
        colors = []
        for p in self.plots:
            base = SITE_COLORS[(p["sic"] - 1) % len(SITE_COLORS)]
            age = (now - p["time"]) / TRAIL_SECONDS
            colors.append((*plt.matplotlib.colors.to_rgb(base), 1.0 - age))
        self.scatter.set_offsets(
            list(zip(angles, ranges)) or [(0.0, -1.0)])
        self.scatter.set_color(colors or "#00ff66")
        for label in self.labels:
            label.remove()
        self.labels = []
        newest = {}
        for p in self.plots:
            if p["callsign"] and p["time"] >= newest.get(
                    p["callsign"], {"time": -1})["time"]:
                newest[p["callsign"]] = p
        for callsign, p in newest.items():
            self.labels.append(self.axes.annotate(
                callsign, (p["azimuth_rad"],
                           p["range_nm"] + LABEL_OFFSET_NM),
                fontsize=7, color="#aaffaa"))

    def run(self):
        animation = FuncAnimation(
            self.figure, self.update, interval=REFRESH_MS,
            cache_frame_data=False)
        plt.show()
        return animation


def main():
    parser = argparse.ArgumentParser(
        description="PPI scope for ssatc ASTERIX Cat 048 multicast streams")
    parser.add_argument("--groups", nargs="+", default=DEFAULT_GROUPS)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--max-range-nm", type=float,
                        default=DEFAULT_MAX_RANGE_NM)
    args = parser.parse_args()
    Scope(args.groups, args.port, args.max_range_nm).run()


if __name__ == "__main__":
    main()
