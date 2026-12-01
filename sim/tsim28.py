"""Event-driven timing simulator for scan28 (reuses the chip models of sim28.py).

Differences from sim28 (zero delay):
  * every chip output changes tpd after the input that caused it (datasheet min or max corner)
  * a heavily loaded net (SCLK: 70 inputs on one 74HCT540 pin) is slow: its delay grows with load
    capacitance, and each input sees the edge at a slightly different time (clock skew), because
    a slow edge crosses each chip's input threshold at a different moment
  * every flip-flop clock edge checks setup (D stable tsu before the edge) and races (D already
    changed by the same clock edge before this flip-flop saw it = hold failure)
Time unit: ns.
"""
import heapq, re
from collections import defaultdict
from sim28 import load_netlist, MODELS, PASSIVE, RAILS, DUT

# ---------------------------------------------------------------- datasheet numbers (ns)
# max: TI datasheets, -40..85 C, VCC 4.5 V (5 V parts) / 3.0 V (3.3 V parts), CL = 50 pF.
# min: HC parts have no min spec -> assumption, marked (est).
DS = {
    #            (min, max)
    'HC74.cq':   (8, 44),      # SN74HC74  CLK->Q 4.5V max 44 (min est.)
    'HC595.qh':  (8, 40),      # SN74HC595 SRCLK->QH' max 40
    'HC595.q':   (8, 37),      # RCLK->QA..QH 37, OE->Q ten 37
    'HC14':      (5, 67),      # SN74HC14 at 3.3V: not in datasheet; interpolated from 2V 155 / 4.5V 31 (est.)
    'HCT540':    (6, 25),      # U3 is now a 74AHCT540 (faster); HCT540 numbers kept as the conservative bound. SN74HCT540 A->Y 50 pF max 25; 150 pF max 38 -> +0.13 ns/pF
    'AHCT541':   (1, 9.5),     # 74AHCT541 5V 50 pF (est. from AHCT family: ~1..9.5)
    'LVC1G157':  (1, 5),       # (est. from LVC1G family at 5V, 1G126 = 4.0)
    'LVC1G126':  (1, 5),       # SN74LVC1G126 5V: tpd 4.0, ten 5.0, tdis 4.2
    'LVC125':    (1, 4.8),     # SN74LVC125A 3.3V: tpd 4.8
    'DUT':       (5, 23),      # SN74HC00 4.5V max 23 (DUT under test, typical HC part)
    'DUT.cq':    (8, 44),
}
TSU = {'HC74': 25, 'HC595': 25}          # setup D/SER before CLK (4.5V, -40..85)
TH = {'HC74': 0, 'HC595': 0}             # hold
TW = 20                                  # min clock pulse width high/low (HC74, HC595)
CIN = 3.5                                # pF per HC input (typ 3, max 10)
CTRACE = 0.5                             # pF per load for board trace (~1.5 cm per load)
SLOPE_TPD = (0.13 * 0.5, 0.13)           # HCT540 extra tpd per pF above 50 pF (min, max)
SLOPE_TT = 0.38                          # HCT540 output transition time per pF (15 ns @50 -> 53 ns @150)
AHCT_TT0, AHCT_TT_SLOPE = 3.0, 0.04      # 74AHCT541 edge: ~5 ns into 50 pF (est.)
AHCT_TPD_SLOPE = 0.02                    # ns/pF above 50 pF (est.)
TSK_O = 1.5                              # output-to-output skew inside one 541 package (est.)


def hct540_load(n_loads):
    c = n_loads * (CIN + CTRACE)
    tt = 15 + SLOPE_TT * max(0, c - 50)
    return c, tt


FF_D = {  # clock pin -> D pin(s) for setup checks
    'HC74': {3: 2, 11: 12},
    'HC595': {11: 14},
}


class TSim:
    def __init__(self, netlist, corner='max', vspread=0.3, skew_order='alternate', dut=None):
        self.val, self.pin2net, self.nets = load_netlist(netlist)
        self.corner = corner
        self.k = 1 if corner == 'max' else 0
        self.rails = dict(RAILS)
        self.chips = {}
        for ref, value in sorted(self.val.items()):
            if value in MODELS:
                self.chips[ref] = MODELS[value](self, ref)
            else:
                assert value in PASSIVE or ref.startswith('J'), value
        self.pulls = defaultdict(set)
        for ref in self.val:
            if ref.startswith('R'):
                a, b = self.pin2net.get((ref, '1')), self.pin2net.get((ref, '2'))
                for x, y in ((a, b), (b, a)):
                    if x in self.rails and y and y not in self.rails:
                        self.pulls[y].add(self.rails[x])
        # loads: net -> [(ref, pin)] for every chip input
        self.loads = defaultdict(list)
        for ref, m in self.chips.items():
            for p in set(m.inputs) | set(m.clocks):
                n = self.pin2net.get((ref, str(p)))
                if n:
                    self.loads[n].append((ref, p))
        self.dut = dut(self) if dut else None
        self.dut_nets = set()
        if self.dut:
            self.dut_nets = {self.dut.net(p) for p in range(1, self.dut.npins + 1)}
        # per-pin arrival offset on the 5 V buses driven by the 74HCT540 and the 74AHCT541 (SCLK fan-out)
        self.offset = {}
        self.net_info = {}
        for ref, m in self.chips.items():
            kind = type(m).__name__
            if kind not in ('HCT540', 'AHCT541'):
                continue
            for p in range(11, 19):
                n = self.pin2net.get((ref, str(p)))
                if not n or n.startswith('unconnected') or not self.loads[n]:
                    continue
                L = self.loads[n]
                c = len(L) * (CIN + CTRACE)
                if kind == 'HCT540':
                    _, tt = hct540_load(len(L))
                    tpd = DS['HCT540'][self.k] + SLOPE_TPD[self.k] * max(0, c - 50)
                    bro = 0.0
                else:
                    tt = AHCT_TT0 + AHCT_TT_SLOPE * c
                    tpd = DS['AHCT541'][self.k] + AHCT_TPD_SLOPE * max(0, c - 50)
                    bro = TSK_O * ((18 - p) % 2)                     # output-to-output skew inside the 541, alternate branches
                skew = tt / 0.8 * vspread / 4.5 + 0.1 * len(L) / 10  # threshold spread over the edge + trace flight
                self.net_info[n] = dict(driver=f'{ref}.{p}', loads=len(L), C=c, tt=tt, skew=skew + bro, tpd=tpd)
                for lr, lp in L:
                    cell = self.cell_of(lr)
                    if skew_order == 'alternate':
                        f = 0.0 if (cell or 1) % 2 else 1.0            # odd cells early, even cells late
                    elif skew_order == 'reverse':
                        f = 1.0 if (cell or 1) % 2 else 0.0
                    else:
                        f = 0.0
                    self.offset[(lr, lp)] = f * skew + bro
        # state
        self.t = 0.0
        self.q = []
        self.seq = 0
        self.drv = defaultdict(dict)           # net -> {src: value}
        self.ext = {}
        self.v = {n: self.rails.get(n, 'Z') for n in self.nets}
        self.pv = {}                           # (ref, pin) -> value seen at that pin
        self.pchg = defaultdict(float)         # (ref, pin) -> time of last change seen at pin
        self.pnet_t = {}                       # (ref, pin) -> net-change time that produced the current pin value
        self.prev_clk = {}
        self.last_rise = {}                    # (ref, clk) -> time
        self.last_edge = {}                    # (ref, clk) -> (time, level)
        self.out_last = {}                     # (ref, pin) -> last scheduled value
        self.nchg = {}                         # net -> last change time
        self.viol = []                         # (t, kind, ref, pin, detail)
        self.armed = False                     # ignore power-up transients until the host is idle
        self.log_nets = set(); self.log = defaultdict(list)
        self.contention = defaultdict(float)   # net -> total ns of 0/1 clash
        self._clash_since = {}
        self.events = 0
        for n in self.nets:
            self.v[n] = self._resolve(n)
        for ref, m in self.chips.items():
            for p in set(m.inputs) | set(m.clocks):
                n = self.pin2net.get((ref, str(p)))
                self.pv[(ref, p)] = self.v.get(n, 'Z') if n else 'Z'
                self.prev_clk[(ref, p)] = self.pv[(ref, p)]
        for ref in self.chips:
            self._eval(ref, cause=None)
        self.run_until(2000)

    @staticmethod
    def cell_of(ref):
        m = re.fullmatch(r'U(\d+)(\d\d)', ref)
        return int(m.group(1)) if m else None

    # --- interface used by the chip models
    def val_of(self, ref, pin):
        pin = int(pin)
        if (ref, pin) in self.pv:
            return self.pv[(ref, pin)]
        n = self.pin2net.get((ref, str(pin)))
        return self.v.get(n, 'Z') if n else 'Z'

    # --- scheduling
    def push(self, t, kind, *data):
        self.seq += 1
        heapq.heappush(self.q, (t, self.seq, kind, data))

    def set_ext(self, net, v, t=None):
        self.push(self.t if t is None else t, 'ext', net, v)

    def _resolve(self, n):
        if n in self.rails:
            return self.rails[n]
        s = set(self.drv[n].values()) - {'Z'}
        if n in self.ext:
            s.add(self.ext[n])
        if s:
            if {0, 1} <= s:
                self._clash_since.setdefault(n, self.t)
            elif n in self._clash_since:
                self.contention[n] += self.t - self._clash_since.pop(n)
            return next(iter(s)) if len(s) == 1 else 'X'
        if n in self._clash_since:
            self.contention[n] += self.t - self._clash_since.pop(n)
        w = self.pulls.get(n)
        if w:
            return next(iter(w)) if len(w) == 1 else 'X'
        return 'Z'

    def _net_changed(self, n):
        new = self._resolve(n)
        if new == self.v[n]:
            return
        self.v[n] = new
        self.nchg[n] = self.t
        if n in self.log_nets:
            self.log[n].append(self.t)
        for ref, pin in self.loads.get(n, ()):
            self.push(self.t + self.offset.get((ref, pin), 0.0), 'pin', ref, pin, new, self.t)
        if n in self.dut_nets:
            self.push(self.t, 'dut')

    def _delay(self, ref, pin, cause):
        name = type(self.chips[ref]).__name__
        k = self.k
        if name == 'HC74':
            return DS['HC74.cq'][k]
        if name == 'HC595':
            return DS['HC595.qh' if pin == 9 else 'HC595.q'][k]
        if name in ('HCT540', 'AHCT541'):
            n = self.pin2net.get((ref, str(pin)))
            info = self.net_info.get(n)
            return info['tpd'] if info else DS[name][k]
        return DS[name][k]

    def _eval(self, ref, cause):
        m = self.chips[ref]
        for pin, val in m.drive():
            key = (ref, pin)
            if self.out_last.get(key) == val:
                continue
            self.out_last[key] = val
            self.push(self.t + self._delay(ref, pin, cause), 'drv', ref, pin, val)

    def _pin(self, ref, pin, val, tnet):
        key = (ref, pin)
        if self.pv.get(key) == val:
            return
        self.pv[key] = val
        self.pchg[key] = self.t
        self.pnet_t[key] = tnet
        m = self.chips[ref]
        name = type(m).__name__
        if pin in m.clocks:
            prev = self.prev_clk.get(key, 'X')
            self.prev_clk[key] = val
            le = self.last_edge.get(key)
            if le and val in (0, 1) and le[1] in (0, 1) and le[1] != val and self.t - le[0] < TW - 1e-9:
                self.armed and self.viol.append((self.t, 'pulse width', ref, pin, f'{self.t - le[0]:.1f} ns < {TW}'))
            if val in (0, 1):
                self.last_edge[key] = (self.t, val)
            if prev == 0 and val == 1:
                d = FF_D.get(name, {}).get(pin)
                if d is not None:
                    dk = (ref, d)
                    tchg = self.pchg.get(dk, -1e9)
                    if tchg >= tnet - 1e-9:                      # D moved after the clock left the driver: same-edge race
                        self.armed and self.viol.append((self.t, 'HOLD/race', ref, pin, f'D pin {d} already took the new value '
                                          f'{self.t - tchg:.1f} ns before this FF saw the clock'))
                    elif self.t - tchg < TSU[name] - 1e-9:
                        self.armed and self.viol.append((self.t, 'setup', ref, pin, f'D pin {d} changed {self.t - tchg:.1f} ns before CLK (need {TSU[name]})'))
                m.on_edge(pin)
        self._eval(ref, cause=pin)

    def _dut(self):
        m = self.dut
        if m is None:
            return
        for c in m.clocks:
            now = m.r(c)
            if m.prev[c] == 0 and now == 1:
                m.on_edge(c)
            m.prev[c] = now
        dl = DS['DUT.cq' if m.clocks else 'DUT'][self.k]
        for pin, val in m.drive():
            key = ('DUT', pin)
            if self.out_last.get(key) == val:
                continue
            self.out_last[key] = val
            self.push(self.t + dl, 'dutdrv', pin, val)

    def run_until(self, t_end):
        while self.q and self.q[0][0] <= t_end:
            t, _, kind, data = heapq.heappop(self.q)
            self.t = t
            self.events += 1
            if kind == 'ext':
                net, v = data
                if v is None:
                    self.ext.pop(net, None)
                else:
                    self.ext[net] = v
                self._net_changed(net)
            elif kind == 'drv':
                ref, pin, val = data
                n = self.pin2net.get((ref, str(pin)))
                if n:
                    self.drv[n][(ref, pin)] = val
                    self._net_changed(n)
            elif kind == 'dutdrv':
                pin, val = data
                n = self.dut.net(pin)
                self.drv[n][('DUT', pin)] = val
                self._net_changed(n)
            elif kind == 'pin':
                self._pin(*data)
            elif kind == 'dut':
                self._dut()
        self.t = max(self.t, t_end)
