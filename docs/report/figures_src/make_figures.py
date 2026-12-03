"""보고서 3장 그림 — 시스템 구성도 · 동작 순서도 · Android 앱 구조 · 브로커 모듈 구조 (SVG → HTML)

python3 make_figures.py  →  같은 폴더에 *.html 생성. PNG는 headless Chrome으로 캡처 (render.sh)
기준: itda-sphero-broker main · itda-shperocam main README와 코드
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "'Apple SD Gothic Neo','Noto Sans KR',sans-serif"

NAVY, INK, SUB = "#1e3a5f", "#1f2937", "#6b7280"
BLUE, RED, PURPLE, GRAY, GREEN, GOLD = "#2f6fb8", "#c0392b", "#7d3c98", "#8c8c8c", "#3b6e2a", "#b8860b"
FILL = {"blue": "#eef3fa", "gold": "#fff4d1", "purple": "#f3e8f7", "gray": "#f4f4f5", "red": "#fbe4e4",
        "green": "#e6f1df", "white": "#ffffff", "navy": NAVY}
STROKE = {"blue": NAVY, "gold": GOLD, "purple": PURPLE, "gray": GRAY, "red": RED, "green": GREEN,
          "white": "#c3cad5", "navy": NAVY}


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.items = w, h, []

    def add(self, s):
        self.items.append(s)

    def text(self, x, y, s, size=16, color=INK, weight=400, anchor="middle"):
        s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
                 f'text-anchor="{anchor}" dominant-baseline="middle">{s}</text>')

    def box(self, x, y, w, h, kind="blue", title=None, lines=(), r=14, sw=2.5, tsize=19, lsize=15,
            align="middle", title_color=None):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{FILL[kind]}" '
                 f'stroke="{STROKE[kind]}" stroke-width="{sw}"/>')
        n = (1 if title else 0) + len(lines)
        lh = lsize * 1.65
        total = (tsize * 1.5 if title else 0) + lh * len(lines)
        cy = y + h / 2 - total / 2
        tx = x + w / 2 if align == "middle" else x + 18
        if title:
            self.text(tx, cy + tsize * 0.75, title, tsize, title_color or (STROKE[kind] if kind != "white" else INK),
                      700, align if align == "middle" else "start")
            cy += tsize * 1.5
        for ln in lines:
            self.text(tx, cy + lh / 2, ln, lsize, SUB if kind != "navy" else "#fff", 400,
                      align if align == "middle" else "start")
            cy += lh
        return (x, y, w, h)

    def label(self, x, y, s, size=15, color=INK, weight=700, w=None):
        """선 위에 얹는 글 — 흰 바탕을 깔아 선과 겹쳐도 읽히게"""
        w = w or len(s) * size * 0.95 + 12
        self.add(f'<rect x="{x - w/2}" y="{y - size*0.8}" width="{w}" height="{size*1.6}" fill="#fff"/>')
        self.text(x, y, s, size, color, weight)

    def diamond(self, cx, cy, w, h, title, lines=()):
        pts = f"{cx},{cy - h/2} {cx + w/2},{cy} {cx},{cy + h/2} {cx - w/2},{cy}"
        self.add(f'<polygon points="{pts}" fill="{FILL["gold"]}" stroke="{GOLD}" stroke-width="2.5"/>')
        off = -9 * len(lines)
        self.text(cx, cy + off, title, 18, INK, 700)
        for i, ln in enumerate(lines):
            self.text(cx, cy + off + 22 * (i + 1), ln, 14, SUB)

    def ellipse(self, cx, cy, rx, ry, label):
        self.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#dfe8f4" stroke="{NAVY}" stroke-width="3"/>')
        self.text(cx, cy, label, 24, NAVY, 700)

    def line(self, pts, color=NAVY, sw=2.5, dash=None, arrow_end=True, arrow_start=False):
        d = "M " + " L ".join(f"{x},{y}" for x, y in pts)
        mid = color.strip("#")
        da = f' stroke-dasharray="{dash}"' if dash else ""
        me = f' marker-end="url(#a{mid})"' if arrow_end else ""
        ms = f' marker-start="url(#s{mid})"' if arrow_start else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}{me}{ms}/>')

    def curve(self, p0, c, p1, color=NAVY, sw=2.5, dash=None, arrow_end=True, arrow_start=False):
        mid = color.strip("#")
        da = f' stroke-dasharray="{dash}"' if dash else ""
        me = f' marker-end="url(#a{mid})"' if arrow_end else ""
        ms = f' marker-start="url(#s{mid})"' if arrow_start else ""
        self.add(f'<path d="M {p0[0]},{p0[1]} Q {c[0]},{c[1]} {p1[0]},{p1[1]}" fill="none" stroke="{color}" '
                 f'stroke-width="{sw}"{da}{me}{ms}/>')

    def render(self):
        defs = []
        for c in (NAVY, BLUE, RED, PURPLE, GRAY, GREEN, GOLD):
            m = c.strip("#")
            defs.append(f'<marker id="a{m}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>')
            defs.append(f'<marker id="s{m}" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" '
                        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>')
        body = "\n".join(self.items)
        return (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;background:#fff}}'
                f'svg{{display:block;font-family:{FONT}}}</style></head><body>'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}"><defs>{"".join(defs)}</defs>'
                f'<rect width="{self.w}" height="{self.h}" fill="#fff"/>{body}</svg></body></html>')


def save(name, svg):
    with open(os.path.join(HERE, name + ".html"), "w", encoding="utf-8") as f:
        f.write(svg.render())
    print(name, svg.w, svg.h)


# ── 1. 시스템 구성도 ────────────────────────────────────────────────────────
def system():
    s = Svg(1640, 1040)
    s.text(820, 52, "재난 대피 안내 로봇 — 시스템 구성도 (v3)", 32, NAVY, 700)
    s.text(820, 92, "노트북 1대가 중계기(브로커 서버)를 맡고, R2 트롤리의 스마트폰이 대피자를 보고 음성으로 안내한다", 17, SUB)

    s.box(40, 140, 340, 210, "gold", "재난 신호", ["대시보드 트리거 (화재·지진·정전)", "R1 조도 센서 — 10 lux 미만 3초 → 정전",
                                              "R1 가속도계 — 2.5G 흔들림 → 지진"], tsize=20)
    s.box(40, 420, 340, 250, "purple", "Android 스마트폰 (R2 트롤리)",
          ["CameraX + ML Kit 자세 감지", "대피자 인식 · 넘어짐 · 시야 이탈", "TTS 음성 안내 (한국어)", "셀피 방위 → 자동 에임 기준"],
          tsize=19)
    s.box(40, 740, 340, 150, "gray", "외부 브라우저", ["Cloudflare Worker · 터널", "보기 전용 · 비밀번호 로그인 시 조작"], tsize=19)

    s.box(470, 130, 560, 790, "white", None, [], r=20, sw=3)
    s.text(750, 168, "중계기 노트북 (맥) — 브로커 서버", 23, NAVY, 700)
    rows = [
        ("웹 서버 (Python 3.9 · Flask)", "상태 보관 · 판단 · 명령 생성 · REST API"),
        ("시나리오 · 경로", "재난 처리 · 경로 ①②③ · 층간 인수인계 · 보관함 출동"),
        ("위치 기반 주행 · R2 추종", "좌표 보정 · 미끄러짐 학습 · R1 발자국 2m 뒤 추종"),
        ("감시 · 예외 처리", "하트비트 → R4 투입 · 이탈 → 수동 조작 · 조도/흔들림"),
        ("웹 대시보드 (HTML · JS)", "트리거 · 모드/경로 선택 · 위치·도면 · 수동 조작"),
    ]
    y = 205
    for t, d in rows:
        s.box(500, y, 500, 108, "white", None, [], r=10, sw=2)
        s.text(522, y + 36, t, 19, INK, 700, "start")
        s.text(522, y + 72, d, 15, SUB, 400, "start")
        y += 126
    s.text(750, 888, "spherov2 (Python)로 BOLT 4대를 BLE로 직접 제어", 16, SUB)

    pos = {"R1": 210, "R2": 430, "R3": 650, "R4": 870}
    desc = {"R1": ("선두", "고른 경로를 위치 기반으로 주행", "매트릭스로 경보·방향 표시"),
            "R2": ("후방", "R1 발자국을 2m 뒤에서 추종", "트롤리 + 스마트폰 탑재"),
            "R3": ("1층 대기", "계단 경로(③) 인수인계", "1층 출구까지 유도"),
            "R4": ("예비 · 시각장애인 휴대", "고장 로봇 역할을 넘겨받음", "들고 걸을 때 R1 IR로 거리 감시")}
    for k, cy in pos.items():
        s.ellipse(1250, cy, 62, 40, k)
        a, b, c = desc[k]
        s.text(1330, cy - 26, a, 20, INK, 700, "start")
        s.text(1330, cy + 4, b, 15, SUB, 400, "start")
        s.text(1330, cy + 30, c, 15, SUB, 400, "start")
        s.line([(1030, 525), (1186, cy + (12 if cy < 525 else -12))], BLUE, 2.6)
    s.text(1100, 560, "BLE", 20, BLUE, 700)
    s.line([(1250, 252), (1250, 388)], RED, 3, arrow_start=True)
    s.text(1205, 320, "IR", 17, RED, 700)
    s.curve((1196, 230), (1110, 560), (1192, 852), RED, 2.6, "8 6")
    s.text(1128, 760, "IR", 15, RED, 700)

    s.line([(380, 245), (470, 245)], NAVY, 2.6)
    s.text(425, 225, "트리거", 15, NAVY, 700)
    s.line([(380, 545), (470, 545)], PURPLE, 2.6, "9 6", arrow_start=True)
    s.text(425, 505, "Wi-Fi", 15, PURPLE, 700)
    s.text(425, 585, "HTTP", 15, PURPLE, 700)
    s.line([(380, 815), (470, 815)], GRAY, 2.6, "9 6", arrow_start=True)
    s.text(425, 795, "인터넷", 15, GRAY, 700)

    s.box(40, 940, 1560, 82, "gray", None, [], r=12, sw=1.5)
    s.text(64, 962, "통신 역할 분담", 17, INK, 700, "start")
    s.text(64, 994, "BLE", 16, BLUE, 700, "start")
    s.text(110, 994, "중계기 ↔ 로봇 4대 — 트리거·주행·표시 명령, 위치(0.1초) 수신, 하트비트", 15, INK, 400, "start")
    s.text(720, 994, "IR", 16, RED, 700, "start")
    s.text(752, 994, "R1 송출 → R2·R4 수신, 약 1~3m — 이탈 감지", 15, INK, 400, "start")
    s.text(1140, 994, "Wi-Fi", 16, PURPLE, 700, "start")
    s.text(1196, 994, "폰 ↔ 중계기 — 감지 결과·프리뷰·TTS 문구", 15, INK, 400, "start")
    save("fig1_system", s)


# ── 2. 동작 순서도 ──────────────────────────────────────────────────────────
def flow():
    s = Svg(1320, 2330)
    s.text(660, 52, "재난 대피 안내 로봇 — 전체 동작 순서도 (v3)", 32, NAVY, 700)
    s.text(660, 90, "4조 잇다 · Sphero BOLT 4대 + 중계기 노트북 + R2 스마트폰", 17, SUB)
    cx, bw = 440, 440
    L = cx - bw / 2

    def node(y, h, kind, title, lines=()):
        s.box(L, y, bw, h, kind, title, lines, tsize=19, lsize=15)
        return y + h

    def side(y, h, kind, title, lines=()):
        s.box(800, y, 470, h, kind, title, lines, tsize=17, lsize=14)

    s.box(cx - 110, 125, 220, 62, "navy", None, [], r=30)
    s.text(cx, 156, "시작", 21, "#fff", 700)
    s.line([(cx, 187), (cx, 225)])
    node(225, 86, "blue", "서버 연결 · 위치 스트리밍 · 하트비트 감시", ["【IDLE】"])
    s.line([(cx, 311), (cx, 350)])
    s.diamond(cx, 410, 470, 120, "로봇 응답 정상?", ["하트비트 1초마다"])
    s.line([(cx + 235, 410), (800, 410)], RED)
    s.text(705, 390, "아니오", 15, RED, 700)
    side(355, 112, "red", "E5 로봇 고장 (3회 연속 미수신)", ["예비 R4가 그 역할을 넘겨받음", "자리에 놓고 에임 → 남은 경로 이어서 주행"])
    s.curve((1035, 467), (1040, 545), (L + bw + 4, 560), RED, 2.2, "8 6")
    s.line([(cx, 470), (cx, 515)])
    s.text(cx + 22, 492, "예", 15, NAVY, 700)
    node(515, 86, "blue", "방향 보정(자동 에임) · 보관함 출동 배치", ["(시연 준비 — 선택)"])
    s.line([(cx, 601), (cx, 640)])
    s.diamond(cx, 700, 470, 120, "트리거 성립?")
    s.add(f'<line x1="{cx + 235}" y1="700" x2="800" y2="700" stroke="{GRAY}" stroke-width="2" stroke-dasharray="4 5"/>')
    side(630, 140, "gray", "트리거 조건", ["정전: R1 조도 10 lux 미만 3초 (3초 미만은 E1 무시)", "화재: 대시보드 (수신반 신호 대신)",
                                          "지진: R1 2.5G 흔들림 → 멈춘 뒤 2초"])
    s.line([(L - 0, 700), (110, 700), (110, 558), (L - 2, 558)], GRAY, 2.2)
    s.label(110, 618, "아니오", 15, GRAY)
    s.label(110, 642, "(대기)", 14, GRAY, 400)
    s.line([(cx, 760), (cx, 805)])
    s.text(cx + 22, 782, "예", 15, NAVY, 700)
    node(805, 100, "blue", "안내 모드 · 경로 적용 【ARMED】", ["경보 화면 1.5초 + 첫 안내 음성", "일반 / 시각장애 / 노인 / 어린이"])
    s.line([(cx, 905), (cx, 945)])
    node(945, 100, "blue", "R1 경로 주행 + R2 좌표 추종 【GUIDING】", ["R1 위치 기반 주행 · 매트릭스 안내 화살표", "R2는 R1 발자국 2m 뒤, 꺾은 곳에서 꺾음"])
    s.line([(cx, 1045), (cx, 1090)])
    s.diamond(cx, 1150, 470, 120, "R2 이탈?", ["IR 2초 · 40cm 1초 · 3m 8초 · 6초 정체"])
    s.line([(cx + 235, 1150), (800, 1150)], RED)
    s.text(705, 1130, "예", 15, RED, 700)
    side(1095, 112, "red", "E2 수동 조작(원격) 전환", ["R2 정지 · 매트릭스 ? · 폰 음성 안내", "대시보드 WASD로 출구까지 안내"])
    s.line([(cx, 1210), (cx, 1255)])
    s.text(cx + 30, 1232, "아니오", 15, NAVY, 700)
    s.diamond(cx, 1315, 470, 120, "대피자 이탈?", ["카메라 2초 안 보임 · R4 IR 3초 끊김"])
    s.line([(cx + 235, 1315), (800, 1315)], RED)
    s.text(705, 1295, "예", 15, RED, 700)
    side(1260, 112, "red", "멈춤 음성 안내 · R1 ↓ 노랑", ["\"경로를 벗어났습니다…\" 반복", "다시 보이면 \"계속 가세요\""])
    s.line([(1270, 1316), (1300, 1316), (1300, 995), (L + bw + 4, 995)], RED, 2.2, "8 6")
    s.text(1205, 975, "돌아오면 유도 계속", 15, RED, 700)
    s.line([(cx, 1375), (cx, 1420)])
    s.text(cx + 30, 1397, "아니오", 15, NAVY, 700)
    s.diamond(cx, 1480, 470, 120, "위치 신호 정상?")
    s.line([(cx + 235, 1480), (800, 1480)], RED)
    s.text(705, 1460, "아니오", 15, RED, 700)
    side(1425, 112, "red", "E4 위치 끊김", ["저장 경로를 시간 기반으로 계속", "고장이면 E5로 (예비 R4 투입)"])
    s.line([(cx, 1540), (cx, 1585)])
    s.text(cx + 22, 1562, "예", 15, NAVY, 700)
    s.diamond(cx, 1645, 470, 120, "경로 끝 도착?")
    s.line([(cx - 235, 1645), (70, 1645), (70, 995), (L - 2, 995)], GRAY, 2.2)
    s.label(70, 1310, "아니오", 15, GRAY)
    s.label(70, 1334, "(유도 계속)", 14, GRAY, 400)
    s.line([(cx, 1705), (cx, 1750)])
    s.text(cx + 22, 1727, "예", 15, NAVY, 700)
    s.diamond(cx, 1810, 470, 120, "계단 경로(③)?")
    s.line([(cx + 235, 1810), (800, 1810)], GREEN)
    s.text(705, 1790, "예", 15, GREEN, 700)
    side(1755, 112, "green", "【HANDOFF】 R1 계단 앞 정지·↓ 표시", ["중계기가 R3 기동 → 1층 구간 유도", "(직진 7.5m → 우회전 7.5m)"])
    s.line([(1035, 1867), (1035, 1990), (L + bw + 4, 1990)], GREEN, 2.4)
    s.line([(cx, 1870), (cx, 1945)])
    s.text(cx + 30, 1905, "아니오", 15, NAVY, 700)
    s.box(L, 1945, bw, 92, "green", "【COMPLETE】 비상구 도착", ["초록 전체 표시 · 비상구 음성 안내"], tsize=19)
    s.line([(cx, 2037), (cx, 2080)])
    s.box(L, 2080, bw, 92, "blue", "상황 해제 → 평시 복귀", ["지나온 좌표를 되짚어 출발점으로 (R2 끝에 U턴)"], tsize=19)
    for i, (k, t) in enumerate((("blue", "처리"), ("gold", "판단"), ("red", "예외 처리"), ("green", "완료"))):
        x = 120 + i * 280
        s.box(x, 2235, 62, 32, k, None, [], r=8, sw=2)
        s.text(x + 78, 2251, t, 17, INK, 400, "start")
    save("fig2_flow", s)


# ── 3. Android 앱 구조 ───────────────────────────────────────────────────────
def android():
    s = Svg(1640, 860)
    s.text(820, 52, "R2 스마트폰 앱 (itda-spherocam) — 구조와 중계기 연동", 30, NAVY, 700)
    s.text(820, 90, "Kotlin · Jetpack Compose · CameraX · ML Kit Pose Detection · OkHttp · Android TTS", 17, SUB)
    s.box(40, 330, 220, 110, "blue", "MainActivity", ["세로 고정 · 권한 · TTS 연결"], tsize=19)
    s.box(330, 150, 330, 140, "blue", "FollowScreen (Compose)", ["카메라 프리뷰 + 스켈레톤", "방향 · 넘어짐 배너 · 마지막 음성"], tsize=18)
    s.box(330, 330, 330, 120, "navy", "FollowViewModel", ["StateFlow 상태 · 이벤트"], tsize=20, title_color="#fff")
    s.box(730, 130, 400, 150, "purple", "PersonDetector (ML Kit)", ["사람 유무 · 방향(면적·X 중심)", "넘어짐: 가로/세로 > 1.0 · 상체 기울기 60°"], tsize=18)
    s.box(730, 310, 400, 110, "purple", "SelfieHeadingTracker", ["셀피 카메라 정면 방위 · 기울기 품질"], tsize=18)
    s.box(730, 450, 400, 110, "purple", "GuideSpeaker (TTS)", ["한국어 음성 안내 — 중계기 문구 읽기"], tsize=18)
    s.box(730, 590, 400, 120, "blue", "BrokerClient (OkHttp)", ["브로커 주소 자동 찾기 · 요청 전송"], tsize=18)
    s.line([(260, 385), (330, 385)])
    s.line([(260, 360), (330, 240)])
    s.line([(495, 330), (495, 292)], NAVY, 2.4, arrow_start=True)
    s.text(560, 310, "상태", 14, SUB)
    for y in (205, 365, 505, 650):
        s.line([(660, 390), (730, y)], NAVY, 2.2)
    s.box(1210, 140, 400, 560, "white", None, [], r=18, sw=2.5)
    s.text(1410, 176, "중계기(브로커) API", 21, NAVY, 700)
    apis = [("POST /api/follow/direction", "0.1초 · 방향 · 사람 · 넘어짐"), ("POST /api/follow/preview", "JPEG 프레임 → 대시보드 미리보기"),
            ("POST /api/phone/heading", "0.5초 · 방위 → 응답에 TTS 문구"), ("POST /api/follow/toggle", "감지 켜기 / 끄기"),
            ("GET /api/discover · /api/auth", "브로커 주소 찾기 · 연결 확인")]
    y = 215
    for a, d in apis:
        s.box(1235, y, 350, 84, "gray", None, [], r=10, sw=1.5)
        s.text(1255, y + 28, a, 15, INK, 700, "start")
        s.text(1255, y + 58, d, 14, SUB, 400, "start")
        y += 94
    s.line([(1132, 650), (1208, 650)], PURPLE, 2.6, "7 5", arrow_start=True)
    s.text(1170, 622, "Wi-Fi", 13, PURPLE, 700)
    s.text(1170, 678, "HTTP", 13, PURPLE, 700)
    s.curve((1208, 445), (1180, 470), (1132, 500), PURPLE, 2.2, "6 5")
    s.text(1170, 425, "TTS", 13, PURPLE, 700)
    s.text(1170, 442, "문구", 13, PURPLE, 700)
    s.box(40, 760, 1570, 72, "gray", None, [], r=12, sw=1.5)
    s.text(64, 796, "흐름 — 카메라 프레임 → 자세 감지 → (방향·사람·넘어짐) 중계기로 전송 → 중계기가 판단해 로봇 제어·음성 문구 결정 → "
                    "폰이 방위 보고 응답으로 받은 새 문구를 TTS로 읽음", 15, INK, 400, "start")
    save("fig3_android", s)


# ── 4. 브로커 모듈 구조 ──────────────────────────────────────────────────────
def broker():
    s = Svg(1640, 1000)
    s.text(820, 52, "중계기(브로커) 소프트웨어 구조 — bandi 패키지", 30, NAVY, 700)
    s.text(820, 90, "Python 3.9 · Flask · spherov2 — 위 계층이 아래 계층을 가져다 씀 (순환 없음)", 17, SUB)
    layers = [
        ("웹 · 대시보드", "gray", [("web/pages", "대시보드 화면"), ("web/api_*", "시스템·로봇·수동·카메라 API"),
                               ("web/auth", "외부 접속 보호"), ("frontend", "HTML · JS")]),
        ("시나리오 · 연결", "gold", [("scenario", "재난 처리 · 인수인계"), ("deploy", "보관함 출동"), ("aim", "나침반 자동 에임"),
                                ("ble", "BLE 연결 · 스트리밍 · 지진")]),
        ("감시 · 예외", "red", [("light", "조도 → 정전"), ("spare", "하트비트 → R4 투입"), ("r4", "시각장애인 휴대 R4"),
                             ("camera", "넘어짐 · 시야 이탈")]),
        ("주행", "blue", [("follow", "R2 발자국 추종 · 모서리"), ("manual", "수동 조작 · TTS 큐"), ("nav", "위치 기반 주행 · 평시 복귀"),
                        ("matrix", "매트릭스 그림")]),
        ("기반", "green", [("hw", "LED · 주행 명령 · 위치 변환"), ("state", "공유 상태 · 로그 · 설정 저장"),
                         ("config", "경로 · 모드 · 재난 · 예외 정의"), ("app", "진입점 · 스레드 시작")]),
    ]
    y = 130
    for name, kind, mods in layers:
        s.box(40, y, 1560, 150, kind, None, [], r=16, sw=2.2)
        s.text(70, y + 75, name, 20, STROKE[kind], 700, "start")
        x = 260
        for m, d in mods:
            s.box(x, y + 22, 320, 106, "white", None, [], r=10, sw=1.8)
            s.text(x + 160, y + 58, m, 19, INK, 700)
            s.text(x + 160, y + 94, d, 15, SUB)
            x += 335
        y += 170
    s.text(820, 980, "BOLT 4대는 hw → spherov2 → BLE로, 스마트폰은 web/api_camera(HTTP)로 연결된다", 16, SUB)
    save("fig4_broker", s)


if __name__ == "__main__":
    system()
    flow()
    android()
    broker()
