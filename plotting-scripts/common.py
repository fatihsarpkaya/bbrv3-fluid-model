"""Shared paths, fonts, colour scale and layout checks of the figure scripts.
Figures 2-4 are drawn at the exact width of their minipages in the paper's one-row layout
(0.368 / 0.378 / 0.234 of the 43-pc text width) and H inches tall; Figures 3 and 4 share one colour scale."""
import os, json
import numpy as np
from matplotlib import colors
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DATA = os.path.join(ROOT, 'Experiment_Data')
PLOTS = os.path.join(ROOT, 'Plots')


def load(*parts):
    return json.load(open(os.path.join(DATA, *parts)))


def save(fig, name):
    os.makedirs(PLOTS, exist_ok=True)
    for ext in ('pdf', 'png'):
        fig.savefig(os.path.join(PLOTS, f'{name}.{ext}'), dpi=600)
    print('wrote', os.path.join(PLOTS, name + '.{pdf,png}'))


TEXTWIDTH = 516 / 72.27
FRAC = {2: 0.368, 3: 0.378, 4: 0.234}
W = {k: round(v * TEXTWIDTH, 4) for k, v in FRAC.items()}
H = 1.95
HEAT_BOTTOM, HEAT_TOP = 0.27, 0.26
FONT = {'font.family': 'serif', 'font.serif': ['DejaVu Serif'], 'pdf.fonttype': 42, 'ps.fonttype': 42}
CMAP = plt.get_cmap('RdYlGn')
NORM_XS, NORM_YS = [0, 0.4, 0.85, 1.0], [0, 0.12, 0.88, 1.0]


class PiecewiseNorm(colors.Normalize):
    """Nonlinear colour scale: the range 0.4-0.85 of Jain's index gets most of the colour map."""
    def __init__(self, xs, ys): super().__init__(vmin=xs[0], vmax=xs[-1]); self.xs = np.array(xs, float); self.ys = np.array(ys, float)
    def __call__(self, value, clip=None): return np.ma.masked_array(np.interp(np.ma.filled(np.ma.asarray(value, dtype=float), np.nan), self.xs, self.ys))
    def inverse(self, value): return np.interp(value, self.ys, self.xs)


NORM = PiecewiseNorm(NORM_XS, NORM_YS); TICKS = [0, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0]
tc = lambda v: 'white' if (lambda r, g, b: 0.2126 * r + 0.7152 * g + 0.0722 * b)(*to_rgb(CMAP(NORM(v)))) < 0.45 else 'black'


def check_layout(fig, cell_texts=(), heads=(), min_gap_in=0.03):
    """Fail if drawn content leaves the canvas, a cell text overflows its cell, or two headings come closer than min_gap_in."""
    fig.canvas.draw(); R = fig.canvas.get_renderer(); dpi = fig.dpi
    tb = fig.get_tightbbox(R); w, h = fig.get_size_inches()
    assert tb.x0 >= -0.005 and tb.y0 >= -0.005 and tb.x1 <= w + 0.005 and tb.y1 <= h + 0.005, \
        ('drawn content outside the canvas (in)', [round(v, 3) for v in (tb.x0, tb.y0, tb.x1 - w, tb.y1 - h)])
    tight = [t.get_text() for t, (x0, x1) in cell_texts if not (t.get_window_extent(R).x0 >= x0 + 0.5 and t.get_window_extent(R).x1 <= x1 - 0.5)]
    assert not tight, ('cell text wider than its cell', tight[:5])
    hb = [x.get_window_extent(R) for x in heads]
    for i in range(len(hb)):
        for j in range(i + 1, len(hb)):
            assert hb[i].x1 + min_gap_in * dpi < hb[j].x0 or hb[j].x1 + min_gap_in * dpi < hb[i].x0 or hb[i].y1 < hb[j].y0 or hb[j].y1 < hb[i].y0, \
                ('headings too close', heads[i].get_text(), heads[j].get_text())
    return R


def mean_min_max(values):
    v = np.array(values, float); return float(v.mean()), float(v.min()), float(v.max())
