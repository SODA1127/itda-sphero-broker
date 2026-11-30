// BANDI 대시보드 — 상태 폴링 — /api/status 받아 화면 전체 갱신
function update() {
  fetch('/api/status')
    .then(r => r.json())
    .then(d => {
      if (d.paths) { PATH_2F = d.paths.floor2; PATH_R2 = d.paths.rear; }
      if (d.follow_gap != null) FOLLOW_GAP_M = d.follow_gap;
      testRunning = !!d.test_running;
      renderManual(d);
      renderMatrixState(d);
      renderDeploy(d);
      // sim badge
      if (d.sim_mode) document.getElementById('simBadge').style.display = 'inline-block';

      // 2F
      const c2 = d.floor2.connected;
      document.getElementById('dot2f').className   = 'dot' + (c2 ? ' on' : '');
      document.getElementById('conn2f').textContent = c2 ? '연결됨' : '연결 안됨';
      document.getElementById('bat2f').style.width  = d.floor2.battery + '%';
      document.getElementById('bat2fTxt').textContent = `배터리 ${d.floor2.battery}%`;
      document.getElementById('ax').textContent = (d.floor2.accel?.x ?? 0).toFixed(2);
      document.getElementById('ay').textContent = (d.floor2.accel?.y ?? 0).toFixed(2);
      document.getElementById('az').textContent = (d.floor2.accel?.z ?? 0).toFixed(2);

      const pill = document.getElementById('signalPill');
      if (d.floor2.signal) {
        pill.textContent = '신호!'; pill.className = 'signal-pill active';
      } else {
        pill.textContent = '대기';  pill.className = 'signal-pill';
      }

      // 1F
      const c1 = d.floor1.connected;
      document.getElementById('dot1f').className   = 'dot' + (c1 ? ' on' : '');
      document.getElementById('conn1f').textContent = c1 ? '연결됨' : '연결 안됨';
      document.getElementById('bat1f').style.width  = d.floor1.battery + '%';
      document.getElementById('bat1fTxt').textContent = `배터리 ${d.floor1.battery}%`;

      const mov = d.floor1.moving;
      document.getElementById('movingBadge').textContent = mov ? '🏃 이동 중' : '';

      // 2F path steps
      function renderSteps(containerId, path, curStep, timeScale) {
        const el = document.getElementById(containerId);
        el.innerHTML = '';
        path.forEach(p => {
          const sp = document.createElement('div');
          sp.className = 'step-box' + (curStep === p.step ? ' active' : curStep > p.step ? ' done' : '');
          sp.textContent = `${p.char} ${p.duration > 0 ? (p.duration * timeScale).toFixed(1) + 's' : '정지'}`;
          sp.title = `step${p.step}: ${p.meters}m 방향${p.heading}°`;
          el.appendChild(sp);
        });
      }
      const ts2 = SPEED_REF / (d.speeds ? d.speeds.floor2 : SPEED_REF);
      const ts1 = SPEED_REF / (d.speeds ? d.speeds.floor1 : SPEED_REF);
      renderSteps('pathSteps2f', PATH_2F, d.floor2.step || 0, ts2);
      const pct2f = d.floor2.total_steps > 0
        ? Math.round((d.floor2.step || 0) / d.floor2.total_steps * 100) : 0;
      document.getElementById('pathProgress2f').style.width = pct2f + '%';
      document.getElementById('pathLabel2f').textContent = d.floor2.moving
        ? `경로 실행 중: ${d.floor2.step} / ${d.floor2.total_steps}`
        : ((d.floor2.step || 0) === 0 ? '대기 중' : '완료');

      // 1F path steps
      renderSteps('pathSteps', PATH_1F, d.floor1.step, ts1);
      const pct = d.floor1.total_steps > 0
        ? Math.round(d.floor1.step / d.floor1.total_steps * 100) : 0;
      document.getElementById('pathProgress').style.width = pct + '%';
      document.getElementById('pathLabel').textContent = mov
        ? `경로 실행 중: ${d.floor1.step} / ${d.floor1.total_steps}`
        : (d.floor1.step === 0 ? '대기 중' : '완료');

      // R2 후방
      const r2 = d.rear;
      document.getElementById('dotR2').className   = 'dot' + (r2.connected ? ' on' : '');
      document.getElementById('connR2').textContent = r2.connected ? '연결됨' : '연결 안됨';
      document.getElementById('batR2Txt').textContent = `배터리 ${r2.battery}%`;
      const tsR2 = SPEED_REF / (d.speeds ? d.speeds.rear : SPEED_REF) * (d.r2_dist_pct || 100) / 100;
      renderSteps('pathStepsR2', PATH_R2, r2.step || 0, tsR2);
      document.getElementById('pathLabelR2').textContent = r2.moving
        ? `R1 경로 추종 중: ${r2.step} / ${r2.total_steps}`
        : ((r2.step || 0) === 0 ? '대기 중' : '완료');

      updateFloorplan(d);
      renderFlow(d);
      renderAim(d);
      renderSpeeds(d);
      document.getElementById('appUrl').textContent = d.app_url;
      shakeOn = !!d.shake_detect;
      const sb = document.getElementById('btnShake');
      sb.textContent = shakeOn ? '🌍 흔들기 지진 감지: 켜짐' : '🌍 흔들기 지진 감지: 꺼짐 (테스트용)';
      sb.style.color = shakeOn ? '' : 'var(--yel)';
      lightOn = !!d.light_detect;
      const lb = document.getElementById('btnLight');
      lb.textContent = lightOn ? '💡 정전 감지: 켜짐' : '💡 정전 감지: 꺼짐 (테스트용)';
      lb.style.color = lightOn ? '' : 'var(--yel)';
      const lux = d.lux;
      const lv = document.getElementById('luxVal');
      lv.textContent = lux == null ? '—' : Math.round(lux);
      lv.style.color = lux != null && lux < BANDI.BLACKOUT_LUX ? 'var(--red)' : '';
      document.getElementById('simLuxBox').hidden = !d.sim_mode;

      // counter
      document.getElementById('triggerCount').textContent = d.trigger_count;

      // connect form: 현재 이름 채우기 (한 번만)
      const inp2f = document.getElementById('inp2f');
      const inp1f = document.getElementById('inp1f');
      const inpR2 = document.getElementById('inpR2');
      const inpR4 = document.getElementById('inpR4');
      if (!inp2f.dataset.touched) setSpheroName(inp2f, d.names?.floor2);
      if (!inp1f.dataset.touched) setSpheroName(inp1f, d.names?.floor1);
      if (!inpR2.dataset.touched) setSpheroName(inpR2, d.names?.rear);
      if (!inpR4.dataset.touched) setSpheroName(inpR4, d.names?.spare);
      inp2f.className = d.floor2.connected ? 'ok' : '';
      inp1f.className = d.floor1.connected ? 'ok' : '';
      inpR2.className = d.rear.connected ? 'ok' : '';
      inpR4.className = d.spare && d.spare.connected ? 'ok' : '';
      renderR4(d);
      renderTakeover(d);

      // 연결 중 → 버튼 비활성
      const btn = document.getElementById('btnConnect');
      if (!d.connecting) btn.disabled = false;

      // log
      const ul = document.getElementById('logList');
      ul.innerHTML = '';
      (d.log || []).forEach(e => {
        const li = document.createElement('li');
        li.innerHTML = `<span class="log-ts">${e.ts}</span><span>${e.msg}</span>`;
        ul.appendChild(li);
      });
    })
    .catch(console.error);
}

// 연결 설정 — 볼트 이름 드롭다운 (config.SPHERO_NAMES + '연결 안 함')
function setSpheroName(sel, name) {
  name = name || '';
  if (name && ![...sel.options].some(o => o.value === name)) sel.add(new Option(name, name));   // 목록에 없는 저장값도 유지
  sel.value = name;
}
['inp2f','inp1f','inpR2','inpR4'].forEach(id => {
  const sel = document.getElementById(id);
  sel.add(new Option('— 연결 안 함 —', ''));
  (BANDI.SPHERO_NAMES || []).forEach(n => sel.add(new Option(n, n)));
  sel.addEventListener('change', e => { e.target.dataset.touched = '1'; });
});

// R1 흔들기 지진 감지 — 테스트 중에는 꺼 두면 로봇을 손으로 옮겨도 지진이 발동하지 않음
let shakeOn = true;
function toggleShake() { postJSON('/api/shake', { on: !shakeOn }); }
// R1 조도 정전 감지 — 테스트 중 불을 끄거나 로봇을 가릴 때는 끔
let lightOn = true;
function toggleLight() { postJSON('/api/light', { on: !lightOn }); }
function setSimLux(lux) { postJSON('/api/light', { sim_lux: lux }); }
// R4 — 시각장애인 휴대 로봇: 연결·들림·R1 IR 인식 상태
const R4_IR = { off: '', wait: 'R1 IR 찾는 중', ok: 'R1 가까이 (IR 인식)', lost: 'R1과 멀어짐!' };
function renderR4(d) {
  const r = d.spare || {};
  const on = r.connected || d.sim_mode;
  const chip = document.getElementById('r4Chip');
  chip.className = 'ir-chip ' + (r.ir === 'lost' ? 'lost' : r.ir === 'ok' ? 'ok' : r.ir === 'wait' ? 'wait' : 'off');
  chip.textContent = '🦯 R4 ' + (!on ? '연결 안 됨' : r.carried ? '들림' : '수납함');
  const parts = [];
  if (R4_IR[r.ir]) parts.push(R4_IR[r.ir]);
  if (on && d.target !== 'blind') parts.push('거리 감시는 시각장애 모드에서만');
  if (r.connected && r.battery) parts.push(`배터리 ${r.battery}%`);
  document.getElementById('r4Note').textContent = parts.join(' · ');
  document.getElementById('r4SimBox').hidden = !d.sim_mode;
}
function r4Sim(body) { postJSON('/api/r4/sim', body); }
function hbSim(robot) { postJSON('/api/hb/sim', { robot }); }
function r4Resume() {
  fetch('/api/r4/resume', { method: 'POST' }).then(r => r.json())
    .then(j => { if (!j.ok) alert(j.error); update(); }).catch(console.error);
}
// 로봇 고장 → 예비 R4 긴급 투입 안내 (E5)
const ROLE_LABEL = { floor2: 'R1', rear: 'R2', floor1: 'R3' };
function renderTakeover(d) {
  const t = d.takeover || {};
  const failed = ['floor2', 'rear', 'floor1'].filter(k => d[k] && d[k].failed).map(k => ROLE_LABEL[k]);
  const box = document.getElementById('takeoverNote');
  let msg = '';
  if (t.key && t.stage === 'placing') {
    const r = ROLE_LABEL[t.key];
    msg = `🛟 ${r} 고장 → 예비 R4가 ${r} 역할로 투입됨. R4를 ${r}가 멈춘 자리에 놓고 ${r} 자동 에임 뒤 눌러 주세요.`;
  } else if (t.key && t.stage === 'running') {
    msg = `🛟 R4가 ${ROLE_LABEL[t.key]} 대신 주행 중 (재연결 전까지 R4가 이 역할)`;
  } else if (failed.length) {
    msg = `🛑 ${failed.join(', ')} 고장 — 대신할 예비 R4 없음 (R4 연결 확인 · 수동 조작 · 상황 해제)`;
  }
  box.style.display = msg ? '' : 'none';
  document.getElementById('takeoverText').textContent = msg;
  document.getElementById('btnResume').hidden = !(t.key && t.stage === 'placing');
}
