"""Finish the connections Freerouting left open, with a simple grid maze router.

run with KiCad's python (board closed in KiCad):
  "<KiCad>/bin/python.exe" pcb/route_rest.py [--dry] [board.kicad_pcb]

1. Rasterizes every net's copper on a 0.1 mm grid (both layers, GND fill islands too) and finds its
   connected clusters.  Clusters with no pad (dangling tracks/vias) are deleted.
2. For every net that still has more than one pad cluster, routes the smallest cluster to any other copper
   of the same net with A* (F.Cu/B.Cu, vias allowed, track 0.15 mm, clearance 0.2 mm + margin).
   Non-GND nets: GND fill on B.Cu counts as free space (it is refilled) but costs more, to keep the plane whole.
3. Refills the GND zone, re-analyses GND and routes its islands to the rest, refills again and saves.
--dry only prints the analysis.
"""
import heapq, math, os, sys, time
import numpy as np
import pcbnew

ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
DRY = '--dry' in sys.argv
# --only=<regex>: route only nets whose name matches; existing copper is never removed or ripped up
ONLY = next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--only=')), None)
PCB = ARGS[0] if ARGS else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scan28.kicad_pcb')

G = 0.1                     # grid mm
W_TR = float(os.environ.get('RR_W', 0.15))   # new track width
VIA_D, VIA_H = float(os.environ.get('RR_VIA', 0.6)), 0.3
CLR = 0.2
MARGIN = float(os.environ.get('RR_MARGIN', 0.04))
R_T = CLR + W_TR / 2 + MARGIN        # keep-out from other copper for a track centreline
R_V = CLR + VIA_D / 2 + MARGIN       # ... for a via centre
EDGE_CLR = 0.5
VIA_COST = 12.0             # in grid steps
B_FILL_PEN = 1.5            # extra per step on B.Cu where the GND plane is (non-GND nets)
MAX_EXP = 1_500_000
MM = pcbnew.ToMM
FM = pcbnew.FromMM
F, B = pcbnew.F_Cu, pcbnew.B_Cu
LAYERS = (F, B)

t0 = time.time()
b = pcbnew.LoadBoard(PCB)
eb = b.GetBoardEdgesBoundingBox()
X0, Y0 = MM(eb.GetLeft()) + 0.05, MM(eb.GetTop()) + 0.05
X1, Y1 = MM(eb.GetRight()) - 0.05, MM(eb.GetBottom()) - 0.05
NX, NY = int(round((X1 - X0) / G)) + 1, int(round((Y1 - Y0) / G)) + 1
HW = NX * NY
gnd_code = b.FindNet('GND').GetNetCode()


def log(*a):
    print(f'[{time.time() - t0:6.1f}s]', *a, flush=True)


# ---------------------------------------------------------------- geometry -> grid
def cell_range(xa, ya, xb, yb):
    ix0 = max(0, int(math.floor((xa - X0) / G))); ix1 = min(NX - 1, int(math.ceil((xb - X0) / G)))
    iy0 = max(0, int(math.floor((ya - Y0) / G))); iy1 = min(NY - 1, int(math.ceil((yb - Y0) / G)))
    return ix0, ix1, iy0, iy1


def seg_mask(x1, y1, x2, y2, r):
    """cells whose centre is within r of segment -> (iy0, ix0, bool array)"""
    ix0, ix1, iy0, iy1 = cell_range(min(x1, x2) - r, min(y1, y2) - r, max(x1, x2) + r, max(y1, y2) + r)
    if ix1 < ix0 or iy1 < iy0:
        return None
    xs = X0 + np.arange(ix0, ix1 + 1) * G
    ys = Y0 + np.arange(iy0, iy1 + 1) * G
    px, py = np.meshgrid(xs, ys)
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        d2 = (px - x1) ** 2 + (py - y1) ** 2
    else:
        t = np.clip(((px - x1) * dx + (py - y1) * dy) / L2, 0, 1)
        d2 = (px - x1 - t * dx) ** 2 + (py - y1 - t * dy) ** 2
    return iy0, ix0, d2 <= r * r


def chains_of(polyset):
    out = []
    for i in range(polyset.OutlineCount()):
        chs = [polyset.Outline(i)] + [polyset.Hole(i, h) for h in range(polyset.HoleCount(i))]
        for ch in chs:
            n = ch.PointCount()
            pts = np.array([[MM(ch.CPoint(k).x), MM(ch.CPoint(k).y)] for k in range(n)])
            if n >= 3:
                out.append(pts)
    return out


def poly_mask(chains):
    """even-odd scanline fill of closed chains -> (iy0, ix0, bool array)"""
    allp = np.vstack(chains)
    ix0, ix1, iy0, iy1 = cell_range(allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())
    if ix1 < ix0 or iy1 < iy0:
        return None
    e1 = np.vstack(chains)
    e2 = np.vstack([np.roll(c, -1, axis=0) for c in chains])
    xa, ya, xb, yb = e1[:, 0], e1[:, 1], e2[:, 0], e2[:, 1]
    m = np.zeros((iy1 - iy0 + 1, ix1 - ix0 + 1), bool)
    for r, iy in enumerate(range(iy0, iy1 + 1)):
        yc = Y0 + iy * G
        sel = (ya <= yc) != (yb <= yc)
        if not sel.any():
            continue
        xc = np.sort(xa[sel] + (yc - ya[sel]) * (xb[sel] - xa[sel]) / (yb[sel] - ya[sel]))
        for k in range(0, len(xc) - 1, 2):
            c0 = max(ix0, int(math.ceil((xc[k] - X0) / G))); c1 = min(ix1, int(math.floor((xc[k + 1] - X0) / G)))
            if c1 >= c0:
                m[r, c0 - ix0:c1 - ix0 + 1] = True
    return iy0, ix0, m


def pad_mask(p, layer, inflate):
    ps = pcbnew.SHAPE_POLY_SET()
    p.TransformShapeToPolygon(ps, layer, FM(inflate) if inflate > 0 else 0, FM(0.005), pcbnew.ERROR_OUTSIDE)
    ch = chains_of(ps)
    return poly_mask(ch) if ch else None


def pos(v):
    if not hasattr(v, 'x'):          # SWIG sometimes hands back an untyped pointer; re-wrap it
        v = pcbnew.VECTOR2I(v)
    return MM(v.x), MM(v.y)


def cell(x, y):
    return int(round((y - Y0) / G)), int(round((x - X0) / G))


# ---------------------------------------------------------------- items
tracks = [t for t in b.GetTracks()]
pads = [p for f in b.GetFootprints() for p in f.Pads()]
zone = [z for z in b.Zones() if z.GetNetCode() == gnd_code][0]


def item_masks(it, inflate):
    """[(layer, mask-tuple)] of an item's copper grown by `inflate`"""
    out = []
    cls = it.GetClass()
    if cls == 'PCB_VIA':
        x, y = pos(it.GetPosition())
        m = seg_mask(x, y, x, y, MM(it.GetWidth(F)) / 2 + inflate)
        out = [(F, m), (B, m)]
    elif cls == 'PCB_TRACK' or cls == 'PCB_ARC':
        x1, y1 = pos(it.GetStart()); x2, y2 = pos(it.GetEnd())
        out = [(it.GetLayer(), seg_mask(x1, y1, x2, y2, MM(it.GetWidth()) / 2 + inflate))]
    elif cls == 'PAD':
        for ly in LAYERS:
            if it.IsOnLayer(ly):
                out.append((ly, pad_mask(it, ly, inflate)))
        if it.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH or not out:
            if it.GetDrillSizeX() > 0:
                x, y = pos(it.GetPosition())
                m = seg_mask(x, y, x, y, MM(it.GetDrillSizeX()) / 2 + 0.25 + inflate)
                out += [(F, m), (B, m)]
    return [(l, m) for l, m in out if m is not None]


# ---------------------------------------------------------------- union find
class UF:
    def __init__(self):
        self.p = [0]

    def new(self):
        self.p.append(len(self.p)); return len(self.p) - 1

    def find(self, a):
        p = self.p
        while p[a] != a:
            p[a] = p[p[a]]; a = p[a]
        return a

    def union(self, a, c):
        a, c = self.find(a), self.find(c)
        if a != c:
            self.p[max(a, c)] = min(a, c)


def rle_label(mask, uf):
    lab = np.zeros(mask.shape, np.int32)
    prev = []
    for y in range(mask.shape[0]):
        row = mask[y]
        if not row.any():
            prev = []; continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        st = np.flatnonzero(d == 1).tolist(); en = np.flatnonzero(d == -1).tolist()
        cur = []; j = 0
        for s, e in zip(st, en):
            i = uf.new()
            while j < len(prev) and prev[j][1] < s:
                j += 1
            k = j
            while k < len(prev) and prev[k][0] <= e:
                uf.union(i, prev[k][2]); k += 1
            lab[y, s:e] = i
            cur.append((s, e, i))
        prev = cur
    return lab


def stamp_bool(arr, oy, ox, mt):
    iy0, ix0, m = mt
    ys, xs = slice(iy0 - oy, iy0 - oy + m.shape[0]), slice(ix0 - ox, ix0 - ox + m.shape[1])
    arr[ys, xs] |= m


# ---------------------------------------------------------------- per-net clusters
MASK_CACHE = {}


def raw_masks(it):
    k = it.m_Uuid.AsString()
    if k not in MASK_CACHE:
        MASK_CACHE[k] = item_masks(it, -0.02)
    return MASK_CACHE[k]


GEO = {}


def geo(it):
    """plain-python geometry of an item, cached (avoids heavy SWIG shape calls)"""
    k = it.m_Uuid.AsString()
    g = GEO.get(k)
    if g is None:
        cls = it.GetClass()
        if cls in ('PCB_TRACK', 'PCB_ARC'):
            x1, y1 = pos(it.GetStart()); x2, y2 = pos(it.GetEnd())
            g = ('trk', (it.GetLayer(),), [(x1, y1), (x2, y2)], (x1, y1, x2, y2), MM(it.GetWidth()) / 2)
        elif cls == 'PCB_VIA':
            x, y = pos(it.GetPosition())
            g = ('via', LAYERS, [(x, y)], (x, y, x, y), MM(it.GetWidth(F)) / 2)
        else:
            x, y = pos(it.GetPosition())
            g = ('pad', tuple(ly for ly in LAYERS if it.IsOnLayer(ly)), [(x, y)], None, 0)
        GEO[k] = g
    return g


PADG = {}


def pad_grown(p):
    k = p.m_Uuid.AsString()
    if k not in PADG:
        PADG[k] = item_masks(p, 0.08)
    return PADG[k]


def anchors(it):
    return geo(it)[2]


def pt_seg(px, py, s):
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def seg_seg(a, c):
    (ax1, ay1, ax2, ay2), (cx1, cy1, cx2, cy2) = a, c

    def orient(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)
    d1 = orient(cx1, cy1, cx2, cy2, ax1, ay1); d2 = orient(cx1, cy1, cx2, cy2, ax2, ay2)
    d3 = orient(ax1, ay1, ax2, ay2, cx1, cy1); d4 = orient(ax1, ay1, ax2, ay2, cx2, cy2)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4:
        return 0.0
    return min(pt_seg(ax1, ay1, c), pt_seg(ax2, ay2, c), pt_seg(cx1, cy1, a), pt_seg(cx2, cy2, a))


def in_pad(pad, ly, x, y):
    for l2, (iy0, ix0, m) in raw_masks(pad):
        if l2 != ly:
            continue
        iy, ix = cell(x, y)
        if 0 <= iy - iy0 < m.shape[0] and 0 <= ix - ix0 < m.shape[1] and m[iy - iy0, ix - ix0]:
            return True
    return False


def touches(a, c):
    """KiCad-like: an anchor of one lies inside the other's copper on a shared layer"""
    ga, gc = geo(a), geo(c)
    for ly in LAYERS:
        if ly not in ga[1] or ly not in gc[1]:
            continue
        for g1, g2, i2 in ((ga, gc, c), (gc, ga, a)):
            for (px, py) in g1[2]:
                if g2[0] == 'pad':
                    if in_pad(i2, ly, px, py):
                        return True
                elif pt_seg(px, py, g2[3]) <= g2[4] + 1e-6:
                    return True
    return False


ISLANDS = None


def refill():
    global ISLANDS
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    ISLANDS = None


def islands():
    """GND fill islands on B.Cu: [(polyset, mask)]"""
    global ISLANDS
    if ISLANDS is None:
        ISLANDS = []
        fp = zone.GetFilledPolysList(B)
        for i in range(fp.OutlineCount()):
            one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(fp.Outline(i))
            for h in range(fp.HoleCount(i)):
                one.AddHole(fp.Hole(i, h))
            mt = poly_mask(chains_of(one))
            if mt:
                ISLANDS.append((one, mt))
    return ISLANDS


class NetMap:
    """copper of one net: clusters found from real geometry (KiCad-like), painted on the grid for the router"""

    def __init__(self, code, its, pds, with_zone):
        self.code = code
        self.its, self.pds, self.with_zone = its, pds, with_zone
        self.raw = []                       # kept for compatibility, unused
        self.ok = bool(its or pds)
        if self.ok:
            self.relabel()

    def relabel(self):
        elems = list(self.its) + list(self.pds)
        n = len(elems)
        isl = islands() if self.with_zone else []
        uf = UF()
        ids = [uf.new() for _ in range(n + len(isl))]
        # bucket items by bbox (2 mm cells) and test same-bucket pairs
        bk = {}
        boxes = []
        for i, it in enumerate(elems):
            ms = raw_masks(it)
            if ms:
                x0 = X0 + min(m[1] for _, m in ms) * G - 0.1; y0 = Y0 + min(m[0] for _, m in ms) * G - 0.1
                x1 = X0 + max(m[1] + m[2].shape[1] for _, m in ms) * G + 0.1; y1 = Y0 + max(m[0] + m[2].shape[0] for _, m in ms) * G + 0.1
            else:
                ps = anchors(it); x0 = min(p[0] for p in ps) - 0.2; x1 = max(p[0] for p in ps) + 0.2
                y0 = min(p[1] for p in ps) - 0.2; y1 = max(p[1] for p in ps) + 0.2
            boxes.append((x0, y0, x1, y1))
            for gx in range(int(x0 // 2), int(x1 // 2) + 1):
                for gy in range(int(y0 // 2), int(y1 // 2) + 1):
                    bk.setdefault((gx, gy), []).append(i)
        seen = set()
        for lst in bk.values():
            for a in range(len(lst)):
                for c in range(a + 1, len(lst)):
                    i, j = lst[a], lst[c]
                    if (i, j) in seen:
                        continue
                    seen.add((i, j))
                    A, C = boxes[i], boxes[j]
                    if A[2] < C[0] or C[2] < A[0] or A[3] < C[1] or C[3] < A[1]:
                        continue
                    if uf.find(ids[i]) == uf.find(ids[j]):
                        continue
                    if touches(elems[i], elems[j]):
                        uf.union(ids[i], ids[j])
        # zone islands: anchors of tracks/vias inside, or pad copper overlapping the island
        for k, (poly, (iy0, ix0, m)) in enumerate(isl):
            zid = ids[n + k]
            for i, it in enumerate(elems):
                if B not in geo(it)[1]:
                    continue
                x0, y0, x1, y1 = boxes[i]
                if x1 < X0 + ix0 * G - 0.2 or x0 > X0 + (ix0 + m.shape[1]) * G + 0.2 or \
                   y1 < Y0 + iy0 * G - 0.2 or y0 > Y0 + (iy0 + m.shape[0]) * G + 0.2:
                    continue
                if geo(it)[0] == 'pad':
                    for ly, (py, px, pm) in pad_grown(it):
                        if ly != B:
                            continue
                        oy0, oy1 = max(py, iy0), min(py + pm.shape[0], iy0 + m.shape[0])
                        ox0, ox1 = max(px, ix0), min(px + pm.shape[1], ix0 + m.shape[1])
                        if oy1 > oy0 and ox1 > ox0 and (pm[oy0 - py:oy1 - py, ox0 - px:ox1 - px] &
                                                        m[oy0 - iy0:oy1 - iy0, ox0 - ix0:ox1 - ix0]).any():
                            uf.union(zid, ids[i])
                else:
                    if any(0 <= cell(*p)[0] - iy0 < m.shape[0] and 0 <= cell(*p)[1] - ix0 < m.shape[1]
                           and m[cell(*p)[0] - iy0, cell(*p)[1] - ix0] for p in anchors(it)):
                        uf.union(zid, ids[i])
        # paint
        parts = []
        for i, it in enumerate(elems):
            for ly, mt in raw_masks(it):
                parts.append((ly, mt, uf.find(ids[i])))
        for k, (poly, mt) in enumerate(isl):
            parts.append((B, mt, uf.find(ids[n + k])))
        self.oy = max(0, min(p[1][0] for p in parts) - 2); self.ox = max(0, min(p[1][1] for p in parts) - 2)
        ey = min(NY, max(p[1][0] + p[1][2].shape[0] for p in parts) + 2)
        ex = min(NX, max(p[1][1] + p[1][2].shape[1] for p in parts) + 2)
        self.shape = (ey - self.oy, ex - self.ox)
        self.lab = {ly: np.zeros(self.shape, np.int32) for ly in LAYERS}
        # islands first so items paint over them
        for ly, (iy0, ix0, m), r in sorted(parts, key=lambda p: p[1][2].size, reverse=True):
            sub = self.lab[ly][iy0 - self.oy:iy0 - self.oy + m.shape[0], ix0 - self.ox:ix0 - self.ox + m.shape[1]]
            sub[m] = r
        self.pad_root = [(p, uf.find(ids[len(self.its) + i])) for i, p in enumerate(self.pds)]
        self.root_of = {elems[i].m_Uuid.AsString(): uf.find(ids[i]) for i in range(n)}

    def at(self, ly, x, y):
        iy, ix = cell(x, y)
        iy -= self.oy; ix -= self.ox
        if 0 <= iy < self.shape[0] and 0 <= ix < self.shape[1]:
            return int(self.lab[ly][iy, ix])
        return 0

    def item_root(self, it):
        return self.root_of.get(it.m_Uuid.AsString(), 0)

    def pad_clusters(self):
        cl = {}
        for p, r in self.pad_root:
            cl.setdefault(r, []).append(p)
        return cl


by_net_tr, by_net_pd = {}, {}
for t in tracks:
    by_net_tr.setdefault(t.GetNetCode(), []).append(t)
for p in pads:
    by_net_pd.setdefault(p.GetNetCode(), []).append(p)


def analyse(code):
    return NetMap(code, by_net_tr.get(code, []), by_net_pd.get(code, []), code == gnd_code)


if ONLY:
    refill()     # the saved board may have its zone unfilled
# ---- phase 1: analysis + dangling cleanup
# KiCad's own connectivity decides which tracks/vias reach a pad; the rest are orphans
b.BuildConnectivity()
_conn = b.GetConnectivity()
KI_LIVE = set()
for p in pads:
    if p.GetNetCode() > 0 and p.m_Uuid.AsString() not in KI_LIVE:
        KI_LIVE.add(p.m_Uuid.AsString())
        for it in _conn.GetConnectedItems(p):
            KI_LIVE.add(it.m_Uuid.AsString())
GRAVE = []   # removed items stay alive: KiCad may still point at them
removed = 0
todo = {}
for code in sorted(set(by_net_tr) | set(by_net_pd)):
    if code <= 0:
        continue
    nm = analyse(code)
    if not nm.ok:
        continue
    cl = nm.pad_clusters()
    dead = [] if ONLY else [t for t in by_net_tr.get(code, []) if t.m_Uuid.AsString() not in KI_LIVE]
    if dead:
        removed += len(dead)
        if not DRY:
            dk = {t.m_Uuid.AsString() for t in dead}
            for t in dead:
                b.Remove(t); t.thisown = 0; GRAVE.append(t)
            tracks[:] = [t for t in tracks if t.m_Uuid.AsString() not in dk]
            by_net_tr[code] = [t for t in by_net_tr[code] if t.m_Uuid.AsString() not in dk]
    if len(cl) > 1:
        todo[code] = len(cl)
log(f'grid {NX}x{NY}, dangling track/via pieces {"to remove" if DRY else "removed"}: {removed}')
log('nets with >1 pad cluster:', {b.GetNetInfo().GetNetItem(c).GetNetname(): n for c, n in todo.items()})
log('extra connections needed:', sum(n - 1 for n in todo.values()))
if DRY:
    sys.exit(0)
# ---------------------------------------------------------------- obstacle grids
# own_*: 0 free, net code, -1 several nets.  hard_*: same but only pads / holes / board edge (never ripped)
RIP_COST = 8.0             # extra per step through another net's track (it gets ripped up and rerouted)
own_t = hard_t = own_v = hard_v = None


def stamp_owner(arr, mt, net):
    iy0, ix0, m = mt
    sub = arr[iy0:iy0 + m.shape[0], ix0:ix0 + m.shape[1]]
    cur = sub[m]
    sub[m] = np.where((cur == 0) | (cur == net), net, -1)


def stamp_item(it):
    net = it.GetNetCode() or -1
    hard = it.GetClass() == 'PAD'
    for ly, mt in item_masks(it, R_T):
        stamp_owner(own_t[ly], mt, net)
        if hard:
            stamp_owner(hard_t[ly], mt, net)
    for ly, mt in item_masks(it, R_V):
        stamp_owner(own_v, mt, net)
        if hard:
            stamp_owner(hard_v, mt, net)
    if hard and it.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:   # no via in pad
        for ly, mt in item_masks(it, 0.05):
            stamp_owner(own_v, mt, -1); stamp_owner(hard_v, mt, -1)


def build_grids():
    global own_t, hard_t, own_v, hard_v
    own_t = {ly: np.zeros((NY, NX), np.int32) for ly in LAYERS}
    hard_t = {ly: np.zeros((NY, NX), np.int32) for ly in LAYERS}
    own_v = np.zeros((NY, NX), np.int32); hard_v = np.zeros((NY, NX), np.int32)
    for it in tracks + pads:
        stamp_item(it)
    e_t = int(math.ceil((EDGE_CLR + W_TR / 2 + MARGIN) / G)); e_v = int(math.ceil((EDGE_CLR + VIA_D / 2 + MARGIN) / G))
    for arr, e in ((own_t[F], e_t), (own_t[B], e_t), (own_v, e_v), (hard_t[F], e_t), (hard_t[B], e_t), (hard_v, e_v)):
        arr[:e, :] = -1; arr[-e:, :] = -1; arr[:, :e] = -1; arr[:, -e:] = -1


fillB = None


def build_fill():
    global fillB
    fillB = np.zeros((NY, NX), bool)
    stamp_bool(fillB, 0, 0, poly_mask(chains_of(zone.GetFilledPolysList(B))))


build_grids(); build_fill()
log('obstacle grids ready')

SQ2 = math.sqrt(2)
RIPPED = {}  # net code -> times ripped
NB = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def astar(seeds, Pb, Vb, Tb, Penb, tbox):
    """Pb/Vb: 0 blocked, 1 free, 2 free after ripping another net's track"""
    INF = float('inf')
    g, par = {}, {}
    tx0, tx1, ty0, ty1 = tbox if tbox else (0, 0, 0, 0)

    def h(s):
        if not tbox:
            return 0.0
        c = s % HW; iy = c // NX; ix = c - iy * NX
        dx = max(tx0 - ix, 0, ix - tx1); dy = max(ty0 - iy, 0, iy - ty1)
        return 1.1 * (max(dx, dy) + (SQ2 - 1) * min(dx, dy))

    heap = []
    for s in seeds:
        g[s] = 0.0; par[s] = -1; heap.append((h(s), 0.0, s))
    heapq.heapify(heap)
    nbs = [(dx + dy * NX, dx, dy * NX, SQ2 if dx and dy else 1.0) for dx, dy in NB]
    exp = 0
    while heap:
        f, gs, s = heapq.heappop(heap)
        if gs > g.get(s, INF):
            continue
        if Tb[s]:
            path = []
            while s != -1:
                path.append(s); s = par[s]
            return path[::-1], exp
        exp += 1
        if exp > MAX_EXP:
            return None, exp
        for d, ddx, ddy, c in nbs:
            t = s + d
            pt = Pb[t]
            if not pt:
                continue
            if ddx and ddy and not (Pb[s + ddx] and Pb[s + ddy]):
                continue
            ng = gs + c * (1 + (B_FILL_PEN if Penb[t] else 0) + (RIP_COST * (pt - 1) if pt >= 2 else 0))
            if ng < g.get(t, INF):
                g[t] = ng; par[t] = s; heapq.heappush(heap, (ng + h(t), ng, t))
        c2 = s % HW
        vb = Vb[c2]
        if vb:
            t = c2 + (HW if s < HW else 0)
            if Pb[t]:
                ng = gs + VIA_COST + (RIP_COST * 6 * (vb - 1) if vb >= 2 else 0)
                if ng < g.get(t, INF):
                    g[t] = ng; par[t] = s; heapq.heappush(heap, (ng + h(t), ng, t))
    return None, exp


def xy(s):
    c = s % HW; iy = c // NX; ix = c - iy * NX
    return X0 + ix * G, Y0 + iy * G


def collides(a, c):
    ga, gc = geo(a), geo(c)
    if not set(ga[1]) & set(gc[1]):
        return False
    return seg_seg(ga[3], gc[3]) < ga[4] + gc[4] + CLR - 1e-4


def commit(path, net_code):
    """add the path as tracks/vias; rip up other-net tracks/vias it violates. returns (new items, victim nets)"""
    ninfo = b.GetNetInfo().GetNetItem(net_code)
    new = []

    def add_track(p1, p2, ly):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(FM(p1[0]), FM(p1[1]))); t.SetEnd(pcbnew.VECTOR2I(FM(p2[0]), FM(p2[1])))
        t.SetWidth(FM(W_TR)); t.SetLayer(ly); t.SetNet(ninfo); b.Add(t); t.thisown = 0; new.append(t)

    def flush(run):
        if len(run) < 2:
            return
        ly = F if run[0] < HW else B
        pts = [run[0]]
        for i in range(1, len(run) - 1):
            if run[i] - run[i - 1] != run[i + 1] - run[i]:
                pts.append(run[i])
        pts.append(run[-1])
        for a, c in zip(pts, pts[1:]):
            add_track(xy(a), xy(c), ly)

    run = [path[0]]
    for a, c in zip(path, path[1:]):
        if (a < HW) != (c < HW):                       # layer change -> via
            flush(run)
            v = pcbnew.PCB_VIA(b)
            x, y = xy(a)
            v.SetPosition(pcbnew.VECTOR2I(FM(x), FM(y))); v.SetWidth(FM(VIA_D)); v.SetDrill(FM(VIA_H))
            v.SetLayerPair(F, B); v.SetNet(ninfo); b.Add(v); v.thisown = 0; new.append(v)
            run = [c]
        else:
            run.append(c)
    flush(run)
    # rip up whatever the new copper now violates
    victims, dead = set(), []
    dead_ids = set()
    for it in new:
        s = geo(it)[3]
        bx0, by0, bx1, by1 = min(s[0], s[2]) - 1.5, min(s[1], s[3]) - 1.5, max(s[0], s[2]) + 1.5, max(s[1], s[3]) + 1.5
        for o in tracks:
            so = geo(o)[3]
            if max(so[0], so[2]) < bx0 or min(so[0], so[2]) > bx1 or max(so[1], so[3]) < by0 or min(so[1], so[3]) > by1:
                continue
            oc = o.GetNetCode()
            if oc == net_code:
                continue
            k = o.m_Uuid.AsString()
            if k not in dead_ids and collides(it, o):
                dead_ids.add(k); dead.append((o, oc))
    if dead:
        tracks[:] = [o for o in tracks if o.m_Uuid.AsString() not in dead_ids]
        for o, oc in dead:
            RIPPED[oc] = RIPPED.get(oc, 0) + 1
            by_net_tr[oc] = [x for x in by_net_tr[oc] if x.m_Uuid.AsString() not in dead_ids]
            b.Remove(o); o.thisown = 0; GRAVE.append(o)
            victims.add(oc)
    for it in new:
        tracks.append(it); by_net_tr.setdefault(net_code, []).append(it)
    if dead:
        build_grids()
    else:
        for it in new:
            stamp_item(it)
    return new, victims


def route_net(code, window_mm, use_pen, rip):
    """connect all pad clusters of one net. returns (made, still open, victim nets)"""
    nm = analyse(code)
    if not nm.ok:
        return 0, 0, set()
    name = b.GetNetInfo().GetNetItem(code).GetNetname()
    failed = set(); made = 0; victims = set()
    while True:
        cl = nm.pad_clusters()
        if len(cl) <= 1:
            break
        keys = {r: frozenset(p.m_Uuid.AsString() for p in cl[r]) for r in cl}
        src_r = next((r for r in sorted(cl, key=lambda r: len(cl[r])) if keys[r] not in failed), None)
        if src_r is None:
            break
        sh = nm.shape
        if rip:
            # soft cell value = 1 + cost level; nets ripped often get expensive to rip again (negotiated congestion)
            hl = np.ones(max(by_net_tr.keys() | by_net_pd.keys()) + 2, np.int32) * 1
            for nc, hcount in RIPPED.items():
                hl[nc] = min(1 + 3 * hcount, 200)

            def lvl(own, hard):
                soft_ok = (hard == 0) | (hard == code)
                lev = np.where(own > 0, hl[np.clip(own, 0, None)], 2)
                return np.where((own == 0) | (own == code), 1, np.where(soft_ok, 1 + lev, 0)).astype(np.uint8)
            P = {ly: lvl(own_t[ly], hard_t[ly]) for ly in LAYERS}
            V = lvl(own_v, hard_v)
        else:
            P = {ly: ((own_t[ly] == 0) | (own_t[ly] == code)).astype(np.uint8) for ly in LAYERS}
            V = ((own_v == 0) | (own_v == code)).astype(np.uint8)
        srcm = {ly: np.zeros((NY, NX), bool) for ly in LAYERS}
        tgtm = {ly: np.zeros((NY, NX), bool) for ly in LAYERS}
        good = np.array(sorted(cl), np.int32)
        for ly in LAYERS:
            lab = nm.lab[ly]
            srcm[ly][nm.oy:nm.oy + sh[0], nm.ox:nm.ox + sh[1]] = lab == src_r
            tgtm[ly][nm.oy:nm.oy + sh[0], nm.ox:nm.ox + sh[1]] = np.isin(lab, good) & (lab != src_r)
            srcm[ly] &= P[ly] > 0; tgtm[ly] &= P[ly] > 0
        sany = srcm[F] | srcm[B]; tany = tgtm[F] | tgtm[B]
        if not sany.any() or not tany.any():
            failed.add(keys[src_r]); log(f'  {name}: no free copper to start/end'); continue
        ys, xs = np.nonzero(sany)
        if window_mm is None:      # window spans source + target
            ty, tx = np.nonzero(tany)
            wx0, wx1 = min(xs.min(), tx.min()), max(xs.max(), tx.max()); wy0, wy1 = min(ys.min(), ty.min()), max(ys.max(), ty.max())
            m = int(6 / G)
            tbox = (tx.min(), tx.max(), ty.min(), ty.max())
        else:
            wx0, wx1, wy0, wy1 = xs.min(), xs.max(), ys.min(), ys.max(); m = int(window_mm / G)
            tbox = None
        win = np.zeros((NY, NX), bool)
        win[max(0, wy0 - m):wy1 + m + 1, max(0, wx0 - m):wx1 + m + 1] = True
        Pb = np.concatenate([(P[F] * win).ravel(), (P[B] * win).ravel()]).tobytes()
        Vb = (V * win).ravel().tobytes()
        Tb = np.concatenate([tgtm[F].ravel(), tgtm[B].ravel()]).astype(np.uint8).tobytes()
        pen = np.zeros(2 * HW, np.uint8)
        if use_pen:
            pen[HW:] = fillB.ravel()
        seeds = np.concatenate([np.flatnonzero(srcm[F].ravel()), np.flatnonzero(srcm[B].ravel()) + HW]).tolist()
        path, exp = astar(seeds, Pb, Vb, Tb, pen.tobytes(), tbox)
        if path is None:
            failed.add(keys[src_r]); log(f'  {name}: FAILED ({len(cl[src_r])} pads, {exp} expansions)')
            continue
        new, vic = commit(path, code)
        victims |= vic
        nm.its = by_net_tr[code]
        for it in new:
            for ly, mt in item_masks(it, -0.02):
                nm.raw.append((ly, mt))
        nm.relabel()
        made += 1
        vn = [b.GetNetInfo().GetNetItem(v).GetNetname() for v in vic]
        log(f'  {name}: routed, {len(path)} cells, {sum(1 for i in new if i.GetClass() == "PCB_VIA")} vias, {exp} exp'
            + (f', ripped {vn}' if vn else ''))
    return made, len(nm.pad_clusters()) - 1, victims


def open_count(code):
    nm = analyse(code)
    return len(nm.pad_clusters()) - 1 if nm.ok else 0


def prune_dangling():
    """remove track ends that touch nothing of their own net (left over from rip-up), repeatedly"""
    total = 0
    while True:
        dead = []
        for t in tracks:
            if t.GetClass() != 'PCB_TRACK':
                continue
            code = t.GetNetCode()
            for end in (t.GetStart(), t.GetEnd()):
                hit = False
                pt = pcbnew.SHAPE_CIRCLE(end, 1)
                for o in by_net_tr.get(code, []):
                    if o is t or o == t:
                        continue
                    if o.IsOnLayer(t.GetLayer()) and o.GetEffectiveShape(t.GetLayer()).Collide(pt, 0):
                        hit = True; break
                if not hit:
                    for p in by_net_pd.get(code, []):
                        if p.IsOnLayer(t.GetLayer()) and p.GetEffectiveShape(t.GetLayer()).Collide(pt, 0):
                            hit = True; break
                if not hit and code == gnd_code and t.GetLayer() == B:
                    hit = zone.GetFilledPolysList(B).Contains(end)
                if not hit:
                    dead.append(t); break
        if not dead:
            return total
        for t in dead:
            tracks.remove(t); by_net_tr[t.GetNetCode()].remove(t); b.Remove(t)
        total += len(dead)


names = lambda c: b.GetNetInfo().GetNetItem(c).GetNetname()
sig = sorted((c for c in todo if c != gnd_code), key=lambda c: (names(c) == 'VCC', todo[c]))
if ONLY:
    import re as _re
    sig = [c for c in sig if _re.fullmatch(ONLY, names(c))]
    for code in sig:
        route_net(code, None, True, False)
    refill(); build_fill()
    if os.environ.get('RR_GND') and open_count(gnd_code):
        route_net(gnd_code, 25, False, False)
        refill()
    log('only-mode done, open:', {names(c): open_count(c) for c in set(sig) | {gnd_code} if open_count(c)})
    b.Save(PCB); log('saved', PCB)
    sys.exit(0)

# pass 1: free space only
for code in sig:
    route_net(code, None, True, False)
log('pass 1 done, open:', {names(c): open_count(c) for c in sig if open_count(c)})

# pass 2..: rip-up and reroute until nothing changes (GND included; zone refilled before each GND turn)
rip_hist = {}
queue = [c for c in sig if open_count(c)] + [gnd_code]
for it_no in range(500):
    if not queue:
        break
    code = queue.pop(0)
    if code == gnd_code:
        refill(); build_fill()
    if open_count(code) == 0:
        continue
    rip_hist[code] = rip_hist.get(code, 0) + 1
    if rip_hist[code] > 25:
        log(f'  give up {names(code)}'); continue
    if code == gnd_code:
        made, left, vic = route_net(code, 25, False, rip_hist[code] > 1)
    else:
        made, left, vic = route_net(code, None, True, True)
    for v in vic:
        if v not in queue:
            queue.append(v)
    if left and made and code not in queue:
        queue.append(code)
    if code == gnd_code and left and code not in queue:
        queue.append(code)
refill()
log('done, open:', {names(c): open_count(c) for c in set(sig) | set(rip_hist) | {gnd_code} if open_count(c)})
b.BuildConnectivity()
_conn = b.GetConnectivity()
live = set()
for p in pads:
    if p.GetNetCode() > 0 and p.m_Uuid.AsString() not in live:
        live.add(p.m_Uuid.AsString())
        for it in _conn.GetConnectedItems(p):
            live.add(it.m_Uuid.AsString())
orph = [t for t in tracks if t.m_Uuid.AsString() not in live]
for t in orph:
    b.Remove(t); t.thisown = 0; GRAVE.append(t)
refill()
log('orphan track/via pieces removed:', len(orph))
b.Save(PCB)
log('saved', PCB)
