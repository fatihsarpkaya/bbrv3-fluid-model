#!/usr/bin/env python3
"""Run one model configuration: python run_model.py -c configs/fig2/fig2_bbrv3_10flows_1bdp.yaml --seed 1

Writes results/<name>_s<seed>.json.gz (see fluid_model/trace.py)."""
import argparse
import gc
import os

from fluid_model.helpers import parse_config, get_environment
from fluid_model.compute_trace import generate_trace
from fluid_model.trace import dump_trace


def main():
    ap = argparse.ArgumentParser(description='Run the fluid model for one configuration.')
    ap.add_argument('-c', '--config', required=True)
    ap.add_argument('--seed', type=int, default=1, help='sets the initial probe phases (the paper uses 1, 2 and 3)')
    ap.add_argument('--out', default='results', help='output folder')
    args = ap.parse_args()

    cfg = parse_config(args.config)
    env = get_environment(cfg['scenario'])
    state = generate_trace(cfg, cfg['scenario'], env, seed=args.seed)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, f"{cfg['name']}_s{args.seed}.json.gz")
    gc.disable()
    dump_trace(cfg, cfg['scenario'], env, state, path)
    print(path, flush=True)
    os._exit(0)  # skip freeing the multi-GB state, which takes minutes for ten-flow runs


if __name__ == '__main__':
    main()
