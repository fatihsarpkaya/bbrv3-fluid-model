"""Per-run metrics of a fluid-model trace, with the definitions of the paper's figures.

  BBR flows alone (Figure 2; window [2 s, end of run)):
    util           link utilization: mean of sum_i xdel_i / C
    J              Jain's index of the per-flow mean delivered rates (1 for a single flow)
    q              mean queueing delay [ms]: mean(tau_0) - base RTT
    loss_overflow  loss [%]: volume dropped by the full buffer / arriving volume   (plotted)
    loss_phys      the simulator's recorded loss [%] (under-counts; kept for reference)
  BBR vs CUBIC (Figures 3-4; window [80, 120) s):
    jain           long-term Jain's index: Jain of each flow's mean delivered rate (CUBIC flows: sending rate)
    bbr_share      share of the delivered rates of the BBR flows [%]
Usage: python model_metrics.py <trace.json[.gz]> ...   [--window LO HI]
Prints one JSON line per trace.  These are the values stored in Experiment_Data/fluid-model/fig*_model_runs.json."""
import sys, re, json, math, argparse, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trace_stream import stream

XRE = re.compile(r'^(x|xdel)_\d+$')


def fifo_metrics(path, lo=2.0, hi=math.inf):
    d = stream(path, want={'t_index', 'stp', 'senders', 'env_C_pkts_per_ms', 'y', 'p', 'q', 'tau', 'p_phys', 'link_latency', 'source_latency_range',
                           lambda k: k.startswith('xdel_')}, numeric={'t_index', 'y', 'p', 'q', 'tau', 'p_phys', lambda k: k.startswith('xdel_')})
    slr = d['source_latency_range']; assert abs(float(slr[0]) - float(slr[1])) < 1e-12, 'unequal source latencies'
    D = 2 * (float(d['link_latency']) + float(slr[0]))                                   # base RTT [ms]
    t = np.frombuffer(d['t_index']) * float(d['stp']) / 1000; s = (t >= lo) & (t < hi); N = int(d['senders']); C = float(d['env_C_pkts_per_ms'])
    y = np.frombuffer(d['y']); tau = np.frombuffer(d['tau'])
    xd = [np.frombuffer(d[f'xdel_{i}'])[s].mean() for i in range(N)]
    r = np.array([v / 100 * C * 1448 / 1514 for v in xd])
    o = dict(util=float(sum(xd) / 100), J=float(r.sum() ** 2 / (N * (r ** 2).sum())) if N > 1 else 1.0, q=float((tau[s] - D).mean()))
    qq = np.frombuffer(d['q']); full = (qq >= 100.0 * (1 - 1e-7)) & (y > 100.0)          # q in % of the buffer, y in % of C
    o['loss_overflow'] = float(100 * np.where(full[s], y[s] - 100.0, 0.0).sum() / y[s].sum())
    o['loss_phys'] = float(100 * (np.frombuffer(d['p_phys'])[s] / 100 * y[s]).mean() / y[s].mean()) if 'p_phys' in d else float('nan')
    return o


def coexistence_metrics(path, lo=80.0, hi=120.0):
    d = stream(path, want={'t_index', 'stp', 'senders', 'cc_combination', lambda k: bool(XRE.match(k))}, numeric={'t_index', lambda k: bool(XRE.match(k))})
    N = int(d['senders']); cc = d['cc_combination']; t = np.frombuffer(d['t_index']) * float(d['stp']) / 1e3
    XD = np.array([np.frombuffer(d[f'xdel_{i}'] if f'xdel_{i}' in d else d[f'x_{i}']) for i in range(N)])
    bbr = np.array([c.startswith('BBR') for c in cc]); s = (t >= lo) & (t < hi)
    md = XD[:, s].mean(1)
    return dict(jain=float(md.sum() ** 2 / (len(md) * (md ** 2).sum())), bbr_share=float(100 * md[bbr].sum() / md.sum()))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('traces', nargs='+'); ap.add_argument('--window', type=float, nargs=2, default=None); a = ap.parse_args()
    for p in a.traces:
        cc = stream(p, want={'cc_combination'})['cc_combination']
        if any(c == 'CUBIC' for c in cc):
            m = coexistence_metrics(p, *(a.window or (80.0, 120.0)))
        else:
            m = fifo_metrics(p, *(a.window or (2.0, math.inf)))
        print(json.dumps(dict(trace=p, **m)), flush=True)
