"""Per-trial metrics of the FABRIC (Linux) experiments from the raw logs in Experiment_Data/linux/*.tar.xz, with the
definitions of the paper's figures.  These are the values stored in Experiment_Data/linux/fig*_linux_trials.json.

  fig2  BBRv3 alone (window [t0 + 2 s, t0 + 60 s), t0 = INIT of the first data socket in the kernel BBR trace):
          util       router dequeued frame bytes x 8 / (100 Mb/s x window)
          qdelay_ms  mean router backlog bytes x 8 / 100 Mb/s
          loss_pct   router drops / (drops + sent packets)
          jain       Jain's index of the per-flow ACK-based delivered rates (ss bytes_acked)
          goodput    router dequeued payload (x 1448/1514) / 96.53 Mb/s, reference only
  fig3, fig4  BBRv3 vs CUBIC (window [80, 120) s from the earliest data-socket SYN on either sender):
          jain       long-term Jain's index of the per-flow throughput (ss bytes_acked, interpolated at 1-s edges)
          bbr_share  share of the ACKed bytes of the BBRv3 flows [%]
Usage: python linux_metrics.py fig2|fig3|fig4   (prints the JSON that the corresponding fig*_linux_trials.json holds under 'trials'/'runs')"""
import sys, os, re, json, glob, tarfile, tempfile
import numpy as np
from common import DATA

HDR = re.compile(r'^(\d+\.\d+) tcp +(\S+) +\d+ +\d+ +[\d\.]+:(\d+) ')
ACK = re.compile(r'bytes_acked:(\d+)')


def extract(name):
    tmp = tempfile.mkdtemp(prefix='linux_logs_')
    with tarfile.open(os.path.join(DATA, 'linux', name + '.tar.xz'), 'r:xz') as tar:
        tar.extractall(tmp)
    return os.path.join(tmp, name), tmp


# ---------------------------------------------------------------- Figure 2
def fig2_trials(D):
    PAY = 1448 / 1514; CAP_PAYLOAD = 100e6 * 1448 / 1500; W0, W1 = 2.0, 60.0
    rows = []
    for res in sorted(glob.glob(f'{D}/bbr_mod_cubic_*-result.json')):
        stem = os.path.basename(res)[:-len('-result.json')]
        m = re.match(r'bbr_mod_cubic_([\d.]+)_100_100_FIFO_none_0_0_0_1_(\d+)_0_0_(\d+)', stem); bdp, N, trial = float(m.group(1)), int(m.group(2)), m.group(3)
        J = json.load(open(res)); ports = [str(c['local_port']) for c in J['start']['connected']]
        inits = {}
        for line in open(f'{D}/{stem}-bbrdiag/trace.txt'):
            if 'bbrdiag' not in line or 'ev=INIT' not in line: continue
            kv = dict(re.findall(r'(\w+)=([-\w\.]+)', line.split('bbrdiag ')[1]))
            if kv.get('sport') in ports: inits[kv['sport']] = int(kv['real_ns']) / 1e9
        t0 = min(inits.values()); a, b = t0 + W0, t0 + W1
        R = np.loadtxt(f'{D}/cubic_bbr_mod_{stem[len("bbr_mod_cubic_"):]}_fifo.log', skiprows=1)
        rt = R[:, 0]; w = (rt >= a) & (rt < b)
        i0, i1 = np.where(w)[0][0], np.where(w)[0][-1]
        span = rt[i1] - rt[i0]
        sent_bytes = R[i1, 6] - R[i0, 6]; sent_pkts = R[i1, 5] - R[i0, 5]; drops = R[i1, 4] - R[i0, 4]
        goodput = sent_bytes * PAY * 8 / span / CAP_PAYLOAD
        util = sent_bytes * 8 / span / 100e6
        qdelay = float(R[w, 3].mean() * 8 / 100e6 * 1e3)
        loss = 100 * drops / (drops + sent_pkts)
        acked = {p: [] for p in ports}; ct = cp = None
        for line in open(f'{D}/{stem}-ss.txt'):
            mm = re.match(r'^(\d+\.\d+) tcp', line)
            if mm:
                ct = float(mm.group(1)); pm = re.search(r'\d+\.\d+\.\d+\.\d+:(\d+) ', line); cp = pm.group(1) if pm else None; continue
            if cp in acked and ct is not None:
                ba = re.search(r'bytes_acked:(\d+)', line)
                if ba: acked[cp].append((ct, int(ba.group(1))))
        rates = []
        for p in ports:
            s = np.array(acked[p]); si = s[(s[:, 0] >= a) & (s[:, 0] < b)]
            rates.append((si[-1, 1] - si[0, 1]) * 8 / (si[-1, 0] - si[0, 0]))
        rates = np.array(rates); jain = rates.sum() ** 2 / (len(rates) * (rates ** 2).sum()) if len(rates) > 1 else 1.0
        rows.append(dict(N=N, bdp=bdp, trial=trial, util=float(util), qdelay_ms=qdelay, loss_pct=loss, jain=float(jain), goodput=goodput,
                         drops=int(drops), retrans_iperf=J['end']['sum_sent']['retransmits'], window_span_s=float(span), router_samples=int(w.sum())))
    rows.sort(key=lambda r: (r['N'], r['bdp'], r['trial']))
    return rows


# ---------------------------------------------------------------- Figures 3 and 4
def ports_of(path):
    return [str(c['local_port']) for c in json.load(open(path))['start']['connected']]


def ss_series(path, ports):
    want = set(ports); syn = {}; ser = {p: [] for p in want}; cur = None
    with open(path, errors='replace') as fh:
        for line in fh:
            m = HDR.match(line)
            if m:
                lp = m.group(3); cur = (float(m.group(1)), lp) if lp in want else None
                if cur and lp not in syn: syn[lp] = cur[0]
                continue
            if cur is not None:
                a = ACK.search(line)
                if a: ser[cur[1]].append((cur[0], int(a.group(1))))
                cur = None
    return syn, ser


def run_bins(bbr_res, cub_res, bbr_ss, cub_ss):
    pb, pc = ports_of(bbr_res), ports_of(cub_res)
    sb, xb = ss_series(bbr_ss, pb); sc, xc = ss_series(cub_ss, pc)
    t0 = min(list(sb.values()) + list(sc.values())); edges = t0 + np.arange(0, 181, 1.0)
    rows = []
    for ser, ports in ((xb, pb), (xc, pc)):
        for p in ports:
            a = np.array(ser[p], float)
            rows.append(np.diff(np.interp(edges, a[:, 0], a[:, 1], left=0.0, right=np.nan)))
    return np.array(rows), len(pb)


def coexistence_metrics(M, nb, lo=80, hi=120):
    X = M[:, lo:hi]; X = X[:, np.all(np.isfinite(X), 0)]
    tot = X.sum(1)
    return dict(jain=float(tot.sum() ** 2 / (len(tot) * (tot ** 2).sum())), bbr_share=float(100 * tot[:nb].sum() / tot.sum()))


def fig3_runs(D):
    runs = {}
    for f in sorted(glob.glob(f'{D}/bbr_mod_cubic_1.0_100_100_FIFO_none_0_0_0_*-result.json')):
        nc, nb, tr = re.search(r'_1\.0_100_100_FIFO_none_0_0_0_(\d)_(\d)_0_0_(\d+)-result\.json$', f).groups()   # CUBIC count first in the file names
        tail = f'1.0_100_100_FIFO_none_0_0_0_{nc}_{nb}_0_0_{tr}'
        M, n_b = run_bins(f, f'{D}/cubic_bbr_mod_{tail}-result.json', f'{D}/bbr_mod_cubic_{tail}-ss.txt', f'{D}/cubic_bbr_mod_{tail}-ss.txt')
        assert n_b == int(nb) and M.shape[0] == int(nb) + int(nc)
        runs.setdefault(f'fig3_bbrv3_{nb}_cubic_{nc}', {})[tr] = coexistence_metrics(M, n_b)
    return runs


def fig4_runs(D):
    runs = {}
    for f in sorted(glob.glob(f'{D}/bbr_mod_cubic_*_100_100_FIFO_none_0_0_0_1_1_0_0_*-result.json')):
        lab, tr = re.search(r'bbr_mod_cubic_([0-9.]+)_100_100_FIFO_none_0_0_0_1_1_0_0_(\d+)-result\.json$', f).groups()
        tail = f'{lab}_100_100_FIFO_none_0_0_0_1_1_0_0_{tr}'
        limit = json.load(open(f'{D}/cubic_bbr_mod_{tail}_fifo.log.meta'))['qdisc_seen'][0]['limit']; buf = round(limit / 1.25e6, 3)   # bfifo limit in BDPs
        M, n_b = run_bins(f, f'{D}/cubic_bbr_mod_{tail}-result.json', f'{D}/bbr_mod_cubic_{tail}-ss.txt', f'{D}/cubic_bbr_mod_{tail}-ss.txt')
        runs.setdefault(f'fig4_bbrv3_1_cubic_1_{buf:g}bdp', {})[tr] = dict(**coexistence_metrics(M, n_b), bfifo_limit_bytes=limit)
    return runs


if __name__ == '__main__':
    which = sys.argv[1]
    name = {'fig2': 'fig2_bbrv3_alone_100ms', 'fig3': 'fig3_coexistence_1bdp_100ms', 'fig4': 'fig4_coexistence_buffers_100ms'}[which]
    D, tmp = extract(name)
    out = {'fig2': fig2_trials, 'fig3': fig3_runs, 'fig4': fig4_runs}[which](D)
    print(json.dumps(out, indent=1))
    import shutil; shutil.rmtree(tmp)
