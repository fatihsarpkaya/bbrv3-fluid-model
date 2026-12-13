# Capturing the Dynamics of BBRv3 in a Fluid Model

This repository contains the artifacts for the paper **"Capturing the Dynamics of BBRv3 in a Fluid Model"**
(Fatih Berkay Sarpkaya, Fraida Fund and Shivendra Panwar, NYU Tandon School of Engineering).

## Abstract

Fluid models help explain congestion control dynamics and interactions without packet-level simulation. However, existing
BBR models do not capture BBRv3's revised mechanisms. We extend Scherrer et al.'s BBRv2 fluid model with BBRv3's probing
logic, phase gains, and bandwidth and inflight control. We validate the model against Linux BBRv3, including coexistence
with CUBIC. The model reproduces characteristic probing behavior and captures key trends in queueing delay, loss, fairness,
and throughput sharing across buffer sizes and flow counts. We also provide insights into BBRv3's probing dynamics and
discuss potential improvements and trade-offs.

## Contents

- [`fluid-model/`](fluid-model/): the fluid model of Section III (the BBRv2 fluid model of Scherrer et al. extended to
  BBRv3) and the configuration of every model run in the paper: `configs/fig1` to `configs/fig4`, `configs/ablation` (the
  BBRv2 UP exit and gains in our model, Section V) and `configs/diagnostic` (the run that also raises the upper inflight bound
  outside probing, Section V).
- [`Experiment_Data/linux/`](Experiment_Data/linux/): the raw logs of the Linux BBRv3 experiments on FABRIC, one xz archive
  per figure (iperf3 results, `ss` logs, kernel BBR traces and router queue logs), and the metrics computed from them
  (`fig*_linux_trials.json`, `probe_exits_linux.json`).
- [`Experiment_Data/fluid-model/`](Experiment_Data/fluid-model/): the metrics of the model runs, three runs per
  configuration (`fig*_model_runs.json`, `ablation_model_runs.json`, `diagnostic_model_runs.json`, `probe_exits_model.json`),
  and the two single-flow traces drawn in Figure 1.
- [`plotting-scripts/`](plotting-scripts/): the figure scripts, and the scripts that compute the metrics from the raw logs
  (`linux_metrics.py`), from model traces (`model_metrics.py`) and the UP-exit statistics of Section VI (`probe_exits.py`).
- [`Plots/`](Plots/): the paper's figures.
- [`experiment_fabric_linux.ipynb`](experiment_fabric_linux.ipynb): the FABRIC experiment notebook, and [`utils/`](utils/),
  the files it uploads to the nodes: the instrumented BBRv3 module `bbr_mod/tcp_bbr_mod.c` with its `Makefile` and the
  kernel-trace capture script `bbr_mod/capture_bbr_diag.sh` (BBRv3 sender), and the router queue logger `fifo_qstats.py`.

## Reproducing the Figures and Numbers

```bash
pip install -r requirements.txt
cd plotting-scripts
python plot_fig1.py      # also prints the probe statistics of Section V (Figure 1)
python plot_fig2.py
python plot_fig3.py
python plot_fig4.py
python probe_exits.py    # UP exits and inflight-bound changes of Section VI
```

The figures are written to `Plots/`. Figures 2-4 and Section VI read the metric files in `Experiment_Data/`; Figure 1 reads
the two model traces and the Figure-1 archive. The Section V ablation (BBRv3 share 91% vs 37% at 1 BDP) compares
`ablation_model_runs.json` with the 1-BDP cell of `fig4_model_runs.json`; the diagnostic run's loss (0.27%, Linux 0.66%) is
in `diagnostic_model_runs.json` and `fig2_linux_trials.json`. The metric files are regenerated from the raw data with

```bash
python linux_metrics.py fig2                                  # or fig3, fig4 (as in fig*_linux_trials.json)
python model_metrics.py <trace>                               # one model trace (as in the *_model_runs.json files)
python probe_exits.py linux                                   # as in probe_exits_linux.json
python probe_exits.py model ../fluid-model/results/fig2_bbrv3_*.json.gz   # as in probe_exits_model.json
```

## Running the Fluid Model

The model needs Python only:

```bash
pip install -r requirements.txt
cd fluid-model
python run_model.py -c configs/fig2/fig2_bbrv3_10flows_1bdp.yaml --seed 1   # one run
./run_all.sh                                                                # every configuration, seeds 1-3
```

[`fluid-model/README.md`](fluid-model/README.md) maps the code to the paper's equations and describes the configurations,
the output and the running time and memory (up to about 30 minutes and 43 GB for a ten-flow run).

## Running the Experiments on FABRIC

You need a [FABRIC](https://fabric-testbed.net/) account, an active project with sufficient quota, configured SSH keys,
and access to the FABRIC JupyterHub environment. Open `experiment_fabric_linux.ipynb` in FABRIC JupyterHub and follow it
section by section (not *Run All*): it creates the dumbbell slice (100-Mb/s bottleneck with `tc-htb` and `bfifo`,
propagation delay with `netem`), installs the kernels (Linux 6.4.0 with the official BBRv3 branch on the BBRv3 sender and
receiver, the L4S-team Linux 6.6 on the other nodes), builds and loads the instrumented BBRv3 module `tcp_bbr_mod` on the
BBRv3 sender (upstream `google/bbr` at commit `6e321d1c`, renamed and extended with kernel-trace logging of its ProbeBW
phases; `utils/bbr_mod/tcp_bbr_mod.diff` lists every change), and runs the `iperf3` flows while logging `ss`, the kernel
trace and the router queue. The presets of the paper's four experiment sets are listed in the notebook's *Execute
Experiment* section.

Raw-log names follow the pattern `<buffer in BDP>_<Mb/s>_<RTT in ms>_FIFO_none_0_0_0_<CUBIC flows>_<BBRv3 flows>_0_0_<trial>`:
`bbr_mod_cubic_...-result.json`, `-ss.txt` and `-bbrdiag/trace.txt` are the BBRv3 sender's iperf3 result, `ss` log and
kernel BBR trace; `cubic_bbr_mod_...-result.json` and `-ss.txt` are the CUBIC sender's; `cubic_bbr_mod_..._fifo.log` is the
router's queue log (10-ms samples of backlog, drops and sent packets). The Figure-2 experiments have no CUBIC flow.
Host names and addresses in the logs are anonymized: the BBRv3 and CUBIC senders appear as `bbr-sender` (192.0.2.11) and
`cubic-sender` (192.0.2.10), their receivers as 198.51.100.11 and 198.51.100.10.

## License

The simulator is a derivative of the BBRv1/BBRv2 fluid model released with *Model-Based Insights on the Performance,
Fairness, and Stability of BBR* (Scherrer, Legner, Perrig, Schmid, ACM IMC 2022; Apache License 2.0). Our additions are
released under the same license; see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
