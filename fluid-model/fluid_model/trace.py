"""Write a run as a gzipped JSON trace, sampled every 1 ms.

Rates (x, xdel, xbtl, xpcg, xmax, fbw, y) are in % of the link capacity, the queue q in % of the buffer, the loss p
(smoothed signal) and p_phys (physical) in %, windows and inflight (w, v, whi, wlo, wmax) in packets, tau in ms, tmin in
% above the base RTT, mprt/mcrs/mdwn in % (0 or 100). bbr3_up_events holds each BBRv3 flow's phase transitions at full
resolution.
"""
import gzip
import json

from fluid_model.names import *

MSSms_to_Mbps = 1514*8*1000/1e6


def dump_trace(cfg, cmb, env, state, path):
    t_range = [k for k in range(cfg[T]) if k >= cfg[start] and k % int(1 / cfg[stp]) == 0]

    d = {
        'name': cfg['name'],
        'senders': env[N],
        'link_capacity': env[C]*MSSms_to_Mbps,
        'link_latency': env[DL],
        'cc_combination': env[CC],
        'switch_buffer': cmb[B],
        'qdisc': env[AQM],
        'source_latency_range': env[SLR],
        'stp': cfg[stp],
        'env_C_pkts_per_ms': env[C],
        't_index': t_range,
        y: [state[y][k]/env[C]*100 for k in t_range],
        q: [state[q][k]/env[B]*100 for k in t_range],
        p: [state[pc][k]*100 for k in t_range],
        'p_phys': [state[p][k]*100 for k in t_range],
        tau: [state[tau][0][k] for k in t_range],
    }
    if events in state:
        d['bbr3_up_events'] = {str(i): state[events][i] for i in range(env[N]) if state[events][i]}

    for i in range(env[N]):
        f = lambda key: f'{key}_{i}'
        d[f(x)] = [state[x][i][k]/env[C]*100 for k in t_range]
        d[f(tau)] = [state[tau][i][k] for k in t_range]
        d[f(w)] = [state[w][i][k] for k in t_range]
        if env[CC][i] == CUBIC:
            d[f(s)] = [state[s][i][k]/(cfg[T]/cfg[stp])*100 for k in t_range]
            d[f(wmax)] = [state[wmax][i][k] for k in t_range]
            continue
        for key in (xbtl, xpcg, xmax, xdel):
            d[f(key)] = [state[key][i][k]/env[C]*100 for k in t_range]
        d[f(v)] = [state[v][i][k] for k in t_range]
        d[f(tstr)] = [state[tstr][i][k]/(cfg[T]*cfg[stp])*100 for k in t_range]
        d[f(tmin)] = [(state[tmin][i][k]/env[D][i]-1)*100 for k in t_range]
        d[f(mprt)] = [state[mprt][i][k]*100 for k in t_range]
        d[f(tprt)] = [state[tprt][i][k]/10000*100 for k in t_range]
        d[f(wlo)] = [state[wlo][i][k] for k in t_range]
        d[f(whi)] = [state[whi][i][k] for k in t_range]
        d[f(mdwn)] = [state[mdwn][i][k]*100 for k in t_range]
        d[f(mcrs)] = [state[mcrs][i][k]*100 for k in t_range]
        if env[CC][i] == BBR3:
            d[f(fbw)] = [state[fbw][i][k]/env[C]*100 for k in t_range]
            d[f(fbw_cnt)] = [state[fbw_cnt][i][k] for k in t_range]
            d[f(hilim)] = [state[hilim][i][k] for k in t_range]
            d[f(mup)] = [state[mup][i][k] for k in t_range]

    with gzip.open(path, 'wt') as fh:
        json.dump(d, fh, indent=4)
