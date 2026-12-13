#!/usr/bin/env python3
"""fifo_qstats.py: sample the bottleneck FIFO qdisc's queue occupancy and drop counter on the router.

Usage:
    ./fifo_qstats.py [logfile] [time_limit_in_seconds] [iface] [--interval-ms 10] [--parent 1:3]

What it measures: the leaf qdisc attached under HTB class 1:3 on the router's egress interface (the experiment's
"FIFO" is `tc qdisc add dev <iface> parent 1:3 handle 3: bfifo limit <n_bdp x BDP bytes>`). HTB shapes at the
bottleneck rate, so the standing queue lives in this leaf; netem runs on the separate delay node, not here.
The script refuses to log any other qdisc kind (default: bfifo, pfifo, pfifo_head_drop) and only reads statistics
(an unprivileged rtnetlink RTM_GETQDISC dump, the same data `tc -s qdisc show` prints) - it changes nothing.

Columns (one line per sample; a line is written only when the FIFO leaf exists):
    timestamp     wall clock (CLOCK_REALTIME, Unix s, ns digits) taken right before the read, like `date +%s.%N`
    mono          CLOCK_MONOTONIC (s) at the same instant - for exact intervals between samples
    qlen_pkts     packets queued in the FIFO at the sample instant (GRO/GSO are off on the router: 1 skb = 1 packet)
    backlog_bytes bytes queued in the FIFO (qdisc packet length, i.e. Ethernet frame without FCS: 1514 B per full packet)
    drops         cumulative packets dropped by the FIFO (tail drops when the byte/packet limit is exceeded)
    sent_pkts sent_bytes   cumulative packets/bytes dequeued by the FIFO
    overlimits requeues    cumulative counters of the leaf (normally 0 for a FIFO)
    limit         the FIFO's configured limit (bytes for bfifo, packets for pfifo)
    read_us       how long the netlink read took (the sampled state is from within this interval)
Counters are cumulative since the qdisc was created: use differences between samples.
A JSON sidecar <logfile>.meta records the qdisc found, the interval, missed samples and the NTP status.
"""
import argparse
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import time

RTM_NEWQDISC, RTM_GETQDISC = 36, 38
NLM_F_REQUEST, NLM_F_DUMP = 0x1, 0x300
NLMSG_ERROR, NLMSG_DONE = 2, 3
TCA_KIND, TCA_OPTIONS, TCA_STATS2 = 1, 2, 7
TCA_STATS_BASIC, TCA_STATS_QUEUE, TCA_STATS_PKT64 = 1, 3, 8
FIFO_KINDS = "bfifo,pfifo,pfifo_head_drop"
COLUMNS = "timestamp mono qlen_pkts backlog_bytes drops sent_pkts sent_bytes overlimits requeues limit read_us"


def tc_handle(text):
    """'1:3' -> 0x00010003 (tc handles are hexadecimal)."""
    major, minor = text.split(":")
    return (int(major or "0", 16) << 16) | int(minor or "0", 16)


def attrs(buf, start, end):
    """Yield (type, payload offset, payload length) of the netlink attributes in buf[start:end]."""
    off = start
    while off + 4 <= end:
        length, kind = struct.unpack_from("=HH", buf, off)
        if length < 4:
            break
        yield kind & 0x3FFF, off + 4, length - 4
        off += (length + 3) & ~3


class QdiscReader:
    def __init__(self, ifindex):
        self.ifindex = ifindex
        self.sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0)  # NETLINK_ROUTE
        self.sock.bind((0, 0))
        self.seq = 0

    def dump(self):
        """All qdiscs of the interface: list of dicts with kind, handle, parent, limit and the gnet stats."""
        self.seq += 1
        req = struct.pack("=IHHII", 36, RTM_GETQDISC, NLM_F_REQUEST | NLM_F_DUMP, self.seq, 0)
        req += struct.pack("=BBHiIII", socket.AF_UNSPEC, 0, 0, self.ifindex, 0, 0, 0)
        self.sock.send(req)
        out = []
        while True:
            buf = self.sock.recv(1 << 16)
            off = 0
            while off + 16 <= len(buf):
                length, mtype, _, seq, _ = struct.unpack_from("=IHHII", buf, off)
                if length < 16:
                    return out
                if seq == self.seq:
                    if mtype == NLMSG_DONE:
                        return out
                    if mtype == NLMSG_ERROR:
                        err = struct.unpack_from("=i", buf, off + 16)[0]
                        raise OSError(-err, os.strerror(-err))
                    if mtype == RTM_NEWQDISC:
                        q = self._parse(buf, off, length)
                        if q is not None:
                            out.append(q)
                off += (length + 3) & ~3

    def _parse(self, buf, off, length):
        _, _, _, ifindex, handle, parent, _ = struct.unpack_from("=BBHiIII", buf, off + 16)
        if ifindex != self.ifindex:
            return None
        q = {"handle": handle, "parent": parent, "kind": "", "limit": None}
        for kind, p, n in attrs(buf, off + 36, off + length):
            if kind == TCA_KIND:
                q["kind"] = buf[p:p + n].split(b"\0")[0].decode()
            elif kind == TCA_OPTIONS and n >= 4:
                q["limit"] = struct.unpack_from("=I", buf, p)[0]  # struct tc_fifo_qopt { __u32 limit; }
            elif kind == TCA_STATS2:
                for k2, p2, n2 in attrs(buf, p, p + n):
                    if k2 == TCA_STATS_BASIC and n2 >= 12:
                        q["bytes"], q["packets"] = struct.unpack_from("=QI", buf, p2)
                    elif k2 == TCA_STATS_PKT64 and n2 >= 8:
                        q["packets"] = struct.unpack_from("=Q", buf, p2)[0]
                    elif k2 == TCA_STATS_QUEUE and n2 >= 20:
                        q["qlen"], q["backlog"], q["drops"], q["requeues"], q["overlimits"] = struct.unpack_from("=IIIII", buf, p2)
        return q


def ns_str(ns):
    return f"{ns // 1_000_000_000}.{ns % 1_000_000_000:09d}"


def timesync_status():
    try:
        return subprocess.run(["timedatectl", "timesync-status"], capture_output=True, text=True, timeout=5).stdout
    except Exception as e:  # noqa: BLE001
        return f"unavailable: {e}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("logfile", nargs="?", default="fifo_qstats.log")
    ap.add_argument("time_limit", nargs="?", type=float, default=60.0, help="seconds")
    ap.add_argument("iface", nargs="?", default="enp8s0")
    ap.add_argument("--interval-ms", type=float, default=10.0, help="sampling period (default 10 ms)")
    ap.add_argument("--parent", default="1:3", help="parent class of the bottleneck FIFO (default 1:3)")
    ap.add_argument("--kinds", default=FIFO_KINDS, help=f"qdisc kinds accepted as the FIFO (default {FIFO_KINDS})")
    a = ap.parse_args()

    ifindex = socket.if_nametoindex(a.iface)
    parent, kinds = tc_handle(a.parent), set(a.kinds.split(","))
    reader = QdiscReader(ifindex)
    period = int(a.interval_ms * 1e6)
    stop = False

    def on_signal(*_):
        nonlocal stop
        stop = True
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)

    meta = {"script": os.path.abspath(__file__), "host": socket.gethostname(), "kernel": os.uname().release,
            "iface": a.iface, "ifindex": ifindex, "parent": a.parent, "accepted_kinds": sorted(kinds),
            "interval_ms": a.interval_ms, "time_limit_s": a.time_limit, "columns": COLUMNS.split(),
            "timesync_start": timesync_status(), "qdisc_seen": [], "rows": 0, "polls": 0, "not_found": 0,
            "late_polls": 0, "skipped_slots": 0}
    print(f"Starting FIFO polling on {a.iface} (parent {a.parent}) every {a.interval_ms:g} ms for {a.time_limit:g} s")
    print(f"Logging output to: {a.logfile}")
    seen = set()
    with open(a.logfile, "w") as f:
        f.write(COLUMNS + "\n")
        t0 = time.monotonic_ns()
        meta["start_wall"] = ns_str(time.time_ns())
        end, k, last_flush = t0 + int(a.time_limit * 1e9), 0, t0
        while not stop:
            target = t0 + k * period
            now = time.monotonic_ns()
            if now < target:
                time.sleep((target - now) / 1e9)
            elif now - target > period:  # fell behind: resume at the next free slot
                skip = (now - target) // period
                meta["skipped_slots"] += int(skip)
                k += int(skip)
                target = t0 + k * period
            if target >= end:
                break
            wall, mono = time.time_ns(), time.monotonic_ns()
            if mono - target > period // 2:
                meta["late_polls"] += 1
            qs = reader.dump()
            read_us = (time.monotonic_ns() - mono) / 1e3
            meta["polls"] += 1
            leaf = [q for q in qs if q["parent"] == parent and q["kind"] in kinds and "qlen" in q]
            if leaf:
                q = leaf[0]
                sig = (q["kind"], q["handle"], q["limit"])
                if sig not in seen:
                    seen.add(sig)
                    meta["qdisc_seen"].append({"at_wall": ns_str(wall), "kind": q["kind"],
                                               "handle": f"{q['handle'] >> 16:x}:{q['handle'] & 0xFFFF:x}",
                                               "limit": q["limit"]})
                f.write(f"{ns_str(wall)} {ns_str(mono)} {q['qlen']} {q['backlog']} {q['drops']} {q.get('packets', 0)} "
                        f"{q.get('bytes', 0)} {q['overlimits']} {q['requeues']} {q['limit']} {read_us:.0f}\n")
                meta["rows"] += 1
            else:
                meta["not_found"] += 1
            if mono - last_flush > 1_000_000_000:
                f.flush()
                last_flush = mono
            k += 1
    meta["end_wall"] = ns_str(time.time_ns())
    meta["timesync_end"] = timesync_status()
    with open(a.logfile + ".meta", "w") as m:
        json.dump(meta, m, indent=1)
    print(f"FIFO polling completed: {meta['rows']} rows, {meta['polls']} polls, FIFO not found in {meta['not_found']}, "
          f"late {meta['late_polls']}, skipped slots {meta['skipped_slots']}; qdisc {meta['qdisc_seen']}")
    if meta["rows"] == 0:
        print(f"WARNING: no {sorted(kinds)} qdisc under parent {a.parent} on {a.iface}", file=sys.stderr)


if __name__ == "__main__":
    main()
