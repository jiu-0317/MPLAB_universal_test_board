"""28-pin scan tester, hierarchical: ONE pair sheet (2 cells, drawn with wires), instantiated 14 times from the root.

pair.kicad_sch = cell A (DUT pin 2p-1) on top + cell B (DUT pin 2p) below. Each cell is drawn like the Logisim cell:
  IC FF  (74HC74 A, CLK=SCLK)   : D = SI                 Q -> UC D and SO
  UC FF  (74HC74 B, CLK=UPDATE) : D = IC Q               Q -> BYPASS mux 0
  BYPASS mux (74LVC1G157, S=BYPASS_EN) : 0 = UC Q, 1 = GPIO          -> DATA mux 1
  VDD mux    (74LVC1G157, S=VDD_EN)    : 0 = logic 0, 1 = logic 1    -> DATA mux 0
  DATA mux   (74LVC1G157, S=DATA_EN)   : 0 = VDD mux, 1 = BYPASS     -> drive buffer
  drive buffer (74LVC1G126, OE = OUT_EN) -> DUT    (all digital, no analog switch)
  (no read buffer): the DUT pin goes straight to capture mux input 1; 100k pull-down on the pin
  CAPTURE mux (74LVC1G157, S=CAPTURE)      : 0 = PO (previous OC), 1 = DUT read
  OC FF  (74HC74, CLK=SCLK)     : D = capture mux        Q = OC
Shared by the two cells of a pair:
  one 74HC595 (U(2p-1)07): QA OUT_EN, QB DATA_EN, QC VDD_EN, QD BYPASS_EN -> cell A; QE..QH the same -> cell B
  one 74HC74  (U(2p-1)02): unit 1 = OC of cell A, unit 2 = OC of cell B
Pair I/O (hierarchical labels): SI SO PO OC CFG_IN CFG_OUT DUT_A DUT_B.  Shared buses are global labels.
"""
import os, re, sys, uuid, shutil

KI = r'C:\Users\mplab\AppData\Local\Programs\KiCad\10.0\share\kicad'
SYMDIR = os.path.join(KI, 'symbols')
OUT = sys.argv[1]
PROJ = 'scan28'
N = 28                 # cells (DUT pins)
NP = N // 2            # pair sheets
REV = '0.9.1'
os.makedirs(OUT, exist_ok=True)
U = lambda: str(uuid.uuid4())
# Fixed UUIDs: KiCad remembers the root UUID in scan28.kicad_pro and rewrites instance paths to it on load.
# A new random root/sheet UUID on every run made the GUI drop every per-instance reference (all copies became U101...).
ROOT = '705b439a-b22b-4a50-bd7e-00a4f51e2412'
SHEET_UUID = [str(uuid.uuid5(uuid.NAMESPACE_URL, f'scan28/pair{p}')) for p in range(1, NP + 1)]
PATHS = [f'/{ROOT}/{s}' for s in SHEET_UUID]
G = lambda n: round(n * 2.54, 2)
r2 = lambda v: round(v, 2)


def block(txt, start):
    d = 0
    for i in range(start, len(txt)):
        if txt[i] == '(':
            d += 1
        elif txt[i] == ')':
            d -= 1
            if d == 0:
                return txt[start:i + 1]
    raise ValueError('unbalanced')


_lib = {}


def libsym(lib, name):
    if lib not in _lib:
        _lib[lib] = open(os.path.join(SYMDIR, lib + '.kicad_sym'), encoding='utf-8').read()
    t = _lib[lib]
    b = block(t, re.search(r'\(symbol "%s"\s' % re.escape(name), t).start())
    assert '(extends' not in b[:300], f'{lib}:{name} extends another symbol'
    return b


PIN_RE = re.compile(r'\(pin (\w+) (\w+)\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(name "([^"]*)".*?\(number "([^"]*)"', re.S)


def parse_pins(b, name):
    pins = {}
    for m in re.finditer(r'\(symbol "%s_(\d+)_(\d+)"' % re.escape(name), b):
        sub = block(b, m.start())
        for p in PIN_RE.finditer(sub):
            typ, _, x, y, a, pname, num = p.groups()
            pins.setdefault(int(m.group(1)), {})[num] = (float(x), float(y), int(a), pname, typ)
    return pins


# ---------------------------------------------------------------- 74LVC1G157 single 2:1 digital MUX (drawn like the Logisim MUX)
def pin_s(typ, x, y, a, name, num):
    return (f'(pin {typ} line (at {x} {y} {a}) (length 5.08) (name "{name}" (effects (font (size 1.27 1.27)))) '
            f'(number "{num}" (effects (font (size 1.27 1.27)))))')


I, O, PW = 'input', 'output', 'power_in'
LVC1G157 = (
    '(symbol "74LVC1G157" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes) '
    '(property "Reference" "U" (at 0 7.62 0) (effects (font (size 1.27 1.27)))) '
    '(property "Value" "74LVC1G157" (at 0 -10.16 0) (effects (font (size 1.27 1.27)))) '
    '(property "Footprint" "Package_TO_SOT_SMD:SOT-23-6" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))) '
    '(property "Datasheet" "https://assets.nexperia.com/documents/data-sheet/74LVC1G157.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))) '
    '(property "Description" "Single 2-input digital multiplexer, S=0 -> I0, S=1 -> I1" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))) '
    '(symbol "74LVC1G157_1_1" (polyline (pts (xy -7.62 5.08) (xy 7.62 2.54) (xy 7.62 -5.08) (xy -7.62 -7.62) (xy -7.62 5.08)) '
    '(stroke (width 0.254) (type default)) (fill (type background))) (text "MUX" (at 0 -2.54 0) (effects (font (size 1.016 1.016)))) '
    + pin_s(I, -12.7, 2.54, 0, '0', '3') + pin_s(I, -12.7, -5.08, 0, '1', '1')
    + pin_s(O, 12.7, 0, 180, 'Y', '4') + pin_s(I, 0, 8.89, 270, 'S', '6') + ') '
    '(symbol "74LVC1G157_2_1" (rectangle (start -5.08 2.54) (end 5.08 -2.54) (stroke (width 0.254) (type default)) (fill (type background))) '
    + pin_s(PW, 0, 7.62, 270, 'VCC', '5') + pin_s(PW, 0, -7.62, 90, 'GND', '2') + ') (embedded_fonts no))')
with open(os.path.join(OUT, PROJ + '.kicad_sym'), 'w', encoding='utf-8') as f:
    f.write(f'(kicad_symbol_lib (version 20231120) (generator "scan28_gen") {LVC1G157})\n')
with open(os.path.join(OUT, 'sym-lib-table'), 'w', encoding='utf-8') as f:
    f.write(f'(sym_lib_table (version 7)\n  (lib (name "{PROJ}")(type "KiCad")(uri "${{KIPRJMOD}}/{PROJ}.kicad_sym")(options "")(descr "74LVC1G157"))\n)\n')

SYMS = {}


def reg(lib_id, text=None):
    lib, name = lib_id.split(':')
    text = text or libsym(lib, name)
    SYMS[lib_id] = (text.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1), parse_pins(text, name))


for lid in ['74xx:74LS74', '74xx:74LS157', '74xx:74HC595', '74xGxx:74LVC1G125', '74xGxx:74LVC1G04', 'Device:R', 'Device:C',
            'Device:C_Polarized', 'power:VCC', 'power:GND', 'power:PWR_FLAG', 'power:+3V3',
            '74xx:74HC14', '74xx:74LS540', '74xx:74LS541', '74xx:74LS125', '74xGxx:74LVC1G126',
            'Connector_Generic:Conn_01x16', 'Connector_Generic:Conn_02x14_Counter_Clockwise']:
    reg(lid)
reg(f'{PROJ}:74LVC1G157', LVC1G157)


def eff(just=None, hide=False, size=1.27):
    return f'(effects (font (size {size} {size})){f" (justify {just})" if just else ""}{" (hide yes)" if hide else ""})'


class Sheet:
    """Drawing code works in local coordinates; (ox, oy) shifts everything written (used to draw cell B below cell A)."""

    def __init__(self, fname, paper, paths, title, pair=False):
        self.fname, self.paper, self.paths, self.title, self.pair = fname, paper, paths, title, pair
        self.items, self.pwr = [], 0
        self.ox = self.oy = 0
        self.half = 'A'

    # references: in the pair sheet, U{n}{k:02d} where n = cell number (A: 2p-1, B: 2p); in the root, plain U{k}
    def refs(self, prefix, k, half=None):
        if not self.pair:
            return [f'{prefix}{k}']
        b = 1 if (half or self.half) == 'A' else 2
        return [f'{prefix}{2 * i + b}{k:02d}' for i in range(len(self.paths))]

    def at(self, x, y):
        return r2(x + self.ox), r2(y + self.oy)


DIR = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}


def calc_pins(lib_id, x, y, unit=1, mirror=False, rot=0):
    """Pin end points (local coordinates) and outward direction of a symbol placed at (x, y)."""
    _, pins = SYMS[lib_id]
    up = dict(pins.get(0, {}))
    up.update(pins.get(unit, {}))
    out = {}
    s = -1 if mirror else 1
    for num, (px, py, a, pname, typ) in up.items():
        dx, dy = DIR[a]
        ox, oy, ddx, ddy = s * px, -py, s * dx, dy
        for _ in range(rot // 90):   # 90 deg CCW on screen (y down): (x, y) -> (y, -x)
            ox, oy, ddx, ddy = oy, -ox, ddy, -ddx
        out[num] = (r2(x + ox), r2(y + oy), (ddx, ddy))
    return out


def place(sh, lib_id, k, prefix, value, x, y, unit=1, fp='', mirror=False, rot=0, ref_off=(0, -2.54), val_off=(0, 2.54),
          hide_ref=False, hide_val=False, half=None):
    _, pins = SYMS[lib_id]
    up = dict(pins.get(0, {}))
    up.update(pins.get(unit, {}))
    refs = sh.refs(prefix, k, half) if isinstance(k, int) else k
    inst = ' '.join(f'(path "{p}" (reference "{r}") (unit {unit}))' for p, r in zip(sh.paths, refs))
    X, Y = sh.at(x, y)
    sh.items.append(
        f'(symbol (lib_id "{lib_id}") (at {X} {Y} {rot}){" (mirror y)" if mirror else ""} (unit {unit}) '
        f'(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "{U()}") '
        f'(property "Reference" "{refs[0]}" (at {r2(X + ref_off[0])} {r2(Y + ref_off[1])} 0) {eff(hide=hide_ref)}) '
        f'(property "Value" "{value}" (at {r2(X + val_off[0])} {r2(Y + val_off[1])} 0) {eff(hide=hide_val)}) '
        f'(property "Footprint" "{fp}" (at {X} {Y} 0) {eff(hide=True)}) '
        f'(property "Datasheet" "" (at {X} {Y} 0) {eff(hide=True)}) '
        f'(property "Description" "" (at {X} {Y} 0) {eff(hide=True)}) '
        + ' '.join(f'(pin "{n}" (uuid "{U()}"))' for n in sorted(up)) +
        f' (instances (project "{PROJ}" {inst})))')
    return calc_pins(lib_id, x, y, unit, mirror, rot)


def wire(sh, *pts):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        assert x1 == x2 or y1 == y2, 'wires must be orthogonal'
        a, b = sh.at(x1, y1), sh.at(x2, y2)
        sh.items.append(f'(wire (pts (xy {a[0]} {a[1]}) (xy {b[0]} {b[1]})) (stroke (width 0) (type default)) (uuid "{U()}"))')


def junction(sh, x, y):
    X, Y = sh.at(x, y)
    sh.items.append(f'(junction (at {X} {Y}) (diameter 0) (color 0 0 0 0) (uuid "{U()}"))')


def pinxy(pins, num):
    x, y, _ = pins[str(num)]
    return x, y


def power(sh, kind, x, y, rot=0, off=None):
    sh.pwr += 1
    off = off or ((0, 3.81) if kind == 'GND' else (0, -3.81))
    refs = [f'#PWR{i + 1}{sh.pwr:03d}' for i in range(len(sh.paths))] if sh.pair else sh.refs('#PWR', sh.pwr)
    place(sh, f'power:{kind}', refs, '#PWR', kind, x, y, rot=rot, ref_off=off, val_off=off, hide_ref=True,
          hide_val=(kind == 'GND'))


LABEL_ANG = {(-1, 0): (180, 'right'), (1, 0): (0, 'left'), (0, 1): (270, 'right'), (0, -1): (90, 'left')}


def label_at(sh, kind, net, x, y, d, shape='passive'):
    x, y = sh.at(x, y)
    ang, just = LABEL_ANG[d]
    if kind == 'global':
        sh.items.append(f'(global_label "{net}" (shape {shape}) (at {x} {y} {ang}) (fields_autoplaced yes) {eff(just)} (uuid "{U()}") '
                        f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {x} {y} 0) {eff(just, hide=True)}))')
    elif kind == 'hier':
        sh.items.append(f'(hierarchical_label "{net}" (shape {shape}) (at {x} {y} {ang}) {eff(just)} (uuid "{U()}"))')
    else:
        ang, just = {(-1, 0): (180, 'right bottom'), (1, 0): (0, 'left bottom'), (0, 1): (270, 'right bottom'),
                     (0, -1): (90, 'left bottom')}[d]
        sh.items.append(f'(label "{net}" (at {x} {y} {ang}) {eff(just)} (uuid "{U()}"))')


def term(sh, pins, num, what, stub=2.54, shape='passive'):
    """Terminate a pin: 'NC', 'VCC', 'GND', 'g:NAME' global label, 'h:NAME' hierarchical label, 'l:NAME' local label."""
    x, y, (dx, dy) = pins[str(num)]
    if what == 'NC':
        X, Y = sh.at(x, y)
        sh.items.append(f'(no_connect (at {X} {Y}) (uuid "{U()}"))')
        return
    ex, ey = r2(x + dx * stub), r2(y + dy * stub)
    wire(sh, (x, y), (ex, ey))
    if what in ('VCC', 'GND', '+3V3'):
        power(sh, what, ex, ey)
    else:
        kind, net = what.split(':', 1)
        label_at(sh, {'g': 'global', 'h': 'hier', 'l': 'local'}[kind], net, ex, ey, (dx, dy), shape)


def text(sh, s, x, y, size=1.27):
    X, Y = sh.at(x, y)
    sh.items.append(f'(text "{s}" (exclude_from_sim no) (at {X} {Y} 0) {eff("left bottom", size=size)} (uuid "{U()}"))')


FP14, FP16 = 'Package_SO:TSSOP-14_4.4x5mm_P0.65mm', 'Package_SO:TSSOP-16_4.4x5mm_P0.65mm'
FPSOT5, FPR, FPC = 'Package_TO_SOT_SMD:SOT-23-5', 'Resistor_SMD:R_0603_1608Metric', 'Capacitor_SMD:C_0603_1608Metric'
MX = f'{PROJ}:74LVC1G157'
FPSOT6 = 'Package_TO_SOT_SMD:SOT-23-6'
FF_PINS = {1: dict(D='2', CK='3', Q='5', NQ='6', PR='4', CL='1'), 2: dict(D='12', CK='11', Q='9', NQ='8', PR='10', CL='13')}
CFG_B = [(15, 'OUT_EN_B'), (1, 'DATA_EN_B'), (2, 'VDD_EN_B'), (3, 'BYPASS_EN_B')]     # cell B config, by cell-A pin position
OY0 = G(3)                                                                              # cell A drawn below the frame edge
DY = G(68)                                                                              # cell B is drawn DY below cell A

# ================================================================ the pair sheet
pair = Sheet('pair.kicad_sch', 'A2', PATHS, 'two DUT pin cells (used 14 times)', pair=True)
c = pair
# refs per cell n: U01 74HC74 (IC+UC), U03 1G157 CAPTURE, U04 1G157 BYPASS, (U05 unused: read buffer removed), U06 1G126 drive,
#                  U08 1G157 VDD, U09 1G157 DATA
# shared, numbered with cell A (n = 2p-1): U07 74HC595 (A: QA-QD, B: QE-QH), U02 74HC74 (unit 1 = OC of A, unit 2 = OC of B)


def mux(k, x, y, mirror=False):
    return place(c, MX, k, 'U', '74LVC1G157', x, y, unit=1, fp=FPSOT6, mirror=mirror,
                 ref_off=((7.62 if mirror else -7.62), -6.35), val_off=(0, 10.16), hide_val=True)


def draw_cell(half):
    A = half == 'A'
    c.half, c.ox, c.oy = half, 0, OY0 + (0 if A else DY)
    sfx = '_' + half
    text(c, f'CELL {half}   (DUT socket pin {"2p-1, odd" if A else "2p, even"})', G(8), G(4), size=2.54)

    # ---- config: cell A has the shared 74HC595, cell B gets QE-QH by label at the same spots
    if A:
        text(c, 'CONFIG  74HC595 shared by cell A and cell B: QA OUT_EN, QB DATA_EN, QC VDD_EN, QD BYPASS_EN -> cell A, '
                'QE-QH the same -> cell B', G(8), G(7))
        sr = place(c, '74xx:74HC595', 7, 'U', '74HC595', G(24), G(16), fp=FP16, ref_off=(2.54, -17.78), val_off=(2.54, 20.32))
        term(c, sr, 14, 'h:CFG_IN', shape='input')
        term(c, sr, 11, 'h:SCLK', stub=7.62, shape='input')
        term(c, sr, 10, 'VCC')
        term(c, sr, 12, 'g:CFG_LATCH', shape='input')
        term(c, sr, 13, 'g:CFG_OE_N', shape='input')
        term(c, sr, 9, 'h:CFG_OUT', shape='output')
        for p, (_, name) in zip((4, 5, 6, 7), CFG_B):
            term(c, sr, p, f'l:{name}')
        term(c, sr, 16, 'VCC')
        term(c, sr, 8, 'GND')
    else:
        text(c, 'CONFIG  from the 74HC595 of cell A (above): QE OUT_EN, QF DATA_EN, QG VDD_EN, QH BYPASS_EN', G(8), G(7))
        sr = calc_pins('74xx:74HC595', G(24), G(16))      # not placed: only where its outputs would be
        for pin, name in CFG_B:
            label_at(c, 'local', name, *pinxy(sr, pin), (-1, 0))

    # ---- scan flip-flops IC -> UC (middle left)
    text(c, 'SCAN  IC = shift (SCLK), UC = update (UPDATE)', G(8), G(28))
    ic = place(c, '74xx:74LS74', 1, 'U', '74HC74', G(16), G(36), unit=1, fp=FP14, ref_off=(-2.54, -8.89), val_off=(8.89, 6.35))
    uc = place(c, '74xx:74LS74', 1, 'U', '74HC74', G(30), G(36), unit=2, fp=FP14, ref_off=(-2.54, -8.89), val_off=(8.89, 6.35))
    term(c, ic, 2, 'h:SI' if A else 'l:IC_A', shape='input')
    term(c, ic, 3, 'h:SCLK', shape='input')
    term(c, ic, 4, 'VCC'); term(c, ic, 1, 'VCC', stub=5.08); term(c, ic, 6, 'NC')
    term(c, uc, 11, 'g:UPDATE', shape='input')
    term(c, uc, 10, 'VCC'); term(c, uc, 13, 'VCC', stub=5.08); term(c, uc, 8, 'NC')
    q, d = pinxy(ic, 5), pinxy(uc, 12)
    tx = G(23)
    wire(c, q, (tx, q[1])); wire(c, (tx, q[1]), d); junction(c, tx, q[1])
    wire(c, (tx, q[1]), (tx, G(32)))
    if A:
        label_at(c, 'local', 'IC_A', tx, G(32), (0, -1))          # -> SI of cell B
    else:
        label_at(c, 'hier', 'SO', tx, G(32), (0, -1), 'output')

    # ---- digital MUXes (74LVC1G157, one per Logisim MUX): BYPASS (mid), VDD (top), DATA (right)
    byp = mux(4, G(44), G(36))
    vdd = mux(8, G(62), G(26))
    dat = mux(9, G(76), G(31))
    text(c, 'BYPASS MUX', G(40), G(40)); text(c, 'VDD MUX', G(59), G(30)); text(c, 'DATA MUX', G(73), G(35))
    wire(c, pinxy(uc, 9), pinxy(byp, 3))                        # UC Q -> bypass 0
    term(c, byp, 1, 'g:GPIO', shape='input')                     # bypass 1
    for pin, kind, rot in [(3, 'GND', 270), (1, 'VCC', 90)]:     # VDD mux: 0 = GND (logic 0), 1 = VCC (logic 1)
        x, y = pinxy(vdd, pin)
        wire(c, (x, y), (x - 2.54, y))
        power(c, kind, x - 2.54, y, rot=rot, off=(-5.08, 0))
    d1, s2a = pinxy(vdd, 4), pinxy(dat, 3)
    wire(c, d1, (G(69), d1[1]), (G(69), s2a[1]), s2a)           # VDD mux -> DATA 0
    d3, s2b = pinxy(byp, 4), pinxy(dat, 1)
    wire(c, d3, (G(70), d3[1]), (G(70), s2b[1]), s2b)           # BYPASS -> DATA 1

    # ---- drive buffer (74LVC1G126, OE active high = OUT_EN) -> DUT
    d2 = pinxy(dat, 4)
    drv = place(c, '74xGxx:74LVC1G126', 6, 'U', '74LVC1G126', G(88), d2[1], fp=FPSOT5, ref_off=(5.08, -12.7), val_off=(0, 12.7))
    wire(c, d2, pinxy(drv, 2))
    term(c, drv, 5, 'VCC'); term(c, drv, 3, 'GND')
    text(c, 'DRIVE BUFFER', G(90), G(38))
    dy = pinxy(drv, 4)
    tap = G(98)
    wire(c, dy, (tap, dy[1])); wire(c, (tap, dy[1]), (G(106), dy[1])); junction(c, tap, dy[1])
    label_at(c, 'hier', 'DUT' + sfx, G(106), dy[1], (1, 0), 'bidirectional')

    # ---- config lines: 595 outputs -> SEL pins (bottom line turns first so nothing crosses)
    PD = []   # (x, y) tee points for the 10k pull-downs, on the vertical part of each config line
    for pin, (tx_, ty_), tee in [(3, pinxy(byp, 6), G(20)), (2, pinxy(vdd, 6), G(18)), (1, pinxy(dat, 6), G(18))]:
        sx, sy = pinxy(sr, pin)
        wire(c, (sx, sy), (tx_, sy), (tx_, tee), (tx_, ty_))
        PD.append((tx_, tee))

    # ---- OUT_EN (QA / QE): right edge, down to the drive buffer OE
    qa = pinxy(sr, 15)
    xo = G(102)
    oe_d = pinxy(drv, 1)
    yt = G(22)
    wire(c, qa, (xo, qa[1]), (xo, G(18)), (xo, yt)); PD.append((xo, G(18)))
    wire(c, (xo, yt), (oe_d[0], yt), oe_d)

    # ---- read path (bottom, flows right -> left): DUT pin -> capture mux input 1 directly (no read buffer)
    #      -> OC FF -> OC.  The mux input only listens, so it can sit on the pin; a driven pin reads back its own value.
    mx = mux(3, G(64), G(56), mirror=True)
    text(c, 'CAPTURE MUX', G(60), G(62))
    text(c, 'READ: DUT pin straight into CAPTURE MUX (input only, no buffer)', G(74), G(61))
    i1 = pinxy(mx, 1)
    wire(c, (tap, dy[1]), (tap, G(40)), (tap, i1[1]), i1)
    # DUT pin pull-down (100k): socket pin never floats, e.g. right after power-up before any config
    junction(c, tap, G(40))
    rdut = place(c, 'Device:R', 6, 'R', '100k', tap - 5.08, G(40) + 3.81, fp=FPR, ref_off=(-3.81, -1.27), val_off=(-3.81, 1.27))
    wire(c, (tap, G(40)), pinxy(rdut, 1)); term(c, rdut, 2, 'GND')
    term(c, mx, 3, 'h:PO' if A else 'l:OC_A', stub=5.08, shape='input')     # capture 0 = previous OC
    term(c, mx, 6, 'g:CAPTURE', stub=5.08, shape='input')

    # OC FF: both cells use the one 74HC74 numbered with cell A (unit 1 here in A, unit 2 in B)
    unit = 1 if A else 2
    P = FF_PINS[unit]
    oc = place(c, '74xx:74LS74', 2, 'U', '74HC74', G(50), G(57), unit=unit, mirror=True, fp=FP14, ref_off=(2.54, -8.89),
               val_off=(-8.89, 6.35), half='A')
    za, od = pinxy(mx, 4), pinxy(oc, P['D'])
    assert za[1] == od[1], (za, od)
    wire(c, za, od)
    term(c, oc, P['CK'], 'h:SCLK', stub=5.08, shape='input')
    term(c, oc, P['Q'], 'l:OC_A' if A else 'h:OC', stub=5.08, shape='output')
    term(c, oc, P['PR'], 'VCC'); term(c, oc, P['CL'], 'VCC', stub=5.08); term(c, oc, P['NQ'], 'NC')

    # ---- net names on the wires (same names as the Logisim drawing, _A / _B per cell) + block names
    def netname(name, x, y):
        label_at(c, 'local', name + sfx, r2(x), r2(y), (1, 0))

    netname('UC_Q', pinxy(uc, 9)[0] + 2.54, pinxy(uc, 9)[1])
    netname('BYP_OUT', d3[0] + 2.54, d3[1])
    netname('VDD_OUT', d1[0] + 1.27, d1[1])
    netname('CAP_OUT', od[0] + 2.54, od[1])
    if A:
        for pin, name in [(15, 'OUT_EN'), (1, 'DATA_EN'), (2, 'VDD_EN'), (3, 'BYPASS_EN')]:
            sx, sy = pinxy(sr, pin)
            netname(name, sx + 5.08, sy)
    text(c, 'IC1', G(11), G(33), size=1.778)
    text(c, 'UC1', G(25), G(33), size=1.778)
    text(c, 'OC1', G(46), G(54), size=1.778)

    # ---- config pull-downs (power-up: all switches off until CFG_OE_N goes low)
    # PD order: BYPASS_EN, VDD_EN, DATA_EN, OUT_EN. Each 10k tees off to the right of its line and hangs to GND.
    for i, (x, y) in enumerate(PD):
        r = place(c, 'Device:R', 2 + i, 'R', '10k', x + 5.08, y + 3.81, fp=FPR, ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
        wire(c, (x, y), pinxy(r, 1)); junction(c, x, y)
        term(c, r, 2, 'GND')


draw_cell('A')
draw_cell('B')

# ---- power units and decoupling for both cells (bottom), legend (right)
c.half, c.ox, c.oy = 'A', 0, 0
YP = G(148)
text(c, 'Power pins / decoupling   (cell A parts U(2p-1)xx C(2p-1)xx, cell B parts U(2p)xx C(2p)xx; '
        'U(2p-1)02 and U(2p-1)07 are shared)', G(8), YP - G(9))
x = G(12)
for k, half in [(1, 'A'), (1, 'B'), (2, 'A')]:
    pu = place(c, '74xx:74LS74', k, 'U', '74HC74', x, YP, unit=3, fp=FP14, ref_off=(3.81, -2.54), val_off=(3.81, 2.54), half=half)
    term(c, pu, 14, 'VCC'); term(c, pu, 7, 'GND')
    x += G(6)
for half in 'AB':
    for k in (3, 4, 8, 9):
        pu = place(c, MX, k, 'U', '74LVC1G157', x, YP, unit=2, fp=FPSOT6, ref_off=(3.81, -2.54), val_off=(3.81, 2.54),
                   hide_val=True, half=half)
        term(c, pu, 5, 'VCC'); term(c, pu, 2, 'GND')
        x += G(5)
x += G(2)
for half, ncap in [('A', 8), ('B', 6)]:
    for i in range(ncap):
        cp = place(c, 'Device:C', 1 + i, 'C', '100nF', x, YP, fp=FPC, ref_off=(2.54, -1.27), val_off=(2.54, 1.27), half=half)
        term(c, cp, 1, 'VCC'); term(c, cp, 2, 'GND')
        x += G(5)

for i, s in enumerate([
        'THIS SHEET = 2 cells, used 14 times: sheet p drives DUT socket pins 2p-1 (cell A, top) and 2p (cell B, bottom).',
        'Shared by A and B: one 74HC595 U(2p-1)07 (QA-QD -> cell A, QE-QH -> cell B)',
        '                   one 74HC74 U(2p-1)02 for both OC flip-flops (unit 1 -> cell A, unit 2 -> cell B).',
        'Inside the sheet: cell A IC -> label IC_A -> cell B SI,  cell A OC -> label OC_A -> cell B PO.',
        '',
        'Signal flow: SI -> IC -> UC -> BYPASS mux -> DATA mux -> DUT   (write)',
        '             DUT pin -> CAPTURE mux -> OC FF -> OC            (read, no buffer: the mux input only listens)',
        'All digital: every MUX is a 74LVC1G157 (S = 0 -> input 0, S = 1 -> input 1). No analog switch.',
        'BYPASS_EN 0 = UC (scan data), 1 = GPIO     VDD_EN 0 = logic 0 (GND), 1 = logic 1 (VCC)',
        'DATA_EN 0 = VDD mux, 1 = BYPASS mux       CAPTURE 0 = previous OC, 1 = DUT',
        'OUT_EN 1 = drive the DUT pin, 0 = drive buffer Hi-Z (pin released, DUT output is read). CAPTURE always sees the pin:',
        '         a driven pin reads back the value driven (catches shorts / bad socket contact).',
        'Power pins of the DUT are driven by the drive buffer (74LVC1G126, 32 mA at 4.5 V): VDD_EN=1 -> VCC pin, VDD_EN=0 -> GND pin.',
        'Config lines have 10k pull-downs: OUT_EN = 0 at power-up, so no pin is driven until the 595 outputs are enabled (CFG_OE_N = 0).',
        'DUT pins have 100k pull-downs: the socket never floats.',
        'Hierarchical labels SI SO PO OC CFG_IN CFG_OUT DUT_A DUT_B SCLK connect to the root (SCLK = one of 5 buffered branches);',
        'UPDATE CAPTURE GPIO CFG_* are shared buses.']):
    if s:
        text(c, s, G(118), G(10 + 2 * i))

# ================================================================ root sheet
root = Sheet(PROJ + '.kicad_sch', 'A1', [f'/{ROOT}'], 'root')
r = root
text(r, '28-pin universal TTL scan tester: 14 copies of pair.kicad_sch (2 cells each), chained. Inside a pair everything is wired; '
        'between pairs only labels.', G(8), G(6))
# ---------------------------------------------------------------- host interface (Jetson 3.3 V <-> board 5 V)
# in : J1 -> pull-down (CFG_OE_N: pull-up) -> 74HC14 Schmitt @3.3V (inverts) -> 74AHCT540 @5V (inverts back, TTL input) -> 5V net
# out: 5V net -> 74LVC125 @3.3V (5V-tolerant input) -> J1
text(r, 'HOST INTERFACE   in: J1 (3.3V) -> 74HC14 Schmitt @3.3V -> 74AHCT540 @5V (two inversions = same polarity)     '
        'out: 5V -> 74LVC125 @3.3V -> J1', G(8), G(140))
J1 = place(r, 'Connector_Generic:Conn_01x16', 1, 'J', 'HOST (Jetson, 3.3V logic)', G(14), G(150), mirror=True,
           fp='Connector_PinHeader_2.54mm:PinHeader_1x16_P2.54mm_Vertical', ref_off=(0, -22.86), val_off=(0, 25.4))
PR = {'VCC': (270, (5.08, 0)), '+3V3': (270, (6.35, 0)), 'GND': (90, (5.08, 0))}
for p, kind in [(1, 'VCC'), (2, 'GND'), (3, 'GND'), (9, 'GND'), (15, '+3V3'), (16, 'VCC')]:
    x, y = pinxy(J1, p)
    wire(r, (x, y), (x + 2.54, y))
    power(r, kind, x + 2.54, y, rot=PR[kind][0], off=PR[kind][1])

# rows, in J1 pin order: (J1 pin, direction, 5V-side net)
ROWS = [(4, 'in', 'l:MOSI'), (5, 'out', 'l:MISO'), (6, 'in', 'l:SCLK_5V'), (7, 'in', 'g:UPDATE'), (8, 'in', 'g:CAPTURE'),
        (10, 'in', 'g:GPIO'), (11, 'in', 'g:CFG_LATCH'), (12, 'in', 'g:CFG_OE_N'), (13, 'out', 'l:SCAN_OUT'), (14, 'out', 'l:CFG_OUT')]
Y0 = pinxy(J1, 4)[1]
PITCH = 15.24
XG = G(50)                      # gate column
XPULL = G(40)                   # pull resistor tee
XPD = G(60)                     # 540-input pull-down tee
HC14_UNITS = [(1, k) for k in range(1, 7)] + [(2, 1)]          # (chip, unit) for inputs 0..6
LVC_UNITS = [1, 2, 3]
X540 = G(76)
B540 = place(r, '74xx:74LS540', 3, 'U', '74AHCT540', X540, Y0 + 12.7, fp='Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm',
             ref_off=(0, -22.86), val_off=(0, 22.86))
text(r, 'SCHMITT TRIGGER  74HC14 @3.3V', G(45), G(144), size=1.778)
text(r, '5V -> 3.3V  74LVC125 @3.3V', G(45), r2(Y0 + PITCH - 5.08), size=1.524)
text(r, 'LEVEL SHIFTER 3.3V -> 5V  74AHCT540', G(72), G(162), size=1.778)
text(r, 'SCAN CELLS  cells 1 -> 28 in 14 pairs (each box = one copy of pair.kicad_sch; box p drives DUT pins 2p-1 and 2p)',
     G(44), G(10), size=1.778)
text(r, 'DUT SOCKET  (pin n <- cell n)', G(8), G(68), size=1.778)
ni = no = 0
pulls = 0
for k, (jp, d, net5) in enumerate(ROWS):
    yr = r2(Y0 + PITCH * k)
    px, py = pinxy(J1, jp)
    xk = G(36 - k)                                              # fan-out: later rows turn earlier -> no crossings
    pts = [(px, py), (xk, py), (xk, yr)] if py != yr else [(px, py)]
    if d == 'in':
        chip, unit = HC14_UNITS[ni]
        g = place(r, '74xx:74HC14', chip, 'U', '74HC14', XG, yr, unit=unit, fp='Package_SO:TSSOP-14_4.4x5mm_P0.65mm',
                  ref_off=(0, -3.81), val_off=(0, 3.81), hide_val=True)
        gi, go = [pinxy(g, pn) for pn, v in sorted(g.items(), key=lambda kv: kv[1][0])]   # left pin = input
        wire(r, *pts, (XPULL, yr)); wire(r, (XPULL, yr), gi); junction(r, XPULL, yr)
        label_at(r, 'local', net5.split(':')[1].replace('_5V', '') + '_3V3', G(41), yr, (1, 0))
        pulls += 1
        res = place(r, 'Device:R', pulls, 'R', '10k', XPULL, yr + 6.35, fp='Resistor_SMD:R_0603_1608Metric',
                    ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
        wire(r, (XPULL, yr), pinxy(res, 1))
        x2, y2 = pinxy(res, 2)
        if net5 == 'g:CFG_OE_N':
            power(r, '+3V3', x2, y2, rot=180, off=(0, 3.81))      # pull-up: config outputs stay off until the host drives it low
        else:
            power(r, 'GND', x2, y2)
        # fan-in to the 540: A_i = A0 + 2.54 i, vertical x increases with i -> no crossings
        a_pin, y_pin = str(2 + ni), str(18 - ni)
        ax, ay = pinxy(B540, a_pin)
        xi = G(62 + ni)
        if go[1] != ay:
            wire(r, go, (XPD, go[1]), (xi, go[1]), (xi, ay), (ax, ay))
        else:
            wire(r, go, (XPD, go[1]), (ax, ay))
        # 5 V-side pull-down: if the Jetson (and so the 74HC14) is off, the 540 input is 0 -> its output 1 -> CFG_OE_N = 1
        junction(r, XPD, go[1])
        rpd = place(r, 'Device:R', 8 + ni, 'R', '10k', XPD, go[1] + 6.35, fp='Resistor_SMD:R_0603_1608Metric',
                    ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
        wire(r, (XPD, go[1]), pinxy(rpd, 1)); power(r, 'GND', *pinxy(rpd, 2))
        term(r, B540, y_pin, net5, shape='output')
        ni += 1
    else:
        g = place(r, '74xx:74LS125', 4, 'U', '74LVC125', XG, yr, unit=LVC_UNITS[no], mirror=True,
                  fp='Package_SO:TSSOP-14_4.4x5mm_P0.65mm', ref_off=(0, -3.81), val_off=(0, 3.81), hide_val=True)
        oe = [pn for pn, v in g.items() if v[2] == (0, 1)][0]
        yy = [pn for pn, v in g.items() if v[2] == (-1, 0)][0]     # mirrored: output on the left, toward J1
        aa = [pn for pn, v in g.items() if v[2] == (1, 0)][0]
        wire(r, *pts, pinxy(g, yy))
        label_at(r, 'local', net5.split(':')[1].replace('_5V', '') + '_3V3', G(41), yr, (1, 0))
        term(r, g, aa, net5, shape='input')
        term(r, g, oe, 'GND')
        no += 1
# 540 spare input A7 + both enables tied to GND, spare output open
tx = r2(pinxy(B540, '9')[0] - 2.54)
for pn in ('9', '1', '19'):
    wire(r, pinxy(B540, pn), (tx, pinxy(B540, pn)[1]))
wire(r, (tx, pinxy(B540, '9')[1]), (tx, pinxy(B540, '1')[1]), (tx, pinxy(B540, '19')[1]))
junction(r, tx, pinxy(B540, '1')[1])
power(r, 'GND', tx, pinxy(B540, '19')[1])
term(r, B540, 11, 'NC')
term(r, B540, 20, 'VCC'); term(r, B540, 10, 'GND')
# SCLK fan-out: 70 clock inputs on one 540 pin give a ~100 ns edge and ~9 ns skew (hold risk, see sim/TIMING_REPORT.md).
# 74AHCT541 (non-inverting, TTL input, fast edges) splits it into 5 branches of <= 3 pairs (15 inputs).
NBR = 5
SCLK_BR = lambda p: f'SCLK{(p - 1) // 3 + 1}'
X541 = r2(X540 + G(22))
B541 = place(r, '74xx:74LS541', 5, 'U', '74AHCT541', X541, Y0 + 12.7, fp='Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm',
             ref_off=(0, -22.86), val_off=(0, 22.86))
text(r, 'SCLK FAN-OUT  74AHCT541', r2(X541 - G(4)), G(162), size=1.778)
text(r, 'SCLK1: pairs 1-3  SCLK2: 4-6  SCLK3: 7-9  SCLK4: 10-12  SCLK5: 13-14', r2(X541 - G(4)), G(164), size=1.27)
tx = r2(pinxy(B541, '2')[0] - 2.54)
for pn in ('2', '3', '4', '5', '6'):                       # A0..A4 = SCLK_5V
    wire(r, pinxy(B541, pn), (tx, pinxy(B541, pn)[1]))
for pn in ('3', '4', '5'):
    junction(r, tx, pinxy(B541, pn)[1])
wire(r, (tx, pinxy(B541, '6')[1]), (tx, pinxy(B541, '2')[1]), (tx, r2(pinxy(B541, '2')[1] - 2.54)))
label_at(r, 'local', 'SCLK_5V', tx, r2(pinxy(B541, '2')[1] - 2.54), (0, -1))
junction(r, tx, pinxy(B541, '2')[1])
for pn in ('7', '8', '9', '1', '19'):                      # A5..A7 and both enables to GND
    wire(r, pinxy(B541, pn), (tx, pinxy(B541, pn)[1]))
wire(r, (tx, pinxy(B541, '7')[1]), (tx, pinxy(B541, '19')[1]))
for pn in ('8', '9', '1'):
    junction(r, tx, pinxy(B541, pn)[1])
power(r, 'GND', tx, pinxy(B541, '19')[1])
for k in range(NBR):
    term(r, B541, str(18 - k), f'l:SCLK{k + 1}')
for pn in ('13', '12', '11'):
    term(r, B541, pn, 'NC')
term(r, B541, 20, 'VCC'); term(r, B541, 10, 'GND')
# unused gates, power units, decoupling
yb = r2(Y0 + PITCH * len(ROWS) + 10.16)
text(r, 'Interface: unused gates / power', G(8), yb - 5.08)
for i, u in enumerate(range(2, 7)):
    g = place(r, '74xx:74HC14', 2, 'U', '74HC14', G(10 + 9 * i), yb + 5.08, unit=u, fp='Package_SO:TSSOP-14_4.4x5mm_P0.65mm',
              ref_off=(0, -3.81), val_off=(0, 3.81), hide_val=True)
    for pn, v in g.items():
        term(r, g, pn, 'GND' if v[2] == (-1, 0) else 'NC')
g = place(r, '74xx:74LS125', 4, 'U', '74LVC125', G(56), yb + 5.08, unit=4, fp='Package_SO:TSSOP-14_4.4x5mm_P0.65mm',
          ref_off=(0, -3.81), val_off=(0, 3.81), hide_val=True)
term(r, g, 12, 'GND'); term(r, g, 11, 'NC'); term(r, g, 13, '+3V3')
for i, (chip, lib, val, unit) in enumerate([(1, '74xx:74HC14', '74HC14', 7), (2, '74xx:74HC14', '74HC14', 7), (4, '74xx:74LS125', '74LVC125', 5)]):
    pu = place(r, lib, chip, 'U', val, G(10 + 8 * i), yb + G(12), unit=unit,
               fp='Package_SO:TSSOP-14_4.4x5mm_P0.65mm', ref_off=(3.81, -2.54), val_off=(3.81, 2.54))
    vcc = [pn for pn, v in pu.items() if v[2] == (0, -1)][0]
    gnd = [pn for pn, v in pu.items() if v[2] == (0, 1)][0]
    term(r, pu, vcc, '+3V3'); term(r, pu, gnd, 'GND')
for i, net in enumerate(['+3V3', '+3V3', '+3V3', 'VCC', 'VCC']):
    cp = place(r, 'Device:C', 3 + i, 'C', '100nF', G(36 + 5 * i), yb + G(12), fp='Capacitor_SMD:C_0603_1608Metric',
               ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
    term(r, cp, 1, net); term(r, cp, 2, 'GND')
x, y = G(64), yb + G(12)
place(r, 'power:PWR_FLAG', ['#FLG03'], '#FLG', 'PWR_FLAG', x, y, ref_off=(0, -5.08), val_off=(0, -3.81), hide_ref=True)
wire(r, (x, y), (x, y - 5.08)); power(r, '+3V3', x, y - 5.08)

J2 = place(r, 'Connector_Generic:Conn_02x14_Counter_Clockwise', 2, 'J', 'DUT socket (DIP-28, 300 mil)', G(18), G(80),
           fp='Package_DIP:DIP-28_W7.62mm_Socket', ref_off=(1.27, -21.59), val_off=(1.27, 22.86))
for p in range(1, 29):
    term(r, J2, p, f'l:DUT{p}')
for i, net in enumerate(['VCC']):
    cp = place(r, 'Device:C_Polarized', 1 + i, 'C', '10uF', G(10 + 8 * i), G(120), fp='Capacitor_SMD:C_1206_3216Metric',
               ref_off=(2.54, -1.27), val_off=(2.54, 1.27))
    term(r, cp, 1, 'VCC' if net == 'VCC' else 'g:VDD_DUT'); term(r, cp, 2, 'GND')
for i, net in enumerate(['VCC', 'GND']):
    x, y = G(30 + 6 * i), G(120)
    place(r, 'power:PWR_FLAG', [f'#FLG0{i + 1}'], '#FLG', 'PWR_FLAG', x, y, ref_off=(0, -5.08), val_off=(0, -3.81), hide_ref=True)
    yy = y + (-5.08 if net == 'VCC' else 5.08)
    wire(r, (x, y), (x, yy)); power(r, net, x, yy)

# chain labels between pair boxes, named after the cell that drives them (cell B = 2p)
icq = lambda p: 'SCAN_OUT' if p == NP else f'IC_Q{2 * p}'
ocq = lambda p: 'MISO' if p == NP else f'OC_Q{2 * p}'
cfq = lambda p: 'CFG_OUT' if p == NP else f'CFG_P{p}'
LEFT = [('SI', 'input', lambda p: 'MOSI' if p == 1 else icq(p - 1)),
        ('PO', 'input', lambda p: None if p == 1 else ocq(p - 1)),
        ('CFG_IN', 'input', lambda p: 'MOSI' if p == 1 else cfq(p - 1)),
        ('SCLK', 'input', SCLK_BR)]
RIGHT = [('SO', 'output', icq), ('OC', 'output', ocq), ('CFG_OUT', 'output', cfq),
         ('DUT_A', 'bidirectional', lambda p: f'DUT{2 * p - 1}'), ('DUT_B', 'bidirectional', lambda p: f'DUT{2 * p}')]
W, H = G(16), G(12)
for p in range(1, NP + 1):
    col, row = (p - 1) // 7, (p - 1) % 7
    sx, sy = G(44 + 50 * col), G(14 + 16 * row)
    pins = []
    for side, lst in [(0, LEFT), (1, RIGHT)]:
        for i, (name, typ, fn) in enumerate(lst):
            px, py = (sx if side == 0 else r2(sx + W)), r2(sy + G(2 + 2 * i))
            ang, just = (180, 'left') if side == 0 else (0, 'right')
            pins.append(f'(pin "{name}" {typ} (at {px} {py} {ang}) {eff(just)} (uuid "{U()}"))')
            ex = r2(px - 2.54) if side == 0 else r2(px + 2.54)
            wire(r, (px, py), (ex, py))
            net = fn(p)
            if net is None:
                power(r, 'GND', ex, py)
            else:
                label_at(r, 'local', net, ex, py, (-1, 0) if side == 0 else (1, 0))
    r.items.append(
        f'(sheet (at {sx} {sy}) (size {W} {H}) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) '
        f'(fields_autoplaced yes) (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000)) (uuid "{SHEET_UUID[p - 1]}") '
        f'(property "Sheetname" "cells{2 * p - 1}_{2 * p}" (at {sx} {r2(sy - 0.71)} 0) {eff("left bottom")}) '
        f'(property "Sheetfile" "pair.kicad_sch" (at {sx} {r2(sy + H + 0.59)} 0) {eff("left top", hide=True)}) '
        + ' '.join(pins) +
        f' (instances (project "{PROJ}" (path "/{ROOT}" (page "{p + 1}")))))')

# ================================================================ write
libtxt = ' '.join(e for e, _ in SYMS.values())
for sh, fuuid in [(root, ROOT), (pair, U())]:
    tail = ' (sheet_instances (path "/" (page "1")))' if sh is root else ''
    s = (f'(kicad_sch (version 20231120) (generator "eeschema") (generator_version "8.0") (uuid "{fuuid}") '
         f'(paper "{sh.paper}") (title_block (title "28-pin scan tester - {sh.title}") (rev "{REV}")) '
         f'(lib_symbols {libtxt}) ' + ' '.join(sh.items) + tail + ')\n')
    with open(os.path.join(OUT, sh.fname), 'w', encoding='utf-8') as f:
        f.write(s)

with open(os.path.join(OUT, 'CONFIG_BITS.md'), 'w', encoding='utf-8') as f:
    f.write('# Config bits (one 74HC595 per pair of cells, chained pair1 -> pair14)\n\n'
            'Pair p = cells 2p-1 (A) and 2p (B). Its 595 holds 8 bits:\n\n'
            '| 595 | QA | QB | QC | QD | QE | QF | QG | QH |\n|---|---|---|---|---|---|---|---|---|\n'
            '| bit | A OUT_EN | A DATA_EN | A VDD_EN | A BYPASS_EN | B OUT_EN | B DATA_EN | B VDD_EN | B BYPASS_EN |\n\n'
            'Send 112 bits on MOSI/SCLK, pulse CFG_LATCH, then drive CFG_OE_N low.\n'
            'The first bit shifted in ends at QH of pair14, so send pair14 first (QH..QA = cell28 BYPASS, VDD, DATA, OUT, '
            'then cell27 BYPASS, VDD, DATA, OUT), pair1 last (QA = cell1 OUT_EN is the very last bit).\n\n'
            '| signal | 0 | 1 |\n|---|---|---|\n'
            '| OUT_EN | release the pin (drive buffer Hi-Z), DUT output is read | drive the pin (CAPTURE reads back the driven value) |\n'
            '| DATA_EN | DUT = VDD mux | DUT = BYPASS mux |\n'
            '| VDD_EN | VDD mux = 0 (GND) | VDD mux = 1 (VCC) |\n'
            '| BYPASS_EN | BYPASS mux = UC (scan data) | BYPASS mux = GPIO |\n')

pro = os.path.join(OUT, PROJ + '.kicad_pro')
if not os.path.exists(pro):
    shutil.copy(os.path.join(KI, 'template', 'kicad.kicad_pro'), pro)
# keep the project's sheet list in step with the schematic (KiCad reads the root UUID from here)
import json
with open(pro, encoding='utf-8') as f:
    pj = json.load(f)
pj['sheets'] = [[ROOT, 'Root']] + [[SHEET_UUID[p - 1], f'cells{2 * p - 1}_{2 * p}'] for p in range(1, NP + 1)]
with open(pro, 'w', encoding='utf-8') as f:
    json.dump(pj, f, indent=2, ensure_ascii=False)
print('ok: pair items', len(pair.items), 'root items', len(root.items))
