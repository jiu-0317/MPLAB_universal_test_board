"""Add GND vias to GND copper that DRC reports as unconnected, so it joins the B.Cu GND plane.

run with KiCad's python (board closed in KiCad):
  "<KiCad>/bin/python.exe" pcb/stitch_gnd.py <drc.json> [board.kicad_pcb]
For every unconnected GND item in the DRC json it walks the GND track at that spot and places one via
(0.6/0.3 mm) at the first point that keeps 0.22 mm from other-net copper on both layers, stays off pads,
keeps hole spacing from other vias and stays 0.8 mm inside the board edge. Then refills zones and saves.
"""
import json, os, sys, math
import pcbnew

DRC = sys.argv[1]
PCB = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scan28.kicad_pcb')
MM = pcbnew.FromMM
VIA_D, VIA_H = MM(0.6), MM(0.3)
CLR = MM(0.22)          # rule 0.2 + margin
PAD_CLR = MM(0.15)      # keep the via off any pad
HOLE_GAP = MM(0.3)      # drill-to-drill spacing
EDGE = MM(0.8)
STEP = MM(0.2)

b = pcbnew.LoadBoard(PCB)
gnd = b.FindNet('GND')
GN = gnd.GetNetCode()
L = (pcbnew.F_Cu, pcbnew.B_Cu)
edge = b.GetBoardEdgesBoundingBox()

tracks = list(b.GetTracks())
pads = [p for f in b.GetFootprints() for p in f.Pads()]
vias = [t for t in tracks if t.GetClass() == 'PCB_VIA']


def near(items, pos, r):
    out = []
    for it in items:
        bb = it.GetBoundingBox()
        if bb.GetLeft() - r <= pos.x <= bb.GetRight() + r and bb.GetTop() - r <= pos.y <= bb.GetBottom() + r:
            out.append(it)
    return out


def fits(pos):
    if not (edge.GetLeft() + EDGE < pos.x < edge.GetRight() - EDGE and edge.GetTop() + EDGE < pos.y < edge.GetBottom() - EDGE):
        return False
    circ = pcbnew.SHAPE_CIRCLE(pos, VIA_D // 2)
    for t in near(tracks, pos, MM(2)):
        if t.GetClass() == 'PCB_VIA':
            if (t.GetPosition() - pos).EuclideanNorm() < (t.GetDrill() + VIA_H) // 2 + HOLE_GAP + MM(0.15):
                return False
        if t.GetNetCode() == GN:
            continue
        for ly in L:
            if t.IsOnLayer(ly) and t.GetEffectiveShape(ly).Collide(circ, CLR):
                return False
    for p in near(pads, pos, MM(3)):
        for ly in L:
            if p.IsOnLayer(ly) and p.GetEffectiveShape(ly).Collide(circ, PAD_CLR if p.GetNetCode() == GN else CLR):
                return False
    for v in added:
        if (v - pos).EuclideanNorm() < VIA_H + HOLE_GAP + MM(0.15):
            return False
    return True


def candidates(pos):
    """points along GND tracks touching pos, nearest first"""
    pts = []
    for t in near(tracks, pos, MM(0.3)):
        if t.GetNetCode() != GN or t.GetClass() != 'PCB_TRACK':
            continue
        a, c = t.GetStart(), t.GetEnd()
        n = max(1, int((c - a).EuclideanNorm() / STEP))
        for i in range(n + 1):
            pts.append(pcbnew.VECTOR2I(int(a.x + (c.x - a.x) * i / n), int(a.y + (c.y - a.y) * i / n)))
    pts.sort(key=lambda q: (q - pos).EuclideanNorm())
    return pts


d = json.load(open(DRC, encoding='utf-8'))
added, missed = [], []
for u in d.get('unconnected_items', []):
    its = [i for i in u['items'] if '[GND]' in i.get('description', '')]
    if not its:
        continue
    done = False
    for it in its:                      # try either side of the gap
        pos = pcbnew.VECTOR2I(MM(it['pos']['x']), MM(it['pos']['y']))
        for q in candidates(pos):
            if fits(q):
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(q); v.SetWidth(VIA_D); v.SetDrill(VIA_H)
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); v.SetNet(gnd)
                b.Add(v); tracks.append(v); added.append(q)
                done = True
                break
        if done:
            break
    if not done:
        missed.append(its[0]['pos'])

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
print(f'vias added {len(added)}, no room {len(missed)}')
for m in missed:
    print('  no room near', round(m['x'], 2), round(m['y'], 2))
