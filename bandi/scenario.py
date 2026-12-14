"""대피 시나리오 — 재난 신호 처리, 2층→1층 인수인계, 테스트 경로"""

import threading
import time

from . import matrix as _mx
from .camera import STILL_STALE_SEC, _follow, _follow_lock, person_visible
from .config import (
    BOX_DISASTERS,
    DEPLOY_START_TTS,
    ALARM_SEC,
    DEFAULT_SPEEDS,
    DISASTERS,
    EVAC_PATH_1F,
    HANDOFF_GONE_SEC,
    QUAKE_SETTLE_SEC,
    ROUTES_2F,
    SIGNAL_COOLDOWN,
    TARGET_MODES,
    TEST_ROUTE_M,
    VOICE_EXIT,
    VOICE_FIRST,
    VOICE_STAIRS,
    _AIM_LABEL,
    _build_2f_paths,
    _build_follow_paths,
    _path_meters,
    _route_to_path,
)
from .follow import _run_r2_delayed, _run_r2_follow
from .hw import _drive, _halt, _is_real, _set_led
from .manual import _queue_tts
from .nav import _run_path, _trail, _trail_lock
from .state import (
    _active,
    _set_phase,
    _state_lock,
    _test_running,
    _trigger_lock,
    log_event,
    raise_exception,
    rt,
    state,
)


def trigger_signal(source: str = "unknown", disaster: str = None):
    """재난 신호 수신 → 2F(R1·R2) 유도 → 계단 인수인계 → 1F(R3) 유도"""
    with _trigger_lock:
        if rt.triggered:
            log_event(f"⚠ 중복 신호 무시 ({source})")
            return
        if not source.startswith("대시보드") and state["phase"] in ("armed", "guiding", "handoff"):
            # 출동·대피자 대기·유도 중 센서가 또 감지 — 처음부터 다시 시작하지 않게 무시 (대시보드 버튼은 그대로 새로 시작)
            log_event(f"⚠ 대피 진행 중 — 센서 신호 무시 ({source})")
            return
        rt.triggered = True
        rt.run_gen += 1
        gen = rt.run_gen

    disaster = disaster or "fire"
    rt.trigger_ts = time.time()
    with _state_lock:
        state["floor2"]["signal"] = True
        state["trigger_count"] += 1
        state["disaster"] = disaster
        state["latency"]  = None
        state["exceptions"] = {}
        for k in ("floor2", "floor1", "rear"):
            state[k]["done"] = False
        mode = TARGET_MODES[state["target"]]

    d = DISASTERS[disaster]
    with _trail_lock:
        away = [_AIM_LABEL[k] for k, t in _trail.items() if t]
    if away:
        log_event(f"⚠ {', '.join(away)} 출발점이 아님 — 지금 위치에서 경로 시작 (먼저 '상황 해제'로 복귀 권장)")
    log_event(f"🚨 {d['icon']} {d['label']} 신호 수신 [{source}] — {d['src']}")
    log_event(f"  안내 대상: {mode['icon']} {mode['label']} · {mode['mps']} m/s · "
              f"LED {mode['led']} · 음성 {mode['voice']}")
    _set_phase("armed")

    # 2F LED: 빨강 (위험 알림) + ② 경보 화면 → 2F 경로 실행 → 완료 후 1F 자동 출발. R3는 신호 받을 때까지 꺼 둠(⑮)
    _set_led(rt.bolt_2f, 255, 0, 0)
    _set_led(rt.bolt_r2, 255, 0, 0)
    _mx.show("floor2", f"alarm_{disaster}")
    _mx.show("rear", f"alarm_{disaster}")
    if state["spare"]["connected"] and _is_real(rt.bolt_r4):    # R4(감지 로봇)에도 같은 경보 — '상황 해제'까지 유지
        _set_led(rt.bolt_r4, 255, 0, 0)
        _mx.show("spare", f"alarm_{disaster}")
    v = VOICE_FIRST[disaster][state["target"]]       # ③ 첫 안내 음성 (지진은 흔들릴 때 문구)
    _queue_tts(v[0] if isinstance(v, tuple) else v)
    t = threading.Thread(target=_run_2f_then_1f, args=(gen,), daemon=True)
    t.start()

    # cooldown 후 신호 리셋
    threading.Thread(target=_reset_signal_after, args=(SIGNAL_COOLDOWN, gen), daemon=True).start()

def _reset_signal_after(seconds: float, gen: int):
    time.sleep(seconds)
    if gen != rt.run_gen:
        return
    with _state_lock:
        state["floor2"]["signal"] = False
    with _trigger_lock:
        rt.triggered = False
    # 화면은 그대로 — 쿨다운이 끝나도 유도는 계속 중 (예전엔 여기서 주행 중 R1에 'Floor 2'를 덮어씀)
    log_event("✅ 신호 리셋 — 새 신호 받을 수 있음")

END_TURN_SEC = 1.5   # 경로 끝 제자리 회전에 주는 시간 (BOLT가 돌고 멈출 때까지)


def _wait_person_gone(gen):
    """계단 앞 — 대피자가 R2 카메라에서 HANDOFF_GONE_SEC 동안 연속으로 안 보이면 True.
    감지가 꺼져 있거나 값이 안 오면 안 보이는 것으로 세므로, 그때는 도착 HANDOFF_GONE_SEC 뒤 출발"""
    now = time.time()
    if not person_visible(now):
        with _follow_lock:
            cam_on = _follow["active"] and now - _follow["last_ts"] <= STILL_STALE_SEC
        if not cam_on:
            log_event(f"⚠ R2 카메라 감지 값이 없음 — 계단 도착 {HANDOFF_GONE_SEC:g}초 뒤 R3 출발")
    log_event(f"👀 대피자가 R2 카메라에서 {HANDOFF_GONE_SEC:g}초 안 보이면 R3 출발")
    last_seen = now
    while gen == rt.run_gen:
        now = time.time()
        if person_visible(now):
            last_seen = now
        elif now - last_seen >= HANDOFF_GONE_SEC:
            log_event(f"🚶 대피자가 R2 카메라에서 {HANDOFF_GONE_SEC:g}초 안 보임 → 중계기가 R3에 출발 명령")
            return True
        time.sleep(0.1)
    return False

def _run_2f_then_1f(gen):
    """2F 경로(R1 선두 + R2 후방 추종) 완료 → 1F 자동 출발 (연결된 쪽만 실행)"""
    def live():
        return gen == rt.run_gen

    if state["disaster"] == "quake":
        log_event("  진동 중 — 음성 안내만, 진동 종료 대기")
        while live() and time.time() - max(rt.last_shake_ts, rt.trigger_ts) < QUAKE_SETTLE_SEC:
            time.sleep(0.1)
        if not live():
            return
        log_event(f"  진동 종료 {QUAKE_SETTLE_SEC:.0f}초 경과 → 유도 시작")
        _queue_tts(VOICE_FIRST["quake"][state["target"]][1])
    else:                                            # ② 화재·정전 경보 화면을 보여 준 뒤 바로 출발 (④)
        end = rt.trigger_ts + ALARM_SEC
        while live() and time.time() < end:
            time.sleep(0.05)
        if not live():
            return

    # 수납함 출동 모드 — 정전·지진: 수납함에서 나와 배치 → 대피자 3초 머묾 확인 → "경로 안내를 시작합니다"
    if state["box_mode"] and state["disaster"] in BOX_DISASTERS and (_active("floor2") or _active("rear")):
        from .deploy import _deploy, _set_stage, _wait_person      # deploy → scenario 순환 import 방지
        if not state["deploy"].get("placed"):
            log_event("📦 수납함 출동 모드 — 수납함에서 나와 대피자를 기다림")
            if not _deploy(gen):
                _set_stage("")
                if live():
                    log_event("⚠ 수납함 출동 실패 — 대피 중단 ('상황 해제'로 복귀)")
                return
        else:
            log_event("📦 이미 수납함에서 나와 있음 — 대피자 확인부터")
        if not _wait_person(gen):
            _set_stage("")
            return
        _queue_tts(DEPLOY_START_TTS)
        _set_stage("")
        if not live():
            return

    r1_on = _active("floor2")
    r2_on = _active("rear")
    route = ROUTES_2F[state["route"]]
    to_stairs = route["end"] == "stairs"             # ③만 계단에서 R3로 넘김, ①② 는 2층 출구에서 끝
    path_r1, path_r2 = _build_2f_paths(state["follow_gap"], state["route"])
    log_event(f"  🗺 2층 경로 {route['label']}")
    with _state_lock:
        state["floor2"]["total_steps"] = len(path_r1)
        state["rear"]["total_steps"]   = len(path_r2)
    log_event(f"  R1·R2 간격 {state['follow_gap']*100:g}cm — R1 {sum(_path_meters(path_r1)):.1f}m · R2 {sum(_path_meters(path_r2)):.1f}m")
    if not r1_on and r2_on:
        raise_exception("E5", "R1 미연결 → R2가 R1 경로를 대신 선도")
    if to_stairs and not _active("floor1"):
        raise_exception("E5", "R3 미연결 → 1층 인수인계 불가")
    _set_phase("guiding")
    if r2_on:
        threading.Thread(target=_run_r2_delayed, args=(gen, state["r2_delay"], path_r2), daemon=True).start()
    if r1_on or r2_on:
        if not r1_on:
            log_event("ℹ️  R1 미연결 — R2만 R1 경로를 따라 주행")
        if not _run_path(rt.bolt_2f, path_r1, "floor2", "2F",
                         move_color=(255, 80, 0), done_color=(255, 0, 0), gen=gen):
            return
        if r1_on and route.get("end_heading") is not None:   # 경로 끝: 정한 방향을 보게 제자리 회전 → 조금 전진 (③: 180° · 0.3m)
            last_h, new_h = route["route"][-1][0], route["end_heading"] % 360
            log_event(f"  ↻ R1 경로 끝 제자리 회전 {last_h}° → {new_h}°")
            _drive("floor2", rt.bolt_2f, new_h, 0)
            end = time.time() + END_TURN_SEC
            while live() and time.time() < end:
                time.sleep(0.05)
            _halt("floor2", rt.bolt_2f, new_h)
            if not live():
                return
            fwd = route.get("end_forward_m") or 0
            if fwd > 0:
                log_event(f"  → R1 {new_h}° 방향으로 {fwd:g}m 전진")
                if not _run_path(rt.bolt_2f, _route_to_path([(new_h, fwd)], "v", DEFAULT_SPEEDS["floor2"]),
                                 "floor2", "2F(끝)", move_color=(255, 80, 0), done_color=(255, 0, 0), gen=gen):
                    return
        if not to_stairs:                            # ①② 2층 출구 도착 — 초록 전체 + 비상구 음성, R3 안 넘김
            log_event("🚪 2F 출구 도달")
            if r1_on:
                _mx.show("floor2", "exit")
                _queue_tts(VOICE_EXIT)
            _set_phase("complete")
            return
        log_event("🏁 2F 계단 앞 도달")
        if r1_on:                                    # ⑫ 계단 앞 도착 — ↓ 초록 + 음성
            _mx.show("floor2", "stairs")
            _queue_tts(VOICE_STAIRS)
        _set_phase("handoff")
        if _active("floor1") and not _wait_person_gone(gen):
            return
    elif not to_stairs:
        log_event("ℹ️  2F 미연결 — 고른 경로는 2층 출구로 끝나 R3는 출발 안 함")
        _set_phase("complete")
        return
    else:
        log_event("ℹ️  2F 미연결 — 1F 직접 출발")
    if not live():
        return
    if state["phase"] != "handoff":
        _set_phase("handoff")
    if _active("floor1"):
        if not _run_path(rt.bolt_1f, EVAC_PATH_1F, "floor1", "1F",
                         move_color=(0, 100, 255), done_color=(0, 255, 0), gen=gen):
            return
        log_event("🚪 R3 비상구 도달")
        _mx.show("floor1", "exit")                   # ⑭ 1층 비상구 도착 — 초록 전체 + 음성
        _queue_tts(VOICE_EXIT)
    _set_phase("complete")

def _test_paths(gap):
    """테스트 경로 — R1·R2는 실제 2층과 같은 따라가기 구조, R3는 혼자 ㄱ자"""
    route = [(TEST_ROUTE_M[0][0], gap + TEST_ROUTE_M[0][1])] + TEST_ROUTE_M[1:]   # R2 출발점 기준
    r1, r2 = _build_follow_paths(route, gap)
    return {"floor2": r1, "rear": r2, "floor1": _route_to_path(TEST_ROUTE_M, "v", DEFAULT_SPEEDS["floor1"])}

def _run_test_path(key, gen, path):
    label = _AIM_LABEL[key]
    bolt = {"floor2": rt.bolt_2f, "rear": rt.bolt_r2, "floor1": rt.bolt_1f}[key]
    try:
        if key == "rear" and _active("floor2"):
            _run_r2_follow(gen, fallback_path=path)
            return
        _run_path(bolt, path, key, f"{label}(테스트)", move_color=(0, 200, 255), done_color=(0, 255, 0), gen=gen)
    finally:
        with _state_lock:
            state[key]["done"] = False      # 실제 경로 '도착'으로 표시되지 않게
            if not any(state[k]["moving"] for k in ("floor2", "rear", "floor1")):
                _test_running["on"] = False
