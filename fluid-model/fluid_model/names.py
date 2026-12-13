# Protocols and queue
CUBIC = 'CUBIC'
BBR2 = 'BBR2'
BBR3 = 'BBR3'
DROPTAIL = 'Drop-tail'

# Configuration
stp = 'stp'
T = 'T'
start = 'start'
N = 'senders'
C = 'link_capacity'
B = 'switch_buffer'
CC = 'cc_combination'
DL = 'link_latency'
SLR = 'source_latency_range'
AQM = 'qdisc'
D = 'D'
D0 = 'd0'
V2_CONTROLLER = 'v2_controller'
HI_RAISE_ANY_PHASE = 'hi_raise_any_phase'

# Network state
q = 'q'        # queue
y = 'y'        # arrival rate at the bottleneck
p = 'p'        # physical loss probability
pc = 'pc'      # smoothed loss signal

# Per-flow state
x = 'x'        # sending rate
w = 'w'        # congestion window
v = 'v'        # inflight
tau = 'tau'    # RTT
wmax = 'wmax'  # CUBIC W_max (origin of the cubic curve)
s = 's'        # CUBIC time since the start of the epoch
tstr = 'tstr'  # start of the current probing cycle
xpcg = 'xpcg'  # pacing rate
xmax = 'xmax'  # maximum delivery rate filter
xbtl = 'xbtl'  # bottleneck bandwidth estimate
xdel = 'xdel'  # delivery rate
tmin = 'tmin'  # minimum RTT estimate
tprt = 'tprt'  # ProbeRTT timer
mprt = 'mprt'  # ProbeRTT indicator
mcrs = 'mcrs'  # CRUISE indicator
mdwn = 'mdwn'  # DOWN indicator
whi = 'whi'    # upper inflight bound
wlo = 'wlo'    # short-term inflight bound
fbw = 'fbw'    # BBRv3 plateau reference rate F
fbw_cnt = 'fbw_cnt'  # BBRv3 rounds without 25% growth n
hilim = 'hilim'      # BBRv3 inflight-bound indicator h (HILIM_* codes)
mup = 'mup'          # BBRv3 UP indicator
det = 'det'          # BBRv3 controller state that is not a time series
events = 'events'    # BBRv3 phase-transition log

# UP exit causes
UPX_NONE, UPX_LOSS, UPX_RISKY, UPX_PLATEAU = 0, 1, 2, 3
UPX_NAMES = {UPX_NONE: 'none', UPX_LOSS: 'loss', UPX_RISKY: 'risky', UPX_PLATEAU: 'plateau'}

# Inflight-bound indicator: off, w_hi is the binding window term only, w_hi limits sending (h = 1)
HILIM_OFF, HILIM_CAP_ONLY, HILIM_ACTIVE = 0, 1, 2
