"""Import a Freerouting session into a board and save it.

run with KiCad's python (close the board in KiCad first):
  "<KiCad>/bin/python.exe" pcb/import_ses.py [src.kicad_pcb] [scan28.ses] [out.kicad_pcb]
default: scan28.kicad_pcb + pcb/scan28.ses -> pcb/scan28_reimported.kicad_pcb (the project board is not overwritten)
Note: all existing tracks are removed first, and SES import moves footprints back to the placement the DSN was exported from.
"""
import os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), 'scan28.kicad_pcb')
SES = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'scan28.ses')
OUT = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, 'scan28_reimported.kicad_pcb')

b = pcbnew.LoadBoard(SRC)
for t in list(b.GetTracks()):          # start from a clean board so a re-import does not double the tracks
    b.Remove(t)
assert pcbnew.ImportSpecctraSES(b, SES), 'SES import failed'
try:                                   # page size API differs between KiCad versions; cosmetic only
    ps = pcbnew.PAGE_INFO()
    ps.SetType(pcbnew.PAGE_SIZE_TYPE_A3)
    b.SetPageSettings(ps)
except Exception as e:
    print('page size not set:', e)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(OUT)
n_tr = sum(1 for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK')
n_via = sum(1 for t in b.GetTracks() if t.GetClass() == 'PCB_VIA')
print(f'{OUT}: tracks {n_tr}, vias {n_via}')
