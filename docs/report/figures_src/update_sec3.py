"""보고서 3장(로봇 설계 및 구현)만 실제 구현(itda-sphero-broker main)에 맞게 고쳐 새 docx로 저장"""
import copy
import sys

import docx
from docx.oxml.ns import qn

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
src, dst = sys.argv[1], sys.argv[2]
d = docx.Document(src)
body = d.element.body
el = list(body.iterchildren())          # 덤프 때의 순번 그대로 (수정 전 목록)


def ptext(p):
    return ''.join(t.text or '' for t in p.iter(W + 't'))


def set_text(p, text):
    """문단 서식은 그대로, 첫 글자 칸에 새 글을 넣고 나머지는 비움"""
    ts = list(p.iter(W + 't'))
    if not ts:                                # 빈 문단 — 글자 칸을 새로 만듦
        from lxml import etree
        r = etree.SubElement(p, W + 'r')
        t = etree.SubElement(r, W + 't')
        ts = [t]
    ts[0].text = text
    ts[0].set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    for t in ts[1:]:
        t.text = ''


def add_after(ref, text):
    """ref 문단을 복사해 바로 뒤에 넣고 글을 바꿈 (주석 표시는 복사하지 않음)"""
    new = copy.deepcopy(ref)
    for tag in ('commentRangeStart', 'commentRangeEnd', 'commentReference', 'bookmarkStart', 'bookmarkEnd'):
        for x in list(new.iter(W + tag)):
            x.getparent().remove(x)
    ref.addnext(new)
    set_text(new, text)
    return new


def set_list(first, lines, existing):
    """first 다음에 오는 existing 문단들을 lines로 — 모자라면 마지막 문단을 복사해 늘리고, 남으면 지움"""
    paras = list(existing)
    for i, line in enumerate(lines):
        if i < len(paras):
            set_text(paras[i], line)
        else:
            paras.append(add_after(paras[-1], line))
    for p in paras[len(lines):]:
        p.getparent().remove(p)


def cell(tbl, r, c):
    return tbl.findall(W + 'tr')[r].findall(W + 'tc')[c]


def set_cell(tc, lines):
    ps = [p for p in tc.findall(W + 'p')]
    keep = [p for p in ps if list(p.iter(W + 't'))] or ps
    if isinstance(lines, str):
        lines = [lines]
    for i, line in enumerate(lines):
        if i < len(keep):
            set_text(keep[i], line)
        else:
            keep.append(add_after(keep[-1], line))
    for p in ps:
        if p not in keep[:len(lines)]:
            p.getparent().remove(p)


def add_row(tbl, values):
    rows = tbl.findall(W + 'tr')
    new = copy.deepcopy(rows[-1])
    rows[-1].addnext(new)
    for tc, v in zip(new.findall(W + 'tc'), values):
        set_cell(tc, v)
    return new


def check(i, starts):
    assert ptext(el[i]).startswith(starts), (i, ptext(el[i])[:40])


# ── 1) 시스템 설계 ───────────────────────────────────────────────────────────
check(67, 'Sphero Bolt 4대')
set_text(el[67], 'Sphero BOLT 4대(R1 선두, R2 후방, R3 1층, R4 예비·시각장애인 휴대), '
                 'R2용 스마트폰 트롤리, 노트북(맥 — 중계기 서버), Android 스마트폰(R2 트롤리 탑재), '
                 '스피로 보관함 2개(2층 중형·1층 소형, 상부 점자 블록)')

check(70, '중앙 서버 BLE')
set_list(el[70], [
    '중계기 서버(브로커): Python 3.9 + Flask, spherov2 라이브러리로 로봇 4대를 블루투스(BLE)로 동시에 제어',
    '웹 대시보드(HTML·JavaScript): 재난 트리거, 안내 대상 모드·대피 경로 선택, 로봇 위치·상태·도면, 수동 조작, 주행 설정',
    'Android 앱(Kotlin): CameraX + ML Kit 자세 감지로 대피자 인식·넘어짐 감지, TTS 음성 안내, 셀피 방위 전송',
    '외부 접속: Cloudflare Worker·터널 — 외부에서는 보기 전용, 비밀번호 로그인 시 조작',
], [el[70]])

check(73, '(1)')
set_list(el[73], [
    '가.  위치 센서(locator) 기반 경로 주행 — 구간 끝 좌표까지 보정하며 이동, 멈춘 뒤 미끄러짐을 속도별로 학습해 보정',
    '나.  조도 센서(정전)·가속도계(지진)로 재난 상황 감지 후 중계기로 전달',
    '다.  8×8 매트릭스와 LED로 재난 경보·안내 방향·계단·비상구 등 상황별 그림 표시',
    '라.  IR 송수신 — R1이 송출하고 R2·R4가 수신해 앞 로봇과 떨어졌는지 확인',
], [el[74], el[75], el[76]])

check(77, '(2)')
set_list(el[77], [
    '가.  재난 신호 수신(대시보드·조도·가속도) 및 재난 상태 판단',
    '나.  스피로 로봇에게 블루투스 주행·표시 명령, 위치(0.1초 간격) 수신',
    '다.  대시보드로 안내 대상 모드(일반·어린이·시각장애인·노인)와 대피 경로(① 최단 ② 보이드 우회 ③ 계단→1층) 선택',
    '라.  모니터링 — 로봇 위치·상태, 이벤트 로그, R2 카메라 미리보기',
    '마.  비상정지',
    '바.  로봇 고장 감지(하트비트) 및 예비 로봇 투입',
    '사.  스피로 로봇 원격 운전(수동 조작), 자동 주행 중 R2 방향 미세 조정(5°)',
    '아.  상황 해제 시 지나온 좌표를 되짚어 출발점으로 복귀(평시 복귀)',
    '자.  보관함 출동 배치, 나침반 자동 에임(스마트폰 셀피 방향을 0°로)',
], [el[78], el[79], el[80], el[81], el[82], el[83], el[84]])

check(85, '(3)')
set_list(el[85], [
    '가.  게이트웨이 스피커 TTS(TEXT TO SPEECH) 음성 안내',
    '나.  사람 넘어짐 감지',
    '다.  대피자 시야 이탈 감지 — 시각장애인 모드에서 음성으로 멈춤·복귀 안내',
    '라.  셀피 카메라 방위 전송(로봇 방향 보정 기준)',
], [el[86], el[87]])

# ── 2-1) 재난 대피 로봇 구성 ──────────────────────────────────────────────────
t97 = el[97]
set_cell(cell(t97, 1, 1), ['R4', '예비 로봇 · 시각장애인 휴대 로봇'])
tc = cell(t97, 2, 0)
ps = [p for p in tc.findall(W + 'p') if ptext(p).strip()]
assert ptext(ps[0]).startswith('1. R1') and ptext(ps[-1]).startswith('*'), [ptext(p)[:10] for p in ps]
set_text(ps[0], '1. R1은 대시보드에서 고른 2층 경로를 위치 센서 기반으로 주행하여 2층 출구 또는 1층으로 통하는 계단 앞까지 안내한다.')
set_text(ps[1], '2. R2는 R1이 실제로 지나간 좌표(발자국)를 일정 간격(기본 2m) 뒤에서 따라가며 R1이 꺾은 지점에서 똑같이 꺾는다. '
                'IR로는 R1을 계속 인식하는지(이탈 여부)를 확인하고, 스마트폰으로 TTS 음성 안내와 넘어짐·시야 이탈 감지를 한다.')
set_text(ps[2], '3. R3는 계단 경로(③)일 때 R1의 안내를 인수인계받아 1층 출구까지 안내한다.')
set_text(ps[3], '4. R4는 예비 로봇으로, 다른 로봇이 고장 나면 그 역할을 넘겨받는다. 시각장애인 모드에서는 시각장애인이 보관함 상부의 '
                '점자 블록으로 R4 칸을 찾아 R4를 들고 R1·R2와 함께 이동한다. R4는 들어 올림을 가속도로 감지하고, R1의 IR 신호를 '
                '3초 이상 받지 못하면 멀어진 것으로 보아 R2 스마트폰이 멈추라고 음성으로 안내한다.')
set_text(ps[-1], '* 스피로 보관함은 소화전 아래에 위치하며, 2층에 중형 보관함 1개(R1, R2, R4), 1층에 소형 보관함 1개(R3)가 있다.')
add_after(ps[-1], '* 보관함 출동: R1·R2가 보관함에서 0.8m 나와 왼쪽으로 꺾어 R1 앞·R2 뒤로 한 줄로 선 뒤, 지금 방향을 0°로 다시 잡고 재난 트리거를 기다린다.')

t99 = el[99]
set_cell(cell(t99, 1, 1), ['R1 조도 센서 10 lux 미만이 3초 이상 지속', '(3초 미만은 오인식으로 무시)'])
set_cell(cell(t99, 1, 2), ['수신반 역할을 대체하는 서버 신호 수신', '(대시보드 화재 트리거)'])
set_cell(cell(t99, 1, 3), ['R1 가속도계 2.5G 이상 흔들림'])
set_cell(cell(t99, 2, 1), ['즉시 — 경보 화면 1.5초 후 출발'])
set_cell(cell(t99, 2, 2), ['즉시 — 경보 화면 1.5초 후 출발,', '꺾을 때마다 방향 음성 안내'])
set_cell(cell(t99, 2, 3), ['흔들리는 동안 위험 안내 음성,', '진동이 2초 멈추면 출발'])
set_cell(cell(t99, 3, 1), ['대시보드에서 고른 경로', '(기본: ① 최단 — 2층 출구)'])
set_cell(cell(t99, 3, 2), ['발화 위치를 피하는 경로를', '대시보드에서 선택(① ② ③)'])
set_cell(cell(t99, 3, 3), ['막힌 곳을 피하는 경로를', '대시보드에서 선택(① ② ③)'])

# ── 2-2) 통신 ────────────────────────────────────────────────────────────────
t102 = el[102]
set_cell(cell(t102, 1, 1), 'R1이 송출, R2·R4가 수신 — 앞 로봇과 떨어졌는지(이탈) 감지 (간격 유지는 위치 좌표로)')
set_cell(cell(t102, 1, 2), '약 1~3m. R2는 2초, R4는 3초 끊기면 이탈')
set_cell(cell(t102, 2, 1), '트리거·주행·표시 명령, 위치(0.1초) 수신, 층간 인수인계, 하트비트·예비 로봇 투입')
set_cell(cell(t102, 2, 2), '로봇별 연결, 1·2층 거리 커버')
add_row(t102, ['Wi-Fi (HTTP)', '스마트폰 ↔ 중계기 — 카메라 감지 결과, TTS 문구, 셀피 방위', '0.1~0.5초 간격'])

# ── 2-3) 단계별 동작 ──────────────────────────────────────────────────────────
t108 = el[108]
rows = {
    1: ['대기', '로봇 연결·위치 수신, 하트비트 감시', '보관함 정지, LED 소등', '정지 상태 유지', '1층 거점 정지 대기'],
    2: ['감지', '트리거 판정(조도·가속도·대시보드) 및 모드 설정', '매트릭스 재난 경보 표시', '스마트폰 첫 안내 음성', '-'],
    3: ['유도', '고른 경로 주행 명령', '위치 기반으로 경로 주행, 안내 화살표 표시', 'R1 좌표 추종(2m 간격)', '대기 상태 유지'],
    4: ['구간 주행', '위치 집계·모니터링, 이탈·뒤처짐 감시', '모서리 앞 정지 후 회전(화재 시 방향 음성)',
        'R1이 꺾은 지점에서 정지·회전, 넘어짐·시야 이탈 감시', '대기 상태 유지'],
    5: ['인수인계\n(1층 안내 필요 시)', 'R1 도달 확인 후 R3 기동', '계단 앞 정지, 하향 표시', 'R1 후방 1m 정지', '1층 대피 유도 시작'],
    6: ['완료', '로그 기록, 상황 해제 시 평시 복귀', '2층 출구 도착 시 초록 표시·비상구 음성', 'R1 후방 1m 정지', '출구 앞 정지 완료'],
}
for r, vals in rows.items():
    for c, v in enumerate(vals):
        if r == 5 and c == 0:
            continue                       # 원래 두 줄 표기 유지
        set_cell(cell(t108, r, c), v)

# ── 2-4) 모드 선택 ────────────────────────────────────────────────────────────
t111 = el[111]
set_cell(cell(t111, 2, 2), '화살표 2초·얼굴 1초 반복')
set_cell(cell(t111, 3, 2), '최대 밝기 화살표 깜빡임')
set_cell(cell(t111, 4, 2), '큰 화살표')
# 표 뒤 문단은 본문 문단(el[96])을 복사해 넣음
ref = copy.deepcopy(el[96])
t111.addnext(ref)
set_text(ref, '※ 속도는 기본 속도(100)에 모드 배율을 곱한 값이다. 트롤리를 끄는 R2는 저속에서 실제 속도가 더 떨어지므로 '
              '느린 모드(어린이·시각장애인·노인)에서 1.2배로 보정한다.')

# ── 2-5) 예외 처리 ────────────────────────────────────────────────────────────
check(114, '(1)')
check(115, '(2)')
set_text(el[114], '(1)  경로 이탈 – R2가 ① R1 IR 신호 2초 끊김, ② R1 경로에서 40cm 넘게 1초 벗어남, ③ R1보다 3m 넘게 8초 뒤처짐, '
                  '④ 6초 동안 전진하지 못함 중 하나에 해당하면 자동 주행을 멈추고 수동 조작(원격)으로 전환하여 출구까지 안내한다.')
set_text(el[115], '(2)  로봇 하드웨어 고장 – 하트비트(1초마다 응답 확인)가 3회 연속 미수신되면 고장으로 판정하고 R4 예비 로봇이 그 역할을 '
                  '넘겨받는다. 운영자가 R4를 멈춘 자리에 놓고 방향을 보정하면 남은 경로를 이어서 주행한다.')
p3 = add_after(el[115], '(3)  센서 오인식 – 조도 하강이 3초 미만이면 정전으로 보지 않고 무시한다.')
p4 = add_after(p3, '(4)  통신 단절 – 위치 신호가 끊기면 저장된 경로를 시간 기반으로 계속 주행한다.')
add_after(p4, '(5)  시각장애인 이탈 – 시각장애인이 든 R4가 R1의 IR 신호를 3초 이상 받지 못하면 R2 스마트폰이 멈추라고 음성으로 '
              '안내하고, 다시 가까워지면 계속 걸으라고 안내한다.')

# ── 2-6) 매트릭스 표시 — 통신 표 모양을 복사해 새 표 ─────────────────────────────
check(117, '2-6)')
mt = copy.deepcopy(t102)
trs = mt.findall(W + 'tr')
for tr in trs[2:]:
    mt.remove(tr)                          # 머리 + 한 줄만 남김
set_cell(cell(mt, 0, 0), '상황')
set_cell(cell(mt, 0, 1), '매트릭스 그림')
set_cell(cell(mt, 0, 2), '색 · 표시 방식')
matrix_rows = [
    ('화재 경보', '불꽃', '빨강 깜빡임 1.5초'),
    ('지진 경보', '물결', '주황 깜빡임, 흔들리는 동안'),
    ('정전 경보', '전구', '흰색 깜빡임 1.5초'),
    ('길 안내 · 일반', '화살표', '초록 켜 둠'),
    ('길 안내 · 시각장애인', '화살표', '초록 최대 밝기 깜빡임'),
    ('길 안내 · 노인', '큰 화살표', '초록 켜 둠'),
    ('길 안내 · 어린이', '화살표 · 얼굴', '화살표 2초 · 얼굴 1초 반복'),
    ('대피자가 안 따라옴', '사람', '노랑 깜빡임 (R1)'),
    ('계단 앞 도착', '계단', '초록 켜 둠'),
    ('비상 정지', '전체', '빨강 전체'),
    ('비상구 도착', '전체', '초록 전체'),
    ('평시 복귀', '화살표', '흐린 흰색'),
]
first = mt.findall(W + 'tr')[1]
for i, vals in enumerate(matrix_rows):
    if i == 0:
        for tc, v in zip(first.findall(W + 'tc'), vals):
            set_cell(tc, v)
    else:
        add_row(mt, vals)
el[117].addnext(mt)
cap = copy.deepcopy(el[96])
mt.addnext(cap)
set_text(cap, '※ 그림은 연결할 때 로봇에 애니메이션으로 한 번 저장해 두고, 상황이 바뀔 때 재생 명령 하나만 보내 주행 중 통신량을 줄인다. '
              '매트릭스 위쪽이 로봇이 가는 방향이 되도록 그림을 270° 돌려 표시한다.')

d.save(dst)
print('saved', dst)
