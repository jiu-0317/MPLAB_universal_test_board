"""Check the hierarchical 28-cell netlist pin by pin (14 pair sheets).
Cell n parts: U{n}01 U{n}03 U{n}04 U{n}06 U{n}08 U{n}09, R{n}02..R{n}06 (no read buffer U{n}05, no R{n}01). Shared per pair (a = odd cell): U{a}07 74HC595, U{a}02 74HC74 (OC: unit 1 cell a, unit 2 cell a+1)."""
import re, sys

t = open(sys.argv[1], encoding='utf-8').read()


def blocks(txt, head):
    out, i = [], 0
    while True:
        i = txt.find('(' + head, i)
        if i < 0:
            return out
        d = 0
        for j in range(i, len(txt)):
            d += txt[j] == '('
            d -= txt[j] == ')'
            if d == 0:
                out.append(txt[i:j + 1]); i = j + 1; break


val = {}
for c in blocks(t[t.index('(components'):t.index('(libparts')], 'comp\n'):
    val[re.search(r'\(ref "([^"]+)"', c).group(1)] = re.search(r'\(value "([^"]+)"', c).group(1)
net = {}
for nb in blocks(t[t.index('(nets'):], 'net\n'):
    name = re.search(r'\(name "([^"]+)"', nb).group(1)
    for nd in blocks(nb, 'node'):
        net[(re.search(r'\(ref "([^"]+)"', nd).group(1), re.search(r'\(pin "([^"]+)"', nd).group(1))] = name

errors = []
J1raw = lambda p: net.get(('J1', str(p)))
VCC, GND, V33 = J1raw(1), J1raw(2), J1raw(15)
HC14 = {'1': '2', '3': '4', '5': '6', '9': '8', '11': '10', '13': '12'}
LVC = {'2': '3', '5': '6', '9': '8', '12': '11'}            # A -> Y
LVC_OE = {'2': '1', '5': '4', '9': '10', '12': '13'}


def find(n, value, pins):
    hits = [(r, p) for (r, p), nn in net.items() if nn == n and val.get(r) == value and p in pins]
    return hits[0] if len(hits) == 1 else (None, None)


def host_in(p):
    """J1 pin (3.3 V) -> 74HC14 -> 74AHCT540 -> 5 V net; also checks the pull resistor and supplies."""
    n0 = J1raw(p)
    g, gi = find(n0, '74HC14', HC14)
    if not g:
        errors.append(f'J1.{p}: no 74HC14 input'); return None
    b, a = find(net.get((g, HC14[gi])), '74AHCT540', {str(i) for i in range(2, 10)})
    if not b:
        errors.append(f'J1.{p}: 74HC14 {g} output does not reach the 540'); return None
    on((g, '14'), V33, f'{g} VCC = 3.3V'); on((b, '20'), VCC, f'{b} VCC = 5V')
    on((b, '1'), GND, '540 G1'); on((b, '19'), GND, '540 G2')
    pr = [r for (r, pp), nn in net.items() if nn == n0 and val.get(r) == '10k']
    other = [net.get((pr[0], q)) for q in '12' if net.get((pr[0], q)) != n0] if len(pr) == 1 else []
    want = V33 if p == 12 else GND
    if other != [want]:
        errors.append(f'J1.{p}: pull resistor {pr} goes to {other}, expected {want}')
    gout = net.get((g, HC14[gi]))
    pd = [r for (r, pp), nn in net.items() if nn == gout and val.get(r) == '10k']
    if len(pd) != 1 or GND not in [net.get((pd[0], q)) for q in '12']:
        errors.append(f'J1.{p}: no 10k pull-down on the 540 input ({pd})')
    return net.get((b, str(20 - int(a))))


def host_out(p):
    """5 V net -> 74LVC125 (3.3 V) -> J1 pin."""
    u, y = find(J1raw(p), '74LVC125', set(LVC.values()))
    if not u:
        errors.append(f'J1.{p}: no 74LVC125 output'); return None
    a = [k for k, v in LVC.items() if v == y][0]
    on((u, LVC_OE[a]), GND, f'{u} ~OE'); on((u, '14'), V33, f'{u} VCC = 3.3V')
    return net.get((u, a))




def same(a, b, what):
    na, nb = net.get(a), net.get(b)
    if na is None or na != nb:
        errors.append(f'{what}: {a}={na} vs {b}={nb}')


def on(a, n, what):
    if net.get(a) != n or n is None:
        errors.append(f'{what}: {a}={net.get(a)}, expected {n}')


SIG = {4: host_in(4), 6: host_in(6), 7: host_in(7), 8: host_in(8), 10: host_in(10), 11: host_in(11), 12: host_in(12),
       5: host_out(5), 13: host_out(13), 14: host_out(14)}
J1 = lambda p: SIG[p]
if len({v for k, v in SIG.items()}) != len(SIG):
    errors.append(f'host nets not distinct: {SIG}')
for p, nm in [(1, VCC), (2, GND), (3, GND), (9, GND), (16, VCC)]:
    on(('J1', str(p)), nm, 'J1 power')
if V33 in (VCC, GND, None):
    errors.append('J1.15 is not a separate 3.3V net')
# SCLK fan-out: 540 SCLK output -> 74AHCT541 A0..A4 -> Y0..Y4 = 5 branches, pair p on branch (p-1)//3
B541 = [r for r, v in val.items() if v == '74AHCT541']
SCLK_BR = {}
if len(B541) != 1:
    errors.append(f'SCLK fan-out: expected one 74AHCT541, found {B541}')
else:
    b5 = B541[0]
    for pn in '23456':
        on((b5, pn), J1(6), f'{b5}.{pn} (A0..A4) = SCLK from the 540')
    for pn in ('7', '8', '9', '1', '19', '10'):
        on((b5, pn), GND, f'{b5}.{pn} GND')
    on((b5, '20'), VCC, f'{b5} VCC')
    SCLK_BR = {k: net.get((b5, str(18 - k))) for k in range(5)}
    if len(set(SCLK_BR.values())) != 5 or J1(6) in SCLK_BR.values():
        errors.append(f'SCLK branches not distinct: {SCLK_BR}')
sclk = lambda n: SCLK_BR.get((((n + 1) // 2) - 1) // 3)
FF = {1: dict(D='2', CK='3', Q='5', SR='1 4'), 2: dict(D='12', CK='11', Q='9', SR='10 13')}
CFG = {1: ('15', '1', '2', '3'), 2: ('4', '5', '6', '7')}     # OUT_EN DATA_EN VDD_EN BYPASS_EN: cell A on QA-QD, cell B on QE-QH


def oc_of(n):
    a = n if n % 2 else n - 1
    return f'U{a}02', FF[1 if n % 2 else 2]


for n in range(1, 29):
    u = lambda k: f'U{n}{k:02d}'
    R = lambda k: f'R{n}{k:02d}'
    a = n if n % 2 else n - 1                    # cell A of this pair owns the shared chips
    want = {1: '74HC74', 3: '74LVC1G157', 4: '74LVC1G157', 6: '74LVC1G126', 8: '74LVC1G157', 9: '74LVC1G157'}
    for gone in (u(5), R(1)):
        if gone in val:
            errors.append(f'cell{n}: {gone} should not exist (read buffer removed)')
    if n % 2:
        want.update({2: '74HC74', 7: '74HC595'})
    else:
        for k in (2, 7):
            if u(k) in val:
                errors.append(f'cell{n}: {u(k)} should not exist (shared chip lives in cell{a})')
    for k, v in want.items():
        if val.get(u(k)) != v:
            errors.append(f'cell{n}: {u(k)} is {val.get(u(k))}, expected {v}')
    F, M, BY, D, VD, DA = (u(k) for k in (1, 3, 4, 6, 8, 9))
    S = f'U{a}07'
    O, P = oc_of(n)
    qoe, qde, qve, qbe = CFG[1 if n % 2 else 2]
    # 74LVC1G157: 1 I1, 2 GND, 3 I0, 4 Y, 5 VCC, 6 S   |   1G125/1G126: 1 OE, 2 A, 3 GND, 4 Y, 5 VCC
    same(('J2', str(n)), (D, '4'), f'cell{n} DUT <- drive buffer Y')
    same(('J2', str(n)), (M, '1'), f'cell{n} DUT pin -> CAPTURE 1 (direct)')
    # write path
    on((F, '2'), J1(4) if n == 1 else net.get((f'U{n - 1}01', '5')), f'cell{n} IC D (scan in)')
    on((F, '3'), sclk(n), f'cell{n} IC CLK = SCLK branch')
    same((F, '5'), (F, '12'), f'cell{n} IC Q -> UC D')
    on((F, '11'), J1(7), f'cell{n} UC CLK = UPDATE')
    same((F, '9'), (BY, '3'), f'cell{n} UC Q -> BYPASS 0')
    on((BY, '1'), J1(10), f'cell{n} BYPASS 1 = GPIO')
    on((VD, '3'), GND, f'cell{n} VDD mux 0 = GND')
    on((VD, '1'), VCC, f'cell{n} VDD mux 1 = VCC')
    same((VD, '4'), (DA, '3'), f'cell{n} VDD mux -> DATA 0')
    same((BY, '4'), (DA, '1'), f'cell{n} BYPASS -> DATA 1')
    same((DA, '4'), (D, '2'), f'cell{n} DATA -> drive buffer A')
    # config 595 -> selects / enables
    same((S, qoe), (D, '1'), f'cell{n} {S}.{qoe} OUT_EN -> drive OE')
    same((S, qde), (DA, '6'), f'cell{n} {S}.{qde} DATA_EN -> DATA S')
    same((S, qve), (VD, '6'), f'cell{n} {S}.{qve} VDD_EN -> VDD S')
    same((S, qbe), (BY, '6'), f'cell{n} {S}.{qbe} BYPASS_EN -> BYPASS S')
    if n % 2:
        on((S, '14'), J1(4) if n == 1 else net.get((f'U{n - 2}07', '9')), f'cell{n} 595 SER chain')
        on((S, '11'), sclk(n), f'cell{n} 595 SRCLK'); on((S, '12'), J1(11), f'cell{n} 595 RCLK'); on((S, '13'), J1(12), f'cell{n} 595 ~OE')
        on((S, '10'), VCC, f'cell{n} 595 ~SRCLR')
    for q in (qoe, qde, qve, qbe):
        pd = [r for (r, p), nn in net.items() if nn == net.get((S, q)) and re.fullmatch(rf'R{n}0\d', r) and val.get(r) == '10k']
        if len(pd) != 1:
            errors.append(f'cell{n} {S}.{q}: pull-downs {pd}')
        else:
            other = '2' if net.get((pd[0], '1')) == net.get((S, q)) else '1'
            on((pd[0], other), GND, f'cell{n} pull-down {pd[0]} to GND')
    # read path
    if n == 1:
        on((M, '3'), GND, 'cell1 CAPTURE 0 = GND')
    else:
        po, pp = oc_of(n - 1)
        on((M, '3'), net.get((po, pp['Q'])), f'cell{n} CAPTURE 0 = previous OC ({po}.{pp["Q"]})')
    on((M, '6'), J1(8), f'cell{n} CAPTURE select')
    same((M, '4'), (O, P['D']), f'cell{n} CAPTURE out -> OC D ({O}.{P["D"]})')
    on((O, P['CK']), sclk(n), f'cell{n} OC CLK = SCLK branch')
    if {net.get((R(6), '1')), net.get((R(6), '2'))} != {net.get(('J2', str(n))), GND} or val.get(R(6)) != '100k':
        errors.append(f'cell{n} 100k pull-down on the DUT pin')
    # power pins
    pw = [(F, '14', '7'), (D, '5', '3')] + [(m, '5', '2') for m in (M, BY, VD, DA)]
    if n % 2:
        pw += [(O, '14', '7'), (S, '16', '8')]
    for ref, vp, gp in pw:
        on((ref, vp), VCC, f'cell{n} {ref} VCC'); on((ref, gp), GND, f'cell{n} {ref} GND')
    for ref, pins in [(O, P['SR']), (F, '1 4 10 13')]:
        for p in pins.split():
            on((ref, p), VCC, f'cell{n} {ref}.{p} ~S/~R')
# chain ends
on(('U2801', '5'), J1(13), 'cell28 IC Q = SCAN_OUT')
on(('U2702', '9'), J1(5), 'cell28 OC (U2702 unit 2) = MISO')
on(('U2707', '9'), J1(14), 'pair14 QH-prime = CFG_OUT')
nets = set(net.values())
print('cells: 28 | ICs:', sum(1 for r in val if r.startswith('U')), '| parts:', len(val), '| nets:', len(nets), '| errors:', len(errors))
for e in errors[:40]:
    print(' ', e)
