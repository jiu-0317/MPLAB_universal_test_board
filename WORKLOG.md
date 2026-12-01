# scan28 PCB 재설계 작업 기록 / 인계 문서

> **이 문서는 작업을 진행하면서 계속 수정해 가는 문서입니다.**
> 단계가 끝나거나 결정이 바뀔 때마다 해당 절과 맨 아래 "변경 이력"을 갱신하세요.
> 다른 세션에서 이어서 작업할 때는 이 문서를 먼저 읽고 시작합니다.

최종 갱신: 2026-11-30

---

## 1. 목표와 절대 규칙

- **목표:** `D:\jiu\kicad\scan28` 프로젝트(28핀 scan tester, rev 0.9.1)를 완성한다.
  - 회로도는 유지하고, **PCB는 처음부터 다시 만든다.**
  - 회로도 검증, 레이아웃, 라우팅은 KiCAD-MCP-Server(MCP)를 사용한다.
- **설정 기준:** 모든 PCB/회로도/환경 설정은 `D:\jiu\kicad\sense_pcb_kicad` 프로젝트를 따른다.
- **절대 규칙:** `sense_pcb_kicad`는 **읽기만** 한다. 절대 수정하지 않는다. 수정 대상은 scan28뿐이다.
  - `.claude/settings.json`에 sense 폴더 Edit/Write deny 규칙이 있다.
  - 사용자가 KiCad에서 sense를 직접 열고 저장하는 일이 있으므로, sense 파일 해시가 바뀌는 것은 정상이다.
- **현재 보류 조건 (2026-11-30):** Jetson 연결 커넥터(J1)가 바뀔 수 있어 회로도가 약간 수정될 예정이다.
  **사용자가 회로도 확정을 알려 주기 전까지 프로젝트 파일(회로도/PCB/pro)은 수정하지 않는다.** 계획만 다듬는다.

## 2. 환경

| 항목 | 값 |
|---|---|
| KiCad | **10.0.8** at `D:\kicad\10.0` (주의: `D:\kicad` 루트는 9.0.6 — 쓰지 말 것) |
| 파일 포맷 | KiCad 10 (version 20260206). PCB에 최상위 net 선언 없음 |
| MCP 서버 | `D:\jiu\kicad\KiCAD-MCP-Server` v2.9.0, 설정 `D:\jiu\kicad\.mcp.json`, 도구는 `mcp__kicad__*` (ToolSearch로 로드) |
| MCP 백엔드 | SWIG(파일 기반). IPC는 연결 안 됨 → 보드 수정 후 KiCad에서 다시 열어야 보임 |
| Python | `D:\kicad\10.0\bin\python.exe` (pcbnew 포함) |
| Freerouting | 2.6.0, `C:\Users\mpl\.kicad-mcp\freerouting.jar` (SHA256 a2929fe3…5729), Java 25 필요 |
| JDK | `C:\Program Files\Java\jdk-25.0.5.0.3` (`.mcp.json`의 JAVA_HOME) |
| Git | `D:\jiu\kicad` 저장소, 브랜치 master, push 안 함. `.gitignore`가 KiCAD-MCP-Server/, sense_pcb_kicad/, 백업, lck 등 제외 |

## 3. 진행 단계와 상태

| 단계 | 내용 | 상태 |
|---|---|---|
| 0 | 환경 준비 (MCP 연결, Freerouting 2.6.0 + JDK 25, git 기준점) | ✅ 완료 (커밋 ec2884e, d0f12d4) |
| 1 | 회로도 검증 | ✅ 완료 — `VERIFY_SCH.md` (ERC 0, verify_cell28 오류 0) |
| 2 | sense 설정 반영, 넷클래스, 빈 PCB 생성 | ✅ 완료 (커밋 719ecf3, 4b67746) |
| — | 레이아웃/라우팅 계획 수립 | ✅ 계획 완료 (아래 6절). **회로도 확정 대기** |
| 3 | PCB 제작 (배치, 라우팅, pour, DRC) | ⏸ 대기 — J1 커넥터 확정 후 |
| 4 | 제작 출력 (거버, 드릴, BOM, CPL — JLCPCB) | 미착수 |

git 커밋 (master): `ec2884e` 기준점 → `d0f12d4` 검증 보고서 + JAVA_HOME → `719ecf3` sense 설정 + 빈 PCB → `4b67746` 넷클래스/넷 색상.
2026-11-30 현재 `scan28/scan28.kicad_pro`에 커밋되지 않은 변경이 있음(KiCad에서 연 것으로 추정 — 다음 세션에서 diff 확인).

## 4. 회로도 요약 (1단계 결과)

자세한 내용은 `VERIFY_SCH.md`. 핵심만:

- 구성: 루트 `scan28.kicad_sch` + `pair.kicad_sch` ×14 (시트 이름 `cells1_2` … `cells27_28`). 셀 28, IC 201, 부품 587, 넷 476.
- 핀 세트(pair) 1개 = 부품 38개: 74LVC1G157 ×8 (SOT-23-6), 74LVC1G126 ×2 (SOT-23-5), 74HC74 ×3 (TSSOP-14), 74HC595 ×1 (TSSOP-16), 100nF ×14, 10k ×8, 100k ×2 (모두 0603).
- 루트 부품: J1 1x16 핀헤더(Jetson, 3.3V), J2 DIP-28 소켓(300mil), U1/U2 74HC14, U4 74LVC125 (3.3V 쪽), U3 74AHCT540, U5 74AHCT541, TP1–28 (Keystone 5010, 패드 2.8 / 드릴 1.6), 10k ×14, 100nF ×5, C1 10µF(1206).
- J1 핀: 1 VCC, 2–3 GND, 4 MOSI, 5 MISO, 6 SCLK, 7 UPDATE, 8 CAPTURE, 9 GND, 10 GPIO, 11 CFG_LATCH, 12 CFG_OE_N, 13 SCAN_OUT, 14 CFG_OUT, 15 +3V3, 16 VCC. **(변경 예정)**
- J2: 핀 n = /DUTn. 핀 1–14 왼쪽 줄(위→아래), 15–28 오른쪽 줄(아래→위).
- 핀 세트 n은 /DUT(2n-1), /DUT(2n)에 연결되고 각 DUT 넷에 TP 1개.
- 직렬 체인 (모두 pair n → pair n+1만 연결):
  - 설정 체인: MOSI → U107(SER) → /CFG_P1 → U307 → … → U2707 → CFG_OUT
  - 스캔 체인: /IC_Qn (74HC74), /OC_Qn
- 브로드캐스트 (U3 74AHCT540 출력):
  - CAPTURE → 74LVC1G157 S 입력 28개
  - GPIO → 74LVC1G157 입력 28개
  - **UPDATE → 74HC74 클록 입력 28개 (클록!)**
  - CFG_LATCH, CFG_OE_N → 74HC595 14개
- SCLK 분배 (U5 74AHCT541): SCLK1 = pair 1–3, SCLK2 = 4–6, SCLK3 = 7–9, SCLK4 = 10–12, SCLK5 = 13–14 (pair당 부하 5개, 클록).

## 5. 결정된 설정 (2단계)

- `scan28/pcb/apply_sense_settings.py`로 재현 가능. sense를 읽기만 하고 scan28 파일을 쓴다.
  - `python apply_sense_settings.py` → `scan28.kicad_pro` 병합
  - `--new-pcb` → 빈 `scan28.kicad_pcb` 새로 생성 (**주의: 기존 PCB를 덮어씀**)
- sense에서 가져온 것: board.design_settings 전체(drc_exclusions는 비움), ERC severities/pin_map, 회로도 drawing/annotation 등 설정, PCB 헤더(층, 스택업, 마스크, plot 설정).
- 보드: 2층, 1.6mm FR4, HAL 무연. 규칙: 최소 클리어런스 0.15, 최소 트랙 0.15, 최소 비아 0.45, 최소 홀 0.2, 홀 간격 0.2, 동박-가장자리 0.5.
- GND pour (sense 값): 양면, 클리어런스 0.4, 최소 두께 0.2, 열 연결 0.3/0.3.
- aux origin은 기판 왼쪽 아래 (외곽을 그린 뒤 설정), 출력 폴더 `mfr/`.
- Pre-defined sizes: 트랙 0.15 / 0.25 / 0.3 / 0.4 / 0.5 / 0.75 / 1.0 mm, 비아 0.7/0.3.
- JLCPCB 1–2층 능력 기준으로 확인 (트랙/간격 0.10, 비아 홀 ≥0.2 권장, 링 0.18, SMD 패드 간 0.15 등).
- TSSOP 패드 0.4mm / 피치 0.65 → 패드 간격 0.25. 그래서 클리어런스 ≤ 0.25, 전원 트랙은 0.4mm.

### 넷클래스 (회로도/PCB 공용, `.kicad_pro`의 net_settings)
모두 비아 0.7/0.3, 클리어런스 0.2. 우선순위 숫자가 작을수록 우선.

| 클래스 | 트랙 | 색 | 패턴 |
|---|---|---|---|
| power_50 | 0.4 | 빨강 | `VCC` |
| power_33 | 0.4 | 주황 | `+3V3` |
| GND | 0.4 | 회색 | `GND` |
| CLK | 0.25 | 노랑 | `/SCLK*` |
| CTRL | 0.3 | 보라 | CAPTURE, UPDATE, GPIO, CFG_LATCH, CFG_OE_N |
| DUT | 0.3 | 분홍 | `/DUT*` |
| CHAIN | 0.25 | 초록 | /MOSI, /MISO, /SCAN_OUT, /CFG_OUT, /CFG_P*, /IC_Q*, /OC_Q*, /cells*/IC_A, /cells*/OC_A |
| CFG | 0.25 | 청록 | /cells*/OUT_EN_*, DATA_EN_*, VDD_EN_*, BYPASS_EN_* |
| HOST_3V3 | 0.25 | 파랑 | `/*_3V3` |
| Default | 0.25 | — | 나머지 (셀 내부 mux) |

넷별 색상 19개 지정 (VCC, +3V3, GND, SCLK 계열, CTRL 5개, MOSI/MISO/SCAN_OUT/CFG_OUT). 382개 이름 있는 넷의 실제 클래스 확인 완료.
**커넥터 변경으로 넷 이름이 바뀌면 패턴을 다시 확인할 것** (특히 HOST_3V3, CTRL).

## 6. 레이아웃·라우팅 계획 (확정 전, 진행하며 수정)

참고 자료: Altium PCB design & review checklist, Hans Rosenberg "Electronic Product Development Checklist" v5, embedded-systems-design PCB checklist, JLCPCB 블로그(kicad-mcp + Claude Code).

### 6.1 배치 (A안 추천 — 사용자 선택 대기)
```
 ┌──────── 상단: J1 + 호스트 블록 (U1 U2 U4, 3V3) │ U3 U5 (5V 버퍼) ────────┐
 │ [M3]                                                              [M3] │
 │ 버스║ pair1  (1,2)   TP1 TP2   ┌─J2─┐  TP28 TP27  pair14 (27,28) ║버스 │
 │ 버스║ pair2  (3,4)   TP3 TP4   │1 28│  …          pair13         ║버스 │
 │  ⋮  ║  ⋮                       │⋮  ⋮│             ⋮              ║  ⋮  │
 │ 버스║ pair7 (13,14)  TP13 TP14 │14 15│ TP15 TP16  pair8  (15,16) ║버스 │
 │ [M3]   └────── 체인 / SCLK3가 아래쪽에서 좌우를 건넘 ──────┘      [M3] │
 └────────────────────────────────────────────────────────────────────────┘
```
- **J2(DUT 소켓)는 기판 중앙.** 이유: J2 핀 순서와 배치가 1:1, 좌우 대칭이라 DUT 배선 길이가 고르고 교차가 없다.
  - 사용자가 소켓 접근성(꽂고 빼기, 위에 Jetson/케이스가 겹치는지)을 알려 주면 가장자리 배치도 검토한다. 가장자리면 배선이 부채꼴로 길어지고 교차가 생긴다.
- 왼쪽 열 pair 1–7 (위→아래), 오른쪽 열 pair 8–14 (아래→위) → U자. 체인은 모두 이웃끼리, 시작(MOSI)과 끝(SCAN_OUT/CFG_OUT)이 위쪽 J1 근처.
- TP1–28은 J2 양옆 두 줄, 각 J2 핀 옆. DUT 배선은 pair → TP → J2 한 줄로 (스텁 금지).
- pair 안쪽 정리: J2 쪽 = DUT 노드(1G157, 1G126), 바깥쪽 = 595, 74HC74, 체인/제어 입력.
- 각 열 바깥 가장자리에 부품 없는 T.Cu 버스 통로: CAPTURE, UPDATE, GPIO, CFG_LATCH, CFG_OE_N, SCLK, VCC 간선. U3/U5에서 좌우 두 갈래, 데이지 체인 + 짧은 가지 (별 모양 분기 금지).
- 호스트 블록(J1, U1, U2, U4, 3V3)은 위쪽 한 구석 독립 블록 → 커넥터가 바뀌어도 이 블록만 다시 함.
- 마운팅홀 M3 4개(모서리, 지름 약 6mm 동박 금지), 피두셜 3개(모서리). 둘 다 PCB에서만 추가해도 됨.
- **기판 크기는 레이아웃 후 결정** (사용자 결정). 예상:
  - 예전 pair 블록 54.3×27.9mm → 약 45×26mm로 줄일 수 있음.
  - A안 약 135×235mm, B안(한쪽 2열×4행) 약 220×150mm. 예전 보드 224×194mm.
  - pair 1개 시험 배치 후 실측으로 확정.

### 6.2 pair 1개 정밀 배치 → 13번 복제
1. pair 1 배치: IC마다 100nF를 VCC 핀 2mm 이내, 캡마다 GND 비아 따로. 부품 간격 ≥0.5mm.
2. pair 1 내부 배선은 손으로 (MCP `route_trace` / `route_pad_to_pad`). 비아 최소, IC 아래 비아 금지.
3. `copy_routing_pattern`으로 나머지 13개 복제 (오른쪽 열은 회전).

### 6.3 라우팅 순서
1. GND: 양면 pour (sense 값). **B.Cu는 거의 끊김 없는 GND로 유지**, B.Cu 배선은 10mm 이하 짧은 교차만. GND 패드마다 자기 비아.
2. 클록(SCLK1–5, UPDATE): 버스로 짧게, 데이지 체인, GND 위로, 다른 신호와 길게 나란히 금지.
3. 전원: J1 VCC → 1.0mm 간선 → 열 버스 0.75/0.5 → IC 진입 0.4. 전압 강하 확인.
4. pair 내부: 6.2에서 복제로 완료.
5. pair 사이: 체인(0.25) 이웃끼리, DUT(0.3)는 J2 쪽 통로.
6. 나머지만 Freerouting 2.6.0 → 결과 검토 후 정리.
7. 마무리: 45°, GND 스티칭 비아(가장자리·빈 영역), 동박 균형.

### 6.4 실크·검증·출력
- 실크: 보드명, rev, 날짜, 층 번호(1/2), J1 핀 이름, J2 핀 1과 번호, TP는 DUT 번호, IC 핀 1.
- 검증: DRC 0, 미연결 0, 회로도-PCB 동기화, **1:1 인쇄로 실물 부품 대 보기** (Keystone 5010, DIP 소켓, 새 J1).
- 출력: sense 출력 설정으로 거버, 드릴, BOM, CPL. J2(`in_bom = no`)와 TP를 BOM에 반영.

## 7. 미결 사항 (사용자 결정 필요)

| # | 항목 | 상태 |
|---|---|---|
| 1 | J1 Jetson 커넥터 변경 → 회로도 수정 | **대기 (최우선)** |
| 2 | 배치 A안 / B안 | A안 추천, 답변 대기 |
| 3 | DUT 소켓 위치: 중앙 vs 가장자리 (접근성, 위에 겹치는 것) | 질문함, 답변 대기 |
| 4 | 회로도 변경 시 같이 넣을 것 (제안): SCLK1–5·UPDATE 직렬 저항 22–33Ω (U5/U3 출력 옆), 10µF 벌크 캡 추가 (열마다 또는 pair 3–4개마다), GND 측정 핀 1–2개 | 제안함 |
| 5 | 실크 크기: sense(선 0.1 / 글자 0.7) vs JLC 권장(0.15 / 1.0) | 결정 필요 |
| 6 | BOM에 J2, TP 포함 | 4단계에서 처리 |

## 8. 다음 세션 시작 순서

1. 이 문서와 `VERIFY_SCH.md`를 읽는다.
2. `git status` / `git log`로 상태 확인 (커밋 안 된 `.kicad_pro` 변경 확인).
3. 사용자가 회로도를 수정했다면: 1단계 검증을 다시 실행 (ERC, `verify_cell28.py`, 넷리스트 검사) → `VERIFY_SCH.md` 갱신 → 넷클래스 패턴 재확인 (`apply_sense_settings.py`의 NET_PATTERNS).
4. 7절 미결 사항이 정해졌는지 확인한 뒤 3단계 시작: `sync_schematic_to_board` → pair 1개 시험 배치(크기 측정) → 기판 크기 확정 → 6절 순서대로.
5. 작업이 끝날 때마다 이 문서의 3절, 7절, 변경 이력을 갱신한다.

## 9. 파일 위치

| 파일 | 설명 |
|---|---|
| `scan28/WORKLOG.md` | 이 문서 (계속 갱신) |
| `scan28/VERIFY_SCH.md` | 1단계 회로도 검증 보고서 |
| `scan28/CONFIG_BITS.md` | 595 체인 비트 정의 |
| `scan28/pcb/apply_sense_settings.py` | sense 설정·넷클래스 반영 스크립트 |
| `scan28/pcb/*.py` (그 외) | 예전 PCB 스크립트 (참고용, 새 PCB에는 그대로 쓰지 않음) |
| `scan28/_old/scan28_v0.9.1_routed_2026-11-25.kicad_pcb` | 예전 라우팅 완료 보드 (224×194mm, M3 4개, 3열×5행 배치) |
| `scan28/scan28.kicad_pcb` | 새 빈 보드 (sense 헤더, 외곽 없음 — DRC invalid_outline 1건은 정상) |
| `scan28/gen_cell28.py`, `verify_cell28.py` | 회로도 생성/검증 스크립트 |
| `scan28/sim/` | 시뮬레이션 (sim28.py) |
| `.mcp.json`, `.claude/settings.json` | MCP 설정, sense 쓰기 금지 규칙 |

## 변경 이력

| 날짜 | 내용 |
|---|---|
| 2026-11-30 | 문서 작성. 0–2단계 완료, 레이아웃·라우팅 계획 수립, J1 커넥터 변경 대기로 파일 수정 보류 |
| 2026-12-01 | 사용자 요청으로 `pair.kicad_sch` 수정: 셀 내부 로컬 라벨 연결(OUT/DATA/VDD/BYPASS_EN_B, IC_A, OC_A)을 직접 그린 배선으로 바꿈. 넷마다 라벨 1개(cell A 쪽)만 남겨 넷 이름·넷클래스 유지. GPIO(cell A) 라벨을 아래로, UC_Q 라벨을 핀 끝으로 옮김. 넷리스트 nets 부분 수정 전과 동일, ERC 0. 글로벌 라벨(CAPTURE/GPIO/UPDATE ×2)과 계층 라벨 SCLK ×5는 그대로 |
