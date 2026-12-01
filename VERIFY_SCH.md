# scan28 회로도 검증 (1단계, 2026-11-30)

대상: `scan28.kicad_sch` + `pair.kicad_sch` (v0.9.1, TP1–TP28 추가본). 회로도는 수정하지 않음.
도구: KiCAD-MCP-Server (`run_erc`, `validate_schematic`, `list_floating_labels`, `find_orphaned_wires`),
kicad-cli 10.0.8 넷리스트 + `verify_cell28.py` + 넷리스트 검사 스크립트.

## 결과 요약
| 항목 | 결과 |
|---|---|
| ERC (KiCad 10.0.8) | 0 오류 / 0 경고 |
| 파일 구조 (`validate_schematic`, 두 시트) | 정상 |
| 끊긴 와이어 (두 시트) | 없음 |
| `verify_cell28.py` (셀 28개 연결) | 오류 0 — 셀 28, IC 201, 부품 587, 넷 476 |
| 이전 넷리스트(11/17) 대비 | TP1–28 추가(각 /DUTn에 1개)만 다름. 다른 부품·연결 변화 없음 |
| IC 전원핀 (201개) | 전부 정상. 3.3V: 74HC14 ×2, 74LVC125. 나머지는 VCC(5V) |
| 100nF 디커플링 | 시트마다 IC 수 = 캡 수 (루트 5/5, pair 14/14). 모두 VCC–GND 또는 3V3–GND |
| 쓰지 않는 입력 | 모두 GND 또는 레일에 묶임 (U2 남는 5게이트, U3 A7, U5 A5–A7, U4 4번째 버퍼: A=GND, OE=3V3) |
| 쓰지 않는 출력 | NC 표시됨 (74HC74 ~Q 84개, U2 출력 5, U3 Y7, U5 Y5–Y7, U4 Y4) |
| 드라이버 없는 입력 넷 | 없음 |
| 74HC595 체인 | MOSI → U107 → U307 → … → U2707 → CFG_OUT, pair1→pair14 순서. CONFIG_BITS.md와 일치 |
| 595 제어선 | SRCLK = SCLKn, RCLK = CFG_LATCH, OE = CFG_OE_N, SRCLR = VCC (14개 동일) |
| SCLK 분배 (U5 74AHCT541) | SCLK1–4: 입력 15개씩, SCLK5: 10개 |
| J2 DIP-28 | 핀 n = /DUTn (1–28), CCW 번호 = DIP 번호 |
| J1 1x16 | 1 VCC, 2–3 GND, 4 MOSI, 5 MISO, 6 SCLK, 7 UPDATE, 8 CAPTURE, 9 GND, 10 GPIO, 11 CFG_LATCH, 12 CFG_OE_N, 13 SCAN_OUT, 14 CFG_OUT, 15 +3V3, 16 VCC |
| 심볼 핀 ↔ footprint 패드 | 모든 조합 핀 번호 일치. 74LVC1G157(1=I1, 2=GND, 3=I0, 4=Y, 5=VCC, 6=S), 1G126(1=OE, 2=A, 3=GND, 4=Y, 5=VCC)은 SOT-23-6/-5 표준 배치와 같음 |
| footprint 라이브러리 | 12종 모두 KiCad 10 기본 라이브러리에 있음 |

## 참고 (오류 아님, PCB 단계에서 고려)
- `list_floating_labels`가 루트 시트 라벨 90개를 "떠 있음"으로 보고하지만, 시트 핀으로만 이어지는 라벨이라 생긴 오탐. 넷리스트에서 해당 넷은 모두 정상 연결.
- 74HC74/540/541/125는 74LS 심볼을 쓰고 Value만 HC/AHCT/LVC. 핀 배치는 같음.
- 팬아웃이 큰 넷: CAPTURE/GPIO/UPDATE는 각각 U3 출력 1개가 입력 28개를 구동하고, CFG_LATCH/CFG_OE_N은 입력 14개. 기판 전체를 도는 긴 배선이 되므로 배치할 때 U3를 셀 영역 중앙에 둘 것.
- TP1–28 (Keystone 5010, 패드 2.8 mm / 드릴 1.6 mm, 스루홀) 28개가 자리를 꽤 차지함.
- 마운팅홀 4개는 회로도에 없음 → PCB에서 직접 추가.
- J2(DIP 소켓)는 `in_bom = no`라 BOM에 없음. 제작 출력 단계에서 BOM/CPL을 다시 맞출 것.
- 5V 벌크 캡은 C1(10 µF) 하나뿐. 보드가 크므로 필요하면 PCB 단계 전에 추가할지 결정.
