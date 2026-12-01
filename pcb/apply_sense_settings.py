"""Copy board/schematic settings from the sense project into scan28 (2단계).

- Reads  ../../sense_pcb_kicad/esp32_c3_mini_1_module.kicad_pro and .kicad_pcb (read only).
- Writes scan28.kicad_pro (merged) and, with --new-pcb, a new empty scan28.kicad_pcb
  whose header (layers, stackup, mask, plot settings) is the sense board's.

Net classes are scan28's own (sense's are for its nets), with widths taken from the
pre-defined sizes and checked against JLCPCB 1-2 layer capabilities.
"""
import json
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent          # scan28/
SENSE = HERE.parent / "sense_pcb_kicad"
SENSE_PRO = SENSE / "esp32_c3_mini_1_module.kicad_pro"
SENSE_PCB = SENSE / "esp32_c3_mini_1_module.kicad_pcb"
PRO = HERE / "scan28.kicad_pro"
PCB = HERE / "scan28.kicad_pcb"


def netclass(name, track, clearance, color, priority, via=(0.7, 0.3)):
    return {
        "bus_width": 12,
        "clearance": clearance,
        "diff_pair_gap": 0.25,
        "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.25,
        "line_style": 0,
        "microvia_diameter": 0.3,
        "microvia_drill": 0.1,
        "name": name,
        "pcb_color": color,
        "priority": priority,
        "schematic_color": color,
        "track_width": track,
        "tuning_profile": "",
        "via_diameter": via[0],
        "via_drill": via[1],
        "wire_width": 12 if name != "Default" else 6,
    }


# track / clearance in mm. All widths are in the pre-defined list (0.15 .. 1.0).
# TSSOP pad 0.40 mm on 0.65 mm pitch -> pad gap 0.25: clearance must stay <= 0.25 and a
# track entering a pad leaves 0.45 - w/2 to the next pad, so power is 0.4 (gap 0.25).
# Classes follow the scan28 schematic's signal groups (lower priority number wins).
NET_CLASSES = [
    netclass("Default", 0.25, 0.2, "rgba(0, 0, 0, 0.000)", 2147483647),  # cell mux internals
    netclass("power_50", 0.4, 0.2, "rgb(220, 0, 0)", 1),      # VCC 5 V
    netclass("power_33", 0.4, 0.2, "rgb(255, 120, 0)", 2),    # +3V3 (J1, U1/U2/U4)
    netclass("GND", 0.4, 0.2, "rgb(132, 132, 132)", 3),
    netclass("CLK", 0.25, 0.2, "rgb(230, 180, 0)", 4),        # SCLK_3V3 -> SCLK_5V -> SCLK1..5
    netclass("CTRL", 0.3, 0.2, "rgb(160, 0, 220)", 5),        # 14/28-load broadcast from U3
    netclass("DUT", 0.3, 0.2, "rgb(255, 0, 160)", 6),         # DUT socket pins + TP
    netclass("CHAIN", 0.25, 0.2, "rgb(0, 170, 0)", 7),        # scan / config serial chains
    netclass("CFG", 0.25, 0.2, "rgb(0, 160, 170)", 8),        # 595 outputs -> cell selects
    netclass("HOST_3V3", 0.25, 0.2, "rgb(0, 110, 255)", 9),   # J1 3.3 V host side
]
NET_PATTERNS = [
    ("power_50", "VCC"),
    ("power_33", "+3V3"),
    ("GND", "GND"),
    ("CLK", "/SCLK*"),
    ("CTRL", "CAPTURE"),
    ("CTRL", "UPDATE"),
    ("CTRL", "GPIO"),
    ("CTRL", "CFG_LATCH"),
    ("CTRL", "CFG_OE_N"),
    ("DUT", "/DUT*"),
    ("CHAIN", "/MOSI"),
    ("CHAIN", "/MISO"),
    ("CHAIN", "/SCAN_OUT"),
    ("CHAIN", "/CFG_OUT"),
    ("CHAIN", "/CFG_P*"),
    ("CHAIN", "/IC_Q*"),
    ("CHAIN", "/OC_Q*"),
    ("CHAIN", "/cells*/IC_A"),
    ("CHAIN", "/cells*/OC_A"),
    ("CFG", "/cells*/OUT_EN_*"),
    ("CFG", "/cells*/DATA_EN_*"),
    ("CFG", "/cells*/VDD_EN_*"),
    ("CFG", "/cells*/BYPASS_EN_*"),
    ("HOST_3V3", "/*_3V3"),
]
# Per-net colours for the main nets (PCB net colour mode / ratsnest).
NET_COLORS = {
    "VCC": "rgb(220, 0, 0)",
    "+3V3": "rgb(255, 120, 0)",
    "GND": "rgb(132, 132, 132)",
    "/SCLK_3V3": "rgb(255, 230, 120)",
    "/SCLK_5V": "rgb(255, 200, 0)",
    "/SCLK1": "rgb(255, 215, 0)",
    "/SCLK2": "rgb(235, 175, 0)",
    "/SCLK3": "rgb(215, 140, 0)",
    "/SCLK4": "rgb(255, 235, 60)",
    "/SCLK5": "rgb(195, 160, 30)",
    "CAPTURE": "rgb(170, 60, 255)",
    "UPDATE": "rgb(120, 0, 200)",
    "GPIO": "rgb(210, 110, 255)",
    "CFG_LATCH": "rgb(90, 40, 180)",
    "CFG_OE_N": "rgb(200, 150, 255)",
    "/MOSI": "rgb(0, 200, 80)",
    "/MISO": "rgb(0, 130, 60)",
    "/SCAN_OUT": "rgb(100, 210, 0)",
    "/CFG_OUT": "rgb(0, 180, 140)",
}

SCH_KEYS_FROM_SENSE = [
    "drawing", "connection_grid_size", "net_format_name", "space_save_all_events",
    "spice_current_sheet_as_root", "spice_external_command", "spice_model_current_sheet_as_root",
    "spice_save_all_currents", "spice_save_all_dissipations", "spice_save_all_voltages",
    "subpart_first_id", "subpart_id_separator", "reuse_designators", "annotation",
]


def merge_pro():
    sense = json.loads(SENSE_PRO.read_text(encoding="utf-8"))
    pro = json.loads(PRO.read_text(encoding="utf-8"))

    pro["board"]["design_settings"] = json.loads(json.dumps(sense["board"]["design_settings"]))
    pro["board"]["design_settings"]["drc_exclusions"] = []
    pro["erc"]["rule_severities"] = sense["erc"]["rule_severities"]
    pro["erc"]["pin_map"] = sense["erc"]["pin_map"]
    for k in SCH_KEYS_FROM_SENSE:
        if k in sense["schematic"]:
            pro["schematic"][k] = sense["schematic"][k]

    ns = pro["net_settings"]
    ns["classes"] = NET_CLASSES
    ns["netclass_patterns"] = [{"netclass": c, "pattern": p} for c, p in NET_PATTERNS]
    ns["netclass_assignments"] = {}
    ns["net_colors"] = NET_COLORS

    PRO.write_text(json.dumps(pro, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", PRO)


def block(text, head):
    """Return the balanced s-expression starting at the first line '\t(head'."""
    i = text.index("\n\t(" + head) + 1
    depth = 0
    for j in range(i, len(text)):
        c = text[j]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
    raise ValueError(head)


def new_pcb():
    s = SENSE_PCB.read_text(encoding="utf-8")
    head = s[: s.index("\n\t(general")]                 # (kicad_pcb (version) (generator ...)
    general = block(s, "general")
    layers = block(s, "layers")
    setup = block(s, "setup")
    setup = setup.replace('(outputdirectory "mfr_1111/")', '(outputdirectory "mfr/")')
    setup = re.sub(r"\(aux_axis_origin [^)]*\)", "(aux_axis_origin 0 0)", setup)
    setup = re.sub(r"\(grid_origin [^)]*\)", "(grid_origin 0 0)", setup)
    title = ('\t(title_block\n\t\t(title "28-pin scan tester")\n\t\t(rev "0.9.1")\n\t)')
    body = "\n".join([head, general, '\t(paper "A4")', title, layers, setup,
                      "\t(embedded_fonts no)"])
    body = body.rstrip() + "\n)\n"
    PCB.write_text(body, encoding="utf-8")
    print("wrote", PCB)


if __name__ == "__main__":
    merge_pro()
    if "--new-pcb" in sys.argv:
        new_pcb()
