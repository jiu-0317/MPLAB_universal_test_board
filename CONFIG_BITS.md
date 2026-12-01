# Config bits (one 74HC595 per pair of cells, chained pair1 -> pair14)

Pair p = cells 2p-1 (A) and 2p (B). Its 595 holds 8 bits:

| 595 | QA | QB | QC | QD | QE | QF | QG | QH |
|---|---|---|---|---|---|---|---|---|
| bit | A OUT_EN | A DATA_EN | A VDD_EN | A BYPASS_EN | B OUT_EN | B DATA_EN | B VDD_EN | B BYPASS_EN |

Send 112 bits on MOSI/SCLK, pulse CFG_LATCH, then drive CFG_OE_N low.
The first bit shifted in ends at QH of pair14, so send pair14 first (QH..QA = cell28 BYPASS, VDD, DATA, OUT, then cell27 BYPASS, VDD, DATA, OUT), pair1 last (QA = cell1 OUT_EN is the very last bit).

| signal | 0 | 1 |
|---|---|---|
| OUT_EN | release the pin (drive buffer Hi-Z), DUT output is read | drive the pin (CAPTURE reads back the driven value) |
| DATA_EN | DUT = VDD mux | DUT = BYPASS mux |
| VDD_EN | VDD mux = 0 (GND) | VDD mux = 1 (VCC) |
| BYPASS_EN | BYPASS mux = UC (scan data) | BYPASS mux = GPIO |
