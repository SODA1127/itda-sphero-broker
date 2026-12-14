"""공유 상태 — 대시보드 state, 런타임 값(rt), 이벤트 로그·예외 표시, 설정 저장"""

from datetime import datetime
import json
import logging
import socket
import threading
import time

from .config import (
    DEFAULT_DEPLOY_SLOT_CM,
    DEFAULT_R2_DIST_PCT,
    DEFAULT_TURN_PAUSE_SEC,
    EVAC_PATH_1F,
    EVAC_PATH_2F,
    EVAC_PATH_R2,
    EXCEPTIONS,
    EXCEPTION_SHOW_SEC,
    FOLLOW_GAP_M,
    GAP_MAX_M,
    GAP_MIN_M,
    R2_SLOW_MODE_BOOST,
    SPEED_FILE,
    SPHERO_1F_NAME,
    SPHERO_2F_NAME,
    SPHERO_R2_NAME,
    SPHERO_R4_NAME,
    TARGET_MODES,
    _load_aim_trim,
    _load_route,
    _load_setting,
    _load_speeds,
)


class _Runtime:
    """여러 모듈이 다시 대입하는 실행 중 값 — 모듈마다 복사본이 생기지 않게 한 객체에 모음"""
    bolt_2f = None          # 연결된 BOLT (없으면 None)
    bolt_1f = None
    bolt_r2 = None
    deploy_skip = False     # 대시보드 '대피자 확인 건너뛰기'
    bolt_r4 = None          # R4 — 수납함에 두고 정전(조도)·지진(흔들림)을 감지 (주행 안 함)
    triggered = False       # 재난 신호 처리 중
    trigger_ts = 0.0
    run_gen = 0             # 트리거·리셋마다 증가 — 이전 세대 주행 스레드는 스스로 멈춘다
    last_shake_ts = 0.0
    last_motion_end = 0.0   # 로봇이 마지막으로 멈춘 시각 — 직후엔 흔들기를 지진으로 보지 않음
    latest_frame = None     # R2 카메라 최신 JPEG (bytes)
    frame_ts = 0.0
    started_at = time.time()  # 브로커 시작 시각 — '이번 실행 로그' 기준
    port = 5001               # 웹 서버 포트 (app.main이 설정) — 앱 연결 주소에 씀


rt = _Runtime()

state = {
    "floor2": {"connected": False, "signal": False, "battery": 0,
               "moving": False, "step": 0, "total_steps": len(EVAC_PATH_2F),
               "accel": {"x": 0.0, "y": 0.0, "z": 0.0}},
    "floor1": {"connected": False, "moving": False, "step": 0,
               "total_steps": len(EVAC_PATH_1F), "battery": 0},
    "rear":   {"connected": False, "moving": False, "step": 0,
               "total_steps": len(EVAC_PATH_R2), "battery": 0},
    "trigger_count": 0,
    "phase": "idle",            # idle → armed → guiding → handoff → complete
    "disaster": None,           # fire / quake / black
    "target": "normal",
    "route": _load_route(),     # 2층 대피 경로 — config.ROUTES_2F (short·void·stairs)
    "exceptions": {},           # "E4": "triggered" | "resolved"
    "estop": False,             # ⑬ 비상 정지 — 모든 로봇 그 자리 정지, 매트릭스 빨강 전체
    "matrix": {},               # 로봇별 지금 매트릭스 화면 이름 (bandi/matrix.py PATTERNS)
    "manual": {"on": False, "reason": "", "heading": 0, "cmd": None, "since": 0.0},   # R2 수동 조작(원격)
    "ir": "off",                # R2가 R1 IR 보는지: off | wait | ok | lost
    "latency": None,            # 트리거 → 선두 출발 (초)
    "log": [],
    "sim_mode": False,
    "names": {"floor2": SPHERO_2F_NAME, "floor1": SPHERO_1F_NAME, "rear": SPHERO_R2_NAME,
              "spare": SPHERO_R4_NAME},
    "connecting": False,
    "speeds": _load_speeds(),
    "turn_pause": _load_setting("turn_pause", DEFAULT_TURN_PAUSE_SEC, 0, 10),
    "aim_trim": _load_aim_trim(),
    "r2_dist_pct": _load_setting("r2_dist_pct", DEFAULT_R2_DIST_PCT, 50, 200),
    "follow_gap": _load_setting("follow_gap", FOLLOW_GAP_M, GAP_MIN_M, GAP_MAX_M),
    "deploy_slot": _load_setting("deploy_slot", DEFAULT_DEPLOY_SLOT_CM, 10, 150),   # 수납함 R1–R2 칸 간격 cm
    # 수납함 출동 진행: stage "" | deploying | waiting | guiding, still = 대피자가 멈춰 있는 초
    "deploy": {"stage": "", "still": 0.0, "placed": False},   # placed: 수납함에서 나와 배치된 상태
    # 수납함 출동 모드 — 정전·지진이면 수납함에서 나와 대피자 3초 머묾 확인 뒤 출발 (끄면 지금 자리에서 바로 출발)
    "box_mode": _load_setting("box_mode", 1, 0, 1) >= 0.5,
    # R4를 흔들면 지진 — 테스트 중 로봇을 손으로 옮기면 오발동하므로 끌 수 있게
    "shake_detect": _load_setting("shake_detect", 1, 0, 1) >= 0.5,
    # R4 조도로 정전 감지 — 테스트 중 로봇을 가리거나 불을 끄면 오발동하므로 끌 수 있게
    "light_detect": _load_setting("light_detect", 1, 0, 1) >= 0.5,
    "lux": None,                # 감지 로봇 조도 (lux) — 마지막으로 읽은 값
    "sim_lux": 300.0,           # 시뮬레이션 조도 — 대시보드에서 바꿔 정전 흉내
    "spare": {"connected": False, "battery": 0, "accel": {"x": 0.0, "y": 0.0, "z": 0.0}},   # R4 (감지 로봇)
    "sense_robot": "",          # 정전·지진을 감지하는 로봇 — R4가 연결되면 "R4", 아니면 "" (자동 감지 없음)
    # 앱이 보낸 셀피 카메라 정면 방위 (자북 기준 시계 방향 도). quality: 1 = 폰 세움, 0 = 눕힘
    "phone": {"azimuth": None, "quality": 0.0, "accuracy": None, "ts": 0.0},
    # 나침반 자동 에임 진행 상태 (로봇별)
    "aim": {"floor2": {"status": "", "msg": ""}, "rear": {"status": "", "msg": ""},
            "floor1": {"status": "", "msg": ""}},
}

_state_lock = threading.Lock()

def log_event(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    entry = {"ts": ts, "msg": msg}
    with _state_lock:
        state["log"].insert(0, entry)
        state["log"] = state["log"][:100]
    logging.info(msg)

_trigger_lock    = threading.Lock()

_broker_stop_evt = threading.Event()

def drive_speed(key):
    """실제 주행 속도(0~255) = 기본 속도 × 안내 대상 모드 배율.
    R2는 기본 속도가 R1 × 1.6이고, 어린이·노인 모드에서 1.2배를 더 곱함 (보고서 2-4)"""
    mode = state["target"]
    v = state["speeds"][key] * TARGET_MODES[mode]["mps"]
    if key == "rear" and mode != "normal":
        v *= R2_SLOW_MODE_BOOST
    return min(255, int(v))

def _robots_in_motion() -> bool:
    return any(state[k]["moving"] or state[k].get("returning") for k in ("floor2", "rear", "floor1"))

def _mark_motion_end():
    rt.last_motion_end = time.time()

def _lan_ip() -> str:
    """폰 앱이 접속할 이 맥의 사설망 IP (UDP connect는 패킷을 보내지 않음)"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()

def _active(key: str) -> bool:
    """실제 연결됐거나 SIM 모드면 주행 대상"""
    return state[key]["connected"] or state["sim_mode"]

def _set_phase(phase: str):
    with _state_lock:
        state["phase"] = phase
    log_event(f"📍 시스템 상태 → {phase.upper()}")

def raise_exception(eid: str, detail: str = ""):
    """예외 E1–E5 표시 — EXCEPTION_SHOW_SEC 동안 발생 상태 후 처리됨으로 바뀜"""
    with _state_lock:
        state["exceptions"][eid] = "triggered"
    log_event(f"⚠ {eid} {EXCEPTIONS[eid]}" + (f" ({detail})" if detail else ""))

    def _resolve():
        time.sleep(EXCEPTION_SHOW_SEC)
        with _state_lock:
            if state["exceptions"].get(eid) == "triggered":
                state["exceptions"][eid] = "resolved"
    threading.Thread(target=_resolve, daemon=True).start()

# R2 U턴이 실제로 옮겨 놓는 거리 — side: U턴 방향 옆으로, along: 다가온 방향으로 (앞으로 밀리면 음수)
# 복귀할 때마다 실측해 반씩 섞고 설정 파일에 저장 (재시작해도 유지)
# corner_slide: R2가 모서리 앞에서 멈춘 뒤 트롤리에 밀려 미끄러지는 거리 — 그만큼 일찍 멈춤
_uturn_learned = {"side": _load_setting("uturn_side", 35.0, 0, 200),
                  "along": _load_setting("uturn_along", -25.0, -150, 150),
                  "corner_slide": _load_setting("corner_slide", 12.0, 3, 60),
                  # R1·R3가 구간 끝에서 멈춘 뒤 미끄러져 목표를 지나치는 거리 — 그만큼 일찍 멈춤
                  "coast_floor2": _load_setting("coast_floor2", 0.0, 0, 60),
                  "coast_floor1": _load_setting("coast_floor1", 0.0, 0, 60)}

_test_running = {"on": False}

def _save_settings():
    with _state_lock:
        data = {**state["speeds"],
                "turn_pause": state["turn_pause"], "aim_trim": state["aim_trim"],
                "r2_dist_pct": state["r2_dist_pct"], "follow_gap": state["follow_gap"],
                "route": state["route"],
                "deploy_slot": state["deploy_slot"],
                "shake_detect": int(state["shake_detect"]),
                "light_detect": int(state["light_detect"]),
                "box_mode": int(state["box_mode"]),
                "uturn_side": _uturn_learned["side"], "uturn_along": _uturn_learned["along"],
                "corner_slide": _uturn_learned["corner_slide"],
                "coast_floor2": _uturn_learned["coast_floor2"], "coast_floor1": _uturn_learned["coast_floor1"]}
    try:
        with open(SPEED_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError as e:
        log_event(f"⚠ 설정 저장 실패: {e}")
