"""Figure 1: single-flow probing dynamics at 30-ms RTT with a 2-BDP drop-tail buffer: BBRv2 model, our BBRv3 model, BBRv3
experiment (Linux).  Pacing gain, router queue (% of the buffer), RTT excess (% of the minimum RTT) and loss over a 15-s window.
Inputs: Experiment_Data/fluid-model/fig1_*_s1.json.gz (model traces) and Experiment_Data/linux/fig1_single_flow_30ms.tar.xz
(FABRIC trials 500-502: iperf3 result, kernel BBR trace, ss log, router queue log).  Output: Plots/fig1.{pdf,png}, drawn at
the IEEEtran column width (252 pt).
The Linux window is the most regular stretch with the maximum probe count and no drops (criterion B below); the models are
aligned on the first probe of that window.  Linux signals: pacing gain from the kernel trace's phase timeline (UP 1.25,
DOWN 232/256, else 1.0), queue = router backlog / 750,000 B, loss = router drops / (drops + sent) per 10 ms, RTT excess =
(srtt - minrtt) / minrtt from ss."""
import io, json, re, os, tarfile, gzip
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from common import DATA, save

LXARCH = os.path.join(DATA, 'linux', 'fig1_single_flow_30ms.tar.xz'); LXDIR = 'fig1_single_flow_30ms'
STEM = 'bbr_mod_cubic_2.0_100_30_FIFO_none_0_0_0_1_1_0_0'
RSTEM = 'cubic_bbr_mod_2.0_100_30_FIFO_none_0_0_0_1_1_0_0'
TRIALS = {'500': dict(ss_delay=0.0156, router_off=-0.0061),      # per-trial clock offsets of the ss and router logs
          '501': dict(ss_delay=0.0157, router_off=-0.0076),
          '502': dict(ss_delay=0.0167, router_off=-0.0075)}
BUF_B = 750000.0; BUF_PKT = BUF_B / 1514
GAIN = {('PROBE_BW', 0): 1.25, ('PROBE_BW', 1): 232 / 256, ('PROBE_BW', 2): 1.0, ('PROBE_BW', 3): 1.0,
        ('PROBE_RTT', None): 1.0, ('STARTUP', None): 2.77344, ('DRAIN', None): 1 / 2.77344}
MODES = {0: 'STARTUP', 1: 'DRAIN', 2: 'PROBE_BW', 3: 'PROBE_RTT'}
W = 15.0; GRID = 0.01
SIG_4 = [('Pacing gain', '#2a78d6', '-', 1.0), ('Queue', '#eb6834', (0, (3.4, 1.4)), 1.0),
         ('RTT excess', '#1baf7a', (0, (5, 1.2, 1, 1.2)), 1.0), ('Loss', '#4a3aa7', (0, (1.3, 1.3)), 1.1)]
C_INK, C_MUTE = '#1a1a1a', '#5a5a5a'

TAR = tarfile.open(LXARCH, 'r:xz'); MEMBERS = {m.name: m for m in TAR.getmembers()}
def text(name): return TAR.extractfile(MEMBERS[f'{LXDIR}/{name}']).read().decode(errors='replace')


def parse_trial(tr):
    p = TRIALS[tr]
    res = json.loads(text(f'{STEM}_{tr}-result.json'))
    port = str(res['start']['connected'][0]['local_port'])
    # ---- kernel BBR trace: phase timeline -> pacing-gain steps, UP episodes, ProbeRTT episodes
    ev = []
    for line in text(f'{STEM}_{tr}-bbrdiag/trace.txt').splitlines(True):
        if 'bbrdiag' not in line: continue
        kv = dict(re.findall(r'(\w+)=([-\w\.]+)', line.split('bbrdiag ')[1]))
        if kv.get('sport') != port: continue
        kv['t'] = int(kv['real_ns']) / 1e9
        ev.append(kv)
    t0 = ev[0]['t']                                   # INIT of the data socket
    for e in ev: e['t'] -= t0
    mode, phase = 'STARTUP', None
    steps = [(0.0, GAIN[('STARTUP', None)])]
    ups, prtts = [], []
    up_open = None; prtt_open = None
    for i, e in enumerate(ev):
        tm, tp = int(e.get('to_mode', -1)), int(e.get('to_phase', -1))
        if e['ev'] == 'MODE' and tm >= 0:
            if i == 0 and tm == 3: continue           # logging artifact at socket start
            new = MODES[tm]
            if new == 'PROBE_RTT': prtt_open = e['t']
            if mode == 'PROBE_RTT' and new != 'PROBE_RTT' and prtt_open is not None:
                prtts.append((prtt_open, e['t'])); prtt_open = None
            mode = new
            if mode != 'PROBE_BW': phase = None
        if tp >= 0: phase = tp
        if e['ev'] == 'UP_ENTER': up_open = e['t']
        if e['ev'] == 'UP_EXIT' and up_open is not None:
            ups.append((up_open, e['t'], e['reason'])); up_open = None
        g = GAIN.get((mode, phase if mode == 'PROBE_BW' else None), 1.0)
        if g != steps[-1][1]: steps.append((e['t'], g))
    # ---- ss log of the data socket
    S, ct, cp = [], None, None
    for line in text(f'{STEM}_{tr}-ss.txt').splitlines(True):
        m = re.match(r'^(\d+\.\d+) tcp', line)
        if m:
            ct = float(m.group(1)); pm = re.search(r'\d+\.\d+\.\d+\.\d+:(\d+) ', line); cp = pm.group(1) if pm else None; continue
        if 'bbr' in line and ct is not None and cp == port:
            g = lambda pat: (float(mm.group(1)) if (mm := re.search(pat, line)) else np.nan)
            S.append((ct - p['ss_delay'] - t0, g(r'pacing_gain:([\d.]+)'), g(r'\bunacked:(\d+)'), g(r'\brtt:([\d.]+)/'), g(r'\bminrtt:([\d.]+)'), g(r'\bcwnd:(\d+)')))
    S = np.array(S, float)
    # ---- router queue log
    R = np.loadtxt(io.StringIO(text(f'{RSTEM}_{tr}_fifo.log')), skiprows=1)
    rt = R[:, 0] - p['router_off'] - t0                # router clock -> sender clock
    queue = R[:, 3] / BUF_B * 100
    dd = np.diff(R[:, 4], prepend=R[0, 4]); ds = np.diff(R[:, 5], prepend=R[0, 5])
    with np.errstate(invalid='ignore', divide='ignore'):
        loss = np.where(dd + ds > 0, 100.0 * dd / (dd + ds), 0.0)
    return dict(tr=tr, port=port, t0=t0, ev=ev, steps=steps, ups=ups, prtts=prtts, ss=S, rt=rt, queue=queue, loss=loss, drops=R[:, 4], sent=R[:, 5],
                goodput=res['end']['sum_received']['bits_per_second'] / 1e6, retrans=res['end']['sum_sent'].get('retransmits', 0))


def gain_on(steps, t):
    ts = np.array([s[0] for s in steps]); gs = np.array([s[1] for s in steps])
    idx = np.searchsorted(ts, t, side='right') - 1
    return gs[np.clip(idx, 0, len(gs) - 1)] * 100


def linux_grid(L, a):
    t = a + np.arange(0, W, GRID)
    gain = gain_on(L['steps'], t)
    queue = np.interp(t, L['rt'], L['queue'])
    rttx = np.interp(t, L['ss'][:, 0], (L['ss'][:, 3] - L['ss'][:, 4]) / L['ss'][:, 4] * 100)
    loss = np.interp(t, L['rt'], L['loss'])
    return t - a, gain, queue, rttx, loss


def model_series(name):
    d = json.load(gzip.open(os.path.join(DATA, 'fluid-model', f'{name}_s1.json.gz'), 'rt'))
    t = np.asarray(d['t_index'], float) * d['stp'] / 1e3
    rtprop = 2 * d['link_latency'] + 2 * d['source_latency_range'][0]
    gain = np.asarray(d['xpcg_0'], float) / np.asarray(d['xbtl_0'], float) * 100
    return dict(t=t, gain=gain, queue=np.asarray(d['q'], float), rttx=(np.asarray(d['tau_0'], float) / rtprop - 1) * 100,
                loss=np.asarray(d.get('p_phys', d['p']), float), ev=d.get('bbr3_up_events', {}).get('0', []), mup=np.asarray(d.get('mup_0', np.zeros(len(t))), float))


def model_grid(M, a):
    t = a + np.arange(0, W, GRID)
    f = lambda y: np.interp(t, M['t'], y)
    return t - a, f(M['gain']), f(M['queue']), f(M['rttx']), f(M['loss'])


# ---------------- figure layout: the column width, with MARGIN of white around the drawn pixels -------------------------
COLW = 252 / 72.27 * 72                    # \columnwidth in PDF points (bp): 251.06
MARGIN = 0.5                               # white margin around the ink (bp)
FIG = dict(height=84.0 * COLW / 248.0,     # 85.04 bp
           title_pad=1.2, tick_len=1.8, tick_pad=1.0, xlabelpad=0.4, ylabelpad=0.8, ylim=(-4, 130), handlelength=1.6,
           colspacing=1.0, textpad=0.4, leg_gap=0.8, gap=7.5, fs_title=7.2, fs_label=7.6, fs_tick=7.2, fs_legend=7.6, lw=1.3,
           lw_loss=1.4)
PANELS = [('BBRv2 model', 't2', 'g2', 'q2', 'r2', 'l2', False), ('BBRv3 model (ours)', 't3', 'g3', 'q3', 'r3', 'l3', False),
          ('BBRv3 experiment', 'tl', 'gl', 'ql', 'rl', 'll', True)]
STY = {s[0]: s for s in SIG_4}


def draw(P, g, D, legend=True):
    """P: style (FIG); g: geometry in bp -- canvas W x H, panel block left x0, panel width pw, gap, axes bottom y0, axes
    height ph; D: the plotted series."""
    plt.rcParams.update({'font.family': 'serif', 'font.serif': ['DejaVu Serif'], 'font.size': P['fs_label'], 'axes.labelsize': P['fs_label'],
                         'axes.titlesize': P['fs_title'], 'axes.linewidth': 0.55, 'xtick.labelsize': P['fs_tick'], 'ytick.labelsize': P['fs_tick'],
                         'xtick.major.width': 0.6, 'ytick.major.width': 0.6, 'xtick.major.size': P['tick_len'], 'ytick.major.size': P['tick_len'],
                         'legend.fontsize': P['fs_legend'], 'pdf.fonttype': 42, 'ps.fonttype': 42})
    fig = plt.figure(figsize=(g['W'] / 72, g['H'] / 72))
    axs = []
    for k in range(3):
        rect = [(g['x0'] + k * (g['pw'] + g['gap'])) / g['W'], g['y0'] / g['H'], g['pw'] / g['W'], g['ph'] / g['H']]
        axs.append(fig.add_axes(rect, sharey=axs[0] if axs else None))
    for ax, (title, kt, kg, kq, kr, kl, is_lx) in zip(axs, PANELS):
        t, gg, q, r, l = (D[k] for k in (kt, kg, kq, kr, kl))
        ax.plot(t, gg, color=STY['Pacing gain'][1], ls=STY['Pacing gain'][2], lw=P['lw'], zorder=2, drawstyle='steps-post' if is_lx else 'default')
        ax.plot(t, q, color=STY['Queue'][1], ls=STY['Queue'][2], lw=P['lw'], zorder=2)
        ax.plot(t, r, color=STY['RTT excess'][1], ls=STY['RTT excess'][2], lw=P['lw'], zorder=3)
        ax.plot(t, l, color=STY['Loss'][1], ls=STY['Loss'][2], lw=P['lw_loss'], zorder=4)
        ax.set_title(title, pad=P['title_pad'], color=C_INK); ax.axhline(100, color='black', lw=0.6, ls=(0, (1.1, 1.6)), zorder=1)
        ax.set_xlim(0, W); ax.set_xticks([0, 5, 10, 15]); ax.set_ylim(*P['ylim']); ax.set_yticks([0, 50, 100]); ax.tick_params(pad=P['tick_pad'])
        ax.grid(axis='y', color='#dddddd', lw=0.5, zorder=0)
        for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
        for sp in ('left', 'bottom'): ax.spines[sp].set_color('#8a8a8a')
        ax.tick_params(colors=C_MUTE); ax.set_xlabel('Time [s]', color=C_INK, labelpad=P['xlabelpad'])
    axs[0].set_ylabel('%', color=C_INK, labelpad=P['ylabelpad']); axs[0].set_xticklabels(['0', '5', '10', '15'])
    for ax in axs[1:]: ax.set_xticklabels(['', '5', '10', '15']); ax.tick_params(labelleft=False)
    leg = None
    if legend:
        fig.canvas.draw(); R = fig.canvas.get_renderer()
        y_lab = min(ax.xaxis.label.get_window_extent(R).y0 for ax in axs) / fig.dpi * 72          # bottom of the x labels (bp)
        xc = (g['x0'] + (3 * g['pw'] + 2 * g['gap']) / 2) / g['W']                               # centre of the panel block
        handles = [Line2D([], [], color=c, ls=ls, lw=P['lw_loss'] if n == 'Loss' else P['lw']) for n, c, ls, _w in SIG_4]
        leg = fig.legend(handles, [s[0] for s in SIG_4], loc='upper center', ncol=4, frameon=False, handlelength=P['handlelength'],
                         columnspacing=P['colspacing'], handletextpad=P['textpad'], borderpad=0, borderaxespad=0,
                         bbox_to_anchor=(xc, (y_lab - P['leg_gap']) / g['H']))
        for tx in leg.get_texts(): tx.set_color(C_INK)
    return fig, axs, leg


def ink(fig, dpi=1440):
    """Bounding box of the drawn pixels (bp, origin bottom left): x0, y0, x1, y1."""
    buf = io.BytesIO(); fig.savefig(buf, format='png', dpi=dpi, facecolor='white'); buf.seek(0)
    a = plt.imread(buf)[..., :3]; m = (a < 250 / 255).any(axis=2); ys, xs = np.where(m); h = a.shape[0]; k = 72 / dpi
    return np.array([xs.min() * k, (h - ys.max() - 1) * k, (xs.max() + 1) * k, (h - ys.min()) * k])


def layout(P, D):
    """Panel geometry (bp) that leaves MARGIN between the ink and every edge of the COLW x height canvas."""
    g = dict(W=COLW, H=P['height'], x0=24.0, pw=70.0, gap=P['gap'], y0=30.0, ph=48.0)
    for it in range(12):
        fig, axs, leg = draw(P, g, D, legend=False); ih = ink(fig); plt.close(fig)     # horizontal: everything but the legend
        fig, axs, leg = draw(P, g, D); ia = ink(fig); plt.close(fig)                   # vertical: the legend is the bottom row
        x1 = g['x0'] + 3 * g['pw'] + 2 * g['gap']; y1 = g['y0'] + g['ph']
        lo, ro, bo, to = g['x0'] - ih[0], ih[2] - x1, g['y0'] - ia[1], ia[3] - y1
        new = dict(g, x0=MARGIN + lo, y0=MARGIN + bo)
        new['pw'] = (COLW - MARGIN - ro - new['x0'] - 2 * g['gap']) / 3
        new['ph'] = g['H'] - MARGIN - to - new['y0']
        d = max(abs(new[k] - g[k]) for k in ('x0', 'pw', 'y0', 'ph')); g = new
        if d < 0.02: break
    return g, it


if __name__ == '__main__':
    LT = {tr: parse_trial(tr) for tr in TRIALS}
    M3 = model_series('fig1_bbrv3_1flow_2bdp_30ms'); M2 = model_series('fig1_bbrv2_1flow_2bdp_30ms')
    # ---------------- per-trial statistics (whole run, after startup: UP starts >= 3 s) --------------
    print('=== per-trial statistics (FABRIC, 60-s runs)')
    for tr, L in LT.items():
        ups = [u for u in L['ups'] if u[0] >= 3.0]
        durs = np.array([(u[1] - u[0]) * 1e3 for u in ups]); causes = {}
        for u in ups: causes[u[2]] = causes.get(u[2], 0) + 1
        starts = np.array([u[0] for u in ups]); per = np.diff(starts)
        pq, pr = [], []
        for i, s0 in enumerate(starts[:-1]):
            s1 = starts[i + 1]; m = (L['rt'] >= s0) & (L['rt'] < s1); pq.append(L['queue'][m].max())
            ms = (L['ss'][:, 0] >= s0) & (L['ss'][:, 0] < s1); pr.append((((L['ss'][ms, 3] - L['ss'][ms, 4]) / L['ss'][ms, 4]) * 100).max())
        print(dict(trial=tr, goodput_Mbps=round(L['goodput'], 2), probes=len(ups), up_ms_med=round(float(np.median(durs)), 1), up_ms_min=round(float(durs.min()), 1),
                   up_ms_max=round(float(durs.max()), 1), causes=causes, period_med_s=round(float(np.median(per)), 2), period_min_s=round(float(per.min()), 2),
                   period_max_s=round(float(per.max()), 2), queue_pk_med=round(float(np.median(pq)), 1), queue_pk_max=round(float(max(pq)), 1),
                   rttx_pk_med=round(float(np.median(pr)), 1), rttx_pk_max=round(float(max(pr)), 1), router_drops=int(L['drops'][-1]), iperf_retrans=int(L['retrans']),
                   probertt_episodes=len(L['prtts']), probertt_ms_med=round(float(np.median([(b - a) * 1e3 for a, b in L['prtts']])), 0) if L['prtts'] else None,
                   minrtt_ms=round(float(np.nanmin(L['ss'][:, 4])), 2)))
    # ---- criterion B: most regular Linux stretch at full probe count, no drops; model aligned on the first probe
    candB = []
    for tr, L in LT.items():
        a_max = min(L['ss'][-1, 0], L['rt'][-1]) - W - 0.5
        for a in np.arange(3.0, a_max, 0.1):
            st = np.array([u[0] for u in L['ups'] if a <= u[0] < a + W]); n = len(st)
            if n < 6: continue
            m = (L['rt'] >= a) & (L['rt'] < a + W)
            dropped = float(L['drops'][m][-1] - L['drops'][m][0]) if m.any() else 0.0
            if dropped > 0: continue
            iv = np.diff(st); cv = float(iv.std() / iv.mean())
            pq = [L['queue'][(L['rt'] >= s0) & (L['rt'] < s1)].max() for s0, s1 in zip(st[:-1], st[1:])]
            candB.append((n, -cv, tr, round(float(a), 2), round(cv, 3), round(float(np.median(pq)), 1), round(float(iv.mean()), 2)))
    candB.sort(reverse=True)
    ties = [c for c in candB if c[0] == candB[0][0] and c[1] == candB[0][1]]
    n, _, tr, a, cv, pqm, ivm = ties[len(ties) // 2]          # middle of the tied starts (same probes)
    L = LT[tr]
    first_l = min(u[0] for u in L['ups'] if a <= u[0] < a + W) - a
    ups3 = np.array([e['t_ms'] / 1e3 for e in M3['ev'] if e['event'] == 'up_entry'])
    b = float(ups3[ups3 - first_l >= 5.0][0] - first_l)
    ev2g = M2['gain']; ups2 = M2['t'][1:][(np.diff((ev2g > 110).astype(int)) == 1)]
    b2 = float(ups2[ups2 - first_l >= 5.0][0] - first_l)
    tl, gl, ql, rl, ll = linux_grid(L, a); t3, g3, q3, r3, l3 = model_grid(M3, b); t2, g2, q2, r2, l2 = model_grid(M2, b2)
    ups_w = [u for u in L['ups'] if a <= u[0] < a + W]
    print(f'window: Linux trial {tr} from {a} s; model from {b:.3f} s; BBRv2 model from {b2:.3f} s')
    print('Linux probes in the window: UP ms', [round((u[1] - u[0]) * 1e3, 1) for u in ups_w], 'causes', [u[2] for u in ups_w], 'intervals s', np.round(np.diff([u[0] for u in ups_w]), 2).tolist())
    print('window peaks: queue % Linux/BBRv3/BBRv2', round(ql.max(), 1), round(q3.max(), 1), round(q2.max(), 1), '| RTT excess %', round(rl.max(), 1), round(r3.max(), 1), round(r2.max(), 1),
          '| loss max %', round(ll.max(), 2), round(l3.max(), 2), round(l2.max(), 2))
    # ---------------- figure -------------------------------------------------------------------
    D = dict(t2=t2, g2=g2, q2=q2, r2=r2, l2=l2, t3=t3, g3=g3, q3=q3, r3=r3, l3=l3, tl=tl, gl=gl, ql=ql, rl=rl, ll=ll)
    g, it = layout(FIG, D)
    fig, axs, leg = draw(FIG, g, D)
    fig.canvas.draw(); R = fig.canvas.get_renderer(); px = 72 / fig.dpi
    tb = [ax.title.get_window_extent(R) for ax in axs]
    title_gaps = [(tb[i + 1].x0 - tb[i].x1) * px for i in range(2)]
    assert min(title_gaps) >= 5.0, ('panel titles closer than 5 pt', title_gaps)
    clear15 = [(axs[k + 1].get_window_extent(R).x0 - axs[k].get_xticklabels()[-1].get_window_extent(R).x1) * px for k in range(2)]
    assert min(clear15) >= 2.5, ('the 15 tick label is closer than 2.5 pt to the next panel', clear15)
    assert leg.get_window_extent(R).y1 < min(ax.xaxis.label.get_window_extent(R).y0 for ax in axs), 'legend overlaps the x labels'
    a = ink(fig)
    assert abs(a[0] - MARGIN) < 0.1 and abs(COLW - a[2] - MARGIN) < 0.1 and abs(a[1] - MARGIN) < 0.1 and abs(g['H'] - a[3] - MARGIN) < 0.1, \
        ('ink margins (bp)', a)
    print(f"figure {COLW:.2f} x {g['H']:.2f} bp, panels {g['pw']:.2f} x {g['ph']:.2f} bp, layout iterations {it + 1}")
    save(fig, 'fig1')
