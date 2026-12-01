"""Remove dangling vias / track stubs without breaking any connection.

run with KiCad's python (board closed in KiCad):
  "<KiCad>/bin/python.exe" pcb/safe_cleanup.py [board.kicad_pcb]
Each round runs kicad-cli DRC, takes every via_dangling / track_dangling / hole_to_hole item, removes it on a
trial basis and keeps the removal only if KiCad's own unconnected count does not go up. Repeats until nothing
more can go (removing a via often turns its stub track into a new dangling item).
"""
import json, os, subprocess, sys, tempfile
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), 'scan28.kicad_pcb')
CLI = os.path.join(os.path.dirname(sys.executable), 'kicad-cli.exe')
KINDS = ('via_dangling', 'track_dangling', 'hole_to_hole')
GRAVE = []


def drc_candidates():
    out = os.path.join(tempfile.gettempdir(), 'scan28_cleanup_drc.json')
    subprocess.run([CLI, 'pcb', 'drc', '--format', 'json', '--severity-all', '-o', out, PCB],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    d = json.load(open(out, encoding='utf-8'))
    ids = []
    for v in d['violations']:
        if v['type'] in KINDS:
            ids += [i['uuid'] for i in v['items']]
    return ids, len(d['unconnected_items'])


total = 0
for rnd in range(10):
    ids, unc = drc_candidates()
    b = pcbnew.LoadBoard(PCB)
    by_id = {t.m_Uuid.AsString(): t for t in b.GetTracks()}
    b.BuildConnectivity()
    base = b.GetConnectivity().GetUnconnectedCount(False)
    removed = 0
    for k in dict.fromkeys(ids):
        t = by_id.get(k)
        if t is None:
            continue
        b.Remove(t)
        b.BuildConnectivity()
        if b.GetConnectivity().GetUnconnectedCount(False) > base:
            b.Add(t)                       # needed after all
        else:
            t.thisown = 0; GRAVE.append(t); removed += 1
    print(f'round {rnd + 1}: candidates {len(set(ids))}, removed {removed}, unconnected {base} (DRC said {unc})', flush=True)
    if not removed:
        break
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(PCB)
    total += removed
print('total removed', total)
