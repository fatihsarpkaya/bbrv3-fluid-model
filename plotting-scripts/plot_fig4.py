"""Figure 4: one BBR flow vs one CUBIC flow (100 Mb/s, 100 ms) vs buffer size, as one heat map whose columns are the systems:
BBRv2 model, our BBRv3 model, BBRv3 experiment (tick labels BBRv2 | BBRv3 | BBRv3, grouped under "model" and "experiment").
Cells: long-term Jain's index (top, colour) and BBR share (bottom); mean of 3 model seeds / 3 Linux trials.  The colour bar at the
right is shared with Figure 3.  Inputs: Experiment_Data/fluid-model/fig4_model_runs.json, Experiment_Data/linux/fig4_linux_trials.json.
Output: Plots/fig4.{pdf,png}."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import load, save, W, H, HEAT_BOTTOM, HEAT_TOP, FONT, CMAP, NORM, TICKS, tc, check_layout, mean_min_max

plt.rcParams.update(dict(FONT, **{'font.size': 6.2, 'axes.labelsize': 6.2, 'axes.titlesize': 6.2, 'xtick.labelsize': 6.0, 'ytick.labelsize': 6.0,
                                  'axes.linewidth': 0.0}))
MOD_RUNS = load('fluid-model', 'fig4_model_runs.json')['runs']; LX_RUNS = load('linux', 'fig4_linux_trials.json')['runs']
BV = ['0.5', '1', '2', '4', '8']
SYS = ['bbrv2', 'bbrv3', 'experiment']               # column order: models first, experiment last


def cell(sys_, b, key):
    runs = LX_RUNS if sys_ == 'experiment' else MOD_RUNS
    r = runs[f"fig4_{'bbrv3' if sys_ == 'experiment' else sys_}_1_cubic_1_{b}bdp"]; vals = [r[k][key] for k in sorted(r)]
    assert len(vals) == 3, (sys_, b, key)
    return mean_min_max(vals)[0]


Wf = W[4]; nrow = len(BV); ncol = len(SYS); left, cbgap, cbw, right = 0.27, 0.07, 0.07, 0.30
bw = Wf - left - cbgap - cbw - right; ph = H - HEAT_BOTTOM - HEAT_TOP     # width and height of the cell block (in)
fig = plt.figure(figsize=(Wf, H)); cells = []
ax = fig.add_axes([left / Wf, HEAT_BOTTOM / H, bw / Wf, ph / H])
M = np.array([[cell(s, b, 'jain') for s in SYS] for b in BV]); Sh = [[f"{cell(s, b, 'bbr_share'):.0f}%" for s in SYS] for b in BV]
im = ax.pcolormesh(np.arange(ncol + 1) - 0.5, np.arange(nrow + 1) - 0.5, M[::-1], cmap=CMAP, norm=NORM, shading='flat', edgecolors='face', linewidth=0.25)
ax.set_xlim(-0.5, ncol - 0.5); ax.set_ylim(nrow - 0.5, -0.5)
ax.vlines([0.5, 1.5], -0.5, nrow - 0.5, color='white', lw=1.1, zorder=3)       # thin white separators between the systems
for r in range(nrow):
    for c in range(ncol):
        i = nrow - 1 - r; v = M[i, c]
        t = ax.text(c, r - 0.16, f'{v:.2f}', ha='center', va='center', fontsize=6.6, color=tc(v))
        ax.text(c, r + 0.24, Sh[i][c], ha='center', va='center', fontsize=5.2, color=tc(v))
        cells.append((t, (ax.transData.transform((c - 0.5, 0))[0], ax.transData.transform((c + 0.5, 0))[0])))
ax.set_yticks(range(nrow)); ax.set_yticklabels(BV[::-1]); ax.set_ylabel('Buffer size [BDP]', labelpad=2)
ax.set_xticks(range(ncol)); ax.tick_params(length=0, pad=1.5)
# grouped x axis: equally wide tick labels BBRv2 | BBRv3 | BBRv3, a rule under each group, and the group names under the rules
ax.set_xticklabels(['BBRv2', 'BBRv3', 'BBRv3'])
xt = ax.get_xaxis_transform()                        # x in data (column) units, y in axes fractions
fig.canvas.draw(); R = fig.canvas.get_renderer(); dpi = fig.dpi
y_ticks = min(l.get_window_extent(R).y0 for l in ax.get_xticklabels()) / dpi          # bottom of the tick labels (in)
RULE_GAP, TEXT_GAP = 1.7 / 72, 1.5 / 72                                               # tick labels -> rule -> group label (in)
fy = lambda y_in: (y_in - HEAT_BOTTOM) / ph                                           # inches from the canvas bottom -> axes fraction
y_rule = y_ticks - RULE_GAP
heads = []
for name, c0, c1 in [('model', 0, 1), ('experiment', 2, 2)]:
    ax.plot([c0 - 0.40, c1 + 0.40], [fy(y_rule)] * 2, transform=xt, color='black', lw=0.45, clip_on=False, solid_capstyle='butt')
    heads.append(ax.text((c0 + c1) / 2, fy(y_rule - TEXT_GAP), name, transform=xt, ha='center', va='top', fontsize=6.2))
x_cb = left + bw + cbgap
cax = fig.add_axes([x_cb / Wf, HEAT_BOTTOM / H, cbw / Wf, ph / H]); cb = fig.colorbar(im, cax=cax, orientation='vertical'); cb.set_ticks(TICKS)
cb.ax.tick_params(length=1.8, pad=1.2, labelsize=6.0, width=0.4); cb.outline.set_linewidth(0.4); cb.set_label("Jain's fairness index", labelpad=2.5, fontsize=6.2)
R = check_layout(fig, cells, heads, min_gap_in=0.03)
tl = [l.get_window_extent(R) for l in ax.get_xticklabels()]
assert all(tl[i].x1 + 0.02 * fig.dpi < tl[i + 1].x0 for i in range(len(tl) - 1)), 'x tick labels closer than 0.02 in'
save(fig, 'fig4')
