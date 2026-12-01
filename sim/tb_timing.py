"""Timing test bench: the real Jetson procedure (SPI mode 0 + GPIO strobes) at a given SCLK frequency.

usage: python tb_timing.py <netlist.net>            -> runs the sweeps and prints a table
Each run: configure 112 bits, 74HC00 truth table (4 vectors, readback), SCAN_OUT / CFG_OUT loopback.
"""
import random, sys
from tsim28 import TSim, DS
from sim28 import DUT_74HC00, socket_pin

NET = sys.argv[1] if len(sys.argv) > 1 else 'scan28.net'
N = 28
J1 = dict(MOSI=4, MISO=5, SCLK=6, UPDATE=7, CAPTURE=8, GPIO=10, CFG_LATCH=11, CFG_OE_N=12, SCAN_OUT=13, CFG_OUT=14)
HOST_IN = ('MOSI', 'SCLK', 'UPDATE', 'CAPTURE', 'GPIO', 'CFG_LATCH', 'CFG_OE_N')
MODE = {'data': (1, 1, 0, 0), 'bypass': (1, 1, 0, 1), 'vcc': (1, 0, 1, 0), 'gnd': (1, 0, 0, 0), 'read': (0, 0, 0, 0)}
HOST_TSU = 5.0        # Jetson SPI input setup before its sampling edge (assumed, ns)


class Host:
    def __init__(self, s, T, gap):
        self.s, self.T, self.gap = s, T, gap
        self.net = {k: s.pin2net[('J1', str(p))] for k, p in J1.items()}
        self.c = s.t
        self.late = []                         # host-side setup misses
        self.rises = []                        # SCLK rising times at J1
        s.log_nets |= {self.net[k] for k in ('MISO', 'SCAN_OUT', 'CFG_OUT')}

    def put(self, sig, v, t):
        self.s.set_ext(self.net[sig], v, t)

    def idle(self):
        for k in HOST_IN:
            self.put(k, 1 if k == 'CFG_OE_N' else 0, self.c)
        self.c += 5000; self.s.run_until(self.c)
        self.s.armed = True

    def sample(self, sig, t):
        n = self.net[sig]
        last = self.s.nchg.get(n, -1e9)
        if last > t - HOST_TSU:
            self.late.append((t, sig, t - last))
        return self.s.v[n]

    def bit(self, b, read=('MISO',)):
        """One SPI mode-0 bit: MOSI + SCLK low at the start, host samples and SCLK rises at T/2."""
        self.put('MOSI', b, self.c); self.put('SCLK', 0, self.c)
        tr = self.c + self.T / 2
        self.s.run_until(tr - 1e-6)
        got = {k: self.sample(k, tr) for k in read}
        self.put('SCLK', 1, tr); self.rises.append(tr)
        self.c += self.T
        self.s.run_until(self.c - 1e-6)
        return got

    def end_spi(self):
        self.put('SCLK', 0, self.c); self.c += self.T / 2; self.s.run_until(self.c)

    def gpio(self, sig, v):
        self.put(sig, v, self.c); self.c += self.gap; self.s.run_until(self.c)

    def configure(self, modes):
        for p in range(N // 2, 0, -1):
            oa, da, va, ba = MODE[modes[2 * p - 1]]
            ob, db, vb, bb = MODE[modes[2 * p]]
            for b in (bb, vb, db, ob, ba, va, da, oa):
                self.bit(b)
        self.end_spi()
        self.gpio('CFG_LATCH', 1); self.gpio('CFG_LATCH', 0); self.gpio('CFG_OE_N', 0)

    def load(self, pattern):
        for n in range(N, 0, -1):
            self.bit(pattern.get(n, 0))
        self.end_spi()
        self.gpio('UPDATE', 1); self.gpio('UPDATE', 0)

    def capture_and_read(self, nxt):
        self.gpio('CAPTURE', 1)
        self.bit(0); self.end_spi()
        self.gpio('CAPTURE', 0)
        got = {}
        for i, n in enumerate(range(N, 0, -1)):
            got[n] = self.bit(nxt.get(N - i, 0))['MISO']
        self.end_spi()
        return got


def hc00_modes():
    m = {n: 'gnd' for n in range(1, N + 1)}
    for p in (1, 2, 4, 5, 9, 10, 12, 13):
        m[socket_pin(p, 14)] = 'data'
    for p in (3, 6, 8, 11):
        m[socket_pin(p, 14)] = 'read'
    m[socket_pin(7, 14)] = 'gnd'; m[socket_pin(14, 14)] = 'vcc'
    return m


GATES = [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)]
COMBOS = [(0, 0), (0, 1), (1, 0), (1, 1)]


def vector(i):
    pat, want = {}, {}
    for g, (a, b, y) in enumerate(GATES):
        va, vb = COMBOS[(i + g) % 4]
        pat[socket_pin(a, 14)], pat[socket_pin(b, 14)] = va, vb
        want[socket_pin(y, 14)] = 0 if (va and vb) else 1
    return pat, want


def run(f_mhz, corner='max', vspread=0.3, gap=1000.0, order='alternate', verbose=False):
    T = 1000.0 / f_mhz
    s = TSim(NET, corner=corner, vspread=vspread, skew_order=order, dut=DUT_74HC00)
    h = Host(s, T, gap); h.idle()
    h.configure(hc00_modes())
    h.c += 1000; s.run_until(h.c)              # software settle before checking power (OE path ~140 ns)
    fails = []
    if not s.dut.powered():
        fails.append('DUT not powered (config chain broken)')
    pat, want = vector(0); h.load(pat)
    for i in range(4):
        nxt, nwant = vector(i + 1) if i < 3 else ({}, {})
        got = h.capture_and_read(nxt)
        if any(got[n] != v for n, v in want.items()):
            fails.append(f'v{i} NAND outputs wrong')
        if any(got[n] != v for n, v in pat.items()) or got[socket_pin(14, 14)] != 1 or got[socket_pin(7, 14)] != 0:
            fails.append(f'v{i} readback wrong')
        if i < 3:
            h.gpio('UPDATE', 1); h.gpio('UPDATE', 0)
            pat, want = nxt, nwant
    random.seed(1)
    P = [random.randint(0, 1) for _ in range(N)]
    for b in P:
        h.bit(b)
    seen = [h.bit(0, read=('SCAN_OUT',))['SCAN_OUT'] for _ in range(N)]
    h.end_spi()
    if seen != P:
        fails.append('SCAN_OUT loopback wrong')
    R = [random.randint(0, 1) for _ in range(4 * N)]
    for b in R:
        h.bit(b)
    seen = [h.bit(0, read=('CFG_OUT',))['CFG_OUT'] for _ in range(4 * N)]
    h.end_spi()
    if seen != R:
        fails.append('CFG_OUT loopback wrong')
    kinds = {}
    for v in s.viol:
        kinds[v[1]] = kinds.get(v[1], 0) + 1
    clash = {n: d for n, d in s.contention.items() if d > 5}
    import bisect
    rt = 0.0                               # SCLK rise at J1 -> MISO/SCAN_OUT/CFG_OUT change at J1
    for n in s.log_nets:
        for tc in s.log[n]:
            i = bisect.bisect_right(h.rises, tc) - 1
            if i >= 0 and tc - h.rises[i] < 400:
                rt = max(rt, tc - h.rises[i])
    res = dict(f=f_mhz, corner=corner, vspread=vspread, gap=gap, fails=fails, viol=kinds, host_late=len(h.late),
               clash=clash, info=s.net_info, first=s.viol[:3], late=h.late[:3], events=s.events, roundtrip=rt)
    if verbose:
        print(res)
    return res


def line(r):
    ok = not r['fails'] and not r['viol'] and not r['host_late'] and not r['clash']
    v = ', '.join(f'{k} {n}' for k, n in r['viol'].items()) or '-'
    return (f"{r['f']:>6.2f} MHz  {r['corner']:>3}  spread {r['vspread']:.2f} V  gap {r['gap']:>5.0f} ns  "
            f"{'PASS' if ok else 'FAIL'}  rt {r['roundtrip']:5.1f} ns  viol: {v}  host-late: {r['host_late']}  "
            f"func: {'; '.join(r['fails'][:3]) or 'ok'}")


if __name__ == '__main__':
    r = run(1, verbose=False)
    for n, i in r['info'].items():
        print(f"{n:10s} {i['driver']:7s} loads {i['loads']:>3}  C {i['C']:5.0f} pF  edge {i['tt']:5.1f} ns  tpd {i['tpd']:5.1f} ns  skew {i['skew']:4.1f} ns")
    print(line(r))
