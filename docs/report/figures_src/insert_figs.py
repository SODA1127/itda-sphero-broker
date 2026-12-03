"""3장에 그림 넣기 — 문단 글로 위치를 찾아 바로 뒤에 그림 + 캡션"""
import copy
import os
import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
src, dst, figdir = sys.argv[1], sys.argv[2], sys.argv[3]
d = docx.Document(src)
body = d.element.body
sec = d.sections[0]
usable = (sec.page_width - sec.left_margin - sec.right_margin) / 360000   # cm


def ptext(e):
    return ''.join(t.text or '' for t in e.iter(W + 't'))


def find(starts, after=None):
    """3장 안에서 글이 starts로 시작하는 문단/표"""
    on = False
    for e in body.iterchildren():
        t = ptext(e)
        if t.startswith('3. 로봇 설계'):
            on = True
        if t.startswith('4. 실험 결과'):
            break
        if on and t.strip().startswith(starts):
            return e
    raise KeyError(starts)


def insert_figure(anchor, img, caption, width_cm):
    width_cm = min(width_cm, usable)
    pic = d.add_paragraph()
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.paragraph_format.space_before = Pt(8)
    pic.add_run().add_picture(os.path.join(figdir, img), width=Cm(width_cm))
    cap = d.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)
    r = cap.add_run(caption)
    r.font.size = Pt(9.5)
    r.bold = True
    anchor.addnext(pic._p)
    pic._p.addnext(cap._p)
    return cap._p


a = find('외부 접속: Cloudflare')
a = insert_figure(a, 'fig1_system.png', '그림 3-1. 시스템 구성도', 16.5)
a = insert_figure(a, 'fig4_broker.png', '그림 3-2. 중계기(브로커) 소프트웨어 구조', 16.5)
a = insert_figure(a, 'fig3_android.png', '그림 3-3. R2 스마트폰 앱 구조와 중계기 연동', 16.5)

a = find('자.  보관함 출동 배치')
insert_figure(a, 'dashboard-guiding.png', '그림 3-4. 웹 대시보드 — 화재 발생 시 2층 R1·R2 유도 화면', 16.0)

a = find('라.  셀피 카메라 방위 전송')
insert_figure(a, 'app_fallen_phone.png', '그림 3-5. R2 스마트폰 앱 — 자세 감지(스켈레톤)와 넘어짐 경고', 5.5)

t = find('진행 단계')            # 2-3 단계별 동작 표
insert_figure(t, 'fig2_flow.png', '그림 3-6. 전체 동작 순서도', 13.0)

a = find('※ 그림은 연결할 때')       # 2-6 매트릭스 표 아래 설명
insert_figure(a, 'fig5_matrix.png', '그림 3-7. LED 매트릭스 상황별 화면 — 실제 그림과 색 (대시보드 미리보기와 같은 데이터)', 16.5)

d.save(dst)
print('saved', dst, f'(본문 폭 {usable:.1f}cm)')
