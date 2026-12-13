"""Figure 3: BBRv3-CUBIC coexistence at 1 BDP (100 Mb/s, 100 ms), 1-5 BBRv3 vs 1-5 CUBIC flows.
(a) our BBRv3 model, (b) BBRv3 experiment.  Cells: long-term Jain's index (top, colour) and aggregate BBRv3 share (bottom); mean of
3 model seeds / 3 Linux trials.
Inputs: Experiment_Data/fluid-model/fig3_model_runs.json, Experiment_Data/linux/fig3_linux_trials.json.  Output: Plots/fig3.{pdf,png}."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import load, save, W, H, HEAT_BOTTOM, HEAT_TOP, FONT, CMAP, NORM, tc, check_layout, mean_min_max

plt.rcParams.update(dict(FONT, **{'font.size': 6.2, 'axes.labelsize': 6.2, 'axes.titlesize': 6.2, 'xtick.labelsize': 6.0, 'ytick.labelsize': 6.0,
                                  'axes.linewidth': 0.0}))
MOD_RUNS = load('fluid-model', 'fig3_model_runs.json')['runs']; LX_RUNS = load('linux', 'fig3_linux_trials.json')['runs']


def cell(runs, b, c, key):
    r = runs[f'fig3_bbrv3_{b}_cubic_{c}']; vals = [r[k][key] for k in sorted(r)]
    assert len(vals) == 3, (b, c, key)
    return mean_min_max(vals)[0]


EXP = np.array([[cell(LX_RUNS, b, c, 'jain') for c in range(1, 6)] for b in range(1, 6)])
MOD = np.array([[cell(MOD_RUNS, b, c, 'jain') for c in range(1, 6)] for b in range(1, 6)])
SEXP = [[f"{cell(LX_RUNS, b, c, 'bbr_share'):.0f}%" for c in range(1, 6)] for b in range(1, 6)]
SMOD = [[f"{cell(MOD_RUNS, b, c, 'bbr_share'):.0f}%" for c in range(1, 6)] for b in range(1, 6)]
panels = [(MOD, SMOD, '(a) BBRv3 model (ours)'), (EXP, SEXP, '(b) BBRv3 experiment')]

Wf = W[3]; nrow = ncol = 5; left, gap, right = 0.25, 0.07, 0.015
pw = (Wf - left - gap - right) / 2; ph = H - HEAT_BOTTOM - HEAT_TOP
fig = plt.figure(figsize=(Wf, H)); x = left; heads = []; cells = []
for k, (M, Sm, title) in enumerate(panels):
    ax = fig.add_axes([x / Wf, HEAT_BOTTOM / H, pw / Wf, ph / H])
    ax.pcolormesh(np.arange(ncol + 1) - 0.5, np.arange(nrow + 1) - 0.5, M[::-1], cmap=CMAP, norm=NORM, shading='flat', edgecolors='face', linewidth=0.25)
    ax.set_xlim(-0.5, ncol - 0.5); ax.set_ylim(nrow - 0.5, -0.5)
    for r in range(nrow):
        for c in range(ncol):
            i = nrow - 1 - r; v = M[i, c]
            t = ax.text(c, r - 0.16, f'{v:.2f}', ha='center', va='center', fontsize=5.8, color=tc(v))
            ax.text(c, r + 0.24, Sm[i][c], ha='center', va='center', fontsize=4.8, color=tc(v))
            cells.append((t, (ax.transData.transform((c - 0.5, 0))[0], ax.transData.transform((c + 0.5, 0))[0])))
    ax.set_xticks(range(ncol)); ax.set_xticklabels([str(c) for c in range(1, 6)]); ax.set_yticks(range(nrow))
    ax.set_yticklabels([str(b) for b in range(1, 6)][::-1] if k == 0 else []); ax.tick_params(length=0, pad=1.5)
    heads.append(ax.set_title(title, pad=3.0))
    if k == 0: ax.set_ylabel('BBRv3 flows', labelpad=2)
    ax.set_xlabel('CUBIC flows', labelpad=1.5)
    x += pw + gap
check_layout(fig, cells, heads, min_gap_in=0.06)
save(fig, 'fig3')
