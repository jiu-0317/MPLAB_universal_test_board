"""Drop a GND stitching via next to every GND SMD pad that has none nearby.

run with KiCad's python (board closed in KiCad):
  "<KiCad>/bin/python.exe" pcb/gnd_pad_vias.py [board.kicad_pcb]
The via goes in solid GND fill on both F.Cu and B.Cu, as close to the pad as it fits (just outside the
thermal-relief gap, preferring the spoke directions). It keeps copper / hole / pad clearances. A pad is skipped
when a GND via already sits within NEAR mm of its edge. Existing copper is never moved or removed.
"""
import math, os, sys
import numpy as np
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), 'scan28.kicad_pcb')
VIA_D, VIA_H = 0.6, 0.3
CLR = 0.2            # copper clearance
H2H = 0.254          # hole to hole
MARGIN = 0.03
NEAR = 1.0           # an existing GND via this close to the pad edge counts as "already has one"
MM, FM = pcbnew.ToMM, pcbnew.FromMM

b = pcbnew.LoadBoard(PCB)
F, B = pcbnew.F_Cu, pcbnew.B_Cu
zones = [z for z in b.Zones() if z.GetNetname() == 'GND']
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
gnd = b.GetNetInfo().GetNetItem('GND')
gcode = gnd.GetNetCode()


def fill_of(ly):
    s = pcbnew.SHAPE_POLY_SET()
    for z in zones:
        if z.IsOnLayer(ly):
            s.Append(z.GetFilledPolysList(ly))
    s.BuildBBoxCaches()
    return s


FILL = {F: fill_of(F), B: fill_of(B)}
RING = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 16, endpoint=False)]


def in_fill(x, y, r):
    for ly in (F, B):
        s = FILL[ly]
        for dx, dy in [(0, 0)] + RING:
            if not s.Contains(pcbnew.VECTOR2I(FM(x + dx * r), FM(y + dy * r)), -1, 0, True):
                return False
    return True


# ---- pads as rotated rectangles
pads = list(b.GetPads())
P = []
for p in pads:
    c = p.GetPosition(); sz = p.GetSize(F) if p.IsOnLayer(F) else p.GetSize(B)
    P.append((MM(c.x), MM(c.y), MM(sz.x) / 2, MM(sz.y) / 2, math.radians(p.GetOrientationDegrees()),
              p.GetNetCode(), p.GetAttribute(), p.IsOnLayer(F), p.IsOnLayer(B)))
PA = np.array([(q[0], q[1], math.hypot(q[2], q[3])) for q in P])


def pad_dist(q, x, y):
    cx, cy, hw, hh, a = q[:5]
    dx, dy = x - cx, y - cy
    ca, sa = math.cos(a), math.sin(a)
    u, v = dx * ca - dy * sa, dx * sa + dy * ca      # KiCad angles are CCW with y down
    ex, ey = max(abs(u) - hw, 0), max(abs(v) - hh, 0)
    return math.hypot(ex, ey)


# ---- holes (vias + PTH)
holes = []
vias_g = []
tracks = []
for t in b.GetTracks():
    if t.GetClass() == 'PCB_VIA':
        c = t.GetPosition()
        holes.append((MM(c.x), MM(c.y), MM(t.GetDrill()) / 2))
        if t.GetNetCode() == gcode:
            vias_g.append((MM(c.x), MM(c.y)))
        else:
            tracks.append((MM(c.x), MM(c.y), MM(c.x), MM(c.y), MM(t.GetWidth(F)) / 2, t.GetNetCode(), None))
    else:
        s, e = t.GetStart(), t.GetEnd()
        tracks.append((MM(s.x), MM(s.y), MM(e.x), MM(e.y), MM(t.GetWidth()) / 2, t.GetNetCode(), t.GetLayer()))
for p in pads:
    if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
        c = p.GetPosition(); d = p.GetDrillSize()
        holes.append((MM(c.x), MM(c.y), MM(max(d.x, d.y)) / 2))
HA = np.array(holes) if holes else np.zeros((0, 3))
TA = np.array([(min(t[0], t[2]), min(t[1], t[3]), max(t[0], t[2]), max(t[1], t[3])) for t in tracks])


def seg_d(px, py, t):
    x1, y1, x2, y2 = t[:4]
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    u = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(px - (x1 + u * dx), py - (y1 + u * dy))


new = []   # (x, y)


def ok(x, y):
    r = VIA_D / 2
    # holes
    if len(HA):
        d = np.hypot(HA[:, 0] - x, HA[:, 1] - y) - HA[:, 2] - VIA_H / 2
        if (d < H2H + MARGIN).any():
            return False
    for nx, ny in new:
        if math.hypot(nx - x, ny - y) < VIA_H + H2H + MARGIN or math.hypot(nx - x, ny - y) < VIA_D + 0.1:
            return False
    # pads (any net: no via touching a pad, keeps mask/solder away too)
    near = np.nonzero(np.hypot(PA[:, 0] - x, PA[:, 1] - y) < PA[:, 2] + r + CLR + 0.5)[0]
    for i in near:
        if pad_dist(P[i], x, y) < r + CLR + MARGIN:
            return False
    # other-net tracks / vias
    if len(TA):
        cand = np.nonzero((TA[:, 0] < x + 1.5) & (TA[:, 2] > x - 1.5) & (TA[:, 1] < y + 1.5) & (TA[:, 3] > y - 1.5))[0]
        for i in cand:
            t = tracks[i]
            if t[5] == gcode:
                continue
            if seg_d(x, y, t) < r + t[4] + CLR + MARGIN:
                return False
    return in_fill(x, y, r + 0.02)


added = skipped = failed = 0
fail_list = []
for i, q in enumerate(P):
    if q[5] != gcode or q[6] != pcbnew.PAD_ATTRIB_SMD:
        continue
    cx, cy, hw, hh, a = q[:5]
    if any(pad_dist(q, vx, vy) <= NEAR for vx, vy in vias_g + new):
        skipped += 1
        continue
    best = None
    ca, sa = math.cos(a), math.sin(a)
    for k in range(0, 24):                 # distance from pad edge to via centre: 0.55 .. 2.85 mm
        dist = 0.55 + 0.1 * k
        pts = []
        # walk the outline of the pad grown by dist; spoke directions (edge midpoints) first
        W, H = hw + dist, hh + dist
        for (u, v) in [(W, 0), (-W, 0), (0, H), (0, -H)]:
            pts.append((u, v))
        n = max(8, int(2 * (W + H) / 0.15))
        for j in range(n):
            s = j / n * 4
            side, f = int(s), s - int(s)
            if side == 0: u, v = -W + 2 * W * f, -H
            elif side == 1: u, v = W, -H + 2 * H * f
            elif side == 2: u, v = W - 2 * W * f, H
            else: u, v = -W, H - 2 * H * f
            pts.append((u, v))
        for u, v in pts:
            x = cx + u * ca + v * sa
            y = cy - u * sa + v * ca
            if ok(x, y):
                best = (x, y); break
        if best:
            break
    if best is None:
        failed += 1
        fail_list.append(pads[i].GetParentFootprint().GetReference() + '.' + pads[i].GetNumber())
        continue
    new.append(best)

for x, y in new:
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(FM(x), FM(y))); v.SetWidth(FM(VIA_D)); v.SetDrill(FM(VIA_H))
    v.SetLayerPair(F, B); v.SetNet(gnd); b.Add(v); v.thisown = 0
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
print(f'GND SMD pads: added {len(new)} vias, skipped {skipped} (via already within {NEAR} mm), no room {failed}')
if fail_list:
    print('no room:', ' '.join(fail_list))
