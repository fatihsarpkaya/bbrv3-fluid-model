#!/usr/bin/env bash
# Run on the BBR sender, after loading/booting the instrumented build.
# Usage: sudo bash capture_bbr_diag.sh NEW_OUTPUT_DIR [SECONDS=90] [LEVEL=2] [DPORT=0]
# Uses the top-level tracefs buffer; its previous contents are cleared.
set -euo pipefail

diag_out=${1:?Usage: capture_bbr_diag.sh NEW_OUTPUT_DIR [SECONDS=90] [LEVEL=2] [DPORT=0]}
diag_seconds=${2:-90}
diag_level=${3:-2}
diag_dport=${4:-0}
diag_trace=/sys/kernel/tracing
[[ $EUID == 0 ]] || { printf 'Run this script with sudo on the Linux sender.\n' >&2; exit 1; }
[[ $diag_seconds =~ ^[0-9]+$ && $diag_seconds -ge 1 && $diag_seconds -le 3600 ]] || exit 1
[[ $diag_level == 1 || $diag_level == 2 ]] || { printf 'LEVEL must be 1 or 2.\n' >&2; exit 1; }
[[ $diag_dport =~ ^[0-9]+$ && $diag_dport -le 65535 ]] || exit 1

shopt -s nullglob
diag_candidates=(/sys/module/*/parameters/bbr_diag_level)
if [[ ${#diag_candidates[@]} != 1 ]]; then
    printf 'Expected one loaded instrumented module; found %s.\n' "${#diag_candidates[@]}" >&2
    printf '%s\n' "${diag_candidates[@]}" >&2
    exit 1
fi
diag_params=${diag_candidates[0]%/bbr_diag_level}
[[ $(cat "$diag_params/bbr_diag_level") == 0 ]] || { printf 'A BBR diagnostic session is already enabled.\n' >&2; exit 1; }
if [[ ! -e $diag_trace/tracing_on ]]; then
    mount -t tracefs nodev "$diag_trace"
fi
if [[ $(cat "$diag_trace/current_tracer") != nop || $(cat "$diag_trace/events/enable") != 0 ]]; then
    printf 'Other tracing is enabled. Use a dedicated top-level tracefs session for this capture.\n' >&2
    exit 1
fi
[[ ! -e $diag_out ]] || { printf 'Output path already exists: %s\n' "$diag_out" >&2; exit 1; }
umask 022
mkdir -- "$diag_out"

diag_old_on=$(cat "$diag_trace/tracing_on")
diag_old_kb=$(cat "$diag_trace/buffer_size_kb")
[[ $diag_old_kb =~ ^[0-9]+$ ]] || { printf 'Nonuniform per-CPU buffer sizes are not supported by this helper.\n' >&2; exit 1; }
diag_old_clock=$(sed -n 's/.*\[\([^]]*\)\].*/\1/p' "$diag_trace/trace_clock")
diag_old_dport=$(cat "$diag_params/bbr_diag_dport")
diag_old_printk=
[[ ! -e $diag_trace/options/trace_printk ]] || diag_old_printk=$(cat "$diag_trace/options/trace_printk")

diag_finish() {
    trap - EXIT
    set +e
    printf '0\n' > "$diag_params/bbr_diag_level"
    printf '0\n' > "$diag_trace/tracing_on"
    cat "$diag_trace/trace" > "$diag_out/trace.txt"
    for diag_cpu in "$diag_trace"/per_cpu/cpu*/stats; do
        printf '\n%s\n' "$diag_cpu"
        cat "$diag_cpu"
    done > "$diag_out/stats.txt"
    printf '%s\n' "$diag_old_dport" > "$diag_params/bbr_diag_dport"
    printf '%s\n' "$diag_old_kb" > "$diag_trace/buffer_size_kb"
    printf '%s\n' "$diag_old_clock" > "$diag_trace/trace_clock"
    [[ -z $diag_old_printk ]] || printf '%s\n' "$diag_old_printk" > "$diag_trace/options/trace_printk"
    printf '%s\n' "$diag_old_on" > "$diag_trace/tracing_on"
    printf 'Saved %s/trace.txt and stats.txt; BBR diagnostics disabled.\n' "$diag_out"
    if awk -F: '/^[[:space:]]*(overrun|commit overrun|dropped events):/ {if ($2+0>0) bad=1} END {exit !bad}' "$diag_out/stats.txt"; then
        printf 'Trace-buffer loss detected: do not treat exit counts as complete.\n' >&2
    fi
    if ! grep -q 'bbrdiag v=1' "$diag_out/trace.txt"; then
        printf 'No BBR diagnostic records: verify the loaded build and that sender sockets use bbr_mod.\n' >&2
    fi
}
trap diag_finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf '0\n' > "$diag_trace/tracing_on"
printf '4096\n' > "$diag_trace/buffer_size_kb" # KiB per CPU, not total
printf 'mono\n' > "$diag_trace/trace_clock"
[[ ! -e $diag_trace/options/trace_printk ]] || printf '1\n' > "$diag_trace/options/trace_printk"
: > "$diag_trace/trace"
printf '%s\n' "$diag_dport" > "$diag_params/bbr_diag_dport"
{
    uname -a
    printf 'module_parameters=%s\nseconds=%s\nlevel=%s\ndport=%s\n' "$diag_params" "$diag_seconds" "$diag_level" "$diag_dport"
    printf 'clock=mono\nbuffer_kb_per_cpu=4096\n'
} > "$diag_out/metadata.txt"
printf '1\n' > "$diag_trace/tracing_on"
printf '%s\n' "$diag_level" > "$diag_params/bbr_diag_level"
printf 'Recording for %s s. Start the experiment now in another terminal. Ctrl-C saves early.\n' "$diag_seconds"
sleep "$diag_seconds"
