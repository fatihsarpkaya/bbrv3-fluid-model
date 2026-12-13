"""Network and queue dynamics of the fluid model of Scherrer et al. (unchanged), integrated with a fixed step."""
import random

from fluid_model.names import *
from fluid_model.cc import bbr, cubic

loss_abruptness = 100


def step_with_delay(cfg, env, state):
    step = cfg[stp]
    step_nr = len(state[q])

    # Bottleneck: arrivals sent d0 earlier, drop-tail queue
    y_at_link = 0
    for i in range(env[N]):
        lookback_i = max(step_nr - int(round(env[D0][i]/step)), 0)
        y_at_link += state[x][i][lookback_i]
    state[q].append(min(max(0, state[q][-1] + ((1-state[p][-1]) * y_at_link - env[C])*step), env[B]))
    state[y].append(y_at_link)

    t = step_nr * cfg[stp]
    for i in range(env[N]):
        state[tau][i].append(env[D][i] + state[q][-1] / env[C])
        # Indices of the delayed values that flow i observes now
        lookback = {tau: max(step_nr - int(env[D][i]/step), 0)}
        lookback[x] = max(step_nr - int(state[tau][i][lookback[tau]]/step), 0)
        lookback[p] = max(step_nr - int((state[tau][i][lookback[tau]]-env[D0][i])/step), 0)
        lookback[tau+q] = max(step_nr - int((env[D][i]-env[D0][i])/step), 0)
        lookback[10] = max(step_nr - int(10000/step), 0)
        if env[CC][i] == CUBIC:
            cubic.cubic_update(cfg, env, state, i, t, lookback)
        else:
            bbr.bbr_update(cfg, env, state, i, t, lookback)

    # Physical loss p (full buffer) and the smoothed loss signal pc
    p_new = (1 - env[C]/y_at_link) if (state[q][-1] == env[B] and y_at_link > env[C]) else 0
    state[p].append(max(0, min(p_new, 1)))
    p_new = (1 - env[C]/y_at_link) * (state[q][-1]/env[B])**loss_abruptness if y_at_link > env[C] else 0
    state[pc].append(max(0, min(p_new, 1)))


def generate_trace(cfg, cmb, env, seed=None):
    """Integrate a scenario for send_duration; the seed sets the flows' initial probe phases."""
    if seed is not None:
        random.seed(seed)
    n = env[N]
    state = {}
    state[w] = [[env[D][i]*env[C]/n] for i in range(n)]
    state[p] = [0]
    state[pc] = [0]
    state[q] = [0]
    state[tau] = [[env[D][i]] for i in range(n)]
    if CUBIC in env[CC]:
        state[wmax] = [[1.1*state[w][i][-1]] for i in range(n)]
        state[s] = [[0] for _ in range(n)]

    for k in (xmax, xpcg, xbtl, xdel):
        state[k] = [[state[w][i][0]/env[D][i]] for i in range(n)]
    state[tmin] = [[env[D][i]] for i in range(n)]
    state[mprt] = [[0] for i in range(n)]
    state[tstr] = [[-10*env[D][i]-random.random()*1000] for i in range(n)]
    state[wlo] = [[state[w][i][0]] for i in range(n)]
    state[whi] = [[(1+2*max(cmb[B]-4, 0)/4)*5/4*state[w][i][0]] for i in range(n)]
    state[mdwn] = [[0] for i in range(n)]
    state[mcrs] = [[1] for i in range(n)]
    state[tprt] = [[5000] if env[CC][i] in (BBR2, BBR3) else [10000] for i in range(n)]
    if BBR3 in env[CC]:
        for k in (fbw, fbw_cnt, hilim, mup):
            state[k] = [[0] for i in range(n)]
        state[det] = [bbr.init_bbr3_state() for i in range(n)]
        state[events] = [[] for i in range(n)]

    state[v] = [[state[w][i][0]] for i in range(n)]
    state[x] = [[state[w][i][0]/env[D][i]] for i in range(n)]
    state[y] = [sum([state[w][i][0]/env[D][i] for i in range(n)])]

    steps_per_s = int(1000/cfg[stp])
    for k in range(cfg[T]-1):
        if k % steps_per_s == 0:
            print(f'{k // steps_per_s} s', flush=True)
        step_with_delay(cfg, env, state)
    return state
