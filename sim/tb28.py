"""Test bench: a virtual Jetson drives J1 (3.3 V side) and runs the real tester procedures.

usage: python tb28.py <netlist.net> [outdir]
"""
import os, random, sys
from sim28 import Sim, DUT_74HC00, DUT_74HC74, socket_pin

NET = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
N = 28
J1 = dict(MOSI=4, MISO=5, SCLK=6, UPDATE=7, CAPTURE=8, GPIO=10, CFG_LATCH=11, CFG_OE_N=12, SCAN_OUT=13, CFG_OUT=14)
HOST_IN = ('MOSI', 'SCLK', 'UPDATE', 'CAPTURE', 'GPIO', 'CFG_LATCH', 'CFG_OE_N')
# one 74HC595 per pair (cells 2p-1, 2p): QA OUT_EN, QB DATA_EN, QC VDD_EN, QD BYPASS_EN of cell 2p-1, QE..QH the same of cell 2p
MODE = {'data': (1, 1, 0, 0), 'bypass': (1, 1, 0, 1), 'vcc': (1, 0, 1, 0), 'gnd': (1, 0, 0, 0), 'read': (0, 0, 0, 0)}

results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print(('  PASS ' if ok else '  FAIL ') + name + (f'   [{detail}]' if detail and not ok else ''))
    return ok


class Host:
    def __init__(self, sim):
        self.s = sim
        self.net = {k: sim.pin2net[('J1', str(p))] for k, p in J1.items()}

    def set(self, sig, v):
        self.s.ext[self.net[sig]] = v

    def release(self, sig):
        self.s.ext.pop(self.net[sig], None)

    def get(self, sig):
        return self.s.v[self.net[sig]]

    def idle(self):
        for k in HOST_IN:
            self.set(k, 1 if k == 'CFG_OE_N' else 0)
        self.s.step()

    def pulse(self, sig):
        self.set(sig, 1); self.s.step()
        self.set(sig, 0); self.s.step()

    def shift(self, bit):
        self.set('MOSI', bit); self.s.step()
        self.pulse('SCLK')

    def configure(self, modes, latch=True):
        """modes[n] for socket pin n = 1..28. Sends pair14 QH..QA first (cell28 then cell27), cell1 QA last."""
        for p in range(N // 2, 0, -1):
            oa, da, va, ba = MODE[modes[2 * p - 1]]
            ob, db, vb, bb = MODE[modes[2 * p]]
            for b in (bb, vb, db, ob, ba, va, da, oa):      # QH QG QF QE (cell 2p)  QD QC QB QA (cell 2p-1)
                self.shift(b)
        if latch:
            self.pulse('CFG_LATCH')
            self.set('CFG_OE_N', 0); self.s.step()

    def load(self, pattern):
        """pattern[n] = value for socket pin n (only used on 'data' pins). Last cell first."""
        for n in range(N, 0, -1):
            self.shift(pattern.get(n, 0))
        self.pulse('UPDATE')

    def capture_and_read(self, next_pattern=None):
        """CAPTURE + one SCLK, then shift out 28 bits on MISO (cell28 first) while shifting in next_pattern."""
        self.set('CAPTURE', 1); self.s.step()
        self.pulse('SCLK')
        self.set('CAPTURE', 0); self.s.step()
        got = {}
        for i, n in enumerate(range(N, 0, -1)):
            got[n] = self.get('MISO')
            nxt = next_pattern.get(N - i, 0) if next_pattern else 0
            self.set('MOSI', nxt); self.s.step()
            self.pulse('SCLK')
        return got


def socket_net(sim, n):
    return sim.pin2net[('J2', str(n))]


def out_en(n):
    """(ref, pin) of the 595 output holding OUT_EN of cell n: QA of the pair's 595 for odd n, QE for even n."""
    return (f'U{n}07', '15') if n % 2 else (f'U{n - 1}07', '4')


def board_drives(sim, n):
    """True if the tester's drive buffer for socket pin n is enabled."""
    return sim.val_of(f'U{n}06', '1') == 1


def new_sim(v33=1, dut=None, watch=True):
    s = Sim(NET, v33=v33)
    if dut:
        s.dut = dut(s)
    if watch:
        for k, p in J1.items():
            s.watch[k] = s.pin2net[('J1', str(p))]
        for n in (1, 2, 3, 28):
            s.watch[f'DUT_PIN{n}'] = socket_net(s, n)
        s.watch['cell1.UC_Q'] = s.pin2net[('U101', '9')]
        s.watch['cell1.OUT_EN'] = s.pin2net[('U107', '15')]
    return s


def hc00_modes():
    m = {n: 'gnd' for n in range(1, N + 1)}          # empty socket holes: hold at 0, never float
    for p in (1, 2, 4, 5, 9, 10, 12, 13):
        m[socket_pin(p, 14)] = 'data'
    for p in (3, 6, 8, 11):
        m[socket_pin(p, 14)] = 'read'
    m[socket_pin(7, 14)] = 'gnd'
    m[socket_pin(14, 14)] = 'vcc'
    return m


# ================================================================ T1 power-up, Jetson pins not driven yet
print('\nT1  power-up (host pins floating, 3.3 V present)')
s = new_sim(dut=DUT_74HC00); h = Host(s)
for k in HOST_IN:
    h.release(k)
s.step(); s.step()
check('CFG_OE_N on the 5 V side is 1 (595 outputs off)', s.val_of('U107', '13') == 1)
check('OUT_EN = 0 in all 28 cells (pull-downs)', all(s.val_of(*out_en(n)) == 0 for n in range(1, N + 1)))
check('no drive buffer enabled -> board drives no DUT pin', not any(board_drives(s, n) for n in range(1, N + 1)))
check('DUT stays unpowered', not s.dut.powered())

print('\nT1b power-up with the Jetson switched off (+3V3 = 0)')
s0 = new_sim(v33=0, watch=False)
s0.step(); s0.step()
oe5 = s0.val_of('U107', '13')
safe = all(s0.val_of(f'U{n}06', '1') in (0,) for n in range(1, N + 1))
check('CFG_OE_N on the 5 V side is a defined 1 when the Jetson is off', oe5 == 1, f'CFG_OE_N(5V) = {oe5}')
check('no drive buffer enabled when the Jetson is off', safe,
      f'OUT_EN in cell1 = {s0.val_of("U107", "15")}, drive OE = {s0.val_of("U106", "1")}')

# ================================================================ T2 74HC00 truth table through the scan chain
print('\nT2  74HC00 in the socket: configure, load, UPDATE, CAPTURE, shift out')
s = new_sim(dut=DUT_74HC00); h = Host(s); h.idle()
modes = hc00_modes()
h.configure(modes)
check('DUT powered by the drive buffers (pin 14 = 1, pin 7 = 0)', s.dut.powered(),
      f'pin14={s.v[socket_net(s, 28)]} pin7={s.v[socket_net(s, 7)]}')
check('read pins: drive buffer off, data pins: drive buffer on',
      all(board_drives(s, n) == (modes[n] != 'read') for n in range(1, N + 1)))
combos = [(0, 0), (0, 1), (1, 0), (1, 1)]
gates = [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)]


def vector(i):
    pat, want = {}, {}
    for g, (a, b, y) in enumerate(gates):
        va, vb = combos[(i + g) % 4]
        pat[socket_pin(a, 14)], pat[socket_pin(b, 14)] = va, vb
        want[socket_pin(y, 14)] = 0 if (va and vb) else 1
    return pat, want


pat, want = vector(0)
h.load(pat)
readback = []                        # no read buffer: CAPTURE sees every pin, driven ones read back their own value
for i in range(4):
    nxt, nwant = vector(i + 1) if i < 3 else ({}, {})
    applied = all(s.v[socket_net(s, n)] == v for n, v in pat.items())
    check(f'vector {i}: DUT inputs show the loaded pattern', applied)
    before = {n: s.v[socket_net(s, n)] for n in pat}
    t0 = len(s.trace)
    got = h.capture_and_read(next_pattern=nxt)
    # the capture SCLK also shifts the IC chain by one: DUT inputs must not move (UC holds until UPDATE)
    held = all(s.trace[k][1]['DUT_PIN1'] == before[1] and s.trace[k][1]['DUT_PIN2'] == before[2] for k in range(t0, len(s.trace)))
    check(f'vector {i}: DUT inputs unchanged during capture + 28-bit shift', held)
    ok = all(got[n] == v for n, v in want.items())
    check(f'vector {i}: MISO returns NAND outputs', ok, f'got { {n: got[n] for n in want} } want {want}')
    readback.append(all(got[n] == v for n, v in pat.items()) and got[socket_pin(14, 14)] == 1 and got[socket_pin(7, 14)] == 0)
    if i < 3:
        h.pulse('UPDATE')            # next pattern was shifted in during the read-out
        pat, want = nxt, nwant
check('driven pins read back on MISO (inputs = loaded pattern, VCC pin = 1, GND pin = 0) in all 4 vectors', all(readback),
      f'{readback}')
check('no bus contention anywhere', not s.contention, f'{list(s.contention)[:5]}')
check('no floating input on any powered chip', not s.floating, f'{list(s.floating)[:5]}')

# ================================================================ T3 bypass: GPIO clocks a 74HC74 in real time
print('\nT3  74HC74 in the socket: CLK1 on GPIO through the per-pin bypass')
s = new_sim(dut=DUT_74HC74); h = Host(s); h.idle()
m = {n: 'gnd' for n in range(1, N + 1)}
for p in (1, 2, 4, 10, 11, 12, 13):
    m[socket_pin(p, 14)] = 'data'
for p in (5, 6, 8, 9):
    m[socket_pin(p, 14)] = 'read'
m[socket_pin(3, 14)] = 'bypass'
m[socket_pin(7, 14)] = 'gnd'; m[socket_pin(14, 14)] = 'vcc'
h.configure(m)
base = {socket_pin(1, 14): 1, socket_pin(4, 14): 1, socket_pin(10, 14): 1, socket_pin(13, 14): 1}
for d in (1, 0, 1):
    h.set('GPIO', 0); s.step()
    h.load({**base, socket_pin(2, 14): d})
    q_before = s.v[socket_net(s, socket_pin(5, 14))]
    h.set('GPIO', 1); s.step()                       # rising edge straight from the Jetson, no UPDATE
    clk = s.v[socket_net(s, socket_pin(3, 14))]
    got = h.capture_and_read()
    check(f'D1={d}: GPIO edge reaches DUT CLK1 directly (pin 3 = {clk})', clk == 1)
    check(f'D1={d}: Q1 = {d}, ~Q1 = {1 - d} after the GPIO edge',
          got[socket_pin(5, 14)] == d and got[socket_pin(6, 14)] == 1 - d,
          f'Q1={got[socket_pin(5, 14)]} ~Q1={got[socket_pin(6, 14)]} (before edge Q1={q_before})')
check('no bus contention', not s.contention, f'{list(s.contention)[:5]}')

# ================================================================ T4 chain loopback + shared MOSI/SCLK
print('\nT4  SCAN_OUT / CFG_OUT loopback, shared MOSI/SCLK does not disturb the latched config')
s = new_sim(dut=DUT_74HC00); h = Host(s); h.idle()
h.configure(hc00_modes())
random.seed(1)
P = [random.randint(0, 1) for _ in range(N)]
for b in P:
    h.shift(b)
seen = []
for _ in range(N):
    seen.append(h.get('SCAN_OUT')); h.shift(0)
check('SCAN_OUT returns the 28 bits in the order they were sent', seen == P, f'{seen} vs {P}')
R = [random.randint(0, 1) for _ in range(4 * N)]
for b in R:
    h.shift(b)
seen = []
for _ in range(4 * N):
    seen.append(h.get('CFG_OUT')); h.shift(0)
check('CFG_OUT returns the 112 config bits in order', seen == R)
check('latched config untouched by all that shifting (no CFG_LATCH): DUT still powered', s.dut.powered())

# ================================================================ T5 negative: misconfiguration must show up as contention
print('\nT5  negative test: drive a DUT output pin by mistake')
s = new_sim(dut=DUT_74HC00); h = Host(s); h.idle()
bad = hc00_modes(); bad[socket_pin(3, 14)] = 'data'
h.configure(bad)
h.load({socket_pin(1, 14): 1, socket_pin(2, 14): 1, socket_pin(3, 14): 1})   # NAND drives 0, tester drives 1
check('simulator flags the contention on DUT pin 3', socket_net(s, 3) in s.contention, f'{list(s.contention)}')
results[-1] = ('T5 contention detected (expected)', results[-1][1], '')

# ================================================================ report + waveform
passed = sum(ok for _, ok, _ in results)
print(f'\n{passed}/{len(results)} checks passed')

# VCD of the T2 run is the most useful one; rebuild it quickly
s = new_sim(dut=DUT_74HC00); h = Host(s); h.idle(); h.configure(hc00_modes())
cut = len(s.trace)
pat, want = vector(1); h.load(pat); h.capture_and_read()
tr = s.trace[cut:]
names = list(tr[0][1])
with open(os.path.join(OUT, 'tb28_vector.vcd'), 'w') as f:
    f.write('$timescale 1us $end\n$scope module scan28 $end\n')
    ids = {n: chr(33 + i) for i, n in enumerate(names)}
    for n in names:
        f.write(f'$var wire 1 {ids[n]} {n.replace(".", "_")} $end\n')
    f.write('$upscope $end\n$enddefinitions $end\n')
    last = {}
    for t, row in tr:
        ch = [(n, row[n]) for n in names if last.get(n) != row[n]]
        if ch:
            f.write(f'#{t}\n')
            for n, x in ch:
                f.write(f'{ {0: "0", 1: "1", "X": "x", "Z": "z"}[x]}{ids[n]}\n')
            last.update(dict(ch))

try:
    from PIL import Image, ImageDraw
    order = ['MOSI', 'SCLK', 'UPDATE', 'CAPTURE', 'MISO', 'cell1.UC_Q', 'DUT_PIN1', 'DUT_PIN2', 'DUT_PIN3', 'DUT_PIN28']
    W, LH, X0 = 1800, 46, 150
    img = Image.new('RGB', (W, LH * len(order) + 40), 'white'); d = ImageDraw.Draw(img)
    dx = (W - X0 - 20) / len(tr)
    for r_, n in enumerate(order):
        y0 = 20 + r_ * LH
        d.text((10, y0 + 12), n, fill=(30, 30, 30))
        for i, (t, row) in enumerate(tr):
            x = row[n]; xa, xb = X0 + i * dx, X0 + (i + 1) * dx
            if x in (0, 1):
                yy = y0 + (6 if x == 1 else 30)
                d.line([(xa, yy), (xb, yy)], fill=(20, 110, 40), width=2)
                if i and tr[i - 1][1][n] in (0, 1) and tr[i - 1][1][n] != x:
                    d.line([(xa, y0 + 6), (xa, y0 + 30)], fill=(20, 110, 40), width=2)
            else:
                d.rectangle([xa, y0 + 6, xb, y0 + 30], fill=(235, 190, 190) if x == 'X' else (210, 210, 230))
    img.save(os.path.join(OUT, 'tb28_vector.png'))
except ImportError:
    pass
sys.exit(0 if passed == len(results) else 1)
