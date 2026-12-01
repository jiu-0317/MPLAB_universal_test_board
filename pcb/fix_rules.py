"""Bring existing copper up to the board-setup minimums, and rip what then breaks clearance.

run with KiCad's python (board closed in KiCad):
  "<KiCad>/bin/python.exe" pcb/fix_rules.py [board.kicad_pcb]
1. every track narrower than min_track_width is widened to it; every via smaller than min_via_diameter
   (or with too thin a ring) is enlarged.
2. kicad-cli DRC; every track/via that now has a clearance / hole error is removed, so the connections it
   carried show up as unconnected and can be rerouted with route_rest.py.
"""
import json, os, subprocess, sys, tempfile
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), 'scan28.kicad_pcb')
CLI = os.path.join(os.path.dirname(sys.executable), 'kicad-cli.exe')

b = pcbnew.LoadBoard(PCB)
ds = b.GetDesignSettings()
min_w = ds.m_TrackMinWidth
min_via = ds.m_ViasMinSize
min_ring = ds.m_ViasMinAnnularWidth
nw = nv = 0
for t in b.GetTracks():
    if t.GetClass() == 'PCB_VIA':
        need = max(min_via, t.GetDrill() + 2 * min_ring)
        if t.GetWidth(pcbnew.F_Cu) < need:
            t.SetWidth(need); nv += 1
    elif t.GetWidth() < min_w:
        t.SetWidth(min_w); nw += 1
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
print(f'widened {nw} tracks to {pcbnew.ToMM(min_w)} mm, enlarged {nv} vias')

out = os.path.join(tempfile.gettempdir(), 'scan28_fix_drc.json')
subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '--severity-all', '-o', out, PCB],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
d = json.load(open(out, encoding='utf-8'))
BAD = ('clearance', 'hole_clearance', 'hole_to_hole', 'copper_edge_clearance', 'shorting_items', 'tracks_crossing')
bad = set()
for v in d['violations']:
    if v['type'] in BAD and v['severity'] == 'error':
        for i in v['items']:
            bad.add(i['uuid'])
b = pcbnew.LoadBoard(PCB)
gone = []
for t in list(b.GetTracks()):
    if t.m_Uuid.AsString() in bad:
        b.Remove(t); t.thisown = 0; gone.append(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
print(f'removed {len(gone)} tracks/vias that broke clearance after widening')
