"""CUBIC with Linux-inspired loss recovery (paper Eq. 10).

On the first loss signal outside recovery the window W sets W_max = W, or W(1 + beta)/2 if W < W_max (fast
convergence), and is held at beta W for one RTT. The epoch then starts with K = cbrt((W_max - beta W)/c), and
w = max(c (dt - K)^3 + W_max, beta W + 3(1 - beta)/(1 + beta) dt/tau), dt being the time since the end of recovery.
"""
from fluid_model.names import *
from fluid_model.helpers import idc

C_CUBIC = 0.4   # packets/s^3
BETA = 0.7
S_UNIT = 1000   # ms per s


def cubic_update(cfg, env, state, i, t, lookback):
    st = env.setdefault('_cubic', {}).get(i)
    if st is None:
        w0, wm0 = state[w][i][-1], state[wmax][i][-1]
        st = env['_cubic'][i] = dict(rec_end=-1.0, t_epoch=t, cwnd_epoch=w0, last_max=wm0, origin=max(wm0, w0),
                                     K=((wm0 - w0) / C_CUBIC) ** (1 / 3) if wm0 > w0 else 0.0, cwnd_rec=w0)
    lossy = idc(state[p][lookback[p]] - 1e-6)
    tau_now = state[tau][i][-1]
    if lossy and t >= st['rec_end']:
        w_loss = state[w][i][-1]
        st['last_max'] = w_loss * (1 + BETA) / 2 if w_loss < st['last_max'] else w_loss
        ssthresh = max(BETA * w_loss, 2.0)
        st.update(rec_end=t + tau_now, cwnd_rec=ssthresh, t_epoch=t + tau_now, cwnd_epoch=ssthresh)
        if st['last_max'] > ssthresh:
            st.update(K=((st['last_max'] - ssthresh) / C_CUBIC) ** (1 / 3), origin=st['last_max'])
        else:
            st.update(K=0.0, origin=ssthresh)
    if t < st['rec_end']:
        s_new, w_new = 0.0, st['cwnd_rec']
    else:
        s_new = t - st['t_epoch']
        w_cubic = C_CUBIC * (s_new / S_UNIT - st['K']) ** 3 + st['origin']
        w_est = st['cwnd_epoch'] + 3 * (1 - BETA) / (1 + BETA) * s_new / max(tau_now, 1e-9)
        w_new = max(1.0, w_cubic, w_est)
    state[wmax][i].append(st['origin'])
    state[s][i].append(s_new)
    state[w][i].append(w_new)
    state[x][i].append(state[w][i][-1] / state[tau][i][-1])
    return state
