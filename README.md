# scan28 — 28핀 스캔셀 범용 TTL 테스터 (KiCad 10, 회로도 v0.9)

## 지금 쓰는 파일
| 파일 | 내용 |
|---|---|
| `scan28.kicad_pro` / `scan28.kicad_sch` | KiCad 프로젝트, 루트 시트 (인터페이스, SCLK 분배 74AHCT541, 2셀 묶음 시트 14개) |
| `pair.kicad_sch` | 2셀 묶음 시트 (14번 재사용, cells1_2 ~ cells27_28) |
| `scan28.kicad_sym`, `sym-lib-table` | 프로젝트 심볼 라이브러리 |
| `scan28.pdf` | 회로도 PDF |
| `scan28_BOM_LCSC.csv` | 부품 목록 (LCSC) |
| `CONFIG_BITS.md` | 설정 체인 112비트 순서 |
| `HOWTO_풀다운_직접하기.md` | 회로도 직접 고치는 방법 |
| `gen_cell28.py` | 회로도 생성기 (다시 만들면 손으로 고친 내용이 덮어써짐 — 주의) |
| `verify_cell28.py` | 넷리스트 연결 검사 |
| `sim/` | 로직 시뮬레이션 (`sim28.py`, `tb28.py`, 결과 `SIM_REPORT.md`, 넷리스트, ERC 보고서) |
| `sim/tsim28.py`, `sim/tb_timing.py` | 타이밍 시뮬레이션 (데이터시트 지연, setup/hold). 결과 `sim/TIMING_REPORT.md` |

## 검사 순서 (PowerShell, 이 폴더에서)
```
& "$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\kicad-cli.exe" sch export netlist scan28.kicad_sch -o sim\scan28.net
python verify_cell28.py sim\scan28.net
cd sim; python tb28.py scan28.net .
```

## `_old/` — 지난 버전 (참고용, 안 써도 됨)
| 폴더 | 내용 |
|---|---|
| `v04_flat` | 평면 구조 (시트 여러 종류) |
| `v05_no_shifter` | 셀 시트 구조, 레벨 시프터 제거 |
| `v06_tmux` | TMUX 버전 |
| `v07_single_cell` | 셀 1개 = 시트 1개 (2셀 묶음 전) |
| `v08_two_buffers` | 2셀 묶음 + 읽기 버퍼(1G125) 있던 버전 |
| `v08_single_sclk` | v0.8 최종: SCLK 하나가 70개 입력 구동 (SCLK 분배 버퍼 넣기 전) |
| `kicad_history/` | KiCad 로컬 히스토리 백업 (날짜_시각) |
