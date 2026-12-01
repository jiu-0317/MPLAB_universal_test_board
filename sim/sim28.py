"""Gate-level logic simulator driven by the KiCad netlist of scan28.

Every chip in the netlist gets a behavioral model (74HC74, 74LVC1G157, 74HC595, ...).
Nets are resolved each step from all drivers:
  strong drivers (chip outputs, host, DUT)  ->  one value, or X on contention (recorded)
  weak drivers   (resistors to a rail)       ->  used only when no strong driver
  nothing                                    ->  Z (an input reading Z is recorded as floating)
Flip-flops and shift registers act on rising clock edges. Zero delay (no timing).
Values: 0, 1, 'X', 'Z'.
"""
import re
from collections import defaultdict

RAILS = {'VCC': 1, 'GND': 0, '+3V3': 1}


def _blocks(txt, head):
    out, i = [], 0
    while True:
        i = txt.find('(' + head, i)
        if i < 0:
            return out
        d = 0
        for j in range(i, len(txt)):
            if txt[j] == '(':
                d += 1
            elif txt[j] == ')':
                d -= 1
                if d == 0:
                    out.append(txt[i:j + 1]); i = j + 1; break


def load_netlist(path):
    t = open(path, encoding='utf-8').read()
    val = {}
    for c in _blocks(t[t.index('(components'):t.index('(libparts')], 'comp\n'):
        val[re.search(r'\(ref "([^"]+)"', c).group(1)] = re.search(r'\(value "([^"]+)"', c).group(1)
    pin2net, nets = {}, set()
    for nb in _blocks(t[t.index('(nets'):], 'net\n'):
        name = re.search(r'\(name "([^"]+)"', nb).group(1)
        nets.add(name)
        for nd in _blocks(nb, 'node'):
            pin2net[(re.search(r'\(ref "([^"]+)"', nd).group(1), re.search(r'\(pin "([^"]+)"', nd).group(1))] = name
    return val, pin2net, nets


def NOT(a):
    return {0: 1, 1: 0}.get(a, 'X')


def MUX(s, i0, i1):
    if s == 0:
        return i0
    if s == 1:
        return i1
    return i0 if (i0 == i1 and i0 in (0, 1)) else 'X'


def TRI(en, a):          # en: 1 = drive
    if en == 1:
        return a if a in (0, 1) else 'X'
    if en == 0:
        return 'Z'
    return 'X'


# ---------------------------------------------------------------- chip models
class Chip:
    vcc = gnd = None
    inputs = ()
    clocks = ()

    def __init__(self, sim, ref):
        self.sim, self.ref = sim, ref
        self.prev = {c: 'X' for c in self.clocks}

    def r(self, pin):
        return self.sim.val_of(self.ref, str(pin))

    def powered(self):
        return self.r(self.vcc) == 1 and self.r(self.gnd) == 0

    def drive(self):              # -> list of (pin, value)
        return []

    def on_edge(self, clk):       # rising edge on clock pin clk
        pass


class HC74(Chip):                 # dual D FF, async ~S/~R
    vcc, gnd = 14, 7
    U = [(2, 3, 4, 1, 5, 6), (12, 11, 10, 13, 9, 8)]   # D, CLK, ~S, ~R, Q, ~Q
    inputs = (2, 3, 4, 1, 12, 11, 10, 13)
    clocks = (3, 11)

    def __init__(self, sim, ref):
        super().__init__(sim, ref)
        self.q = ['X', 'X']

    def _async(self, u):
        d, c, s, rr, q, qn = self.U[u]
        if self.r(s) == 0:
            self.q[u] = 1
        if self.r(rr) == 0:
            self.q[u] = 0

    def drive(self):
        if not self.powered():
            return []
        out = []
        for u, (d, c, s, rr, q, qn) in enumerate(self.U):
            self._async(u)
            out += [(q, self.q[u]), (qn, NOT(self.q[u]))]
        return out

    def on_edge(self, clk):
        for u, (d, c, s, rr, q, qn) in enumerate(self.U):
            if c == clk and self.r(s) == 1 and self.r(rr) == 1:
                v = self.r(d)
                self.q[u] = v if v in (0, 1) else 'X'


class LVC1G157(Chip):             # 1 I1, 2 GND, 3 I0, 4 Y, 5 VCC, 6 S
    vcc, gnd = 5, 2
    inputs = (1, 3, 6)

    def drive(self):
        return [(4, MUX(self.r(6), self.r(3), self.r(1)))] if self.powered() else []


class LVC1G125(Chip):             # 1 ~OE, 2 A, 4 Y
    vcc, gnd = 5, 3
    inputs = (1, 2)

    def drive(self):
        return [(4, TRI(NOT(self.r(1)), self.r(2)))] if self.powered() else []


class LVC1G126(LVC1G125):         # 1 OE (active high)
    def drive(self):
        return [(4, TRI(self.r(1), self.r(2)))] if self.powered() else []


class HC595(Chip):
    vcc, gnd = 16, 8
    Q = (15, 1, 2, 3, 4, 5, 6, 7)          # QA..QH
    inputs = (14, 11, 12, 10, 13)
    clocks = (11, 12)                      # SRCLK, RCLK

    def __init__(self, sim, ref):
        super().__init__(sim, ref)
        self.sh = ['X'] * 8
        self.st = ['X'] * 8

    def drive(self):
        if not self.powered():
            return []
        if self.r(10) == 0:
            self.sh = [0] * 8
        oe = NOT(self.r(13))
        return [(p, TRI(oe, self.st[i])) for i, p in enumerate(self.Q)] + [(9, self.sh[7])]

    def on_edge(self, clk):
        if clk == 12:                       # RCLK: storage <- shift register (before a shift in the same step)
            self.st = list(self.sh)
        if clk == 11 and self.r(10) == 1:
            v = self.r(14)
            self.sh = [v if v in (0, 1) else 'X'] + self.sh[:7]


class HC14(Chip):
    vcc, gnd = 14, 7
    P = [(1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)]
    inputs = (1, 3, 5, 9, 11, 13)

    def drive(self):
        return [(y, NOT(self.r(a))) for a, y in self.P] if self.powered() else []


class HCT540(Chip):               # A0..A7 = 2..9, Y0..Y7 = 18..11, ~G1 = 1, ~G2 = 19
    vcc, gnd = 20, 10
    inputs = (1, 19) + tuple(range(2, 10))

    def drive(self):
        if not self.powered():
            return []
        en = 1 if (self.r(1) == 0 and self.r(19) == 0) else (0 if 1 in (self.r(1), self.r(19)) else 'X')
        return [(18 - i, TRI(en, NOT(self.r(2 + i)))) for i in range(8)]


class AHCT541(HCT540):            # same pinout as the 540, non-inverting (SCLK fan-out)
    def drive(self):
        if not self.powered():
            return []
        en = 1 if (self.r(1) == 0 and self.r(19) == 0) else (0 if 1 in (self.r(1), self.r(19)) else 'X')
        return [(18 - i, TRI(en, self.r(2 + i))) for i in range(8)]


class LVC125(Chip):
    vcc, gnd = 14, 7
    P = [(1, 2, 3), (4, 5, 6), (10, 9, 8), (13, 12, 11)]
    inputs = (1, 2, 4, 5, 10, 9, 13, 12)

    def drive(self):
        return [(y, TRI(NOT(self.r(oe)), self.r(a))) for oe, a, y in self.P] if self.powered() else []


MODELS = {'74HC74': HC74, '74LVC1G157': LVC1G157, '74LVC1G125': LVC1G125, '74LVC1G126': LVC1G126,
          '74HC595': HC595, '74HC14': HC14, '74HCT540': HCT540, '74AHCT540': HCT540, '74AHCT541': AHCT541, '74LVC125': LVC125}
PASSIVE = ('100nF', '10uF', '10k', '100k', 'TestPoint')   # TestPoint: bare pad, no logic


# ---------------------------------------------------------------- DUT models (plugged into the DIP-28 socket J2)
def socket_pin(dut_pin, npins):
    """DIP-N chip pushed to the top of the 28-pin socket: pins 1..N/2 -> 1..N/2, the rest to 28-(N-p)."""
    return dut_pin if dut_pin <= npins // 2 else 28 - (npins - dut_pin)


class DUT:
    npins = 14
    vcc, gnd = 14, 7
    inputs = ()
    clocks = ()

    def __init__(self, sim):
        self.sim = sim
        self.ref = 'DUT:' + type(self).__name__
        self.prev = {c: 'X' for c in self.clocks}

    def net(self, p):
        return self.sim.pin2net[('J2', str(socket_pin(p, self.npins)))]

    def r(self, p):
        return self.sim.v.get(self.net(p), 'Z')

    def powered(self):
        return self.r(self.vcc) == 1 and self.r(self.gnd) == 0

    def drive(self):
        return []

    def on_edge(self, clk):
        pass


class DUT_74HC00(DUT):            # quad NAND
    G = [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)]
    inputs = (1, 2, 4, 5, 9, 10, 12, 13)

    def drive(self):
        if not self.powered():
            return []
        out = []
        for a, b, y in self.G:
            va, vb = self.r(a), self.r(b)
            out.append((y, 1 if 0 in (va, vb) else (0 if va == vb == 1 else 'X')))
        return out


class DUT_74HC74(DUT):            # dual D FF: 1 ~CLR1, 2 D1, 3 CLK1, 4 ~PRE1, 5 Q1, 6 ~Q1, 8 ~Q2, 9 Q2, 10 ~PRE2, 11 CLK2, 12 D2, 13 ~CLR2
    U = [(2, 3, 4, 1, 5, 6), (12, 11, 10, 13, 9, 8)]
    inputs = (1, 2, 3, 4, 10, 11, 12, 13)
    clocks = (3, 11)

    def __init__(self, sim):
        super().__init__(sim)
        self.q = ['X', 'X']

    def drive(self):
        if not self.powered():
            return []
        out = []
        for u, (d, c, s, rr, q, qn) in enumerate(self.U):
            if self.r(s) == 0:
                self.q[u] = 1
            if self.r(rr) == 0:
                self.q[u] = 0
            out += [(q, self.q[u]), (qn, NOT(self.q[u]))]
        return out

    def on_edge(self, clk):
        if not self.powered():
            return
        for u, (d, c, s, rr, q, qn) in enumerate(self.U):
            if c == clk and self.r(s) == 1 and self.r(rr) == 1:
                v = self.r(d)
                self.q[u] = v if v in (0, 1) else 'X'


# ---------------------------------------------------------------- simulator
class Sim:
    def __init__(self, netlist, v33=1):
        self.val, self.pin2net, self.nets = load_netlist(netlist)
        self.rails = dict(RAILS); self.rails['+3V3'] = v33
        self.chips = []
        unknown = set()
        for ref, value in sorted(self.val.items()):
            if value in MODELS:
                self.chips.append(MODELS[value](self, ref))
            elif not (value in PASSIVE or ref.startswith('J')):
                unknown.add(value)
        assert not unknown, f'no model for {unknown}'
        # weak pulls: a resistor with one end on a rail
        self.pulls = []
        for ref, value in self.val.items():
            if ref.startswith('R'):
                a, b = self.pin2net.get((ref, '1')), self.pin2net.get((ref, '2'))
                for x, y in ((a, b), (b, a)):
                    if x in self.rails and y and y not in self.rails:
                        self.pulls.append((y, x))
        self.v = {n: self.rails.get(n, 'Z') for n in self.nets}
        self.ext = {}                       # net -> value (host / test drivers)
        self.dut = None
        self.t = 0
        self.contention = {}                # net -> first time
        self.floating = {}                  # (ref, pin) -> first time
        self.trace = []                     # (t, {name: value})
        self.watch = {}                     # name -> net

    def val_of(self, ref, pin):
        n = self.pin2net.get((ref, pin))
        return self.v.get(n, 'Z') if n else 'Z'

    def parts(self):
        return self.chips + ([self.dut] if self.dut else [])

    def _resolve(self):
        strong, weak = defaultdict(set), defaultdict(set)
        for n, x in self.ext.items():
            strong[n].add(x)
        for m in self.parts():
            for pin, x in m.drive():
                n = m.net(pin) if isinstance(m, DUT) else self.pin2net.get((m.ref, str(pin)))
                if n and x != 'Z':
                    strong[n].add(x)
        for n, rail in self.pulls:
            weak[n].add(self.rails[rail])
        new, clash = {}, []
        for n in self.nets:
            if n in self.rails:
                new[n] = self.rails[n]
            elif strong[n]:
                s = strong[n]
                new[n] = next(iter(s)) if len(s) == 1 else 'X'
                if {0, 1} <= s:
                    clash.append(n)
            elif weak[n]:
                s = weak[n]
                new[n] = next(iter(s)) if len(s) == 1 else 'X'
            else:
                new[n] = 'Z'
        return new, clash

    def settle(self):
        for _ in range(200):
            new, clash = self._resolve()
            if new == self.v:
                break
            self.v = new
        else:
            raise RuntimeError('combinational loop did not settle')
        for n in clash:
            self.contention.setdefault(n, self.t)
        for m in self.parts():
            if m.powered() if isinstance(m, DUT) else m.powered():
                for p in m.inputs:
                    x = m.r(p)
                    if x == 'Z':
                        self.floating.setdefault((m.ref, str(p)), self.t)

    def step(self):
        """Settle, fire rising edges until quiet, record a trace sample."""
        self.settle()
        for _ in range(10):
            fired = []
            for m in self.parts():
                for c in m.clocks:
                    now = m.r(c)
                    if m.prev[c] == 0 and now == 1:
                        fired.append((m, c))
                    m.prev[c] = now
            if not fired:
                break
            for m, c in fired:          # all edges sample the pre-edge values at the same instant
                m.on_edge(c)
            self.settle()
        self.trace.append((self.t, {k: self.v.get(n, 'Z') for k, n in self.watch.items()}))
        self.t += 1
