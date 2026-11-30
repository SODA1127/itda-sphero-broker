"""로봇 고장 감지(하트비트)와 R4 예비 로봇 긴급 투입 (예외 E5)

하트비트: 연결된 실제 로봇(R1·R2·R3)에 HB_SEC마다 짧은 요청(배터리 조회)을 보내 HB_TIMEOUT 안에 답이 없으면 1회 미수신.
HB_MISS회 이어지면 고장 → E5, 그 로봇의 주행을 멈추고 남은 경로를 기록한다.

긴급 투입: 예비 R4가 연결돼 있으면(시각장애인이 들고 걷는 중이 아니면) 즉시 고장 난 로봇의 역할을 넘겨받는다.
R4는 수납함에 있으므로 운영자가 R4를 멈춘 자리에 옮겨 놓고 → (그 역할) 자동 에임 → '▶ R4로 이어서 출발'.
그러면 R4가 고장 난 로봇이 멈춘 좌표에서 남은 경로만 이어서 간다 (R2는 같은 좌표계로 계속 따라감).
"""

import threading
import time

from .config import HB_MISS, HB_SEC, HB_TIMEOUT, _AIM_LABEL, _route_to_path, DEFAULT_SPEEDS
from .hw import _bolt_of, _is_real, _make_loc_listener, _org_off, _raw, _set_led, _set_matrix, _sim_pose
from .manual import _queue_tts
from .state import _state_lock, log_event, raise_exception, rt, state

ROLE_COLOR = {"floor2": (255, 80, 0), "rear": (255, 180, 0), "floor1": (0, 100, 255)}
ROLE_NUM = {"floor2": "1", "rear": "2", "floor1": "3"}
SPARE_TTS = "안내 로봇을 예비 로봇으로 바꾸고 있습니다. 그 자리에서 잠시 기다려 주세요."
_BOLT_ATTR = {"floor2": "bolt_2f", "rear": "bolt_r2", "floor1": "bolt_1f"}

_hb = {k: {"miss": 0, "pending": None} for k in _BOLT_ATTR}
_lock = threading.Lock()


def _set_takeover(**kw):
    with _state_lock:
        state["takeover"].update(**kw)


# ── 하트비트 ────────────────────────────────────────────────────────────────
def _ping(key, bolt):
    """답이 HB_TIMEOUT 안에 오면 True. 앞 요청이 아직 안 끝났으면 새로 보내지 않고 미수신"""
    h = _hb[key]
    t = h["pending"]
    if t is not None and t.is_alive():
        return False
    box = {}

    def run():
        try:
            bolt.get_battery_percentage()
            box["ok"] = True
        except Exception as e:
            box["err"] = e
    t = threading.Thread(target=run, daemon=True)
    h["pending"] = t
    t.start()
    t.join(HB_TIMEOUT)
    return bool(box.get("ok"))


HB_GRACE_SEC = 10.0    # 연결 직후 (매트릭스 그림 올리기·자동 에임으로 BLE가 바쁨) 이만큼은 확인 안 함


def _alive_by_stream(key):
    """위치 스트리밍(0.1초마다)이 아직 오면 살아 있음 — 명령 응답만 늦는 경우(BLE 바쁨)를 고장으로 안 봄"""
    return _raw(key) is not None


def heartbeat_loop(stop_evt):
    t_start = time.time()
    while not stop_evt.wait(HB_SEC):
        for key in _BOLT_ATTR:
            bolt = _bolt_of(key)
            if (not state[key]["connected"] or not _is_real(bolt) or state[key].get("failed")
                    or time.time() - t_start < HB_GRACE_SEC or state["aim"][key]["status"] == "running"):
                _hb[key]["miss"] = 0
                continue
            if _ping(key, bolt) or _alive_by_stream(key):
                if _hb[key]["miss"]:
                    log_event(f"💓 {_AIM_LABEL[key]} 응답 다시 옴")
                _hb[key]["miss"] = 0
                continue
            _hb[key]["miss"] += 1
            n = _hb[key]["miss"]
            log_event(f"💓 {_AIM_LABEL[key]} 하트비트 미수신 {n}/{HB_MISS}")
            if n >= HB_MISS:
                on_failure(key, f"하트비트 {HB_MISS}회 미수신")


def start(stop_evt):
    for k in _hb:
        _hb[k].update(miss=0, pending=None)
    threading.Thread(target=heartbeat_loop, args=(stop_evt,), daemon=True).start()
    log_event(f"💓 하트비트 감시 시작 — {HB_SEC:g}초마다, {HB_MISS}회 미수신이면 고장 → R4 투입")


# ── 고장 처리 · 긴급 투입 ─────────────────────────────────────────────────────
def on_failure(key, why):
    label = _AIM_LABEL[key]
    with _lock:
        if state[key].get("failed"):
            return
        with _state_lock:
            state[key]["failed"] = True
            state[key]["connected"] = False
    raise_exception("E5", f"{label} 고장 — {why}")
    log_event(f"🛑 {label} 고장 판정 ({why}) — 주행 멈춤")
    _promote(key)


def _spare_available(key):
    s = state["spare"]
    if state["takeover"]["key"]:
        return False, "R4가 이미 다른 로봇 대신 투입됨"
    if rt.bolt_r4 is None:
        return False, "예비 R4 미연결"
    if _is_real(_bolt_of(key)) and not (s["connected"] and _is_real(rt.bolt_r4)):
        return False, "예비 R4 미연결"          # 실제 로봇 고장은 실제 R4만 대신 (시뮬레이션 더미가 넘겨받지 않게)
    if state["target"] == "blind" and s["carried"]:
        return False, "R4는 시각장애인이 들고 있음"
    return True, ""


def _promote(key):
    label = _AIM_LABEL[key]
    ok, why = _spare_available(key)
    if not ok:
        log_event(f"⚠ {label} 역할을 대신할 예비 로봇 없음 ({why}) — 수동 조작·상황 해제로 대응")
        return
    r4 = rt.bolt_r4
    rt.bolt_r4 = None
    setattr(rt, _BOLT_ATTR[key], r4)
    if _is_real(r4):
        try:                                         # R4 위치 스트리밍을 이 역할 이름으로 받음 (가속도 = 들어 올림 감지는 끔)
            r4.sensor_control.enable('locator')
            r4.sensor_control.add_sensor_data_listener(_make_loc_listener(key))
        except Exception as e:
            log_event(f"  ⚠ R4 위치 스트리밍 전환 실패: {e}")
    with _state_lock:
        state["spare"].update(connected=False, ir="off")
        state[key].update(connected=True, by_r4=True)
    _set_takeover(key=key, stage="placing")
    rt.takeover_evt.clear()
    color = ROLE_COLOR[key]
    _set_led(r4, *color)
    _set_matrix(r4, *color, ROLE_NUM[key])
    _queue_tts(SPARE_TTS)
    log_event(f"🛟 예비 R4 긴급 투입 → {label} 역할. R4를 {label}가 멈춘 자리에 놓고 "
              f"[{label} 자동 에임] → [▶ R4로 이어서 출발]")


def remaining_path(key):
    """고장 난 로봇이 못 간 나머지 경로 (주행 단계)"""
    info = rt.fail_info.get(key) or {}
    route = info.get("route") or []
    if not route:
        return None
    return _route_to_path(route, info.get("end_char", "v"), DEFAULT_SPEEDS[key])


def resume():
    """'▶ R4로 이어서 출발' — 멈춘 좌표를 R4의 지금 자리로 잡고 이어서 가게 신호"""
    to = state["takeover"]
    key = to["key"]
    if not key or to["stage"] != "placing":
        return False, "이어서 출발할 투입 대기 없음"
    info = rt.fail_info.get(key) or {}
    pos = info.get("pos")
    bolt = _bolt_of(key)
    if pos is not None:
        if _is_real(bolt):
            from .nav import _reset_origin
            _reset_origin(key, bolt)                 # R4 지금 자리 = 고장 난 로봇이 멈춘 좌표
            _org_off[key] = (pos[0], pos[1])
        else:
            _sim_pose[key][0], _sim_pose[key][1] = pos
    with _state_lock:
        state[key]["failed"] = False
    _set_takeover(stage="running")
    rt.takeover_evt.set()
    log_event(f"▶ R4가 {_AIM_LABEL[key]} 대신 이어서 출발" + (f" — 멈춘 좌표 ({pos[0]:.0f}, {pos[1]:.0f})부터" if pos else ""))
    return True, ""


def wait_resume(key, gen, tick=None):
    """고장 → 투입 → 이어서 출발 신호를 기다림. 출발이면 True, 상황 해제·투입 불가면 False.
    tick: 기다리는 동안 0.2초마다 부름 (R2 대신일 때 R1 발자국을 계속 모음)"""
    t_end = time.time() + 2.0
    while state["takeover"]["key"] != key and time.time() < t_end and gen == rt.run_gen:
        time.sleep(0.05)                             # 고장 판정 직후 투입 처리가 끝나기를 잠깐 기다림
    if state["takeover"]["key"] != key:
        return False
    while gen == rt.run_gen:
        if tick:
            tick()
        if rt.takeover_evt.wait(0.2):
            return gen == rt.run_gen and state["takeover"]["stage"] == "running"
    return False


def run_path_spare(key, path, label, move_color, done_color, gen, turn_pause=None):
    """_run_path — 도중에 로봇이 고장 나면 R4 투입을 기다렸다가 남은 경로를 R4로 이어서 간다"""
    from .nav import _run_path
    ok = _run_path(_bolt_of(key), path, key, label, move_color, done_color, gen, turn_pause)
    while not ok and gen == rt.run_gen and key in rt.fail_info:
        if not wait_resume(key, gen):
            return False
        rest = remaining_path(key)
        rt.fail_info.pop(key, None)
        if rest is None:
            log_event(f"  R4({_AIM_LABEL[key]}) 남은 경로 없음 — 도착으로 봄")
            return True
        ok = _run_path(_bolt_of(key), rest, key, f"R4({label})", move_color, done_color, gen, turn_pause)
    return ok


def follow_spare(gen, run_follow):
    """R2 따라가기 — 도중에 R2가 고장 나면 R4 투입을 기다렸다가 R4가 다시 R1을 따라감"""
    from .nav import _common
    from .hw import _pos

    ok = run_follow()
    while not ok and gen == rt.run_gen and "rear" in rt.fail_info:
        info = rt.fail_info["rear"]
        crumbs = info.get("crumbs") or []

        def feed():                       # R2가 멈춘 동안에도 R1은 계속 가므로 발자국을 이어서 모음
            lp = _common("floor2", _pos("floor2", rt.bolt_2f))
            if lp is None or not crumbs:
                return
            lx, ly, ls = crumbs[-1]
            d = ((lp[0] - lx) ** 2 + (lp[1] - ly) ** 2) ** 0.5
            if d >= 3.0:
                crumbs.append((lp[0], lp[1], ls + d))
        if not wait_resume("rear", gen, tick=feed):
            return False
        info = rt.fail_info.pop("rear", None)
        ok = run_follow(resume=info)
    return ok


def reset():
    """상황 해제·리셋 — 고장 표시와 대기 중인 투입을 지움 (R4가 넘겨받은 역할은 재연결 전까지 유지)"""
    rt.fail_info.clear()
    with _state_lock:
        for k in _BOLT_ATTR:
            state[k]["failed"] = False
        if state["takeover"]["stage"] == "placing":
            state["takeover"]["stage"] = "aborted"
    rt.takeover_evt.set()
