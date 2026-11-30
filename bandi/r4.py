"""R4 — 시각장애인이 수납함에서 꺼내 들고 걷는 로봇

시각장애인은 수납함 위 점자 블록으로 R4 칸을 찾아 R4를 들고 R1·R2와 함께 걷는다.
- 들어 올림: R4 가속도가 1G에서 크게 벗어나면 '들림' → (시각장애 모드면) 폰 음성 안내
- 거리 감시: 시각장애 모드로 R1·R2가 안내하는 동안 R1이 IR을 송출하고 R4 IR 수신기가 읽는다.
  한 번 잡힌 뒤 R4_LOST_SEC 동안 R1 신호가 안 잡히면 '멀어짐' → R2 폰이 음성으로 멈추라고 안내,
  다시 잡히면 '가까워짐' 안내. (BOLT IR 원거리 채널은 약 1~3m)
시뮬레이션 모드에서는 대시보드 버튼(들기·멀어짐)으로 같은 흐름을 시험한다.
"""

import threading
import time

from .config import (
    R4_ARM_SEC,
    R4_BACK_TTS,
    R4_LOST_SEC,
    R4_LOST_TTS,
    R4_PICKUP_G,
    R4_PICKUP_TTS,
    R4_POLL_SEC,
    R4_REPEAT_SEC,
    R4_REPEAT_TTS,
)
from .hw import _is_real
from .manual import _queue_tts
from .state import _state_lock, log_event, raise_exception, rt, state

_mon = {"active": False, "t0": 0.0, "seen_ts": None, "ever": False, "lost_ts": None,
        "alert_ts": None, "warned": False, "ir_mine": False}


def _set(**kw):
    with _state_lock:
        state["spare"].update(**kw)


def _blind_guiding():
    """시각장애 모드로 R1·R2가 안내 중인지"""
    return state["target"] == "blind" and (state["floor2"]["moving"] or state["rear"]["moving"])


def on_accel(data):
    """R4 가속도 콜백 — 1G에서 R4_PICKUP_G 넘게 벗어나면 들어 올린 것으로"""
    if not isinstance(data, dict) or "accelerometer" not in data:
        return                         # 다른 역할로 투입돼 위치만 받는 중
    try:
        acc = data.get("accelerometer", {})
        g = (float(acc.get("x", 0) or 0) ** 2 + float(acc.get("y", 0) or 0) ** 2
             + float(acc.get("z", 0) or 0) ** 2) ** 0.5
    except Exception:
        return
    if abs(g - 1.0) > R4_PICKUP_G:
        mark_pickup(f"{g:.2f}G")


def mark_pickup(why=""):
    if state["spare"]["carried"]:
        return
    _set(carried=True)
    log_event("🦯 R4 들어 올림 감지" + (f" ({why})" if why else ""))
    if state["target"] == "blind":
        _queue_tts(R4_PICKUP_TTS)


def reset():
    """상황 해제·리셋 — 다시 수납함에 둔 것으로"""
    _set(carried=False, ir="off")


def _r1_ir(start):
    """R1 IR 송출 켜기/끄기 — R2 따라가기와 같은 채널 (rt.r1_ir_on으로 공유)"""
    if not _is_real(rt.bolt_2f):
        return False
    try:
        from spherov2.commands.sensor import Sensor
        from .follow import IR_FAR_CH, IR_NEAR_CH, _ir_cmd
        if start:
            _ir_cmd(Sensor.start_robot_to_robot_infrared_broadcasting, rt.bolt_2f, IR_FAR_CH, IR_NEAR_CH)
        else:
            _ir_cmd(Sensor.stop_robot_to_robot_infrared_broadcasting, rt.bolt_2f)
        rt.r1_ir_on = start
        return True
    except Exception as e:
        log_event(f"  🦯 R1 IR {'송출' if start else '중지'} 실패: {e}")
        return False


def _r4_sees_r1(sim):
    if sim:
        return state.get("r4_sim_seen", True)
    try:
        from spherov2.commands.sensor import Sensor
        from .follow import _ir_cmd
        r = _ir_cmd(Sensor.get_bot_to_bot_infrared_readings, rt.bolt_r4)
        return any(bool(v) for v in r)
    except Exception:
        return None


def _begin(sim):
    _mon.update(active=True, t0=time.time(), seen_ts=None, ever=False, lost_ts=None,
                alert_ts=None, warned=False, ir_mine=False)
    if not sim and not rt.r1_ir_on:
        _mon["ir_mine"] = _r1_ir(True)
    _set(ir="wait")
    log_event("🦯 R4 거리 감시 시작 — R4가 R1 IR을 놓치면 멈추라고 음성 안내")


def _end():
    _mon["active"] = False
    if _mon["ir_mine"] and not state["rear"]["moving"]:      # R2 따라가기가 IR을 쓰는 중이면 그대로 둠
        _r1_ir(False)
    _mon["ir_mine"] = False
    _set(ir="off")
    log_event("🦯 R4 거리 감시 끝")


def _tick(sim):
    now = time.time()
    seen = _r4_sees_r1(sim)
    if seen is None:
        return
    m = _mon
    if seen:
        if m["lost_ts"] is not None:
            log_event(f"🦯 R4가 다시 R1 가까이 — {now - m['lost_ts']:.0f}초 만에 IR 다시 잡힘")
            _queue_tts(R4_BACK_TTS)
        if not m["ever"]:
            log_event("🦯 R4가 R1 IR을 잡음 — 거리 감시 중")
        m.update(seen_ts=now, ever=True, lost_ts=None, alert_ts=None)
        _set(ir="ok")
        return
    if not m["ever"]:
        if not m["warned"] and now - m["t0"] > R4_ARM_SEC:
            m["warned"] = True
            log_event(f"  🦯 R4가 {R4_ARM_SEC:g}초 동안 R1 IR을 한 번도 못 잡음 — R4를 R1 쪽으로 향하게 들거나 더 가까이")
        return
    if now - m["seen_ts"] < R4_LOST_SEC:
        return
    if m["lost_ts"] is None:
        m.update(lost_ts=now, alert_ts=now)
        _set(ir="lost")
        raise_exception("E2", f"R4(시각장애인)가 R1과 멀어짐 — IR {R4_LOST_SEC:g}초 끊김")
        log_event("🦯 R4 멀어짐 → R2 폰 음성 안내")
        _queue_tts(R4_LOST_TTS)
    elif now - m["alert_ts"] >= R4_REPEAT_SEC:
        m["alert_ts"] = now
        _queue_tts(R4_REPEAT_TTS, log=False)


def monitor_loop(stop_evt, sim=False):
    """시각장애 모드 안내 중에만 R4–R1 거리 감시 (stop_evt가 set되면 끝)"""
    while not stop_evt.wait(R4_POLL_SEC):
        real = any(state[k]["connected"] for k in ("floor2", "rear", "floor1", "spare"))
        if sim and real:                  # --sim으로 켠 뒤 실제 로봇 연결 — 실제 R4 감시 루프가 맡음
            on = False
        else:
            on = (sim or (state["spare"]["connected"] and _is_real(rt.bolt_r4))) and _blind_guiding()
        try:
            if on and not _mon["active"]:
                _begin(sim)
            elif not on and _mon["active"]:
                _end()
            if _mon["active"]:
                _tick(sim)
        except Exception as e:
            log_event(f"  🦯 R4 감시 오류: {e}")
    if _mon["active"]:
        _end()


def start(stop_evt, sim=False):
    threading.Thread(target=monitor_loop, args=(stop_evt, sim), daemon=True).start()
