"""KR260_검증보드_설계.md 의 그림 생성기. SVG를 만들고, render_png()가 Chrome headless로 PNG를 만든다.
실행: python make_figs.py   (이 폴더에 NN_name.svg / NN_name.png 생성)
"""
import os, subprocess, sys

OUT = os.path.dirname(os.path.abspath(__file__))
FONT = "'Malgun Gothic','맑은 고딕','Noto Sans KR',sans-serif"

C = dict(
    host=('#e8f0fe', '#3b6fd8'), scan=('#f1e8fd', '#7b4bc4'), mux=('#fff7d6', '#b8961a'),
    cfg=('#fdebd8', '#c8662a'), dut=('#e3f6e8', '#2e8b57'), pwr=('#fde2e2', '#c0392b'),
    kr=('#eef0f3', '#59606b'), note=('#ffffff', '#9aa0a6'), safe=('#e6f4f1', '#178a7a'),
    white=('#ffffff', '#555555'),
)
INK = '#222222'


class Fig:
    def __init__(self, w, h):
        self.w, self.h, self.b = w, h, []

    # ---------- primitives
    def text(self, x, y, s, size=14, anchor='start', weight='normal', color=INK, italic=False):
        s = s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        st = ' font-style="italic"' if italic else ''
        self.b.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                      f'font-weight="{weight}" fill="{color}"{st} dominant-baseline="middle">{s}</text>')

    def lines(self, x, y, items, size=14, anchor='middle', gap=None, weight='normal', color=INK):
        gap = gap or size * 1.3
        y0 = y - gap * (len(items) - 1) / 2
        for i, s in enumerate(items):
            w = weight if i == 0 else 'normal'
            self.text(x, y0 + i * gap, s, size if i == 0 else size - 2, anchor, w, color)

    def box(self, x, y, w, h, label=None, kind='white', size=14, r=6, dash=False, sw=1.6, bold_first=True):
        f, s = C[kind]
        d = ' stroke-dasharray="6 4"' if dash else ''
        self.b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" stroke="{s}" stroke-width="{sw}"{d}/>')
        if label:
            items = label if isinstance(label, (list, tuple)) else [label]
            self.lines(x + w / 2, y + h / 2, items, size, weight='bold' if bold_first else 'normal')
        return (x, y, w, h)

    def wire(self, pts, arrow=True, color='#333', sw=1.6, dash=False, start_arrow=False):
        p = ' '.join(f'{a},{b}' for a, b in pts)
        m = ' marker-end="url(#ar)"' if arrow else ''
        if start_arrow:
            m += ' marker-start="url(#ar)"'
        d = ' stroke-dasharray="5 4"' if dash else ''
        self.b.append(f'<polyline points="{p}" fill="none" stroke="{color}" stroke-width="{sw}"{d}{m}/>')

    def dot(self, x, y, r=3.5, color='#333'):
        self.b.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')

    def poly(self, pts, kind='mux', sw=1.6):
        f, s = C[kind]
        p = ' '.join(f'{a},{b}' for a, b in pts)
        self.b.append(f'<polygon points="{p}" fill="{f}" stroke="{s}" stroke-width="{sw}"/>')

    def raw(self, s):
        self.b.append(s)

    # ---------- components
    def mux(self, x, y, w=90, h=110, name='MUX', top='0', bot='1', sname='S'):
        """trapezoid. returns pin coords dict: in_top, in_bot, s, out"""
        self.poly([(x, y), (x + w, y + h * .2), (x + w, y + h * .8), (x, y + h)])
        it, ib = (x, y + h * .28), (x, y + h * .78)
        self.text(x + 8, it[1], top, 13, weight='bold')
        self.text(x + 8, ib[1], bot, 13, weight='bold')
        self.lines(x + w / 2 + 6, y + h / 2, name if isinstance(name, list) else [name], 12, weight='bold')
        return dict(in_top=it, in_bot=ib, s=(x + w / 2, y + h * .1), out=(x + w, y + h / 2))

    def ff(self, x, y, w=120, h=80, name='FF', clk='CLK', kind='scan'):
        self.box(x, y, w, h, None, kind)
        self.text(x + 8, y + 22, 'D', 13, weight='bold')
        self.text(x + w - 8, y + 22, 'Q', 13, anchor='end', weight='bold')
        # clock triangle
        cy = y + h - 20
        self.b.append(f'<polyline points="{x},{cy - 7} {x + 10},{cy} {x},{cy + 7}" fill="none" stroke="{C[kind][1]}" stroke-width="1.6"/>')
        self.text(x + 14, cy, clk, 12)
        self.lines(x + w / 2, y + h / 2 - 2, name if isinstance(name, list) else [name], 13, weight='bold')
        return dict(d=(x, y + 22), q=(x + w, y + 22), clk=(x, cy))

    def buf(self, x, y, w=70, h=70, kind='host'):
        f, s = C[kind]
        self.b.append(f'<polygon points="{x},{y - h / 2} {x},{y + h / 2} {x + w},{y}" fill="{f}" stroke="{s}" stroke-width="1.6"/>')
        return dict(a=(x, y), y=(x + w, y), oe=(x + w / 2, y - h / 4))

    def res(self, x, y, horiz=True, label=None, length=50):
        """zigzag resistor from (x,y)"""
        pts, n = [], 6
        if horiz:
            pts.append((x, y)); seg = length / (n + 2)
            pts.append((x + seg, y))
            for i in range(n):
                pts.append((x + seg * (i + 1.5), y + (-7 if i % 2 == 0 else 7)))
            pts.append((x + seg * (n + 1), y)); pts.append((x + length, y))
        else:
            pts.append((x, y)); seg = length / (n + 2)
            pts.append((x, y + seg))
            for i in range(n):
                pts.append((x + (-7 if i % 2 == 0 else 7), y + seg * (i + 1.5)))
            pts.append((x, y + seg * (n + 1))); pts.append((x, y + length))
        self.wire(pts, arrow=False)
        if label:
            if horiz:
                self.text(x + length / 2, y - 18, label, 12, 'middle')
            else:
                self.text(x + 14, y + length / 2, label, 12)

    def gnd(self, x, y):
        self.wire([(x, y), (x, y + 8)], arrow=False)
        for i, hw in enumerate((10, 6, 2)):
            self.wire([(x - hw, y + 8 + i * 4), (x + hw, y + 8 + i * 4)], arrow=False)

    def title(self, s, sub=None):
        self.text(20, 24, s, 17, weight='bold')
        if sub:
            self.text(20, 46, sub, 13, color='#555')

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
                f'font-family="{FONT}">'
                '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
                'orient="auto-start-reverse"><path d="M0,1 L10,5 L0,9 z" fill="#333"/></marker></defs>'
                f'<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>' + ''.join(self.b) + '</svg>')


FIGS = {}


def fig(name, w, h):
    def deco(fn):
        FIGS[name] = (w, h, fn)
        return fn
    return deco


# =====================================================================================  01 전체 구조
@fig('01_structure', 1180, 640)
def f01(g):
    g.title('현재 회로 전체 구조 (v0.9.1)', '호스트 인터페이스 → 공용 신호 → pair 시트 14개(셀 28개) → DUT 핀')
    y = 110
    g.box(20, y - 28, 110, 56, ['호스트', '3.3V 로직'], 'kr')
    g.box(160, y - 28, 60, 56, 'J1', 'host')
    g.box(250, y - 28, 170, 56, ['U1, U2', '74HC14 @3.3V'], 'host')
    g.box(450, y - 28, 180, 56, ['U3', '74AHCT540 @5V'], 'host')
    g.wire([(130, y), (160, y)]); g.wire([(220, y), (250, y)]); g.wire([(420, y), (450, y)])
    bx = 660
    g.wire([(630, y), (bx, y)], arrow=False)
    rows = [(78, 'MOSI', 'IC 체인 입력 + config 체인 입력 (공용)'), (118, 'SCLK_5V', None),
            (158, 'UPDATE / CAPTURE / GPIO', '28셀 공용'), (198, 'CFG_LATCH / CFG_OE_N', '74HC595 14개 공용')]
    g.wire([(bx, 78), (bx, 198)], arrow=False)
    for ry, nm, note in rows:
        g.wire([(bx, ry), (bx + 30, ry)])
        g.text(bx + 36, ry, nm, 14, weight='bold')
        if note:
            g.text(bx + 36 + (len(nm) * 8.6) + 14, ry, note, 12, color='#555')
    g.box(800, 102, 150, 32, 'U5 74AHCT541', 'host', 12)
    g.wire([(772, 118), (800, 118)])
    g.wire([(950, 118), (980, 118)]); g.text(986, 118, 'SCLK1 … SCLK5', 14, weight='bold')

    # pair boxes (stacked shadows)
    px, py, pw, ph = 250, 260, 640, 190
    for k in (2, 1):
        g.box(px + 10 * k, py - 10 * k, pw, ph, None, 'note', dash=True, sw=1.2)
    g.box(px, py, pw, ph, None, 'white')
    g.text(px + pw / 2, py + 22, 'pair 시트 ×14   (cells1_2 … cells27_28, pair p = 셀 2p-1, 2p)', 14, 'middle', 'bold')
    g.box(px + 20, py + 45, 140, 70, ['셀 A', 'DUT 2p-1'], 'scan')
    g.box(px + 175, py + 45, 140, 70, ['셀 B', 'DUT 2p'], 'scan')
    g.box(px + 330, py + 45, 140, 70, ['74HC595 ×1', '두 셀 설정 4+4비트'], 'cfg', 13)
    g.box(px + 485, py + 45, 140, 70, ['74HC74 ×1', '두 셀 OC FF'], 'scan', 13)
    g.text(px + 340, py + 140, '셀마다: IC FF · UC FF · MUX 3개 · 구동버퍼', 12, color='#444')
    g.text(px + 340, py + 160, '            · CAPTURE MUX', 12, color='#444')
    ins = [(py + 50, 'SI (MOSI)'), (py + 95, 'PO'), (py + 140, 'CFG_IN (MOSI)')]
    for iy, nm in ins:
        g.wire([(px - 140, iy), (px, iy)]); g.text(px - 145, iy, nm, 13, 'end', 'bold')
    outs = [(py + 50, 'SO'), (py + 95, 'OC'), (py + 140, 'CFG_OUT')]
    for oy, nm in outs:
        g.wire([(px + pw, oy), (px + pw + 60, oy)]); g.text(px + pw + 66, oy, f'{nm}  → 다음 pair …', 13, weight='bold')

    # DUT
    for cx, lab in ((px + 90, 'DUT_A'), (px + 245, 'DUT_B')):
        g.wire([(cx, py + 115), (cx, 505)])
        g.text(cx + 6, 480, lab, 12, weight='bold')
    g.box(px - 10, 505, 400, 46, ['/DUT1 … /DUT28', 'J2 DIP-28 소켓 · TP1–28 · 100k 풀다운'], 'dut', 13)

    # last pair outputs
    yb = 600
    g.text(20, yb - 26, '마지막 pair(14) 출력', 13, weight='bold', color='#555')
    g.box(20, yb - 14, 330, 30, 'SO → SCAN_OUT · OC → MISO · CFG_OUT → CFG_OUT', 'scan', 12, bold_first=False)
    g.box(390, yb - 14, 170, 30, 'U4 74LVC125 @3.3V', 'host', 12)
    g.box(600, yb - 14, 60, 30, 'J1', 'host', 12)
    g.box(700, yb - 14, 90, 30, '호스트', 'kr', 12)
    g.wire([(350, yb), (390, yb)]); g.wire([(560, yb), (600, yb)]); g.wire([(660, yb), (700, yb)])


# =====================================================================================  02 쓰기 경로
@fig('02_write_path', 1250, 470)
def f02(g):
    g.title('셀 쓰기 경로 (셀 A, pair 1 실제 부품)', 'MOSI → IC FF → UC FF → BYPASS MUX → DATA MUX → 구동버퍼 → /DUT1')
    ic = g.ff(90, 140, name=['U101A', 'IC FF'], clk='SCLK1')
    g.wire([(50, 162), ic['d']]); g.text(46, 162, 'MOSI', 13, 'end', 'bold')
    uc = g.ff(320, 140, name=['U101B', 'UC FF'], clk='UPDATE')
    g.wire([ic['q'], uc['d']]); g.text(240, 150, 'IC_A', 12, 'middle', 'bold')
    g.dot(275, 162)
    g.wire([(275, 162), (275, 90), (320, 90)])
    g.text(326, 90, '→ U201A D  (셀 B의 IC FF = 체인 다음 칸)', 12, color='#555')
    vdd = g.mux(600, 100, name=['U108', 'VDD'], top='0', bot='1')
    g.wire([(540, vdd['in_top'][1]), vdd['in_top']]); g.text(534, vdd['in_top'][1], 'GND (0)', 12, 'end')
    g.wire([(540, vdd['in_bot'][1]), vdd['in_bot']]); g.text(534, vdd['in_bot'][1], 'VCC (1)', 12, 'end')
    g.wire([(vdd['s'][0], 75), vdd['s']]); g.text(vdd['s'][0], 64, 'VDD_EN_A', 12, 'middle', 'bold', C['cfg'][1])
    byp = g.mux(600, 255, name=['U104', 'BYPASS'], top='0', bot='1')
    g.wire([uc['q'], (470, uc['q'][1]), (470, byp['in_top'][1]), byp['in_top']]); g.text(478, 225, 'UC_Q_A', 12, 'start', 'bold')
    g.wire([(540, byp['in_bot'][1]), byp['in_bot']]); g.text(534, byp['in_bot'][1], 'GPIO', 13, 'end', 'bold')
    g.wire([(byp['s'][0], 232), byp['s']]); g.text(byp['s'][0] + 6, 228, 'BYPASS_EN_A', 12, 'start', 'bold', C['cfg'][1])
    dat = g.mux(830, 200, name=['U109', 'DATA'], top='0', bot='1')
    g.wire([vdd['out'], (760, vdd['out'][1]), (760, dat['in_top'][1]), dat['in_top']]); g.text(735, vdd['out'][1] - 12, 'VDD_OUT_A', 12, 'middle', 'bold')
    g.wire([byp['out'], (760, byp['out'][1]), (760, dat['in_bot'][1]), dat['in_bot']]); g.text(735, byp['out'][1] + 14, 'BYP_OUT_A', 12, 'middle', 'bold')
    g.wire([(dat['s'][0], 170), dat['s']]); g.text(dat['s'][0], 160, 'DATA_EN_A', 12, 'middle', 'bold', C['cfg'][1])
    b = g.buf(975, dat['out'][1], kind='dut')
    g.wire([dat['out'], b['a']])
    g.text(1010, dat['out'][1] + 48, 'U106 74LVC1G126', 12, 'middle', 'bold')
    g.wire([(b['oe'][0], 170), b['oe']]); g.text(b['oe'][0], 160, 'OUT_EN_A', 12, 'middle', 'bold', C['cfg'][1])
    g.wire([b['y'], (1075, b['y'][1])])
    g.box(1075, b['y'][1] - 44, 160, 88, ['/DUT1', 'J2 핀1 · TP1', 'R106 100k↓', 'CAPTURE MUX I1'], 'dut', 13)
    g.box(20, 400, 1210, 50, None, 'note', sw=1)
    g.text(36, 415, '주황색 = 설정 4비트 (U107 74HC595 QA=OUT_EN, QB=DATA_EN, QC=VDD_EN, QD=BYPASS_EN).  MUX: S=0 → 0 입력, S=1 → 1 입력', 12)
    g.text(36, 436, 'OUT_EN=0 → Hi-Z(핀 놓아줌) · DATA_EN=0 → 고정 0/1(VDD_EN) · DATA_EN=1, BYPASS_EN=0 → 스캔 패턴(UPDATE↑ 때 갱신) · BYPASS_EN=1 → GPIO 실시간', 12)


# =====================================================================================  03 읽기 경로
@fig('03_read_path', 1100, 330)
def f03(g):
    g.title('셀 읽기 경로 (셀 A)', 'DUT 핀이 CAPTURE MUX 입력에 직접 연결 (읽기 버퍼 없음)')
    m = g.mux(420, 100, name=['U103', 'CAPTURE'], top='1', bot='0')
    g.wire([(150, m['in_top'][1]), m['in_top']])
    g.box(30, m['in_top'][1] - 22, 120, 44, '/DUT1', 'dut')
    g.dot(210, m['in_top'][1]); g.res(210, m['in_top'][1], horiz=False, label='R106 100k', length=34)
    g.gnd(210, m['in_top'][1] + 34)
    g.wire([(330, m['in_bot'][1]), m['in_bot']])
    g.text(325, m['in_bot'][1], '앞 셀 OC', 13, 'end', 'bold')
    g.text(325, m['in_bot'][1] + 20, '(셀1: GND, 셀2: OC_A, 셀3: /OC_Q2 …)', 11, 'end', color='#555')
    g.wire([(m['s'][0], 70), m['s']]); g.text(m['s'][0], 60, 'CAPTURE', 12, 'middle', 'bold', C['host'][1])
    oc = g.ff(620, m['out'][1] - 22, name=['U102A', 'OC FF'], clk='SCLK1')
    g.wire([m['out'], oc['d']]); g.text(565, m['out'][1] - 12, 'CAP_OUT_A', 12, 'middle', 'bold')
    g.wire([oc['q'], (900, oc['q'][1])]); g.text(820, oc['q'][1] - 12, 'OC_A', 12, 'middle', 'bold')
    g.text(906, oc['q'][1], '다음 셀 CAPTURE MUX 0', 13, weight='bold')
    g.box(620, 225, 460, 70, None, 'note', sw=1)
    g.text(636, 245, 'CAPTURE=1 + SCLK↑ : OC FF ← 자기 DUT 핀 (28핀 동시 스냅샷)', 12)
    g.text(636, 270, 'CAPTURE=0 + SCLK↑ : OC FF ← 앞 셀 OC (MISO 쪽으로 한 칸 시프트)', 12)


def chain(g, y, items, kinds, start, end, wbox=118):
    x = 20
    g.text(x, y, start, 14, weight='bold'); x += len(start) * 9 + 12
    first = True
    for it, k in zip(items, kinds):
        if it == '…':
            g.wire([(x, y), (x + 26, y)]); g.text(x + 34, y, '…', 18, weight='bold'); x += 60
            continue
        g.wire([(x, y), (x + 26, y)]); x += 26
        g.box(x, y - 26, wbox, 52, it, k, 12)
        x += wbox
    g.wire([(x, y), (x + 26, y)])
    g.text(x + 32, y, end, 14, weight='bold')


# =====================================================================================  04 IC 체인
@fig('04_ic_chain', 1240, 210)
def f04(g):
    g.title('IC 체인 (스캔 입력) 순서', 'SCLK↑ 마다 한 칸 이동 — 28클록 뒤 처음 보낸 비트가 셀 28에 도착')
    chain(g, 120, [['U101A', '셀 1 IC'], ['U201A', '셀 2 IC'], ['U301A', '셀 3 IC'], ['U401A', '셀 4 IC'], '…', ['U2701A', '셀 27 IC'], ['U2801A', '셀 28 IC']],
          ['scan'] * 7, 'MOSI', 'SCAN_OUT', 125)
    g.text(310, 160, '/IC_Q2 (pair 1 SO → pair 2 SI)', 11, 'middle', color='#555')
    g.text(20, 190, '패턴은 셀 28 값부터 보내고 셀 1 값을 마지막에.  각 IC FF 출력은 같은 셀의 UC FF로도 감 (UPDATE↑ 때 복사).', 12, color='#333')


# =====================================================================================  05 OC 체인
@fig('05_oc_chain', 1240, 220)
def f05(g):
    g.title('OC 체인 (스캔 출력) 순서', 'CAPTURE MUX와 OC FF가 번갈아 이어짐 — 끝이 MISO')
    items = [['U103', '셀1 MUX'], ['U102A', '셀1 OC'], ['U203', '셀2 MUX'], ['U102B', '셀2 OC'], ['U303', '셀3 MUX'], '…', ['U2803', '셀28 MUX'], ['U2702B', '셀28 OC']]
    kinds = ['mux', 'scan', 'mux', 'scan', 'mux', None, 'mux', 'scan']
    chain(g, 120, items, kinds, 'GND', 'MISO', 104)
    g.text(20, 185, '캡처 직후 MISO = 셀 28 값.  이후 SCLK↑ 마다 셀 27, 26 … 1 순서로 나옴 (셀 1 자리는 GND=0으로 채워짐).', 12)


# =====================================================================================  06 595 내부
@fig('06_595_inside', 1120, 330)
def f06(g):
    g.title('74HC595 안의 두 레지스터', '시프트 레지스터(SRCLK) → 출력 레지스터(RCLK) → /OE 게이트 → QA..QH')

    def reg(x, y, lab, kind):
        g.box(x, y, 320, 80, None, kind)
        g.text(x + 160, y + 18, lab, 13, 'middle', 'bold')
        for i, b in enumerate('ABCDEFGH'):
            g.box(x + 12 + i * 37, y + 34, 33, 34, b, 'white', 12, r=3, sw=1.2)
    reg(140, 110, '시프트 레지스터 8비트', 'cfg')
    reg(580, 110, '출력 레지스터 8비트', 'cfg')
    g.wire([(60, 161), (152, 161)]); g.text(55, 161, 'SER', 14, 'end', 'bold')
    g.wire([(460, 150), (580, 150)])
    g.text(520, 136, 'RCLK↑ 때', 12, 'middle', 'bold'); g.text(520, 170, '8비트 한꺼번에 복사', 11, 'middle')
    # OE gate: buffers
    b = g.buf(940, 150, 50, 60, 'cfg')
    g.wire([(900, 150), b['a']])
    g.wire([b['y'], (1030, 150)]); g.text(1036, 150, 'QA..QH', 14, weight='bold')
    g.wire([(b['oe'][0], 90), b['oe']]); g.text(b['oe'][0], 80, '/OE', 13, 'middle', 'bold')
    g.text(300, 215, 'SRCLK↑ 마다 한 칸씩 (A → H)', 12, 'middle')
    g.wire([(446, 178), (446, 250), (560, 250)])
    g.text(566, 250, "QH' = 시프트 레지스터 마지막 칸 → 다음 595의 SER", 12, weight='bold')
    g.box(20, 280, 1080, 36, None, 'note', sw=1)
    g.text(36, 298, '/OE=0 → 출력 레지스터 값이 QA..QH로 나감.  /OE=1 → QA..QH 전부 Hi-Z → 설정선 10k 풀다운으로 0 → 해당 셀 모두 OUT_EN=0 (핀 해제)', 12)


# =====================================================================================  07 config 체인
@fig('07_cfg_chain', 1180, 190)
def f07(g):
    g.title('config 체인 순서 (74HC595 14개)', 'pair 1이 체인 처음, pair 14가 끝')
    chain(g, 115, [['U107', 'pair 1'], ['U307', 'pair 2'], ['U507', 'pair 3'], '…', ['U2507', 'pair 13'], ['U2707', 'pair 14']],
          ['cfg'] * 6, 'MOSI', 'CFG_OUT', 130)
    g.text(20, 165, "각 595: SER ← 앞 pair QH',  SRCLK = SCLKn,  RCLK = CFG_LATCH,  /OE = CFG_OE_N,  /SRCLR = VCC", 12)


def bitstrip(g, y, cells, label_left, label_right, values=None, hi_last=False):
    """cells: list of (cellname, role or None) ; each cell 4 bits BYP VDD DATA OUT"""
    x, bw = 60, 34
    names = ['BYP', 'VDD', 'DATA', 'OUT']
    for ci, c in enumerate(cells):
        if c == '…':
            g.text(x + 30, y + 30, '…', 22, 'middle', 'bold'); x += 60
            continue
        nm, kind, vals = c
        g.box(x, y, bw * 4 + 8, 86, None, kind)
        g.text(x + (bw * 4 + 8) / 2, y + 14, nm, 12, 'middle', 'bold')
        for i in range(4):
            bx = x + 4 + i * bw
            last = hi_last and ci == len(cells) - 1 and i == 3
            g.box(bx, y + 28, bw - 2, 30, vals[i] if vals else '', 'pwr' if last else 'white', 13, r=3, sw=1.2)
            g.text(bx + bw / 2 - 1, y + 72, names[i], 10, 'middle', color='#555')
        x += bw * 4 + 14
    return x


# =====================================================================================  08 비트 순서
@fig('08_cfg_bit_order', 1180, 270)
def f08(g):
    g.title('설정 112비트를 보내는 순서', '왼쪽이 먼저 보내는 비트. pair 14 → pair 1, 각 pair 안에서는 QH → QA')
    cells = [('셀 28 (pair14 QH..QE)', 'cfg', None), ('셀 27 (pair14 QD..QA)', 'cfg', None), ('셀 26 (pair13)', 'cfg', None), '…',
             ('셀 2 (pair1 QH..QE)', 'cfg', None), ('셀 1 (pair1 QD..QA)', 'cfg', None)]
    end = bitstrip(g, 90, cells, '', '')
    g.wire([(60, 200), (end - 14, 200)])
    g.text(60, 222, '첫 비트 → 112클록 뒤 pair 14 QH (셀 28 BYPASS_EN)', 12, weight='bold')
    g.text(end - 14, 222, '마지막 비트 → pair 1 QA (셀 1 OUT_EN)', 12, 'end', 'bold')
    g.text(60, 250, '시간 순서 (SCLK↑ 마다 한 비트, MOSI)', 12, color='#555')


# =====================================================================================  09 예시
@fig('09_cfg_example', 1180, 300)
def f09(g):
    g.title('설정 비트 예시', '셀 1 = data, 셀 2 = read, 셀 27 = read, 셀 28 = vcc (나머지 생략)')
    cells = [('셀 28 · vcc', 'pwr', list('0101')), ('셀 27 · read', 'white', list('0000')), '…',
             ('셀 2 · read', 'white', list('0000')), ('셀 1 · data', 'scan', list('0011'))]
    end = bitstrip(g, 90, cells, '', '', hi_last=True)
    g.wire([(60, 200), (end - 14, 200)])
    g.text(60, 220, '맨 처음 (pair 14)', 12, weight='bold'); g.text(end - 14, 220, '맨 마지막 = 셀 1 OUT_EN = 1', 12, 'end', 'bold', C['pwr'][1])
    g.box(20, 240, 1140, 46, None, 'note', sw=1)
    g.text(36, 254, '역할 → (OUT, DATA, VDD, BYP):  data (1,1,0,0) · read (0,0,0,0) · vcc (1,0,1,0) · gnd (1,0,0,0) · bypass (1,1,0,1)   — 보내는 순서는 BYP, VDD, DATA, OUT', 12)
    g.text(36, 274, '112비트를 다 민 뒤 CFG_LATCH↑ 한 번 → 모든 설정이 동시에 출력 레지스터로 → CFG_OE_N=0 이면 셀에 반영', 12)


# =====================================================================================  10 호스트 인터페이스
@fig('10_host_if', 1180, 300)
def f10(g):
    g.title('호스트 → 보드 신호 경로 (7선)', '3.3V → 5V. 74HC14와 74AHCT540이 각각 반전 → 전체는 비반전')
    y = 130
    g.box(20, y - 28, 80, 56, 'J1', 'host')
    g.wire([(100, y), (330, y)])
    g.dot(180, y)
    g.res(180, y, horiz=False, length=46); g.gnd(180, y + 46)
    g.text(194, y + 72, 'R1–R6 10k ↓GND', 12, weight='bold')
    g.text(194, y + 90, 'R7 10k ↑+3V3 (CFG_OE_N만)', 12, weight='bold', color=C['pwr'][1])
    g.box(330, y - 34, 190, 68, ['U1, U2 74HC14', '반전 · 슈미트 · @3.3V'], 'host', 13)
    g.wire([(520, y), (760, y)])
    g.dot(620, y)
    g.res(620, y, horiz=False, length=46); g.gnd(620, y + 46)
    g.text(634, y + 72, 'R8–R14 10k ↓GND', 12, weight='bold')
    g.text(634, y + 90, '호스트 3.3V 꺼짐 → 540 입력 0', 12, color='#555')
    g.box(760, y - 34, 200, 68, ['U3 74AHCT540', '반전 · TTL 입력 · @5V'], 'host', 13)
    g.wire([(960, y), (1010, y)]); g.text(1016, y, '보드 안 (5V)', 14, weight='bold')
    g.box(20, 245, 1140, 40, None, 'note', sw=1)
    g.text(36, 265, '호스트 핀이 떠 있으면: 대부분 0, CFG_OE_N만 1 (595 꺼짐).  호스트 3.3V가 꺼지면: 540 출력 전부 1 → CFG_OE_N=1 → 595 꺼짐.  둘 다 DUT 핀은 해제됨.', 12)


# =====================================================================================  11 타이밍
@fig('11_timing', 1240, 530)
def f11(g):
    g.title('한 벡터 시험 타이밍 (설정 → 첫 패턴 → 출력 켜기 → 캡처·읽기 → 다음 패턴)')
    names = ['CFG_OE_N', 'SCLK', 'MOSI', 'CFG_LATCH', 'UPDATE', 'CAPTURE', 'MISO']
    x0, x1 = 130, 1220
    top, gap, hh = 90, 50, 22
    ys = {n: top + i * gap for i, n in enumerate(names)}
    for n in names:
        g.text(20, ys[n], n, 13, weight='bold')
        g.wire([(x0, ys[n] + hh / 2 + 4), (x1, ys[n] + hh / 2 + 4)], arrow=False, color='#e3e3e3', sw=1)
    # phase boundaries (x)
    P = dict(cfg=(140, 420), latch=(440, 470), pat=(490, 640), upd=(650, 680), oe=700, cap=(730, 790), rd=(800, 1100), upd2=(1120, 1150))

    def lvl(n, segs):
        y = ys[n]; hi, lo = y - hh / 2, y + hh / 2
        pts = []
        for xa, v in segs:
            yy = hi if v else lo
            if pts:
                pts.append((xa, pts[-1][1]))
            pts.append((xa, yy))
        pts.append((x1, pts[-1][1]))
        g.wire(pts, arrow=False, color='#1a1a1a', sw=1.8)

    lvl('CFG_OE_N', [(x0, 1), (P['oe'], 0)])
    lvl('CFG_LATCH', [(x0, 0), (P['latch'][0], 1), (P['latch'][1], 0)])
    lvl('UPDATE', [(x0, 0), (P['upd'][0], 1), (P['upd'][1], 0), (P['upd2'][0], 1), (P['upd2'][1], 0)])
    lvl('CAPTURE', [(x0, 0), (P['cap'][0], 1), (P['cap'][1], 0)])

    # SCLK bursts
    def burst(xa, xb, label):
        y = ys['SCLK']; hi, lo = y - hh / 2, y + hh / 2
        segs = []
        w = 14; x = xa
        k = 0
        while x + w <= xb:
            if k == 3:
                g.text(x + 6, y, '…', 16, weight='bold'); x += 26; k += 1; continue
            g.wire([(x, lo), (x, hi), (x + w / 2, hi), (x + w / 2, lo), (x + w, lo)], arrow=False, color='#1a1a1a', sw=1.8)
            x += w; k += 1
            if k > 6:
                break
        g.text((xa + xb) / 2, y - 22, label, 11, 'middle', 'bold', C['host'][1])
    g.wire([(x0, ys['SCLK'] + hh / 2), (x1, ys['SCLK'] + hh / 2)], arrow=False, color='#1a1a1a', sw=1.8)
    burst(P['cfg'][0] + 40, P['cfg'][1], '×112')
    burst(P['pat'][0] + 10, P['pat'][1], '×28')
    burst(P['cap'][0] + 22, P['cap'][0] + 40, '캡처 1회')
    burst(P['rd'][0] + 60, P['rd'][1], '×28')

    def bus(n, segs):
        y = ys[n]; hi, lo = y - hh / 2, y + hh / 2
        for xa, xb, lab, kind in segs:
            if lab is None:
                g.wire([(xa, y), (xb, y)], arrow=False, color='#999', sw=1.4)
                continue
            f, s = C[kind]
            g.raw(f'<polygon points="{xa},{y} {xa + 6},{hi} {xb - 6},{hi} {xb},{y} {xb - 6},{lo} {xa + 6},{lo}" fill="{f}" stroke="{s}" stroke-width="1.4"/>')
            g.text((xa + xb) / 2, y, lab, 11, 'middle', 'bold')
    bus('MOSI', [(x0, P['cfg'][0] + 30, None, None), (P['cfg'][0] + 30, P['cfg'][1], '설정 112비트 (셀28 BYP … 셀1 OUT)', 'cfg'),
                 (P['cfg'][1], P['pat'][0], None, None), (P['pat'][0], P['pat'][1], '패턴 28비트 (셀28 먼저)', 'scan'),
                 (P['pat'][1], P['rd'][0], None, None), (P['rd'][0], P['rd'][1], '다음 패턴 28비트', 'scan'), (P['rd'][1], x1, None, None)])
    bus('MISO', [(x0, P['cap'][1], None, None), (P['cap'][1], P['rd'][1], '셀 28 → 셀 27 → … → 셀 1  (캡처 결과)', 'dut'), (P['rd'][1], x1, None, None)])

    # phase labels
    yl = top + len(names) * gap + 10
    phases = [(P['cfg'][0], P['cfg'][1], '① 설정'), (P['latch'][0] - 6, P['latch'][1] + 6, '②'), (P['pat'][0], P['pat'][1], '③ 첫 패턴'),
              (P['upd'][0] - 6, P['upd'][1] + 6, '④'), (P['oe'] - 14, P['oe'] + 14, '⑤'), (P['cap'][0], P['cap'][1], '⑥ 캡처'),
              (P['rd'][0], P['rd'][1], '⑦ 읽기 + 다음 패턴'), (P['upd2'][0] - 6, P['upd2'][1] + 6, '⑧')]
    for xa, xb, lab in phases:
        g.wire([(xa, yl), (xb, yl)], arrow=False, color='#888', sw=1)
        g.text((xa + xb) / 2, yl + 14, lab, 12, 'middle', 'bold')
    g.text(20, yl + 40, '② CFG_LATCH↑  ④ UPDATE↑ (핀에 첫 패턴)  ⑤ CFG_OE_N=0 (출력 켜기)  ⑧ UPDATE↑ (다음 패턴 적용) → ⑥으로 반복', 12, color='#333')


# =====================================================================================  12 시스템 구성
@fig('12_system', 1200, 880)
def f12(g):
    g.title('KR260 + 검증 보드 전체 구성', '모드 스위치가 하드웨어로 두 경로 중 하나만 켠다')
    g.box(200, 60, 800, 150, None, 'kr')
    g.text(600, 80, 'KR260', 16, 'middle', 'bold')
    g.box(240, 100, 230, 50, ['PS (ARM)', 'Ubuntu / PYNQ'], 'white', 13)
    g.box(560, 100, 230, 50, ['PL (FPGA 로직)', 'scan_ctrl · dut_io'], 'white', 13)
    g.wire([(470, 125), (560, 125)], start_arrow=True); g.text(515, 113, 'AXI', 11, 'middle')
    g.box(350, 165, 300, 34, 'Pmod J2 / J18 / J19 / J20 (32 IO)', 'white', 12)
    g.box(670, 165, 280, 34, 'RPi 헤더 J21 (3.3V)', 'white', 12)

    g.box(20, 250, 1160, 610, None, 'white', sw=2)
    g.text(40, 272, '검증 보드', 15, weight='bold')
    # normal path
    g.wire([(500, 199), (500, 300)]); g.text(510, 228, '2x6 케이블 ×4', 12)
    g.box(400, 300, 200, 40, '직렬 100Ω ×28', 'safe', 13)
    g.wire([(500, 340), (500, 380)])
    g.box(380, 380, 240, 56, ['레벨 시프터', 'TXS0108E ×4 (3.3V↔5V)'], 'safe', 13)
    g.wire([(500, 436), (500, 650)], start_arrow=True)
    g.text(510, 590, '일반 모드에서만 연결', 12, weight='bold', color=C['safe'][1])
    # mode switch
    g.box(50, 380, 250, 56, ['모드 스위치', 'SPDT break-before-make'], 'pwr', 13)
    g.text(175, 366, 'TEST_N / NORM_N → KR260도 읽음 (인터록)', 11, 'middle', color='#555')
    g.wire([(300, 408), (380, 408)]); g.text(340, 396, 'NORM_N', 11, 'middle', 'bold')
    g.text(340, 422, '→ 반전 → OE', 11, 'middle')
    g.wire([(140, 436), (140, 480), (990, 480)], color=C['pwr'][1])
    g.text(150, 494, 'TEST_N → OR 게이트 (TEST 위치가 아니면 595 강제 OFF)', 11, weight='bold', color=C['pwr'][1])
    # test path
    g.wire([(810, 199), (810, 300)]); g.text(820, 228, '40핀 리본', 12)
    g.box(700, 300, 220, 40, '테스트 IF 10선 + 모드 2선', 'host', 13)
    g.wire([(810, 340), (810, 370)])
    g.box(680, 370, 260, 50, ['기존 J1 회로', 'U1·U2 74HC14 · U3 540 · U4 125 · U5 541'], 'host', 11)
    g.wire([(730, 420), (730, 560)])
    g.text(724, 520, 'MOSI · SCLK', 11, 'end'); g.text(724, 536, 'UPDATE · CAPTURE · GPIO', 11, 'end')
    g.wire([(890, 560), (890, 420)])
    g.text(896, 520, 'MISO', 11); g.text(896, 536, 'SCAN_OUT · CFG_OUT', 11)
    g.box(680, 560, 230, 60, ['스캔셀 28개', '구동버퍼 · CAPTURE MUX'], 'scan', 13)
    # OR + 595
    g.wire([(940, 395), (1065, 395), (1065, 455)]); g.text(1072, 420, 'CFG_OE_N', 11, weight='bold'); g.text(1072, 436, '(U3.Y6)', 11)
    g.box(990, 455, 150, 50, ['OR 게이트', '74AHCT1G32'], 'pwr', 12)
    g.wire([(1065, 505), (1065, 560)]); g.text(1072, 530, '→ 595 /OE', 11, weight='bold')
    g.box(980, 560, 170, 60, ['74HC595 ×14', '셀마다 설정 4비트'], 'cfg', 13)
    g.wire([(980, 590), (910, 590)]); g.text(945, 578, '설정', 11, 'middle')
    # DUT
    g.box(380, 650, 560, 40, '/DUT1 … /DUT28', 'dut', 14)
    g.wire([(795, 620), (795, 650)], start_arrow=True)
    g.wire([(660, 690), (660, 730)])
    g.box(480, 730, 360, 46, ['JP1–28 (1x2 점퍼) → J2 DIP-28 ZIF', '전원 핀만 점퍼 빼고 점퍼선'], 'dut', 13)
    g.box(60, 730, 290, 46, ['DUT_5V 레일 → J_PWR1/2', '로드 스위치 · eFuse · INA226'], 'pwr', 12)
    g.wire([(350, 753), (480, 753)]); g.text(415, 741, '점퍼선', 11, 'middle', 'bold', C['pwr'][1])
    g.box(60, 800, 290, 40, '배럴잭 5V → 보드 VCC · 3.3V LDO', 'pwr', 12)
    g.wire([(205, 800), (205, 776)])


# =====================================================================================  13 직결 배선
@fig('13_direct_path', 1180, 320)
def f13(g):
    g.title('일반 모드 직결 경로 (핀 1개)', 'KR260 Pmod → 직렬 100Ω → 레벨 시프터 (3.3V ↔ 5V) → /DUTn')
    y = 140
    g.box(20, y - 28, 150, 56, ['KR260', 'Pmod 핀 (3.3V)'], 'kr', 13)
    g.wire([(170, y), (220, y)], arrow=False)
    g.res(220, y, label='100Ω', length=60)
    g.wire([(280, y), (330, y)])
    g.box(330, y - 40, 230, 80, None, 'safe')
    g.text(445, y - 22, 'TXS0108E (1채널)', 12, 'middle', 'bold')
    g.text(345, y + 10, 'A 3.3V', 13, weight='bold'); g.text(545, y + 10, 'B 5V', 13, 'end', 'bold')
    g.wire([(400, y + 10), (500, y + 10)], start_arrow=True)
    g.wire([(445, 62), (445, y - 40)]); g.text(455, 66, 'OE ← NORM (NORM_N 반전, High = 연결)', 12, weight='bold')
    g.wire([(560, y), (700, y)])
    g.dot(700, y)
    g.box(700, y - 20, 120, 40, '/DUTn', 'dut', 14)
    branches = ['JPn 점퍼 → J2 소켓 핀 n', '구동버퍼 U?06 Y (Hi-Z)', 'CAPTURE MUX U?03 I1', 'R?06 100k ↓GND', 'TPn']
    for i, b in enumerate(branches):
        yy = 80 + i * 34
        g.wire([(820, y), (860, y), (860, yy), (900, yy)])
        g.text(906, yy, b, 12)
    g.box(20, 262, 1140, 46, None, 'note', sw=1)
    g.text(36, 276, '100Ω: KR260과 DUT가 반대로 구동해도 약 33 mA 이하.  TXS0108E: A쪽 VCCA = 보드 3.3V, B쪽 VCCB = DUT_5V.  OE=Low면 I/O Hi-Z + 내부 풀업 꺼짐.', 12)
    g.text(36, 296, '테스트 모드: 레벨 시프터 끊김, Pmod는 입력 + 풀다운.  DUT 입력이 TTL 문턱(VIH 2.0V)이면 74CB3T3245(/OE ← NORM_N)로 대체 가능.', 12)


# =====================================================================================  14 모드 선택 로직
@fig('14_mode_logic', 1180, 470)
def f14(g):
    g.title('모드 선택 로직', 'SPDT 스위치 하나가 595 출력(스캔 구동)과 레벨 시프터(KR260 직결) 중 하나만 켠다')
    g.box(20, 130, 170, 200, ['모드 스위치', 'SPDT', 'break-before-make', '공통 단자 = GND'], 'pwr', 13)
    yT, yN = 170, 300
    g.wire([(190, yT), (560, yT)])
    g.text(200, yT - 12, 'TEST_N', 13, weight='bold', color=C['pwr'][1])
    g.dot(300, yT); g.wire([(300, yT), (300, 196)], arrow=False)
    g.box(220, 196, 170, 34, '10k↑3.3V · 100nF↓', 'safe', 12, bold_first=False)
    g.wire([(420, 140), (560, 140)])
    g.text(415, 140, 'CFG_OE_N_HOST (U3.Y6)', 12, 'end', 'bold')
    g.box(560, 120, 170, 70, ['OR 게이트', '74AHCT1G32 @5V'], 'pwr', 13)
    g.wire([(730, 155), (800, 155)]); g.text(765, 140, '10k↑VCC', 11, 'middle')
    g.box(800, 125, 190, 60, ['74HC595 ×14', '/OE = CFG_OE_N_595'], 'cfg', 12)
    g.wire([(990, 155), (1030, 155)])
    g.box(1030, 125, 130, 60, ['구동버퍼 ×28', '셀 출력'], 'scan', 12)
    g.text(560, 215, 'TEST가 아니면 → 595 Hi-Z → OUT_EN=0 → 구동버퍼 28개 Hi-Z', 12, color=C['pwr'][1])
    g.wire([(190, yN), (560, yN)])
    g.text(200, yN - 12, 'NORM_N', 13, weight='bold', color=C['safe'][1])
    g.dot(300, yN); g.wire([(300, yN), (300, 326)], arrow=False)
    g.box(220, 326, 170, 34, '10k↑3.3V · 100nF↓', 'safe', 12, bold_first=False)
    g.box(560, 270, 170, 60, ['인버터', '74LVC1G04 @3.3V'], 'safe', 12)
    g.wire([(730, 300), (800, 300)]); g.text(765, 285, 'NORM', 11, 'middle', 'bold'); g.text(765, 316, '10k↓GND', 11, 'middle')
    g.box(800, 270, 190, 60, ['레벨 시프터 ×4', 'TXS0108E, OE=1 연결'], 'safe', 12)
    g.wire([(990, 300), (1030, 300)], start_arrow=True)
    g.box(1030, 270, 130, 60, ['/DUT1–28', '↔ KR260 Pmod'], 'dut', 12)
    g.text(560, 350, 'NORMAL일 때만 NORM=1 → 레벨 시프터 연결', 12, color=C['safe'][1])
    g.box(20, 380, 1140, 76, None, 'note', sw=1)
    g.text(36, 398, 'TEST : TEST_N=0, NORM_N=1 → 595는 호스트 CFG_OE_N을 따름, 레벨 시프터 끊김', 12)
    g.text(36, 418, 'NORMAL : TEST_N=1, NORM_N=0 → 595 강제 OFF, 레벨 시프터 연결', 12)
    g.text(36, 438, '전환 중 · 고장 · 선 빠짐 : 둘 다 1 → 둘 다 OFF.   TEST_N, NORM_N은 KR260 RPi 헤더 입력으로도 연결 (소프트웨어 인터록)', 12)


# =====================================================================================  16 점퍼 1핀
@fig('16_jumper_pin', 1180, 480)
def f16(g):
    g.title('DUT 소켓 핀 1개의 전원 점퍼 (JPn)', '소켓 핀 n과 /DUTn 사이에 1x2 점퍼. 전원 핀은 쇼트 점퍼를 빼고 점퍼선으로 공용 전원 단자에 연결')
    for px, power in ((20, False), (600, True)):
        g.box(px, 66, 560, 270, None, 'white', sw=1.2)
        g.text(px + 280, 86, '전원 핀: 쇼트 점퍼 뺌 + 점퍼선' if power else '신호 핀: 쇼트 점퍼 꽂음', 14, 'middle', 'bold',
               C['pwr'][1] if power else C['dut'][1])
        y = 240
        g.box(px + 20, y - 30, 150, 60, ['/DUTn', '셀 · 레벨 시프터 · TP'], 'dut', 13)
        p2, p1 = px + 230, px + 300
        g.wire([(px + 170, y), (p2, y)], arrow=False)
        g.box(p2, y - 12, 24, 24, None, 'white', r=2, sw=1.4)
        g.box(p1, y - 12, 24, 24, None, 'white', r=2, sw=1.4)
        g.dot(p2 + 12, y, 4); g.dot(p1 + 12, y, 4)
        g.text(p2 + 12, y + 26, '2', 11, 'middle'); g.text(p1 + 12, y + 26, '1', 11, 'middle')
        g.text(px + 277, y + 46, 'JPn (1x2, 2.54 mm)', 12, 'middle', 'bold')
        g.wire([(p1 + 24, y), (px + 400, y)], arrow=False)
        g.text(px + 362, y - 12, 'SOCK_n', 11, 'middle', color='#555')
        g.box(px + 400, y - 30, 140, 60, ['J2 ZIF 소켓', '핀 n'], 'dut', 13)
        g.box(px + 200, 110, 260, 44, ['공용 전원 단자 J_PWR', 'DUT_5V ×2 · GND ×2'], 'pwr', 12)
        if not power:
            g.raw(f'<rect x="{p2 - 6}" y="{y - 16}" width="{p1 - p2 + 36}" height="32" rx="5" fill="#333" '
                  f'fill-opacity="0.18" stroke="#333" stroke-width="1.4"/>')
            g.text(px + 277, y + 68, '쇼트 점퍼 꽂음 → 소켓 핀 n = /DUTn', 12, 'middle', 'bold', C['dut'][1])
        else:
            g.wire([(p1 + 12, y - 12), (p1 + 12, 156)], color=C['pwr'][1], sw=2.2, dash=True)
            g.text(p1 + 22, 185, '점퍼선', 12, weight='bold', color=C['pwr'][1])
            g.text(p1 + 22, 203, '(5V 또는 GND)', 11, color=C['pwr'][1])
            g.text(px + 277, y + 68, '쇼트 점퍼 없음 → /DUTn 분리', 12, 'middle', 'bold', C['pwr'][1])
    g.box(20, 352, 1140, 112, None, 'note', sw=1)
    g.text(36, 372, '신호 핀: JPn에 쇼트 점퍼를 꽂는다 → 소켓 핀 n = /DUTn. 지금 회로(J2 핀 n이 /DUTn에 직결)와 전기적으로 같다.', 12)
    g.text(36, 396, '전원 핀: 쇼트 점퍼를 빼서 소켓 핀을 /DUTn에서 끊고, JPn 1번 핀(소켓 쪽)에 점퍼선을 꽂아 J_PWR의 5V 또는 GND에 연결한다.', 12)
    g.text(36, 420, '끊긴 /DUTn은 핀맵에서 power → 테스트 모드 셀 설정 0000, 일반 모드 Pmod 입력. 셀 구동버퍼와 KR260이 칩 전원에 닿는 경로가 없다.', 12)
    g.text(36, 444, '점퍼 작업은 DUT_5V를 끈 상태에서만 한다.', 12, weight='bold', color=C['pwr'][1])


# =====================================================================================  17 소켓 주변 배치
@fig('17_jumper_layout', 1180, 700)
def f17(g):
    g.title('소켓 주변 배치 (위에서 본 그림)', '예: VCC = 28번, GND = 14번인 칩 → JP28, JP14만 쇼트 점퍼를 빼고 점퍼선으로 연결')
    sx0, sx1, sy0 = 520, 660, 140
    g.box(sx0, sy0, sx1 - sx0, 350, None, 'dut')
    g.text(590, sy0 + 165, 'J2', 15, 'middle', 'bold'); g.text(590, sy0 + 187, 'DIP-28 ZIF', 12, 'middle')
    ys = [sy0 + 12 + i * 25 for i in range(14)]
    g.box(150, sy0, 150, 350, ['/DUT1–14', '셀 · 레벨 시프터', 'TP1–14'], 'dut', 13)
    g.box(880, sy0, 150, 350, ['/DUT28–15', '셀 · 레벨 시프터', 'TP28–15'], 'dut', 13)
    g.text(454, sy0 - 14, 'JP1–JP14', 12, 'middle', 'bold')
    g.text(770, sy0 - 14, 'JP28–JP15', 12, 'middle', 'bold')
    for side, pins in (('L', range(1, 15)), ('R', range(28, 14, -1))):
        for y, pn in zip(ys, pins):
            if side == 'L':
                g.text(sx0 + 10, y, str(pn), 11, weight='bold')
                s1, s2 = 462, 430
                g.wire([(sx0, y), (s1 + 16, y)], arrow=False)
                g.wire([(s2, y), (300, y)], arrow=False)
            else:
                g.text(sx1 - 10, y, str(pn), 11, 'end', 'bold')
                s1, s2 = 702, 734
                g.wire([(sx1, y), (s1, y)], arrow=False)
                g.wire([(s2 + 16, y), (880, y)], arrow=False)
            for sx in (s1, s2):
                g.box(sx, y - 8, 16, 16, None, 'white', r=2, sw=1.2)
            if pn not in (14, 28):
                xa = min(s1, s2) - 3
                g.raw(f'<rect x="{xa}" y="{y - 10}" width="54" height="20" rx="4" fill="#333" fill-opacity="0.18" '
                      f'stroke="#333" stroke-width="1.1"/>')
    g.box(520, 72, 140, 44, ['J_PWR1', '5V ×2 · GND ×2'], 'pwr', 12)
    g.box(520, 538, 140, 44, ['J_PWR2', '5V ×2 · GND ×2'], 'pwr', 12)
    g.wire([(710, 144), (710, 94), (662, 94)], color=C['pwr'][1], sw=2.2, dash=True)
    g.text(730, 78, '점퍼선: 28번 → 5V', 12, weight='bold', color=C['pwr'][1])
    g.text(730, 102, '디커플링 100nF ×2 + 10µF (J_PWR 옆)', 11, color='#555')
    g.wire([(470, 485), (470, 560), (518, 560)], color=C['pwr'][1], sw=2.2, dash=True)
    g.text(460, 548, '점퍼선: 14번 → GND', 12, 'end', 'bold', C['pwr'][1])
    g.text(672, 560, '디커플링 100nF ×2 + 10µF', 11, color='#555')
    g.box(20, 600, 1140, 86, None, 'note', sw=1)
    g.raw('<rect x="36" y="610" width="40" height="16" rx="4" fill="#333" fill-opacity="0.18" stroke="#333" stroke-width="1.1"/>')
    g.text(86, 618, '쇼트 점퍼 꽂음 = 신호 핀 (소켓 핀 n ↔ /DUTn)', 12)
    g.wire([(36, 644), (76, 644)], arrow=False, color=C['pwr'][1], sw=2.2, dash=True)
    g.text(86, 644, '쇼트 점퍼 뺌 + 점퍼선 = 전원 핀 (소켓 핀 n → J_PWR의 5V 또는 GND)', 12)
    g.text(36, 670, '배치: JP는 소켓 양옆에 소켓 핀과 같은 순서로. J_PWR1/2는 소켓 위·아래 (어느 쪽 핀이든 점퍼선이 짧게).  실크: 소켓 핀 번호, JP 번호, 5V/GND', 12)


# =====================================================================================  18 DUT_5V 레일
@fig('18_dut_power', 1180, 380)
def f18(g):
    g.title('DUT_5V 레일', '보드 5V → 로드 스위치 → 전류 제한 → 전류 감시 → J_PWR1/2 → 점퍼선 → 칩 전원 핀')
    items = [(['보드 VCC 5V', '배럴잭'], 'pwr'), (['로드 스위치', '켜기 / 끄기'], 'pwr'), (['eFuse', '전류 제한'], 'pwr'),
             (['INA226 + 션트', '전류 · 전압 측정'], 'pwr'), (['J_PWR1 / J_PWR2', '+ 디커플링'], 'pwr'), (['점퍼선', '→ 칩 VCC 핀'], 'dut')]
    xs = [20 + i * 192 for i in range(6)]
    for i, ((lab, kind), x) in enumerate(zip(items, xs)):
        g.box(x, 150, 160, 70, lab, kind, 13)
        if i:
            g.wire([(x - 32, 185), (x, 185)])
    g.box(212, 70, 160, 40, 'EN ← KR260 Pmod 여유 핀', 'kr', 11, bold_first=False)
    g.wire([(292, 110), (292, 150)]); g.text(300, 130, '기본 OFF (10k↓)', 11)
    g.box(404, 70, 160, 40, 'FLT → KR260 (선택)', 'kr', 11, bold_first=False)
    g.wire([(484, 150), (484, 110)])
    g.wire([(676, 220), (676, 260)])
    g.box(596, 260, 160, 40, 'I2C → KR260 (RPi 헤더)', 'kr', 11, bold_first=False)
    g.wire([(868, 220), (868, 260)])
    g.box(788, 260, 160, 40, '레벨 시프터 VCCB', 'safe', 11, bold_first=False)
    g.box(20, 320, 1140, 44, None, 'note', sw=1)
    g.text(36, 342, 'eFuse 전류 한계와 INA226 경보 임계값은 칩 대기·동작 전류를 확인한 뒤 정한다.  GND는 보드 GND 공통.  점퍼 작업은 레일 OFF에서만.', 12)


# =====================================================================================  19 전원 공급 대안 비교
@fig('19_power_options', 1180, 470)
def f19(g):
    g.title('DUT 전원 공급 방법 비교', '검토한 세 가지 주요 안. (다)를 채택')
    titles = ['(가) 셀 구동버퍼로 전원', '(나) 핀마다 로드 스위치', '(다) 1x2 점퍼 + 공용 단자 (채택)']
    bullets = [
        ['출력 약 20Ω (32 mA에서 최소 3.8V)', '/DUTn에 디커플링 캡을 달 수 없음', '일반 모드: 595가 꺼져 전원도 꺼짐', '→ 살리려면 셀 게이트 28개 추가'],
        ['80 mΩ, 디커플링 가능, 두 모드 동작', '부품 약 165개 추가 (핀당 5~6개)', '전원 설정용 595 체인 별도 필요', 'VCC/GND 동시 켜짐 인터록 필요'],
        ['부품 약 30개, 면적 작음', '전원 품질 좋음 (점퍼선 짧게)', '칩 교체 시 점퍼 2~4개 이동', '점퍼 실수 → INA226 전류로 감지'],
    ]
    for i, x in enumerate((20, 405, 790)):
        chosen = i == 2
        g.box(x, 66, 370, 270, None, 'white', sw=2.4 if chosen else 1.2)
        g.text(x + 185, 86, titles[i], 14, 'middle', 'bold', C['safe'][1] if chosen else INK)
        if i == 0:
            g.box(x + 20, 125, 130, 50, ['구동버퍼', '74LVC1G126'], 'scan', 12)
            g.wire([(x + 150, 150), (x + 180, 150)])
            g.box(x + 180, 130, 80, 40, '/DUTn', 'dut', 12)
            g.wire([(x + 260, 150), (x + 290, 150)])
            g.box(x + 290, 130, 60, 40, '소켓', 'dut', 12)
        elif i == 1:
            g.box(x + 20, 112, 90, 36, 'DUT_5V', 'pwr', 12)
            g.wire([(x + 110, 130), (x + 130, 130)])
            g.box(x + 130, 112, 110, 36, 'TPS22917', 'pwr', 12)
            g.wire([(x + 240, 130), (x + 260, 130)])
            g.box(x + 260, 112, 90, 36, '/DUTn', 'dut', 12)
            g.wire([(x + 305, 148), (x + 305, 178), (x + 240, 178)])
            g.box(x + 130, 162, 110, 32, 'N-MOSFET', 'pwr', 12)
            g.wire([(x + 130, 178), (x + 110, 178)])
            g.box(x + 20, 162, 90, 32, 'GND', 'white', 12)
        else:
            g.box(x + 20, 140, 80, 36, '/DUTn', 'dut', 12)
            g.wire([(x + 100, 158), (x + 125, 158)], arrow=False)
            g.box(x + 125, 150, 16, 16, None, 'white', r=2, sw=1.2)
            g.box(x + 165, 150, 16, 16, None, 'white', r=2, sw=1.2)
            g.wire([(x + 181, 158), (x + 230, 158)], arrow=False)
            g.box(x + 230, 140, 110, 36, '소켓 핀 n', 'dut', 12)
            g.box(x + 150, 100, 190, 30, 'J_PWR (5V · GND)', 'pwr', 12)
            g.wire([(x + 173, 150), (x + 173, 131)], color=C['pwr'][1], sw=2, dash=True)
            g.text(x + 133, 186, 'JPn', 11, 'middle', 'bold')
        for k, s in enumerate(bullets[i]):
            g.text(x + 20, 230 + k * 24, '· ' + s, 12)
    g.box(20, 352, 1140, 100, None, 'note', sw=1)
    g.text(36, 372, '기타 검토 후 제외: 칩별 퍼스낼리티 보드 PCB (DIP-28 고정이라 불필요) · 핀마다 2x3 점퍼 SIG/5V/GND (168핀, (다)로 대체)', 12)
    g.text(36, 398, '74LVC2G126 두 채널 병렬 (약 2배, 디커플링·일반 모드 문제는 그대로) · 74ABT126 / FCT126 / ABT244 (출력 High가 32 mA에서 2.0V, 15 mA에서 2.4V)', 12)
    g.text(36, 424, '게이트 드라이버 (UCC27517A, IRS2003, HIP4082) · RS-485 드라이버 (SN75176, MAX1487) — 용도가 다름', 12)


# =====================================================================================  15 FPGA 구조
@fig('15_fpga', 1180, 470)
def f15(g):
    g.title('KR260 FPGA / 소프트웨어 구조')
    g.box(20, 70, 200, 80, ['PS', 'Ubuntu + PYNQ (Python)'], 'kr', 13)
    g.wire([(220, 110), (280, 110)])
    g.box(280, 70, 30, 370, None, 'host')
    g.raw('<text x="295" y="255" font-size="13" font-weight="bold" text-anchor="middle" transform="rotate(-90 295 255)" dominant-baseline="middle">AXI-Lite</text>')
    ips = [
        ('scan_ctrl IP (테스트 모드)', ['레지스터: CTRL, STATUS, CLKDIV, CFG_BITS[112], PATTERN[28], CAPTURE_RESULT[28]',
                                       'FSM: CONFIG / LOAD / CAPTURE_READ / CAPTURE_READ_LOAD_NEXT', '(대량 시험) BRAM 벡터 메모리 + 자동 반복'], 'scan', 'RPi 헤더 10선'),
        ('dut_io IP (일반 모드)', ['레지스터: DIR[28] (1=출력), OUT[28], IN[28]', '(선택) 패턴 생성기: BRAM → 고정 주기 OUT 갱신 + IN 동시 기록'], 'dut', 'Pmod 28선'),
        ('mode_in', ['TEST_N, NORM_N 읽기 → 인터록'], 'pwr', 'RPi 헤더 2선'),
        ('AXI IIC', ['INA226 (DUT 전원 전류 감시)'], 'pwr', 'RPi 헤더 I2C'),
    ]
    y = 70
    for nm, ls, kind, dst in ips:
        h = 34 + 20 * len(ls)
        g.wire([(310, y + h / 2), (350, y + h / 2)])
        g.box(350, y, 640, h, None, kind)
        g.text(366, y + 18, nm, 13, weight='bold')
        for i, s in enumerate(ls):
            g.text(380, y + 40 + i * 20, s, 12)
        g.wire([(990, y + h / 2), (1040, y + h / 2)])
        g.text(1046, y + h / 2, dst, 12, weight='bold')
        y += h + 16


def render_png(svg_path, png_path, w, h):
    chrome = None
    for c in [r'C:\Program Files\Google\Chrome\Application\chrome.exe',
              r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe']:
        if os.path.exists(c):
            chrome = c; break
    if not chrome:
        print('Chrome/Edge not found: PNG skipped'); return
    url = 'file:///' + svg_path.replace('\\', '/')
    subprocess.run([chrome, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=2',
                    f'--window-size={w},{h}', f'--screenshot={png_path}', url],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)


if __name__ == '__main__':
    only = sys.argv[1:]
    for name, (w, h, fn) in FIGS.items():
        if only and name not in only:
            continue
        g = Fig(w, h); fn(g)
        sp = os.path.join(OUT, name + '.svg')
        open(sp, 'w', encoding='utf-8').write(g.svg())
        render_png(sp, os.path.join(OUT, name + '.png'), w, h)
        print('ok', name)
