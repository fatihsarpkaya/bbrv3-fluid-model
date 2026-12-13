# BBRv3 fluid model

The model of Section III of the paper: the BBRv2 fluid model of Scherrer et al. (ACM IMC 2022,
[simonschdev/imc22-bbr-fluid-model](https://github.com/simonschdev/imc22-bbr-fluid-model)) extended to BBRv3. The network
and queue dynamics, the delivery-rate and bandwidth estimators and the BBRv2 controller are those of the released code; this
repository keeps the parts the paper uses (drop-tail queue, BBRv2, BBRv3 and CUBIC flows).

## Code

| file | contents |
|---|---|
| `fluid_model/compute_trace.py` | bottleneck queue and loss, delayed feedback, initial state, integration loop |
| `fluid_model/cc/bbr.py` | `bbr2_update`: the BBRv2 model of Scherrer et al.; `bbr3_update`: our BBRv3 model |
| `fluid_model/cc/bwlo.py` | short-term bandwidth bound x_lo, Eqs. (6)-(7) |
| `fluid_model/cc/cubic.py` | CUBIC with loss recovery, Eq. (10), used with both BBR models |
| `fluid_model/trace.py` | output trace |
| `fluid_model/helpers.py` | configuration, scenario, sigmoid and indicator functions |

The BBRv3 model in `bbr3_update` follows the paper's equations:

| paper | code |
|---|---|
| sending rate and window, Eqs. (1) and (8) | `cwnd_gain`, `hi_cap`, `w_pbw`, `x_pcg`; gains in `phase_gains` |
| inflight with lost data removed, Eq. (2) | `dv_pbw` |
| UP termination, Eq. (3) | `plateau_step` (F_i, n_i), `hi_limited_code` (h_i), `probe_samples` (eligibility epsilon_i), `probe_feedback` (rho_i and the re-probe after a cautious probe) |
| upper inflight bound, Eqs. (4)-(5) | `hi_growth_stage` (2^k_i), `hi_loss_event` |
| short-term bandwidth bound, Eqs. (6)-(7) | `BwLo` |
| probe scheduling and DOWN exit, Eq. (9) | `cyc` (time and rounds since DOWN entry or ProbeRTT exit), `down_to_cruise`, `down_to_refill` |
| minimum RTT and ProbeRTT | `min_rtt` (5-s and 10-s windows), `prt` (entry on expiry of the 5-s window, exit after max(200 ms + d_p, RTT)) |
| short-term inflight bound w_lo | `update_wlo`, the rule of the BBRv2 model |

## Configurations

`configs/fig1` to `configs/fig4` hold the runs of Figures 1-4, `configs/ablation` the Section V run with BBRv2's UP exit
(inflight of 1.25 BDP after one minimum RTT) and phase gains (2 and 0.75) in our model (`v2_controller: true`), and
`configs/diagnostic` the Section V run that also raises the upper inflight bound to the inflight of any sample without
excessive loss, as Linux does (`hi_raise_any_phase: true`). A configuration gives:

| key | meaning |
|---|---|
| `send_duration` | run length [s] |
| `truncate_front` | start of the written trace [s] |
| `step` | integration step [ms] |
| `senders`, `cc_combination` | number of flows and their algorithms (`BBR2`, `BBR3`, `CUBIC`); a one-element list applies to all flows |
| `link_capacity` | bottleneck capacity [Mb/s] |
| `link_latency`, `source_latency_range` | one-way delays [ms]; base RTT = 2 x (link + source latency) |
| `switch_buffer` | buffer in multiples of capacity x link latency (so 2 is 1 BDP of the base RTT) |
| `qdisc` | `Drop-tail` |

## Running

```bash
pip install -r ../requirements.txt
python run_model.py -c configs/fig2/fig2_bbrv3_10flows_1bdp.yaml --seed 1
./run_all.sh                       # every configuration, seeds 1-3; JOBS=4 ./run_all.sh runs four at a time
python ../plotting-scripts/model_metrics.py results/fig2_bbrv3_10flows_1bdp_s1.json.gz
```

The paper uses three runs per configuration, seeds 1, 2 and 3. The seed sets only the flows' initial probe phases; a run
is otherwise deterministic. A run writes `results/<name>_s<seed>.json.gz`: per-flow series sampled every 1 ms (rates in %
of the capacity, windows and inflight in packets, phase indicators) and the BBRv3 phase transitions at full resolution
(`bbr3_up_events`); `fluid_model/trace.py` lists the units.

## Run time and memory (0.01-ms step, one core per run)

| configuration | wall time | peak memory |
|---|---|---|
| 1 flow, 60 s | 2-3 min | 4 GB |
| 2 flows, 120 s (Figure 4 and the ablation) | 7 min | 10 GB |
| 10 flows, 60 s (Figure 2 and the diagnostic run) | 26 min | 33 GB |
| 10 flows, 120 s (Figure 3, 5 vs 5) | about 30 min | about 43 GB |

The model keeps the whole history in memory, so run few large configurations at a time.
