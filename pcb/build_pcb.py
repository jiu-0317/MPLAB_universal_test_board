"""Build scan28.kicad_pcb from the netlist: footprints, nets, placement by pair blocks, outline, GND zone.

run with KiCad's python:  "<KiCad>/bin/python.exe" pcb/build_pcb.py
Placement (mm, board top-left = ORIGIN):
  left strip   : DUT socket J2 (pins near the pairs that drive them)
  grid 3 x 5   : 14 pair blocks (cells 2p-1 / 2p), slot 15 = host interface (U1..U5, R1..R14, C1, C3..C7)
  bottom edge  : J1 host header under the interface slot
"""
import os, re, sys, json
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
NET = os.path.join(PROJ, 'sim', 'scan28.net')
OUT = os.path.join(PROJ, 'scan28.kicad_pcb')
FPLIB = os.path.join(os.path.dirname(os.path.dirname(sys.executable)), 'share', 'kicad', 'footprints')

MM = pcbnew.FromMM
ORIGIN = (100.0, 60.0)
COLS, ROWS = 3, 5
X0 = 30.0                     # grid starts right of the socket strip
PX, PY = 64.0, 36.0           # pair block pitch
W_BOARD = X0 + COLS * PX + 2
H_BOARD = ROWS * PY + 14      # + bottom strip for J1


def blocks(txt, head):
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


t = open(NET, encoding='utf-8').read()
comps = {}
for c in blocks(t[t.index('(components'):t.index('(libparts')], 'comp\n'):
    ref = re.search(r'\(ref "([^"]+)"', c).group(1)
    val = re.search(r'\(value "([^"]+)"', c).group(1)
    fp = re.search(r'\(footprint "([^"]+)"', c)
    sp = re.search(r'\(sheetpath\s*\(names "[^"]*"\)\s*\(tstamps "([^"]*)"\)', c)
    ts = re.search(r'\(sheetpath.*?\)\s*\)\s*\(tstamps "([^"]+)"', c, re.S)
    if fp:
        comps[ref] = dict(val=val, fp=fp.group(1), path=(sp.group(1) if sp else '/') + (ts.group(1) if ts else ''))
pin2net = {}
for nb in blocks(t[t.index('(nets'):], 'net\n'):
    name = re.search(r'\(name "([^"]+)"', nb).group(1)
    for nd in blocks(nb, 'node'):
        pin2net[(re.search(r'\(ref "([^"]+)"', nd).group(1), re.search(r'\(pin "([^"]+)"', nd).group(1))] = name

board = pcbnew.NewBoard(OUT)
nets = {}


def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n
    return nets[name]


def at(x, y):
    return pcbnew.VECTOR2I(MM(ORIGIN[0] + x), MM(ORIGIN[1] + y))


fps = {}
for ref, c in sorted(comps.items()):
    lib, name = c['fp'].split(':')
    f = pcbnew.FootprintLoad(os.path.join(FPLIB, lib + '.pretty'), name)
    assert f, c['fp']
    f.SetReference(ref)
    f.SetValue(c['val'])
    f.SetFPIDAsString(c['fp'])
    try:
        f.SetPath(pcbnew.KIID_PATH(c['path']))
    except Exception:
        pass
    for pad in f.Pads():
        n = pin2net.get((ref, pad.GetNumber()))
        if n and not n.startswith('unconnected'):
            pad.SetNet(net(n))
    board.Add(f)
    fps[ref] = f
    f.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
    f.Reference().SetTextThickness(MM(0.12))
    f.Value().SetVisible(False)


def put(ref, x, y, rot=0):
    f = fps.pop(ref)
    f.SetPosition(at(x, y))
    if rot:
        f.SetOrientationDegrees(rot)


# ---- pair blocks
IC_ORDER = [(1, 9.0), (2, 9.0), (7, 9.0), (3, 5.0), (4, 5.0), (8, 5.0), (9, 5.0), (6, 5.0)]   # (U suffix, x pitch)


def slot(i):
    """slot 0..14 -> top-left (x, y); columns filled top to bottom, snaking so the chain stays short."""
    col, row = divmod(i, ROWS)
    if col % 2:
        row = ROWS - 1 - row
    return X0 + col * PX, row * PY


for p in range(1, 15):
    bx, by = slot(p - 1)
    for half, n in enumerate((2 * p - 1, 2 * p)):
        y = by + 4 + half * 17
        x = bx + 5
        for k, pitch in IC_ORDER:
            r = f'U{n}{k:02d}'
            if r in fps:
                put(r, x + pitch / 2, y)
                x += pitch
            elif half == 1 and k in (2, 7):
                x += pitch                                  # keep cell B ICs under cell A's
        small = sorted([r for r in list(fps) if re.fullmatch(rf'[CR]{n}\d\d', r)])
        for j, r in enumerate(small):
            put(r, bx + 3 + (j % 18) * 3.2, y + 6.5 + (j // 18) * 2.2, 90)

# ---- host interface (slot 15)
bx, by = slot(14)
for i, r in enumerate(['U1', 'U2', 'U3', 'U5', 'U4']):
    put(r, bx + 6 + i * 11, by + 6)
small = sorted([r for r in list(fps) if re.fullmatch(r'[CR]\d{1,2}', r)], key=lambda s: (s[0], int(s[1:])))
for j, r in enumerate(small):
    put(r, bx + 3 + (j % 18) * 3.2, by + 15 + (j // 18) * 4.0, 90)
put('J1', bx + 10, ROWS * PY + 7, 90)

# ---- DUT socket on the left strip, centred
put('J2', 8.0, (ROWS * PY) / 2 - 16.5)
assert not fps, f'unplaced: {sorted(fps)}'

# ---- outline
pts = [(0, 0), (W_BOARD, 0), (W_BOARD, H_BOARD), (0, H_BOARD)]
for a, b in zip(pts, pts[1:] + pts[:1]):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(at(*a)); s.SetEnd(at(*b))
    s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1))
    board.Add(s)
for (x, y) in [(3.5, 3.5), (W_BOARD - 3.5, 3.5), (3.5, H_BOARD - 3.5), (W_BOARD - 3.5, H_BOARD - 3.5)]:
    h = pcbnew.FootprintLoad(os.path.join(FPLIB, 'MountingHole.pretty'), 'MountingHole_3.2mm_M3')
    h.SetPosition(at(x, y)); h.SetReference(f'H{len([1 for _ in board.GetFootprints() if _.GetReference().startswith("H")]) + 1}')
    h.Value().SetVisible(False)
    board.Add(h)

# ---- GND plane on the bottom layer
z = pcbnew.ZONE(board)
z.SetLayer(pcbnew.B_Cu)
z.SetNet(net('GND'))
z.SetLocalClearance(MM(0.3))
z.SetMinThickness(MM(0.25))
z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
ol = z.Outline()
ol.NewOutline()
for (x, y) in [(0.5, 0.5), (W_BOARD - 0.5, 0.5), (W_BOARD - 0.5, H_BOARD - 0.5), (0.5, H_BOARD - 0.5)]:
    p = at(x, y); ol.Append(p.x, p.y)
board.Add(z)

title = board.GetTitleBlock()
title.SetTitle('28-pin scan tester'); title.SetRevision('0.9.1')
board.Save(OUT)

# ---- net classes in the project: power nets 0.4 mm
pro = os.path.join(PROJ, 'scan28.kicad_pro')
pj = json.load(open(pro, encoding='utf-8'))
ns = pj.setdefault('net_settings', {})
cls = [c for c in ns.get('classes', []) if c['name'] != 'Power']
base = dict(cls[0]) if cls else {}
pw = dict(base, name='Power', track_width=0.4, clearance=0.2, via_diameter=0.8, via_drill=0.4, priority=0)
ns['classes'] = cls + [pw]
ns['netclass_patterns'] = [{'netclass': 'Power', 'pattern': n} for n in ('VCC', 'GND', '+3V3')]
json.dump(pj, open(pro, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
print(f'board {W_BOARD:.0f} x {H_BOARD:.0f} mm, footprints {len(board.GetFootprints())}, nets {len(nets)}')
