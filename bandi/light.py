"""정전 감지 — 감지 로봇(R4, 없으면 R1) 조도 센서가 BLACKOUT_LUX 미만을 BLACKOUT_SEC 이상 읽으면 정전 신호

위치 스트리밍(주행에 쓰는 locator) 설정은 건드리지 않도록 조도는 따로 LIGHT_POLL_SEC마다 읽는다.
3초가 되기 전에 다시 밝아지면 센서 오인식(E1)으로 보고 무시한다 — 손으로 가리기·그림자 등.
시뮬레이션 모드에서는 대시보드가 넣어 준 가짜 조도(state['sim_lux'])로 같은 판단을 한다.
"""

import threading
import time

from .config import BLACKOUT_LUX, BLACKOUT_RESET_LUX, BLACKOUT_SEC, E1_MIN_DIP_SEC, LIGHT_POLL_SEC
from .state import _state_lock, log_event, raise_exception, state

_dark = {"since": None, "fired": False, "min": None}
_dark_lock = threading.Lock()


def on_lux(lux, now=None):
    """조도 값 하나 처리 — 3초 넘게 어두우면 정전 신호, 그 전에 밝아지면 E1"""
    from .scenario import trigger_signal          # scenario ↔ light 순환 import 방지
    now = now or time.time()
    with _state_lock:
        state["lux"] = round(lux, 1)
    fire, ignored = None, None
    with _dark_lock:
        d = _dark
        if lux < BLACKOUT_LUX:
            if d["since"] is None:
                d.update(since=now, fired=False, min=lux)
            d["min"] = min(d["min"], lux)
            dur = now - d["since"]
            if not d["fired"] and dur >= BLACKOUT_SEC and state["light_detect"]:
                d["fired"] = True
                fire = (dur, d["min"])
        elif lux >= BLACKOUT_RESET_LUX and d["since"] is not None:     # 다시 밝아짐 (경계에서 깜빡이지 않게 여유)
            dur = now - d["since"]
            if not d["fired"] and dur >= E1_MIN_DIP_SEC and state["light_detect"]:
                ignored = dur
            d.update(since=None, fired=False, min=None)
    if fire:
        dur, mn = fire
        trigger_signal(f"{state.get('sense_robot') or 'R1'} 조도 {mn:.0f} lux · {dur:.1f}초", "black")
    elif ignored is not None:
        raise_exception("E1", f"조도 {BLACKOUT_LUX:g} lux 미만 {ignored:.1f}초 — 3초 미만이라 정전 아님")


def light_loop(bolt, stop_evt, sim=False, who="R1"):
    """감지 로봇 조도를 주기적으로 읽음 (stop_evt가 set되면 끝)"""
    warned = False
    while not stop_evt.wait(LIGHT_POLL_SEC):
        if sim:
            if any(state[k]["connected"] for k in ("floor2", "rear", "floor1")):
                continue                              # --sim으로 켠 뒤 실제 로봇 연결 — 실제 R1 조도 루프가 맡음
            lux = state.get("sim_lux")
            if lux is None:
                continue
        else:
            try:
                lux = float(bolt.get_ambient_light_sensor_value())
            except Exception as e:
                if not warned:
                    warned = True
                    log_event(f"⚠ {who} 조도 센서 읽기 실패 — 정전 자동 감지 꺼짐 ({e})")
                continue
            if warned:
                warned = False
                log_event(f"💡 {who} 조도 센서 다시 읽힘")
        on_lux(lux)
    with _state_lock:
        state["lux"] = None


def start(bolt, stop_evt, sim=False, who="R1"):
    with _dark_lock:
        _dark.update(since=None, fired=False, min=None)
    with _state_lock:
        state["sense_robot"] = who
    threading.Thread(target=light_loop, args=(bolt, stop_evt, sim, who), daemon=True).start()
    log_event(f"💡 {who} 조도 감시 시작 — {BLACKOUT_LUX:g} lux 미만 {BLACKOUT_SEC:g}초면 정전"
              + (" (시뮬레이션: 대시보드 조도 입력)" if sim else ""))
