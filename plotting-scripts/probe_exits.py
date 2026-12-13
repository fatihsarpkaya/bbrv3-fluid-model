"""Section VI: how ProbeBW-UP phases end, BBRv3 alone at 100-ms RTT (the Figure 2 scenarios, window [2, 60) s).

For each scenario (1 or 10 flows, 0.5-8 BDP, three runs): UP exits by cause (loss, cautious stop at the learned bound,
bandwidth plateau, interrupted by ProbeRTT), and the median relative change of the upper inflight bound between a flow's
consecutive loss-ended probes.

  python probe_exits.py                      table from Experiment_Data/{linux,fluid-model}/probe_exits_*.json
  python probe_exits.py linux                recompute the Linux values from Experiment_Data/linux/fig2_bbrv3_alone_100ms.tar.xz
  python probe_exits.py model <trace> ...    recompute the model values from traces of the fig2_bbrv3_* configurations
"""
import collections, json, os, re, statistics, sys, tarfile, tempfile
from common import DATA
from trace_stream import stream

W0, W1 = 2.0, 60.0
UNSET = 4e9   # inflight_hi of a Linux flow that has not set it yet
CAUSES = {'LOSS': 'loss', 'RISKY': 'cautious', 'PLATEAU': 'plateau', 'PROBE_RTT': 'probertt',
          'loss': 'loss', 'risky': 'cautious', 'plateau': 'plateau', 'probertt': 'probertt'}
STEM = re.compile(r'bbr_mod_cubic_([\d.]+)_100_100_FIFO_none_0_0_0_1_(\d+)_0_0_(\d+)-result\.json$')


def summarize(exits, bounds):
    """exits: cause labels; bounds: per flow, the upper bound at each loss-ended exit, in time order."""
    c = collections.Counter(exits)
    done = sum(v for k, v in c.items() if k != 'probertt')
    ch = [abs(b / a - 1) for seq in bounds for a, b in zip(seq, seq[1:]) if max(a, b) < UNSET]
    return dict(exits=dict(sorted(c.items())), loss_or_cautious_share=round((c['loss'] + c['cautious']) / max(done, 1), 4),
                bound_change_median=round(statistics.median(ch), 4) if ch else None, bound_change_n=len(ch))


def linux_episodes(d, stem):
    """UP exits (time, sport, reason, inflight_hi) of the data sockets, time from the first kernel-trace event."""
    res = json.load(open(f'{d}/{stem}-result.json'))
    ports = {str(c['local_port']) for c in res['start']['connected']}
    ev = []
    for line in open(f'{d}/{stem}-bbrdiag/trace.txt', errors='replace'):
        if 'bbrdiag' not in line:
            continue
        kv = dict(re.findall(r'(\w+)=([-\w\.]+)', line.split('bbrdiag ')[1]))
        if kv.get('sport') in ports:
            ev.append((int(kv['real_ns']) / 1e9, kv))
    t0 = min(t for t, _ in ev)
    out, open_up = [], set()
    for t, kv in sorted(ev, key=lambda e: e[0]):
        if kv['ev'] == 'UP_ENTER':
            open_up.add(kv['sport'])
        elif kv['ev'] == 'UP_EXIT' and kv['sport'] in open_up:
            open_up.discard(kv['sport'])
            out.append((t - t0, kv['sport'], kv['reason'], int(kv['ih'])))
    return out


def linux():
    tmp = tempfile.mkdtemp(prefix='probe_exits_')
    with tarfile.open(os.path.join(DATA, 'linux', 'fig2_bbrv3_alone_100ms.tar.xz'), 'r:xz') as tar:
        tar.extractall(tmp)
    d = os.path.join(tmp, 'fig2_bbrv3_alone_100ms')
    acc = collections.defaultdict(lambda: ([], []))
    for f in sorted(os.listdir(d)):
        m = STEM.match(f)
        if not m:
            continue
        key = f'{int(m.group(2))}f_{float(m.group(1)):g}bdp'
        per_flow = collections.defaultdict(list)
        for t, sport, reason, ih in sorted(linux_episodes(d, f[:-len('-result.json')])):
            if W0 <= t < W1:
                acc[key][0].append(CAUSES[reason])
                if reason == 'LOSS':
                    per_flow[sport].append(ih)
        acc[key][1].extend(per_flow.values())
    return {k: summarize(*v) for k, v in sorted(acc.items())}


def model(traces):
    acc = collections.defaultdict(lambda: ([], []))
    for path in traces:
        d = stream(path, want={'senders', 'switch_buffer', 'link_latency', 'bbr3_up_events'})
        assert d['link_latency'] == 50, 'not a Figure 2 scenario'
        key = f"{d['senders']}f_{d['switch_buffer'] / 2:g}bdp"
        for lst in d['bbr3_up_events'].values():
            bounds = []
            for e in lst:
                if not W0 <= e['t_ms'] / 1e3 < W1:
                    continue
                if e['event'] == 'up_exit':
                    acc[key][0].append(CAUSES[e['cause']])
                    if e['cause'] == 'loss':
                        bounds.append(e['whi'])
                elif e['event'] == 'up_interrupted_prtt':
                    acc[key][0].append('probertt')
            acc[key][1].append(bounds)
    return {k: summarize(*v) for k, v in sorted(acc.items())}


def table():
    L = json.load(open(os.path.join(DATA, 'linux', 'probe_exits_linux.json')))['scenarios']
    M = json.load(open(os.path.join(DATA, 'fluid-model', 'probe_exits_model.json')))['scenarios']
    print(f"{'scenario':12s} {'UP exits, BBRv3 experiment':64s} {'UP exits, BBRv3 model':64s} loss/cautious share   bound change")
    for k in sorted(L, key=lambda s: (int(s.split('f')[0]), float(s.split('_')[1][:-3]))):
        bc = lambda r: '-' if r['bound_change_median'] is None else f"{100 * r['bound_change_median']:.2f}%"
        print(f"{k:12s} {json.dumps(L[k]['exits']):64s} {json.dumps(M[k]['exits']):64s} "
              f"{100 * L[k]['loss_or_cautious_share']:5.1f}% / {100 * M[k]['loss_or_cautious_share']:5.1f}%   "
              f"{bc(L[k])} / {bc(M[k])}")


if __name__ == '__main__':
    if len(sys.argv) == 1:
        table()
    elif sys.argv[1] == 'linux':
        print(json.dumps(linux(), indent=1))
    elif sys.argv[1] == 'model':
        print(json.dumps(model(sys.argv[2:]), indent=1))
    else:
        sys.exit(__doc__)
