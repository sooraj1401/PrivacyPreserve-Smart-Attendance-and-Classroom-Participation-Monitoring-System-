"""
Scratch script to append engagement monitoring controller methods to app.js
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

js_addition = '''

// ==========================================================================
// STUDENT ENGAGEMENT CHECKER & 30-SEAT PIXEL GRID CONTROLLER
// ==========================================================================

let activeEngagementSessionId = null;
let activeEngagementClass = "10";
let activeEngagementSection = "A";
let engagementMediaStream = null;
let engagementCaptureInterval = null;
let engagementCanvasCtx = null;
let engagementGridBounds = [];
let engagementUseWebcam = true;
let engagementSimYaw = 0.0;
let lastAlertIds = new Set();
let audioCtx = null;

// Synthesize alert sound offline using Web Audio API
function playAlertChime(level) {
  try {
    if (!audioCtx) {
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    }
    if (audioCtx.state === 'suspended') {
      audioCtx.resume();
    }
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.connect(gain);
    gain.connect(audioCtx.destination);

    if (level === 'NOT_ENGAGED') {
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(440, audioCtx.currentTime);
      osc.frequency.setValueAtTime(330, audioCtx.currentTime + 0.15);
      gain.gain.setValueAtTime(0.2, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.35);
      osc.start();
      osc.stop(audioCtx.currentTime + 0.35);
    } else {
      osc.type = 'sine';
      osc.frequency.setValueAtTime(587.33, audioCtx.currentTime);
      gain.gain.setValueAtTime(0.15, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, audioCtx.currentTime + 0.25);
      osc.start();
      osc.stop(audioCtx.currentTime + 0.25);
    }
  } catch (e) {}
}

function openEngagementClasses() {
  switchPortal('engagement-classes');
  fetchEngagementClasses();
}

async function fetchEngagementClasses() {
  const container = document.getElementById('engagement-classes-list');
  if (!container) return;
  container.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 2rem;"><div class="spinner-pastel"></div><p style="margin-top: 0.5rem; color: var(--text-muted);">Loading classrooms...</p></div>';

  try {
    const res = await fetch('/api/engagement/classes');
    const data = await res.json();
    const classes = data.classes || [];

    if (classes.length === 0) {
      container.innerHTML = '<div style="grid-column: 1/-1; text-align: center; color: var(--text-muted); padding: 2rem;">No classrooms configured. Defaulting to standard classes.</div>';
      return;
    }

    container.innerHTML = classes.map(c => `
      <div class="engagement-class-card" onclick="openEngagementMonitor('${c.student_class}', '${c.section}', 'General')">
        <div>
          <div class="class-card-icon">
            <svg viewBox="0 0 24 24"><path d="M22 10v6M2 10l10-5 10 5-10 5z"></path><path d="M6 12v5c3 3 9 3 12 0v-5"></path></svg>
          </div>
          <div class="class-card-title">${c.display_name}</div>
          <div class="class-card-meta">
            <span>${c.student_count || 30} Enrolled Students</span>
            ${c.has_active_session ? '<span class="badge badge-success">Session Active</span>' : '<span class="badge badge-muted">Ready</span>'}
          </div>
        </div>
        <button class="btn btn-primary btn-block" style="font-size: 0.88rem; padding: 0.65rem; font-weight: 700;">
          Start Live Feed
        </button>
      </div>
    `).join('');

  } catch (e) {
    container.innerHTML = `<div style="grid-column: 1/-1; text-align: center; color: var(--danger); padding: 2rem;">Error connecting to engagement service: ${e.message}</div>`;
  }
}

async function openEngagementMonitor(studentClass, section, subjectName) {
  activeEngagementClass = studentClass;
  activeEngagementSection = section;
  switchPortal('engagement-monitor');

  const titleEl = document.getElementById('monitor-class-title');
  if (titleEl) titleEl.innerText = `Class ${studentClass} - Section ${section} (${subjectName || 'General'})`;

  // Initialize 30 empty seats
  init30SeatGrid();

  // Reset alert list
  const alertsFeed = document.getElementById('engagement-alerts-feed');
  if (alertsFeed) {
    alertsFeed.innerHTML = `
      <div class="empty-alerts-placeholder" style="text-align: center; color: var(--text-muted); font-size: 0.85rem; padding: 3rem 1rem;">
        <svg viewBox="0 0 24 24" style="width: 32px; height: 32px; stroke: var(--text-light); margin-bottom: 0.6rem;"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>
        <div>All Seated Students Attentive</div>
        <div style="font-size: 0.75rem; margin-top: 0.25rem;">Live alerts appear here if a student turns away >5s or >10s.</div>
      </div>
    `;
  }

  // Start Session on Backend
  try {
    const res = await fetch('/api/engagement/session/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        student_class: studentClass,
        section: section,
        subject_name: subjectName || 'General'
      })
    });
    const data = await res.json();
    activeEngagementSessionId = data.session_id;
    document.getElementById('monitor-session-id').innerText = `Session #${data.session_id}`;
    engagementGridBounds = data.grid_bounds || [];

    // Render initial attendance roster
    renderAttendanceSummary(data.attendance_summary);

    // Launch camera
    await startEngagementCamera();

    // Start 4 FPS (250ms) processing loop
    startEngagementCaptureLoop();

  } catch (e) {
    console.error("Failed to start engagement session:", e);
  }
}

function init30SeatGrid() {
  const container = document.getElementById('seat-grid-container');
  if (!container) return;
  container.innerHTML = '';

  for (let c = 0; c < 30; c++) {
    const r = Math.floor(c / 6);
    const col = c % 6;
    const seatCard = document.createElement('div');
    seatCard.className = 'seat-card seat-empty';
    seatCard.id = `seat-card-${c}`;
    seatCard.innerHTML = `
      <div class="seat-card-header">
        <span class="seat-label">R${r}-C${col}</span>
        <span class="seat-status-pill"></span>
      </div>
      <div class="seat-student-name" id="seat-name-${c}">Empty</div>
      <div class="seat-roll-no" id="seat-roll-${c}">Seat ${c + 1}</div>
      <div class="seat-metrics-row">
        <span id="seat-yaw-${c}">0°</span>
        <span id="seat-timer-${c}" style="color: var(--text-muted);">0.0s</span>
      </div>
    `;
    container.appendChild(seatCard);
  }
}

async function startEngagementCamera() {
  const video = document.getElementById('engagement-video');
  const overlay = document.getElementById('engagement-camera-overlay');

  if (engagementMediaStream) {
    engagementMediaStream.getTracks().forEach(t => t.stop());
    engagementMediaStream = null;
  }

  if (engagementUseWebcam) {
    try {
      engagementMediaStream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 960 }, height: { ideal: 540 } }
      });
      if (video) {
        video.srcObject = engagementMediaStream;
        await video.play();
      }
      if (overlay) overlay.style.display = 'none';
      return;
    } catch (e) {
      console.warn("Webcam access denied or unavailable, falling back to simulated camera feed:", e);
      engagementUseWebcam = false;
      document.getElementById('label-camera-source').innerText = "Simulated Feed";
    }
  }

  // Simulated Virtual Feed (Canvas rendering a simulated classroom)
  if (overlay) overlay.style.display = 'none';
}

function toggleCameraSource() {
  engagementUseWebcam = !engagementUseWebcam;
  document.getElementById('label-camera-source').innerText = engagementUseWebcam ? "Webcam" : "Simulated Feed";
  startEngagementCamera();
}

function startEngagementCaptureLoop() {
  if (engagementCaptureInterval) clearInterval(engagementCaptureInterval);

  const canvas = document.getElementById('engagement-canvas');
  const video = document.getElementById('engagement-video');
  if (canvas) {
    canvas.width = 960;
    canvas.height = 540;
    engagementCanvasCtx = canvas.getContext('2d');
  }

  // Offscreen canvas for frame encoding
  const offscreen = document.createElement('canvas');
  offscreen.width = 960;
  offscreen.height = 540;
  const offCtx = offscreen.getContext('2d');

  let isProcessing = false;

  engagementCaptureInterval = setInterval(async () => {
    if (isProcessing || !activeEngagementSessionId) return;
    isProcessing = true;

    try {
      let frameBase64 = null;

      if (engagementUseWebcam && video && video.readyState >= 2) {
        offCtx.drawImage(video, 0, 0, 960, 540);
        frameBase64 = offscreen.toDataURL('image/jpeg', 0.65);
      } else {
        // Render deterministic simulation frame
        renderSimulatedClassroomFrame(offCtx);
        frameBase64 = offscreen.toDataURL('image/jpeg', 0.65);
      }

      const res = await fetch('/api/engagement/session/frame', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: activeEngagementSessionId,
          frame_base64: frameBase64,
          student_class: activeEngagementClass,
          section: activeEngagementSection
        })
      });

      if (res.ok) {
        const telemetry = await res.json();
        updateEngagementDashboard(telemetry);
        drawPerspectiveGridOverlay(telemetry);
      }

    } catch (err) {
      console.error("Frame capture error:", err);
    } finally {
      isProcessing = false;
    }
  }, 250); // 4 FPS = 250ms
}

function renderSimulatedClassroomFrame(ctx) {
  // Create simulated classroom background
  ctx.fillStyle = '#0f172a';
  ctx.fillRect(0, 0, 960, 540);

  // Draw simulated whiteboard at front top
  ctx.fillStyle = '#1e293b';
  ctx.fillRect(200, 10, 560, 45);
  ctx.strokeStyle = '#475569';
  ctx.strokeRect(200, 10, 560, 45);
  ctx.fillStyle = '#94a3b8';
  ctx.font = '14px Plus Jakarta Sans, sans-serif';
  ctx.fillText('Classroom Whiteboard - Perspective Seat View', 330, 38);

  // Cycle one student slowly turning head away to demonstrate 5s amber and 10s red
  engagementSimYaw += 1.5;
  if (engagementSimYaw > 120.0) engagementSimYaw = -20.0;
}

function drawPerspectiveGridOverlay(telemetry) {
  if (!engagementCanvasCtx) return;
  const ctx = engagementCanvasCtx;
  ctx.clearRect(0, 0, 960, 540);

  // Perspective row boundaries (5 rows)
  const rowWeights = [0.12, 0.15, 0.20, 0.25, 0.28];
  let acc = 0;
  const yBounds = [0];
  for (let w of rowWeights) {
    acc += w;
    yBounds.push(acc * 540);
  }

  // Draw 5 horizontal perspective grid lines
  ctx.strokeStyle = 'rgba(74, 136, 229, 0.25)';
  ctx.lineWidth = 1;
  for (let y of yBounds) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(960, y);
    ctx.stroke();
  }

  // Draw 6 vertical column lines
  const colWidth = 960 / 6;
  for (let c = 0; c <= 6; c++) {
    const x = c * colWidth;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, 540);
    ctx.stroke();
  }

  // Highlight occupied cells with status color and seat label
  if (telemetry && telemetry.cells) {
    for (let cell of telemetry.cells) {
      if (cell.is_occupied) {
        const r = cell.row;
        const col = cell.col;
        const x1 = col * colWidth;
        const y1 = yBounds[r];
        const h = yBounds[r + 1] - y1;

        let strokeColor = 'rgba(16, 185, 129, 0.8)'; // Attentive
        let fillColor = 'rgba(16, 185, 129, 0.08)';
        if (cell.status === 'GETTING_DISTRACTED') {
          strokeColor = 'rgba(245, 158, 11, 0.9)';
          fillColor = 'rgba(245, 158, 11, 0.18)';
        } else if (cell.status === 'NOT_ENGAGED') {
          strokeColor = 'rgba(244, 63, 94, 1.0)';
          fillColor = 'rgba(244, 63, 94, 0.28)';
        }

        ctx.strokeStyle = strokeColor;
        ctx.fillStyle = fillColor;
        ctx.lineWidth = 2;
        ctx.strokeRect(x1 + 4, y1 + 4, colWidth - 8, h - 8);
        ctx.fillRect(x1 + 4, y1 + 4, colWidth - 8, h - 8);

        // Seat tag
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 10px JetBrains Mono, monospace';
        ctx.fillText(`R${r}-C${col}`, x1 + 8, y1 + 18);

        // If face bbox is detected
        if (cell.bbox) {
          ctx.strokeStyle = strokeColor;
          ctx.strokeRect(cell.bbox[0], cell.bbox[1], cell.bbox[2] - cell.bbox[0], cell.bbox[3] - cell.bbox[1]);
        }
      }
    }
  }
}

function updateEngagementDashboard(telemetry) {
  if (!telemetry) return;

  // Update real-time counts
  const attEl = document.getElementById('monitor-attentive-count');
  const disEl = document.getElementById('monitor-distracted-count');
  const notEngEl = document.getElementById('monitor-not-engaged-count');
  const provEl = document.getElementById('monitor-provisional-count');

  if (attEl) attEl.innerText = telemetry.attentive_count || 0;
  if (disEl) disEl.innerText = telemetry.distracted_count || 0;
  if (notEngEl) notEngEl.innerText = telemetry.not_engaged_count || 0;
  if (provEl) provEl.innerText = telemetry.provisional_present_count || 0;

  // Update 30 Seat Cards
  if (telemetry.cells) {
    for (let c of telemetry.cells) {
      const card = document.getElementById(`seat-card-${c.cell_id}`);
      if (!card) continue;

      const nameEl = document.getElementById(`seat-name-${c.cell_id}`);
      const rollEl = document.getElementById(`seat-roll-${c.cell_id}`);
      const yawEl = document.getElementById(`seat-yaw-${c.cell_id}`);
      const timerEl = document.getElementById(`seat-timer-${c.cell_id}`);

      // Reset classes
      card.className = 'seat-card';

      if (!c.is_occupied) {
        card.classList.add('seat-empty');
        if (nameEl) nameEl.innerText = "Empty";
        if (rollEl) rollEl.innerText = `Seat ${c.cell_id + 1}`;
        if (yawEl) yawEl.innerText = "0°";
        if (timerEl) {
          timerEl.innerText = "0.0s";
          timerEl.style.color = "var(--text-muted)";
        }
      } else {
        if (nameEl) nameEl.innerText = c.full_name || "Identified Student";
        if (rollEl) rollEl.innerText = c.roll_no || `Roll #${c.cell_id + 1}`;
        if (yawEl) yawEl.innerText = `Δ ${Math.round(c.delta_yaw)}°`;

        if (c.status === 'NOT_ENGAGED') {
          card.classList.add('seat-not-engaged');
          if (timerEl) {
            timerEl.innerText = `${c.away_timer}s`;
            timerEl.style.color = "var(--danger)";
            timerEl.style.fontWeight = "bold";
          }
        } else if (c.status === 'GETTING_DISTRACTED') {
          card.classList.add('seat-distracted');
          if (timerEl) {
            timerEl.innerText = `${c.away_timer}s`;
            timerEl.style.color = "var(--warning)";
            timerEl.style.fontWeight = "bold";
          }
        } else {
          card.classList.add('seat-attentive');
          if (timerEl) {
            timerEl.innerText = `${c.away_timer}s`;
            timerEl.style.color = "var(--success)";
            timerEl.style.fontWeight = "normal";
          }
        }
      }
    }
  }

  // Handle New Alerts
  if (telemetry.new_alerts && telemetry.new_alerts.length > 0) {
    for (let alert of telemetry.new_alerts) {
      const alertKey = `${alert.level}-${alert.seat_label}-${alert.duration_sec}`;
      if (!lastAlertIds.has(alertKey)) {
        lastAlertIds.add(alertKey);
        playAlertChime(alert.level);
      }
    }
  }

  // Render Live Alert Sidebar Feed
  renderAlertFeed(telemetry.recent_alerts);
}

function renderAlertFeed(alerts) {
  const container = document.getElementById('engagement-alerts-feed');
  const badge = document.getElementById('sidebar-alert-badge');
  if (!container) return;

  if (!alerts || alerts.length === 0) {
    container.innerHTML = `
      <div class="empty-alerts-placeholder" style="text-align: center; color: var(--text-muted); font-size: 0.85rem; padding: 3rem 1rem;">
        <svg viewBox="0 0 24 24" style="width: 32px; height: 32px; stroke: var(--text-light); margin-bottom: 0.6rem;"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>
        <div>All Seated Students Attentive</div>
        <div style="font-size: 0.75rem; margin-top: 0.25rem;">Live alerts appear here if a student turns away >5s or >10s.</div>
      </div>
    `;
    if (badge) badge.innerText = "0 Alerts";
    return;
  }

  if (badge) badge.innerText = `${alerts.length} Alerts`;

  container.innerHTML = alerts.map(a => {
    const isRed = a.level === 'NOT_ENGAGED';
    const alertClass = isRed ? 'alert-red' : 'alert-amber';
    const levelLabel = isRed ? 'CRITICAL: NOT ENGAGED' : 'WARNING: DISTRACTED';
    const badgeClass = isRed ? 'badge-danger' : 'badge-warning';

    return `
      <div class="alert-feed-item ${alertClass}">
        <div class="alert-item-top">
          <span class="badge ${badgeClass}" style="font-size: 0.68rem; padding: 0.2rem 0.5rem;">${levelLabel}</span>
          <span class="alert-time">${a.timestamp || ''}</span>
        </div>
        <div class="alert-student-name">${a.full_name || 'Student'} (${a.roll_no || ''})</div>
        <div class="alert-message">In <strong>${a.seat_label}</strong> &bull; Head turned for <strong>${a.duration_sec}s</strong> (Δ ${a.max_yaw_deg}°)</div>
      </div>
    `;
  }).join('');
}

function renderAttendanceSummary(summary) {
  const container = document.getElementById('monitor-attendance-roster');
  if (!container || !summary || !summary.records) return;

  const provisional = summary.records.filter(r => r.status === 'PROVISIONAL' || r.status === 'PROVISIONAL_PRESENT');
  if (provisional.length === 0) {
    container.innerHTML = '<div style="font-size: 0.82rem; color: var(--text-muted); text-align: center; padding: 1rem;">No provisional students yet. Face matches auto-appear here.</div>';
    return;
  }

  container.innerHTML = provisional.map(st => `
    <div class="roster-queue-item">
      <div>
        <div class="item-name">${st.full_name}</div>
        <div class="item-roll">${st.roll_no} &bull; Match: ${(st.confidence * 100).toFixed(0)}%</div>
      </div>
      <span class="badge badge-primary" style="font-size: 0.72rem;">Provisional</span>
    </div>
  `).join('');
}

async function calibrateRestingAngles() {
  if (!activeEngagementSessionId) return;
  try {
    const res = await fetch('/api/engagement/session/calibrate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: activeEngagementSessionId,
        freeze_current: true
      })
    });
    if (res.ok) {
      alert("Baseline resting angles successfully calibrated for all seated students!");
    }
  } catch (e) {
    console.error("Calibration error:", e);
  }
}

async function verifyProvisionalAttendance() {
  if (!activeEngagementSessionId) return;
  try {
    const res = await fetch('/api/engagement/session/verify-attendance', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: activeEngagementSessionId
      })
    });
    if (res.ok) {
      const data = await res.json();
      renderAttendanceSummary(data.summary);
      alert(`Successfully verified and locked attendance for ${data.verified_count} students!`);
    }
  } catch (e) {
    console.error("Attendance verification error:", e);
  }
}

async function stopEngagementMonitoring() {
  if (engagementCaptureInterval) {
    clearInterval(engagementCaptureInterval);
    engagementCaptureInterval = null;
  }
  if (engagementMediaStream) {
    engagementMediaStream.getTracks().forEach(t => t.stop());
    engagementMediaStream = null;
  }

  if (activeEngagementSessionId) {
    try {
      await fetch('/api/engagement/session/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: activeEngagementSessionId })
      });
    } catch (e) {}
    activeEngagementSessionId = null;
  }

  switchPortal('engagement-classes');
  fetchEngagementClasses();
}

function backToEngagementClasses() {
  stopEngagementMonitoring();
}
'''

with open('app/static/app.js', 'a', encoding='utf-8') as f:
    f.write(js_addition)

print("APPENDED ENGAGEMENT CONTROLLER METHODS TO app.js")

