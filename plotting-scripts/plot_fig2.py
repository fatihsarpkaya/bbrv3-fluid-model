"""Figure 2: link utilization, mean queueing delay, packet loss and Jain's index vs buffer size at 100-ms base RTT, for the
Linux experiment, our BBRv3 model and the BBRv2 model.  Each metric is a pair of panels, 1 flow | 10 flows, sharing a y axis,
except Jain's index, shown for 10 flows only (a single flow's index is 1 by definition); colour and marker give the system.
Points are means of the three model seeds / three Linux trials, bars their min-max range.
Inputs: Experiment_Data/fluid-model/fig2_model_runs.json, Experiment_Data/linux/fig2_linux_trials.json.  Output: Plots/fig2.{pdf,png}."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from common import load, save, W, check_layout

MOD = load('fluid-model', 'fig2_model_runs.json')['runs']; LX = load('linux', 'fig2_linux_trials.json')['trials']
BV = [0.5, 1, 2, 4, 8]
LOSS_KEY = 'loss_overflow'                 # model loss = volume dropped by the full buffer / arriving volume
MODEL_KEY = {'util': 'util', 'q': 'q', 'loss': LOSS_KEY, 'J': 'J'}
LINUX_KEY = {'util': 'util', 'q': 'qdelay_ms', 'loss': 'loss_pct', 'J': 'jain'}
SCALE = {'util': 100, 'q': 1, 'loss': 1, 'J': 1}


def model_runs(sys_, n, bv):
    r = MOD[f"fig2_{sys_}_{'1flow' if n == 1 else '10flows'}_{bv:g}bdp"]
    return [r[k] for k in ('1', '2', '3')]


def linux_runs(n, bv):
    rr = [t for t in LX if t['N'] == n and t['bdp'] == bv]
    assert len(rr) == 3, (n, bv)
    return rr


def series(sysk, n, key):
    """mean, min and max over the three runs at each buffer size"""
    ys, lo, hi = [], [], []
    for bv in BV:
        if sysk == 'lx': v = [t[LINUX_KEY[key]] for t in linux_runs(n, bv)]
        else: v = [r[MODEL_KEY[key]] for r in model_runs('bbrv2' if sysk == 'v2' else 'bbrv3', n, bv)]
        v = np.array(v, float) * SCALE[key]; ys.append(v.mean()); lo.append(v.min()); hi.append(v.max())
    ys, lo, hi = np.array(ys), np.array(lo), np.array(hi)
    assert np.all(lo <= ys + 1e-12) and np.all(ys <= hi + 1e-12), ('mean outside min-max', sysk, n, key)
    return ys, lo, hi


plt.rcParams.update({'font.family': 'serif', 'font.serif': ['DejaVu Serif'], 'font.size': 6.5, 'axes.labelsize': 6.3, 'axes.titlesize': 6.3,
    'axes.linewidth': 0.55, 'xtick.labelsize': 5.8, 'ytick.labelsize': 5.8, 'pdf.fonttype': 42})
COL = {'lx': '#6e6e6e', 'fin': '#2a78d6', 'v2': '#eb6834'}     # experiment in neutral grey, the two models in colour
MRK = {'lx': 'o', 'fin': 's', 'v2': '^'}
LAB = {'lx': 'BBRv3 experiment', 'fin': 'BBRv3 model', 'v2': 'BBRv2 model'}
ORDER = ('v2', 'fin', 'lx')                # drawing order: the experiment on top
style = lambda k: dict(color=COL[k], ls='-', lw=0.9, marker=MRK[k], ms=2.3, mew=0.6, mec=COL[k], mfc=COL[k])
EB_LW = 0.55                               # error-bar line width (pt); bars take the colour of their line and have no caps

FIG_H = 1.81                               # in
fig = plt.figure(figsize=(W[2], FIG_H))
outer = fig.add_gridspec(2, 2, left=0.125, right=0.992, bottom=0.165, top=0.845, wspace=0.36, hspace=0.16)
METRICS = [('Utilization [%]', 'util', (90, 100), [90, 95, 100]), ('Delay [ms]', 'q', (0, 120), [0, 50, 100]),
           ('Loss [%]', 'loss', (0, 0.75), [0, 0.3, 0.6]), ("Jain's index", 'J', (0.78, 1.005), [0.8, 0.9, 1.0])]
top_axes = []
for idx, (name, key, ylim, yticks) in enumerate(METRICS):
    row = idx // 2
    inner = outer[row, idx % 2].subgridspec(1, 2, wspace=0.10)
    for j, n in enumerate((1, 10)):
        if key == 'J' and n == 1: continue                 # a single flow's Jain's index is 1 by definition: no panel
        ax = fig.add_subplot(inner[0, j])
        for sysk in ORDER:
            ys, lo, hi = series(sysk, n, key)
            assert lo.min() >= ylim[0] - 1e-9 and hi.max() <= ylim[1] + 1e-9, ('bar outside the axis', name, n, sysk)
            ax.plot(BV, ys, clip_on=False, zorder=3 + ORDER.index(sysk), **style(sysk))
            d = hi > lo                                    # no bar where the three runs are identical (zero loss)
            if d.any():
                ax.errorbar(np.array(BV)[d], ys[d], yerr=[(ys - lo)[d], (hi - ys)[d]], fmt='none', ecolor=COL[sysk], elinewidth=EB_LW,
                            capsize=0, clip_on=False, zorder=2)
        ax.set_xscale('log', base=2); ax.set_xticks(BV); ax.minorticks_off(); ax.set_ylim(*ylim); ax.set_yticks(yticks)
        # the end labels 0.5 and 8 would collide between neighbouring panels
        ax.set_xticklabels(['', '1', '2', '4', ''] if row == 1 else [''] * 5)
        ax.grid(axis='y', color='#dddddd', lw=0.45, zorder=0)
        for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
        ax.tick_params(pad=1.0, length=1.6, width=0.5)
        if j == 0 or key == 'J': ax.set_ylabel(name, labelpad=1.5)   # the Jain's index panel has no left partner
        else: ax.tick_params(labelleft=False)              # the pair shares its y axis
        if row == 0: ax.set_title('1 flow' if n == 1 else '10 flows', pad=2.0); top_axes.append(ax)
fig.text(0.5, 0.012, 'Buffer size [BDP]', ha='center', va='bottom', fontsize=6.3)
leg = fig.legend([Line2D([], [], **style(k)) for k in ('lx', 'fin', 'v2')], [LAB[k] for k in ('lx', 'fin', 'v2')], loc='upper center', ncol=3,
                 frameon=False, bbox_to_anchor=(0.5, 1.005), fontsize=5.9, columnspacing=0.7, handlelength=1.4, handletextpad=0.3,
                 borderaxespad=0.1)
R = check_layout(fig)
assert leg.get_window_extent(R).y0 > min(ax.title.get_window_extent(R).y1 for ax in top_axes), 'legend overlaps the top panel titles'
save(fig, 'fig2')
