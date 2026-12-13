"""BBR controllers: the BBRv2 model of Scherrer et al. (released code) and our BBRv3 model (paper Section III).

Equation numbers refer to the paper. Time is in ms, volumes in packets, rates in packets/ms.
"""
import math

from fluid_model.names import *
from fluid_model.helpers import sig, smoothsig, idc, Gamma
from fluid_model.cc.bwlo import BwLo

GROWTH_RATIO = 1.25     # plateau: growth of the delivery rate over the reference F
FULL_BW_CNT = 3         # plateau: rounds without such growth
BETA = 0.3              # multiplicative decrease of w_hi
PROBE_MAX_ROUNDS = 63   # probe scheduling, Eq. (9)
PROBE_RTT_MS = 200.0
MIN_RTT_SHORT_WIN_MS = 5000.0
MIN_RTT_LONG_WIN_MS = 10000.0
V2_PROBE_INFLIGHT_GAIN = 1.25   # BBRv2 UP exit, used by the v2_controller ablation
REL_TOL = 1e-9
ABS_TOL = 1e-12


def bbr_update(cfg, env, state, i, t, lookback):
    if env[CC][i] == BBR2:
        return bbr2_update(cfg, env, state, i, t, lookback)
    return bbr3_update(cfg, env, state, i, t, lookback)


def init_bbr3_state():
    return {'bwlo': BwLo(), 'prt': {'expired': False, 't_enter': -1e9}, 'mark': 0, 'was_up': False,
            'was_up_prev': False, 'probe_samples': 0, 'ps_close': None, 'risk_was_up': False,
            'probe_start': None, 'probe_end': None, 'precautionary': False, 'prev_probe_too_high': False}


def delivery_rate(env, state, i, lookback, y_fb):
    """Share of the link rate delivered to flow i, from the arrival rate y_fb that its feedback refers to."""
    if y_fb >= env[C] or state[q][lookback[tau+q]] > 0:
        return state[x][i][lookback[x]] / y_fb * env[C] if y_fb > 0 else 0.0
    return state[x][i][lookback[x]]


def bbr2_update(cfg, env, state, i, t, lookback):
    step = cfg[stp]
    step_nr = int(t/step)
    tau_fb = state[tau][i][lookback[tau]]
    t_net = t - state[tstr][i][-1]
    RTprop = state[tmin][i][lookback[tau]]
    T_pbw = min(2000+i/env[N]*1000, PROBE_MAX_ROUNDS*RTprop)

    xdel_new = delivery_rate(env, state, i, lookback, state[y][lookback[p]])
    state[xdel][i].append(xdel_new)

    # ProbeRTT every 10 s unless the minimum RTT decreased
    state[mprt][i].append(state[mprt][i][-1] + step * (idc(-state[tprt][i][lookback[tau]]) * (idc(state[tmin][i][-1]-state[tmin][i][lookback[10]]) * (1-state[mprt][i][lookback[tau]]) - state[mprt][i][-1])))
    state[tprt][i].append(state[tprt][i][-1] + step * (idc(-state[tprt][i][lookback[tau]]) * (10000 - 9800 * idc(state[tmin][i][-1]-state[tmin][i][lookback[10]]) * (1-state[mprt][i][lookback[tau]]) - state[tprt][i][-1]) - 1))
    mprt_val = round(state[mprt][i][-1])
    mcrs_val = max(state[mcrs][i][-1], 0)

    bdp = state[xbtl][i][-1] * RTprop
    w_prt = bdp/2
    w_pbw = min(2*math.ceil(bdp), min(state[wlo][i][-1], (1-mcrs_val*0.15)*state[whi][i][-1]))
    state[w][i].append((1-mprt_val) * w_pbw + mprt_val * w_prt)

    state[xmax][i].append(state[xmax][i][-1] + step * (1-mprt_val) * (5*Gamma(xdel_new-state[xmax][i][-1]) - sig(10 - t_net) * state[xmax][i][-1]))
    lookback_Tpbw = max(step_nr-int(T_pbw/step), 0)
    max_bw_sample = max(state[xmax][i][lookback_Tpbw], state[xmax][i][-1])
    state[xbtl][i].append(state[xbtl][i][-1] + (1-mprt_val) * idc(state[mdwn][i][-1]-0.1) * (max_bw_sample-state[xbtl][i][-1]))

    # Inflight, relaxed toward the drain target in CRUISE
    drain_target = min(bdp, 0.85*state[whi][i][-1])
    dv_pbw = state[x][i][-1] - xdel_new
    dv_pbw = (1-mcrs_val) * dv_pbw + mcrs_val * (drain_target - state[v][i][-1])
    dv_prt = state[w][i][-1] - state[v][i][-1]
    dv = (1-mprt_val) * dv_pbw + mprt_val * dv_prt
    state[v][i].append(max(state[v][i][-1] + step*dv, 0))

    # UP ends at 1.25 BDP inflight or 2 % loss; DOWN ends at the drain target or after 10 RTTs
    x_ifl = state[w][i][-1] / tau_fb
    dmdwn = (1-mcrs_val) * idc(t_net - RTprop) * min(idc(state[v][i][-1]-499/400*bdp)+idc(state[pc][lookback[p]]-0.02), 1) * (1 - state[mdwn][i][-1]) \
          - state[mdwn][i][-1] * min(idc(drain_target - state[v][i][-1]) + idc(t_net - 10*RTprop), 1)
    state[mdwn][i].append(state[mdwn][i][-1] + dmdwn)
    phase0 = (1-mcrs_val) * sig(t_net - RTprop) * (1-state[mdwn][i][-1]) * (1/4)
    phase1 = state[mdwn][i][-1] * 1/4
    x_pcg = state[xbtl][i][-1] * (1 + phase0 - phase1)
    state[xpcg][i].append(x_pcg)
    x_prt = state[v][i][-1] / state[tau][i][-1]
    state[x][i].append((1-mprt_val) * min(x_ifl, x_pcg) + mprt_val * x_prt)

    # Inflight bounds
    bdp = state[xbtl][i][-1] * RTprop
    hi_growth = (1-mcrs_val) * idc(t_net - RTprop) * smoothsig(state[v][i][-1] - state[whi][i][-1]) * 2**(t_net/RTprop)
    hi_decay = (1-mcrs_val) * idc(state[pc][lookback[p]]-0.02) * 0.3/env[D][i] * state[whi][i][-1]
    state[whi][i].append(max(state[whi][i][-1] + step*(hi_growth - hi_decay), 1.15 * bdp))
    update_wlo(env, state, i, step, mcrs_val, lookback)

    # CRUISE until the next probing cycle
    dmcrs = (idc(-dmdwn-0.1) * (1 - mcrs_val) - idc(t_net - T_pbw) * mcrs_val) / step
    state[mcrs][i].append(state[mcrs][i][-1] + step * dmcrs)

    state[tmin][i].append(state[tmin][i][-1] + step * (-Gamma(state[tmin][i][-1] - tau_fb)))
    state[tstr][i].append(state[tstr][i][-1] + idc(t - state[tstr][i][-1] - T_pbw) * (t - state[tstr][i][-1]))
    return state


def update_wlo(env, state, i, step, mcrs_val, lookback):
    """Short-term inflight bound of the BBRv2 model: w_hi outside CRUISE, 10 % decay per RTT under 2 % loss in CRUISE."""
    dwlo = (1-state[mcrs][i][-1]) * (state[whi][i][-1] - state[wlo][i][-1])/step \
         - mcrs_val * idc(state[pc][lookback[p]]-0.02) * -math.log(0.9)/env[D][i] * state[wlo][i][-1]
    state[wlo][i].append(state[wlo][i][-1] + step*dwlo)


def phase_gains(mcrs_val, mdwn_val, up_gate):
    """Gain terms of Eq. (8): 1 + phase0 - phase1 is 1.25 in UP, 0.90 in DOWN and 1 otherwise."""
    phase0 = (1 - mcrs_val) * up_gate * (1 - mdwn_val) * (1/4)
    phase1 = mdwn_val * 0.10
    return phase0, phase1


def hi_limited_code(in_up, window, hi_cap, tau_fb, wanted_rate):
    """h_i = 1 (HILIM_ACTIVE) when w_hi is the binding window term and the window, not pacing, limits sending."""
    if not in_up:
        return HILIM_OFF
    if not math.isclose(window, hi_cap, rel_tol=REL_TOL, abs_tol=ABS_TOL):
        return HILIM_OFF
    if tau_fb <= 0:
        return HILIM_CAP_ONLY
    if (window / tau_fb) <= wanted_rate * (1 + REL_TOL):
        return HILIM_ACTIVE
    return HILIM_CAP_ONLY


def plateau_step(sample_bw, raw_send_step, step_idx, in_up, hi_limited, was_up, F, n, mark):
    """Bandwidth plateau detector: reference rate F, rounds n without 25 % growth, round marker.

    A round ends when feedback returns for data sent at or after the marker (raw_send_step >= mark).
    Returns (F, n, mark, in_up, plateau)."""
    valid = math.isfinite(sample_bw) and sample_bw > 0.0
    if not in_up:
        F, n, mark = 0.0, 0, step_idx
    elif not was_up:
        F, n, mark = (sample_bw if valid else 0.0), 0, step_idx
    elif hi_limited:
        if valid:
            F = sample_bw
        n, mark = 0, step_idx
    elif valid:
        if F <= 0.0:
            F, n, mark = sample_bw, 0, step_idx
        else:
            round_end = raw_send_step >= mark
            if round_end:
                mark = step_idx
            if sample_bw >= GROWTH_RATIO * F * (1 - REL_TOL):
                F, n = sample_bw, 0
            elif round_end:
                n = min(n + 1, FULL_BW_CNT)
    plateau = bool(in_up) and (not hi_limited) and n >= FULL_BW_CNT
    return F, n, mark, bool(in_up), plateau


def probe_feedback(ctrl, in_up, step_idx, raw_send_step, loss_now, in_prtt):
    """Follows each probe's feedback: remembers excessive loss of probe data (rho_i) and returns True when a
    cautious probe's feedback has arrived without such loss, so that a new probing cycle starts at once."""
    if in_up and not ctrl['risk_was_up']:
        ctrl.update(probe_start=step_idx, probe_end=None, precautionary=False)
    ctrl['risk_was_up'] = bool(in_up)
    first, last = ctrl['probe_start'], ctrl['probe_end']
    if first is not None and raw_send_step >= first and (last is None or raw_send_step <= last):
        if loss_now:
            ctrl['prev_probe_too_high'] = True
    if in_prtt:
        ctrl['precautionary'] = False
    if last is not None and raw_send_step >= last:
        retry = ctrl['precautionary'] and not ctrl['prev_probe_too_high'] and not in_prtt
        ctrl.update(probe_start=None, probe_end=None, precautionary=False)
        return bool(retry)
    return False


def hi_growth_stage(ctrl, in_up, step_idx, raw_send_step, hi_limited):
    """2^k_i of Eq. (4): k_i counts the UP rounds in which w_hi limits the sender."""
    if not in_up:
        ctrl.update(hi_up=False, hi_k=0, hi_mark=step_idx)
        return 0.0
    if not ctrl.get('hi_up', False):
        ctrl.update(hi_up=True, hi_k=0, hi_mark=step_idx)
    elif raw_send_step >= ctrl['hi_mark']:
        if hi_limited:
            ctrl['hi_k'] = min(ctrl['hi_k'] + 1, 30)
        ctrl['hi_mark'] = step_idx
    return 2.0 ** ctrl['hi_k'] if hi_limited else 0.0


def log(state, i, step_idx, t, event, **fields):
    state[events][i].append({'step': step_idx, 't_ms': t, 'event': event, **fields})


def bbr3_update(cfg, env, state, i, t, lookback):
    step = cfg[stp]
    step_nr = int(t/step)
    step_idx = len(state[x][i])
    ctrl = state[det][i]
    v2 = env[V2_CONTROLLER]

    tau_fb = state[tau][i][lookback[tau]]
    t_net = t - state[tstr][i][-1]
    RTprop = state[tmin][i][lookback[tau]]
    raw_send_step = step_idx - int(tau_fb/step)   # send index of the data whose feedback arrives now
    up_gate_sig = sig(t_net - RTprop)
    up_gate_idc = idc(t_net - RTprop)

    # Probe scheduling, Eq. (9): wait and estimator window
    cyc = ctrl.setdefault('cycle', {'t0': state[tstr][i][0], 'mark': step_idx, 'rounds': 0, 'last_len': None})
    probe_wait = 2000+i/env[N]*1000
    T_est = min(probe_wait, PROBE_MAX_ROUNDS*RTprop)
    if cyc['last_len'] is not None and cyc['last_len'] > 0:
        T_est = cyc['last_len']

    y_fb = state[y][min(lookback[x] + int(round(env[D0][i]/step)), len(state[y]) - 1)]
    xdel_new = delivery_rate(env, state, i, lookback, y_fb)
    state[xdel][i].append(xdel_new)

    # ProbeRTT: entry when the 5-s minimum-RTT window expires, exit after max(200 ms + d_p, RTT)
    prt = ctrl['prt']
    in_prt = round(state[mprt][i][-1]) == 1
    prt_exit = in_prt and (t - prt['t_enter']) > tau_fb and idc(-state[tprt][i][lookback[tau]])
    prt_enter = not in_prt and prt['expired']
    if prt_enter:
        state[mprt][i].append(1.0)
        state[tprt][i].append(PROBE_RTT_MS)
        prt['t_enter'] = t
    elif prt_exit:
        state[mprt][i].append(0.0)
        state[tprt][i].append(5000.0)
        if 'min_rtt' in ctrl:
            ctrl['min_rtt'][1] = t
    else:
        state[mprt][i].append(1.0 if in_prt else 0.0)
        state[tprt][i].append(state[tprt][i][-1] - step)
    prt['expired'] = False
    prt_exit = bool(prt_exit)
    mprt_val = round(state[mprt][i][-1])
    mcrs_val = max(state[mcrs][i][-1], 0)
    mdwn_val = max(state[mdwn][i][-1], 0)

    # Short-term bandwidth bound, Eqs. (6)-(7)
    bl = ctrl['bwlo']
    phase = ('ProbeRTT' if mprt_val else 'DOWN' if mdwn_val > 0.5 else 'CRUISE' if mcrs_val > 0.5 else
             'REFILL' if t_net < RTprop else 'UP')
    bl.observe(step_idx, raw_send_step, step, xdel_new, state[x][i][lookback[x]] * state[p][lookback[p]], phase,
               state[xbtl][i][-1])
    bw_eff = bl.eff(state[xbtl][i][-1])

    # Window, Eq. (8)
    bdp = bw_eff * RTprop
    cwnd_gain = 2.0 if v2 else 2.0 + 0.25 * ((1-mcrs_val) * up_gate_sig * (1-mdwn_val))
    w_prt = bdp/2
    hi_cap = (1-mcrs_val*0.15) * state[whi][i][-1]
    w_pbw = min(cwnd_gain * math.ceil(bdp), min(state[wlo][i][-1], hi_cap))
    state[w][i].append((1-mprt_val) * w_pbw + mprt_val * w_prt)

    # Bottleneck bandwidth estimate, updated in DOWN
    state[xmax][i].append(state[xmax][i][-1] + step * (1-mprt_val) * (5*Gamma(xdel_new-state[xmax][i][-1]) - sig(10 - t_net) * state[xmax][i][-1]))
    lookback_Tpbw = max(step_nr-int(T_est/step), 0)
    max_bw_sample = max(state[xmax][i][lookback_Tpbw], state[xmax][i][-1])
    state[xbtl][i].append(state[xbtl][i][-1] + (1-mprt_val) * idc(state[mdwn][i][-1]-0.1) * (max_bw_sample-state[xbtl][i][-1]))
    bw_eff_pace = bl.eff(state[xbtl][i][-1])

    # Inflight, Eq. (2): lost data leaves the inflight one feedback RTT after it was sent
    dv_pbw = state[x][i][-1] - xdel_new
    dv_pbw -= state[x][i][lookback[x]] * state[p][lookback[p]]
    dv_prt = state[w][i][-1] - state[v][i][-1]
    dv = (1-mprt_val) * dv_pbw + mprt_val * dv_prt
    state[v][i].append(max(state[v][i][-1] + step*dv, 0))

    x_ifl = state[w][i][-1] / tau_fb
    drain_target = min(bdp, 0.85*state[whi][i][-1])
    in_up = round((1-round(mcrs_val))*(1-round(mdwn_val))*(1-round(mprt_val))) * up_gate_idc == 1 \
        and not (prt_exit or prt_enter)

    # UP termination, Eq. (3)
    phase0_up, phase1_up = phase_gains(mcrs_val, 0.0, up_gate_sig)
    wanted_rate = bw_eff_pace * (1 + phase0_up - phase1_up)
    hilim_code = hi_limited_code(in_up, state[w][i][-1], hi_cap, tau_fb, wanted_rate)
    hi_limited = hilim_code == HILIM_ACTIVE
    F, n, ctrl['mark'], ctrl['was_up'], plateau = plateau_step(
        xdel_new, raw_send_step, step_idx, in_up, hi_limited, ctrl['was_up'],
        state[fbw][i][-1], state[fbw_cnt][i][-1], ctrl['mark'])
    plateau_now = 1 if plateau else 0
    if v2:
        if in_up and not ctrl.get('v2_was_up', False):
            ctrl['v2_up_t0'] = t
        ctrl['v2_was_up'] = bool(in_up)
        queuing = (in_up and (t - ctrl.get('v2_up_t0', t)) >= RTprop
                   and state[v][i][-1] >= V2_PROBE_INFLIGHT_GAIN * state[xbtl][i][-1] * RTprop)
        plateau_now = 1 if queuing else 0

    # Loss eligibility epsilon_i: set at UP entry, cleared one round after the probe ends or at the first response
    if ctrl['ps_close'] is not None and raw_send_step >= ctrl['ps_close']:
        ctrl['probe_samples'] = 0
        ctrl['ps_close'] = None
    elif ctrl['probe_samples'] and ctrl['was_up_prev'] and not in_up and ctrl['ps_close'] is None:
        ctrl['ps_close'] = step_idx
    if in_up and not ctrl['was_up_prev']:
        ctrl['probe_samples'] = 1
        ctrl['ps_close'] = None
    ctrl['was_up_prev'] = bool(in_up)

    loss_now = idc(state[pc][lookback[p]]-0.02) * ctrl['probe_samples']
    accelerated_refill = probe_feedback(ctrl, in_up, step_idx, raw_send_step, loss_now, bool(mprt_val))
    risky_now = bool(in_up and ctrl['prev_probe_too_high'] and hi_limited)
    prev_probe_too_high = ctrl['prev_probe_too_high']
    up_stop = min(loss_now + risky_now + plateau_now, 1)

    # DOWN ends in REFILL when a probe is due, else in CRUISE once inflight reaches the drain target
    if raw_send_step >= cyc['mark']:
        cyc['rounds'] += 1
        cyc['mark'] = step_idx
    probe_due_clock = 0
    if not mprt_val and not prt_exit and not prt_enter:
        probe_due_clock = 1 if ((t - cyc['t0']) >= probe_wait or cyc['rounds'] >= PROBE_MAX_ROUNDS) else 0
    probe_due = max(probe_due_clock, int(accelerated_refill))
    down_to_cruise = idc(drain_target - state[v][i][-1]) * (1 - probe_due)
    down_to_refill = probe_due
    dmdwn = (1-mcrs_val) * up_gate_idc * up_stop * (1 - state[mdwn][i][-1]) \
          - state[mdwn][i][-1] * min(down_to_cruise + down_to_refill, 1)
    if prt_enter:
        down_to_cruise = down_to_refill = 0
        dmdwn = -state[mdwn][i][-1]
    elif mprt_val or prt_exit:
        dmdwn = 0.0
    refill_now = bool(probe_due_clock and (state[mdwn][i][-1] > 0.5 or mcrs_val > 0.5))
    state[mdwn][i].append(state[mdwn][i][-1] + dmdwn)
    exit_up = dmdwn > 0.5
    exit_down = dmdwn < -0.5

    if prt_enter and state[mup][i][-1]:
        log(state, i, step_idx, t, 'up_interrupted_prtt', v=state[v][i][-1], whi=state[whi][i][-1])
    if exit_up or prt_exit:
        cyc['last_len'] = t - cyc['t0']
        cyc.update(t0=t, mark=step_idx, rounds=0)
    exit_cause = UPX_NONE
    if exit_up:
        exit_cause = (UPX_LOSS if loss_now > 0.5 else UPX_RISKY if risky_now > 0.5 else
                      UPX_PLATEAU if plateau_now > 0.5 else UPX_NONE)
        ctrl['prev_probe_too_high'] = exit_cause == UPX_LOSS
        ctrl['precautionary'] = exit_cause == UPX_RISKY
        ctrl['probe_end'] = step_idx
    if ctrl['probe_samples'] and (exit_up or prt_enter):
        ctrl['ps_close'] = step_idx

    phase0, phase1 = phase_gains(mcrs_val, state[mdwn][i][-1], up_gate_sig)
    if v2:
        phase1 = state[mdwn][i][-1] * 0.25
    if accelerated_refill or prt_exit or prt_enter or mprt_val:
        phase0, phase1 = 0.0, 0.0

    state[fbw][i].append(F)
    state[fbw_cnt][i].append(n)
    state[hilim][i].append(hilim_code)
    state[mup][i].append(1 if in_up else 0)
    if in_up and not state[mup][i][-2]:
        log(state, i, step_idx, t, 'up_entry', w=state[w][i][-1], whi=state[whi][i][-1], v=state[v][i][-1])
    if exit_up:
        log(state, i, step_idx, t, 'up_exit', cause=UPX_NAMES[exit_cause], fbw_cnt=n, hilim=hilim_code,
            w=state[w][i][-1], whi=state[whi][i][-1], v=state[v][i][-1], bdp=bdp, tau=tau_fb,
            prev_probe_too_high=bool(prev_probe_too_high))
    if exit_down:
        log(state, i, step_idx, t, 'down_exit',
            to_state='PROBE_RTT' if prt_enter else 'CRUISE' if down_to_cruise else 'REFILL',
            v=state[v][i][-1], drain_target=drain_target)

    # Sending rate, Eqs. (1) and (8)
    x_pcg = bw_eff_pace * (1 + phase0 - phase1)
    state[xpcg][i].append(x_pcg)
    x_prt = state[v][i][-1] / state[tau][i][-1]
    state[x][i].append((1-mprt_val) * min(x_ifl, x_pcg) + mprt_val * x_prt)

    # Upper inflight bound: growth in UP, Eq. (4); once-per-probe loss response, Eq. (5)
    bdp = state[xbtl][i][-1] * RTprop
    hi_growth = hi_growth_stage(ctrl, in_up and not exit_up, step_idx, raw_send_step, hi_limited) \
        * state[xdel][i][-1] / max(state[w][i][-1], 1.0)
    whi_next = state[whi][i][-1] + step*hi_growth
    k = max(raw_send_step, 0)
    if ctrl['probe_samples'] and idc(state[pc][lookback[p]]-0.02):
        tx_in_flight = min(state[v][i][k], state[w][i][k])
        log(state, i, step_idx, t, 'hi_loss_event', whi_before=state[whi][i][-1],
            whi_after=max(tx_in_flight, (1.0 - BETA) * bdp), tx_in_flight=tx_in_flight)
        whi_next = max(tx_in_flight, (1.0 - BETA) * bdp)
        ctrl['probe_samples'] = 0
        ctrl['ps_close'] = None
    elif env[HI_RAISE_ANY_PHASE] and not idc(state[pc][lookback[p]]-0.02):
        whi_next = max(whi_next, min(state[v][i][k], state[w][i][k]))
    state[whi][i].append(whi_next)
    update_wlo(env, state, i, step, mcrs_val, lookback)

    # CRUISE: entered from DOWN at the drain target or on leaving ProbeRTT, left when a probe is due
    if prt_enter or mprt_val:
        dmcrs = -mcrs_val / step
    elif prt_exit:
        dmcrs = (1 - mcrs_val) / step
    else:
        dmcrs = (idc(-dmdwn-0.1) * down_to_cruise * (1 - mcrs_val) - probe_due_clock * mcrs_val) / step
    state[mcrs][i].append(state[mcrs][i][-1] + step * dmcrs)
    if accelerated_refill:
        state[mcrs][i][-1] = 0.0
        log(state, i, step_idx, t, 'precautionary_reprobe', whi=state[whi][i][-1], v=state[v][i][-1])
    if prt_exit:
        log(state, i, step_idx, t, 'prtt_exit_cruise', v=state[v][i][-1], whi=state[whi][i][-1])
    was_crs, now_crs = state[mcrs][i][-2] > 0.5, state[mcrs][i][-1] > 0.5
    if was_crs and not now_crs and not prt_enter:
        log(state, i, step_idx, t, 'refill_entry', v=state[v][i][-1], whi=state[whi][i][-1])
    elif now_crs and not was_crs:
        log(state, i, step_idx, t, 'cruise_entry', v=state[v][i][-1], drain_target=drain_target)

    # Minimum RTT: 5-s short-term window (its expiry triggers ProbeRTT) and 10-s long-term window
    mr = ctrl.setdefault('min_rtt', [state[tmin][i][-1], t, state[tmin][i][-1], t])
    pm, ps, rm, rs = mr
    if t - ps > MIN_RTT_SHORT_WIN_MS:
        prt['expired'] = True
    if tau_fb < pm or t - ps > MIN_RTT_SHORT_WIN_MS:
        pm, ps = tau_fb, t
    if pm <= rm or t - rs > MIN_RTT_LONG_WIN_MS:
        rm, rs = pm, ps
    ctrl['min_rtt'] = [pm, ps, rm, rs]
    state[tmin][i].append(rm)

    state[tstr][i].append(t if (accelerated_refill or refill_now) else state[tstr][i][-1])
    return state
