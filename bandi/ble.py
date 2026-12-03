"""BLE 연결 — Sphero 연결·센서 스트리밍·하트비트, 감지 로봇(R4, 없으면 R1)의 흔들기(지진)·조도(정전) 감지"""

import contextlib
import threading
import time

from .config import SHAKE_DEV_R4, SHAKE_QUIET_SEC, SHAKE_THRESHOLD, _AIM_LABEL
from . import light as _light
from . import matrix as _mx
from .hw import LOC_INTERVAL_MS, _is_real, _make_loc_listener, _scroll_connected, _set_led
from .nav import _clear_trail, _reset_origin
from .scenario import trigger_signal
from .state import _broker_stop_evt, _robots_in_motion, _state_lock, log_event, rt, state


def _make_shake_listener(key, who):
    """가속도 콜백 — 감지 로봇(state['sense_robot'])이 흔들리면 지진.
    R1은 주행·회전·충돌로도 흔들리므로 로봇이 움직이는 동안·직후는 무시. R4는 수납함에 가만히 있으므로 그대로 판단"""
    def _on(data: dict):
        try:
            acc = data.get('accelerometer', {})
            ax = float(acc.get('x', 0) or 0)
            ay = float(acc.get('y', 0) or 0)
            az = float(acc.get('z', 0) or 0)
            with _state_lock:
                state[key]["accel"] = {"x": round(ax, 2), "y": round(ay, 2), "z": round(az, 2)}
            magnitude = (ax**2 + ay**2 + az**2) ** 0.5
            shaken = (abs(magnitude - 1.0) >= SHAKE_DEV_R4) if who == "R4" else (magnitude > SHAKE_THRESHOLD)
            if not shaken or not state["shake_detect"] or state.get("sense_robot") != who:
                return
            if who == "R1" and (_robots_in_motion() or time.time() - rt.last_motion_end < SHAKE_QUIET_SEC):
                return   # R1 자신의 주행·회전·충돌 — 지진 아님
            rt.last_shake_ts = time.time()          # 흔들리는 동안 계속 갱신 → 멈춘 뒤 2초 지나면 유도 시작
            if rt.triggered or state["phase"] in ("armed", "guiding", "handoff"):
                return                              # 이미 대피 중 — 흔들림 시각만 갱신 (중복 신호 로그 안 남김)
            trigger_signal(f"{who}-shake({magnitude:.1f}G)", "quake")
        except Exception:
            pass
    return _on

CONNECT_TRIES = 3      # 스캔 뒤 실제 BLE 접속 재시도 횟수

def _connect_sphero(name: str, label: str):
    """BLE 스캔 후 연결. 실패 시 None 반환."""
    try:
        from spherov2 import scanner
        log_event(f"🔍 {label} Sphero 스캔 중: {name} … (최대 30초)")
        toy = scanner.find_toy(toy_name=name)
        log_event(f"✅ {label} Sphero 연결: {name}")
        return toy
    except Exception as e:
        msg = str(e) or "BLE 스캔 타임아웃 또는 기기 미발견"
        log_event(f"❌ {label} Sphero 연결 실패: {msg}")
        log_event(f"  💡 Sphero Edu 앱에서 {name} 연결 해제 후 재시도하세요")
        return None

def _broker_main(sim: bool):
    """브로커 메인 루프 (별도 데몬 스레드)"""

    if sim:
        log_event("🟡 시뮬레이션 모드 — Sphero 없이 대시보드 동작")

        class _Dummy:
            class _DummyDrive:
                def roll_start(self, *a, **kw): pass
                def roll_stop(self, *a, **kw):  pass
            class _DummyLed:
                def set_leds(self, *a, **kw): pass
            class _DummySensor:
                def enable(self, *a, **kw): pass
                def set_interval(self, *a, **kw): pass
                def add_sensor_data_listener(self, *a, **kw): pass
            def wake(self, *a, **kw): pass
            def get_battery_percentage(self): return 0
            def set_compressed_frame_player_one_color(self, *a, **kw): pass
            def set_compressed_frame_player_single_character(self, *a, **kw): pass
            def add_sensor_streaming_data_notify_listener(self, *a, **kw): pass
            def remove_sensor_streaming_data_notify_listener(self, *a, **kw): pass
            @property
            def drive_control(self):     return self._DummyDrive()
            @property
            def multi_led_control(self): return self._DummyLed()
            @property
            def sensor_control(self):    return self._DummySensor()

        rt.bolt_2f = _Dummy()
        rt.bolt_1f = _Dummy()
        rt.bolt_r2 = _Dummy()
        _light.start(None, threading.Event(), sim=True)     # 대시보드 가짜 조도로 정전 판단
        # SIM 모드: 실제 BLE 연결 아님 → connected는 False 유지
        while True:
            time.sleep(30)
        return

    with _state_lock:
        name_2f = state["names"]["floor2"]
        name_1f = state["names"]["floor1"]
        name_r2 = state["names"]["rear"]
        name_r4 = state["names"].get("spare", "")

    if name_r2 and name_r2 in (name_2f, name_1f):
        log_event(f"⚠ R2 이름({name_r2})이 다른 슬롯과 같음 — R2 연결 스킵")
        name_r2 = ""
    if name_r4 and name_r4 in (name_2f, name_1f, name_r2):
        log_event(f"⚠ R4 이름({name_r4})이 다른 슬롯과 같음 — R4 연결 스킵")
        name_r4 = ""

    toy_2f = _connect_sphero(name_2f, "2층(R1)") if name_2f else None
    toy_1f = _connect_sphero(name_1f, "1층(R3)") if name_1f else None
    toy_r2 = _connect_sphero(name_r2, "2층 후방(R2)") if name_r2 else None
    toy_r4 = _connect_sphero(name_r4, "R4(감지)") if name_r4 else None

    with _state_lock:
        state["floor2"]["connected"] = bool(toy_2f)
        state["floor1"]["connected"] = bool(toy_1f)
        state["rear"]["connected"]   = bool(toy_r2)
        state["spare"]["connected"]  = bool(toy_r4)
        state["connecting"] = False
        state["aim"] = {k: {"status": "", "msg": ""} for k in ("floor2", "rear", "floor1")}
    _clear_trail()

    connected = [f for f, t in [("2F", toy_2f), ("1F", toy_1f), ("R2", toy_r2), ("R4", toy_r4)] if t]
    skipped   = [f for f, n in [("2F", name_2f), ("1F", name_1f), ("R2", name_r2)] if not n]
    if skipped:
        log_event(f"ℹ️  {', '.join(skipped)} 이름 없음 — 스킵")
    if not connected:
        log_event("⚠ 연결된 Sphero가 없습니다")
    else:
        log_event(f"🟢 연결 완료: {', '.join(connected)}")

    # BOLT 컨텍스트 매니저: 연결된 것만 열기
    # (toy가 None이면 더미 클래스로 대체)
    class _Dummy:
        """Sphero 없을 때 오류 없이 넘어가는 더미"""
        class _DummyDrive:
            def roll_start(self, *a, **kw): pass
            def roll_stop(self, *a, **kw):  pass
        class _DummyLed:
            def set_leds(self, *a, **kw): pass
        class _DummySensor:
            def enable(self, *a, **kw): pass
            def set_interval(self, *a, **kw): pass
            def add_sensor_data_listener(self, *a, **kw): pass
        def __enter__(self):   return self
        def __exit__(self, *_): pass
        def wake(self, *a, **kw): pass
        def get_battery_percentage(self): return 0
        def set_compressed_frame_player_one_color(self, *a, **kw): pass
        def set_compressed_frame_player_single_character(self, *a, **kw): pass
        def add_sensor_streaming_data_notify_listener(self, *a, **kw): pass
        def remove_sensor_streaming_data_notify_listener(self, *a, **kw): pass
        @property
        def drive_control(self):  return self._DummyDrive()
        @property
        def multi_led_control(self): return self._DummyLed()
        @property
        def sensor_control(self): return self._DummySensor()

    # find_toy()가 이미 BOLT 인스턴스를 반환 — 그대로 컨텍스트 매니저로 사용.
    # 스캔으로 찾았어도 실제 접속(macOS CoreBluetooth)이 '기기 없음'으로 실패할 때가 있어 몇 번 다시 시도하고,
    # 끝내 안 되면 그 로봇만 미연결로 두고 나머지는 계속 (예전엔 스레드가 조용히 죽고 '연결됨'으로 남았음)
    def _enter(stack, toy, key, label):
        if toy is None:
            return stack.enter_context(_Dummy())
        for attempt in range(1, CONNECT_TRIES + 1):
            try:
                return stack.enter_context(toy)
            except Exception as e:
                log_event(f"⚠ {label} BLE 접속 실패 ({attempt}/{CONNECT_TRIES}): {e}")
                time.sleep(1.0)
        with _state_lock:
            state[key]["connected"] = False
        log_event(f"❌ {label} 접속 포기 — 로봇을 깨운 뒤 '연결 해제' → '연결 시작'")
        return stack.enter_context(_Dummy())

    with contextlib.ExitStack() as stack:
        b2 = _enter(stack, toy_2f, "floor2", "2층(R1)")
        b1 = _enter(stack, toy_1f, "floor1", "1층(R3)")
        br = _enter(stack, toy_r2, "rear", "2층 후방(R2)")
        b4 = _enter(stack, toy_r4, "spare", "R4(감지)")
        rt.bolt_2f, rt.bolt_1f, rt.bolt_r2, rt.bolt_r4 = b2, b1, br, b4

        # wake → 매트릭스 그림 저장 → 초기 LED: 녹색 + 매트릭스 "Floor N" 스크롤 → 잠시 뒤 끔(⓪ 평소 대기)
        for bolt, floor, num, key in [(b2, "2F", "2", "floor2"), (b1, "1F", "1", "floor1"), (br, "R2", "2", "rear")]:
            try:
                bolt.wake()
            except Exception:
                pass
            if _is_real(bolt):
                _mx.forget(bolt)
                _mx.prepare(bolt)
            _set_led(bolt, 0, 255, 0)
            threading.Thread(
                target=_scroll_connected, args=(bolt, num, 0, 255, 0, key), daemon=True
            ).start()
            log_event(f"💡 {floor} 매트릭스 'Floor {num}' 스크롤 시작")

        # 센서 스트리밍: R1 가속도(흔들기 = 지진) + 세 로봇 위치(locator)
        for bolt, key in ((b2, "floor2"), (br, "rear"), (b1, "floor1")):
            if not _is_real(bolt):
                continue
            try:
                if hasattr(bolt, "set_locator_flags"):
                    bolt.set_locator_flags(False)
                bolt.sensor_control.set_interval(LOC_INTERVAL_MS)
                if key == "floor2":
                    bolt.sensor_control.enable('accelerometer', 'locator')
                    bolt.sensor_control.add_sensor_data_listener(_make_shake_listener("floor2", "R1"))
                else:
                    bolt.sensor_control.enable('locator')
                bolt.sensor_control.add_sensor_data_listener(_make_loc_listener(key))
                _reset_origin(key, bolt)
                log_event(f"📡 {_AIM_LABEL[key]} 위치 센서 스트리밍 시작" + (" + 가속도(흔들면 지진)" if key == "floor2" else ""))
            except Exception as e:
                log_event(f"⚠ {_AIM_LABEL[key]} 센서 스트리밍 불가: {e} — 시간 기반으로 주행")

        # R4 — 수납함에 가만히 두고 정전(조도)·지진(흔들림) 감지. 연결돼 있으면 R1 대신 R4가 감지
        sense = "R4" if _is_real(b4) else "R1"
        if _is_real(b4):
            try:
                b4.wake()
            except Exception:
                pass
            _mx.forget(b4)
            _mx.prepare(b4)                              # 경보 화면을 R4에도 미리 저장 (재난 때 R1·R2와 같이 표시)
            _set_led(b4, 0, 0, 60)                       # 흐린 파랑 — 감지 대기
            try:
                b4.sensor_control.set_interval(LOC_INTERVAL_MS)
                b4.sensor_control.enable('accelerometer')
                b4.sensor_control.add_sensor_data_listener(_make_shake_listener("spare", "R4"))
                log_event("📡 R4 가속도 스트리밍 시작 — 흔들리면 지진")
            except Exception as e:
                sense = "R1"
                log_event(f"⚠ R4 가속도 스트리밍 불가: {e} — 정전·지진 감지는 R1이 맡음")
        with _state_lock:
            state["sense_robot"] = sense
        log_event(f"🛰 정전·지진 감지 로봇: {sense}" + (" (수납함에 가만히 두세요)" if sense == "R4" else " (R4 미연결)"))

        log_event("🟢 브로커 준비 완료 — 신호 대기 중")

        # 하트비트: 30초마다 배터리 조회 (stop event로 중단 가능)
        _broker_stop_evt.clear()
        light_bolt = b4 if sense == "R4" else b2
        if _is_real(light_bolt) and hasattr(light_bolt, "get_ambient_light_sensor_value"):
            _light.start(light_bolt, _broker_stop_evt, who=sense)   # 감지 로봇 조도 → 정전 (연결 해제되면 멈춤)
        while not _broker_stop_evt.wait(30):
            bats = {}
            for key, bolt in (("floor2", b2), ("floor1", b1), ("rear", br), ("spare", b4)):
                if not _is_real(bolt):
                    continue
                try:
                    bats[key] = bolt.get_battery_percentage()     # 한 로봇이 응답 없어도 나머지는 계속
                except Exception:
                    pass
            with _state_lock:
                for key, v in bats.items():
                    state[key]["battery"] = v
            if bats:
                names = {"floor2": "2F", "floor1": "1F", "rear": "R2", "spare": "R4"}
                log_event("🔋 배터리 — " + "  ".join(f"{names[k]}: {v}%" for k, v in bats.items()))

    # with 블록 종료 → BLE 연결 해제됨
    rt.bolt_2f = None
    rt.bolt_1f = None
    rt.bolt_r2 = None
    rt.bolt_r4 = None
    with _state_lock:
        state["floor2"]["connected"] = False
        state["floor1"]["connected"] = False
        state["rear"]["connected"]   = False
        state["spare"]["connected"]  = False
        state["sense_robot"] = "R1"
    log_event("🔌 Sphero 연결 해제 완료")
