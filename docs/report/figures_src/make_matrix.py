"""LED 매트릭스 상황별 화면 그림 — bandi.matrix.catalog()(대시보드 미리보기와 같은 데이터)로 8×8 LED를 그림

python3.9 make_matrix.py → fig5_matrix.html (headless Chrome으로 PNG 캡처)
그림은 로봇에 올리기 전 원본 방향 (위쪽 = 로봇이 가는 방향). 로봇에는 MATRIX_ROTATE_DEG만큼 돌려 저장됨
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
from bandi.matrix import catalog  # noqa: E402

FONT = "'Apple SD Gothic Neo','Noto Sans KR',sans-serif"


def panel(frame, color, size=13, gap=3):
    cells = []
    for r in range(8):
        for c in range(8):
            on = frame is not None and frame[r][c] == "#"
            glow = f"box-shadow:0 0 6px {color};" if on and color.lower() not in ("#5a5a5a",) else ""
            cells.append(f'<i style="background:{color if on else "#2a2f38"};{glow}"></i>')
    return (f'<div class="px" style="grid-template-columns:repeat(8,{size}px);grid-auto-rows:{size}px;gap:{gap}px">'
            + "".join(cells) + "</div>")


def card(p):
    frames = p["frames"]
    seq = []
    size, gap = {1: 13, 2: 11, 3: 8}.get(len(frames), 8), {1: 3, 2: 3, 3: 2}.get(len(frames), 2)
    for i, f in enumerate(frames):
        if i:
            seq.append('<span class="ar">→</span>')
        seq.append(panel(f, p["color"], size, gap))
    timing = "켜 둠" if len(frames) == 1 else f"{p['fps']}장/초 반복"
    return (f'<div class="card"><div class="seq">{"".join(seq)}</div>'
            f'<b>{p["label"]}</b><small>{p["desc"]}</small><em>{timing}</em></div>')


def main():
    REPORT_SKIP = {"return"}   # 평시 복귀는 시연에서 빠져 보고서 그림에서 뺌
    cards = "".join(card(p) for p in catalog() if p["name"] not in REPORT_SKIP)
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;background:#fff;font-family:{FONT};color:#1f2937}}
.wrap{{width:1600px;padding:34px 40px 30px;box-sizing:border-box}}
h1{{margin:0;text-align:center;font-size:31px;color:#1e3a5f}}
.sub{{text-align:center;color:#6b7280;font-size:17px;margin:12px 0 28px}}
.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px}}
.card{{border:2px solid #d4d9e1;border-radius:14px;padding:18px 12px 14px;display:flex;flex-direction:column;
      align-items:center;background:#f8fafc}}
.seq{{display:flex;align-items:center;gap:6px;background:#151a21;border-radius:12px;padding:12px 14px;height:150px;box-sizing:border-box}}
.px{{display:grid}} .px i{{display:block;border-radius:50%}}
.ar{{color:#8b95a5;font-size:20px;font-weight:700}}
b{{margin-top:13px;font-size:19px}} small{{margin-top:6px;font-size:15px;color:#6b7280}}
em{{margin-top:4px;font-style:normal;font-size:13px;color:#9aa3af}}
.foot{{margin-top:22px;color:#6b7280;font-size:15px;text-align:center}}
</style></head><body><div class="wrap">
<h1>Sphero BOLT 8×8 LED 매트릭스 — 상황별 화면</h1>
<div class="sub">중계기가 상황마다 한 화면을 골라 로봇에 띄움 · 깜빡임·번갈아 보이기는 로봇이 스스로 반복 (주행 중 BLE 명령 최소화)</div>
<div class="grid">{cards}</div>
<div class="foot">그림 위쪽 = 로봇이 가는 방향 · 번호(②⑤⑩⑫⑬⑭)는 LED 매트릭스 수정안의 '재난별 동작' 순서</div>
</div></body></html>"""
    with open(os.path.join(HERE, "fig5_matrix.html"), "w", encoding="utf-8") as f:
        f.write(html)
    print("fig5_matrix.html", len(catalog()), "patterns")


if __name__ == "__main__":
    main()
