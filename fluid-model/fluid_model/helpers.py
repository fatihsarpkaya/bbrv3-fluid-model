import math
import random

import yaml

from fluid_model.names import *

MSS = 1514  # bytes per packet

sharpness = 500
smooth_sharpness = 5

# Sigmoid (numerically stable), its smooth variant, the indicator 1(z >= 0) and the ramp z * sigma(z)
sig = lambda z: 1/(1 + math.exp(-sharpness*z)) if z >= 0 else 1 - 1/(1 + math.exp(sharpness*z))
smoothsig = lambda z: 1/(1 + math.exp(-smooth_sharpness*z)) if z >= 0 else 1 - 1/(1 + math.exp(smooth_sharpness*z))
idc = lambda z: 1 if z >= 0 else 0
Gamma = lambda z: z * sig(z)


def parse_config(path):
    with open(path) as f:
        raw = yaml.safe_load(f)
    cfg = {'name': raw['name'], stp: raw['step']}
    cfg[T] = int(raw['send_duration'] * 1000 / cfg[stp])
    cfg[start] = int(raw.get('truncate_front', 0) * 1000 / cfg[stp])
    cfg['scenario'] = {k: raw[k] for k in (N, C, B, CC, DL, SLR, AQM)}
    for k in (V2_CONTROLLER, HI_RAISE_ANY_PHASE):
        cfg['scenario'][k] = bool(raw.get(k, False))
    return cfg


def get_environment(cmb):
    """Link, buffer and flows of a scenario, in packets and ms."""
    if cmb[AQM] != DROPTAIL:
        raise ValueError('only the drop-tail queue is supported')
    env = {N: cmb[N], DL: cmb[DL], SLR: cmb[SLR], AQM: cmb[AQM]}
    env[C] = cmb[C] * 1e6 / (MSS * 8 * 1000)
    bdp = math.ceil((cmb[C]/8 * 1e6 * env[DL]/1000)/MSS)
    env[B] = int(cmb[B] * bdp)

    env[CC] = []
    for cc in sorted(cmb[CC]):
        env[CC] += [cc] * int(env[N]/len(cmb[CC]))
    if any(cc not in (BBR2, BBR3, CUBIC) for cc in env[CC]):
        raise ValueError('flows must be BBR2, BBR3 or CUBIC')
    if BBR2 in env[CC] and BBR3 in env[CC]:
        raise ValueError('a scenario runs either BBR2 or BBR3 flows')

    random.seed(1)
    env[D], env[D0] = [], []
    for _ in range(env[N]):
        d0 = float("%.1f" % random.uniform(cmb[SLR][0], cmb[SLR][1]))
        env[D0].append(d0)
        env[D].append(2*env[DL] + 2*d0)

    env[V2_CONTROLLER] = cmb[V2_CONTROLLER]
    env[HI_RAISE_ANY_PHASE] = cmb[HI_RAISE_ANY_PHASE]
    return env
