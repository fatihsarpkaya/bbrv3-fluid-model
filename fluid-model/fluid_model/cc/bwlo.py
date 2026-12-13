"""Short-term bandwidth bound x_lo (paper Eqs. 6-7), Linux bw_lo.

Once per feedback round outside REFILL and UP, a round with lost volume of at least one packet sets
x_lo = max(max delivery rate of the round, 0.7 x_lo), x_lo starting from x_btl. Fractional lost volume carries over.
x_lo is reset on entering REFILL or ProbeRTT; entering DOWN clears the round's loss and delivery-rate maximum.
"""
import math


class BwLo:
    PROBING = ('REFILL', 'UP')
    RESET_ON = ('REFILL', 'ProbeRTT')

    def __init__(self):
        self.bw_lo = math.inf
        self.bw_latest = 0.0
        self.loss_in_round = 0
        self.loss_remainder = 0.0
        self.mark = 0
        self.phase = None

    def _enter(self, phase):
        if phase == self.phase:
            return
        self.phase = phase
        if phase in self.RESET_ON:
            self.bw_lo = math.inf
        if phase == 'DOWN':
            self.loss_in_round = 0
            self.bw_latest = 0.0

    def observe(self, step_idx, raw_send_step, dt, delivery_rate, loss_rate, phase, max_bw):
        self.loss_remainder += max(loss_rate, 0.0) * dt
        lost = math.floor(self.loss_remainder)
        self.loss_remainder -= lost
        self._enter(phase)
        self.bw_latest = max(self.bw_latest, delivery_rate)
        self.loss_in_round += lost
        if raw_send_step < self.mark:
            return False
        cut = phase not in self.PROBING and self.loss_in_round > 0
        if cut:
            if math.isinf(self.bw_lo):
                self.bw_lo = max_bw
            self.bw_lo = max(self.bw_latest, 0.7 * self.bw_lo)
            self.bw_lo = max(self.bw_lo, 1e-9)
        self.mark = step_idx
        self.bw_latest = delivery_rate
        self.loss_in_round = 0
        return cut

    def eff(self, max_bw):
        """x_eff = min(x_btl, x_lo)."""
        return max_bw if math.isinf(self.bw_lo) else min(max_bw, self.bw_lo)
