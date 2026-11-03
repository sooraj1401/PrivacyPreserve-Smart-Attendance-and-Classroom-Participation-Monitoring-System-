"""
Update app.js with 5-Second 4-Quadrant Multithreaded Snapshot Capture Loop & Notifications
"""

replacement = '''function startEngagementCaptureLoop() {
  if (engagementCaptureInterval) clearInterval(engagementCaptureInterval);

  const canvas = document.getElementById('engagement-canvas');
  const video = document.getElementById('engagement-video');
  if (canvas) {
    canvas.width = 960;
    canvas.height = 540;
    engagementCanvasCtx = canvas.getContext('2d');
  }

  // Offscreen canvas for volatile snapshot capture
  const offscreen = document.createElement('canvas');
  offscreen.width = 960;
  offscreen.height = 540;
  const offCtx = offscreen.getContext('2d');

  let countdown = 5;
  let isProcessing = false;

  const updateCountdownUI = (sec) => {
    const el = document.getElementById('monitor-countdown-sec');
    if (el) el.innerText = `${sec}s`;
    const pill = document.getElementById('monitor-countdown-badge');
    if (pill) {
      if (sec === 0) {
        pill.innerText = "Analyzing 4 Quadrants...";
      } else {
        pill.innerHTML = `Next Photo: <strong id="monitor-countdown-sec">${sec}s</strong>`;
      }
    }
  };

  updateCountdownUI(5);

  // Ticks every 1 second, captures photo every 5 seconds
  engagementCaptureInterval = setInterval(async () => {
    if (!activeEngagementSessionId) return;

    countdown -= 1;
    if (countdown > 0) {
      updateCountdownUI(countdown);
      return;
    }

    // Countdown reached 0: Capture photo and process 4 quadrants
    updateCountdownUI(0);
    if (isProcessing) return;
    isProcessing = true;

    try {
      let frameBase64 = null;

      if (engagementUseWebcam && video && video.readyState >= 2) {
        offCtx.drawImage(video, 0, 0, 960, 540);
        frameBase64 = offscreen.toDataURL('image/jpeg', 0.70);
      } else {
        // Render simulated classroom snapshot
        renderSimulatedClassroomFrame(offCtx);
        frameBase64 = offscreen.toDataURL('image/jpeg', 0.70);
      }

      // Dispatch 5-second snapshot to backend for 4-quadrant multithreaded analysis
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

      // Older image immediate deletion from client RAM
      offCtx.clearRect(0, 0, 960, 540);
      frameBase64 = null;

      if (res.ok) {
        const telemetry = await res.json();
        updateEngagementDashboard(telemetry);
        draw4QuadrantOverlay(telemetry);
        update4QuadrantBoard(telemetry);
        if (telemetry.notification) {
          showCycleNotification(telemetry.notification);
        }
      }

    } catch (err) {
      console.error("5-second snapshot capture error:", err);
    } finally {
      isProcessing = false;
      countdown = 5;
      updateCountdownUI(5);
    }
  }, 1000); // 1-second interval ticking down to 5s snapshot
}

function renderSimulatedClassroomFrame(ctx) {
  // Clear background
  ctx.fillStyle = '#0f172a';
  ctx.fillRect(0, 0, 960, 540);

  // Whiteboard
  ctx.fillStyle = '#1e293b';
  ctx.fillRect(180, 8, 600, 40);
  ctx.strokeStyle = '#475569';
  ctx.strokeRect(180, 8, 600, 40);
  ctx.fillStyle = '#94a3b8';
  ctx.font = 'bold 13px Plus Jakarta Sans, sans-serif';
  ctx.fillText('Classroom Whiteboard - 4 Quadrants Analysis View', 300, 32);

  // Simulated classroom seating rows
  ctx.strokeStyle = 'rgba(74, 136, 229, 0.15)';
  ctx.lineWidth = 1;
  ctx.strokeRect(30, 60, 900, 450);

  // Cycle simulation angle
  engagementSimYaw += 15.0;
  if (engagementSimYaw > 120.0) engagementSimYaw = -20.0;
}

function draw4QuadrantOverlay(telemetry) {
  if (!engagementCanvasCtx) return;
  const ctx = engagementCanvasCtx;
  ctx.clearRect(0, 0, 960, 540);

  const midX = 480;
  const midY = 270;

  // 1. Draw 4-Quadrant Divider Crosshairs
  ctx.strokeStyle = 'rgba(74, 136, 229, 0.45)';
  ctx.lineWidth = 2;
  ctx.setLineDash([6, 4]);

  // Vertical Divider
  ctx.beginPath();
  ctx.moveTo(midX, 0);
  ctx.lineTo(midX, 540);
  ctx.stroke();

  // Horizontal Divider
  ctx.beginPath();
  ctx.moveTo(0, midY);
  ctx.lineTo(960, midY);
  ctx.stroke();

  ctx.setLineDash([]); // Reset line dash

  // 2. Draw Quadrant Title Badges
  const quadTitles = [
    { text: 'Q1: TOP-LEFT', x: 18, y: 30, color: '#60a5fa' },
    { text: 'Q2: TOP-RIGHT', x: 498, y: 30, color: '#60a5fa' },
    { text: 'Q3: BOTTOM-LEFT', x: 18, y: 295, color: '#60a5fa' },
    { text: 'Q4: BOTTOM-RIGHT', x: 498, y: 295, color: '#60a5fa' }
  ];

  ctx.font = 'bold 11px JetBrains Mono, monospace';
  for (let q of quadTitles) {
    ctx.fillStyle = 'rgba(15, 23, 42, 0.75)';
    ctx.fillRect(q.x - 4, q.y - 14, 130, 20);
    ctx.fillStyle = q.color;
    ctx.fillText(q.text, q.x, q.y);
  }

  // 3. Draw Detected Student Face Boxes & Engagement Status
  if (telemetry && telemetry.all_students) {
    for (let st of telemetry.all_students) {
      const box = st.bbox;
      if (!box || box.length < 4) continue;

      const isEngaged = st.is_engaged;
      const strokeColor = isEngaged ? '#10b981' : '#f43f5e';
      const fillColor = isEngaged ? 'rgba(16, 185, 129, 0.12)' : 'rgba(244, 63, 94, 0.22)';

      const bw = box[2] - box[0];
      const bh = box[3] - box[1];

      ctx.strokeStyle = strokeColor;
      ctx.lineWidth = isEngaged ? 2 : 3;
      ctx.fillStyle = fillColor;

      ctx.fillRect(box[0], box[1], bw, bh);
      ctx.strokeRect(box[0], box[1], bw, bh);

      // Student Tag Badge
      const tagText = `${st.full_name} (${st.yaw}°)` + (isEngaged ? '' : ' ⚠️ NOT ENGAGED');
      ctx.font = 'bold 11px Plus Jakarta Sans, sans-serif';
      const textWidth = ctx.measureText(tagText).width;

      ctx.fillStyle = isEngaged ? 'rgba(16, 185, 129, 0.9)' : 'rgba(244, 63, 94, 0.95)';
      ctx.fillRect(box[0], Math.max(0, box[1] - 20), textWidth + 12, 20);

      ctx.fillStyle = '#ffffff';
      ctx.fillText(tagText, box[0] + 6, Math.max(14, box[1] - 5));
    }
  }
}

function update4QuadrantBoard(telemetry) {
  if (!telemetry || !telemetry.quadrants) return;

  const quads = ['Q1', 'Q2', 'Q3', 'Q4'];
  for (let qId of quads) {
    const qData = telemetry.quadrants[qId] || {};
    const cardEl = document.getElementById(`quad-card-${qId}`);
    const badgeEl = document.getElementById(`quad-badge-${qId}`);
    const metaEl = document.getElementById(`quad-meta-${qId}`);
    const listEl = document.getElementById(`quad-students-${qId}`);

    const total = qData.total_count || (qData.students ? qData.students.length : 0);
    const unengaged = qData.unengaged_count || (qData.unengaged_students ? qData.unengaged_students.length : 0);
    const students = qData.students || [];

    if (metaEl) {
      metaEl.innerText = `${total} Student(s) Detected • ${unengaged} Unengaged`;
    }

    if (badgeEl && cardEl) {
      cardEl.classList.remove('quad-alert');
      if (unengaged > 0) {
        badgeEl.className = 'badge badge-danger';
        badgeEl.innerText = `${unengaged} Not Engaged`;
        cardEl.classList.add('quad-alert');
      } else if (total > 0) {
        badgeEl.className = 'badge badge-success';
        badgeEl.innerText = 'All Engaged';
      } else {
        badgeEl.className = 'badge badge-muted';
        badgeEl.innerText = 'No Students';
      }
    }

    if (listEl) {
      if (students.length === 0) {
        listEl.innerHTML = `<span style="font-size: 0.75rem; color: var(--text-muted); font-style: italic;">No faces detected in ${qId}</span>`;
      } else {
        listEl.innerHTML = students.map(st => {
          const isEng = st.is_engaged;
          const tagClass = isEng ? 'tag-engaged' : 'tag-unengaged';
          const icon = isEng ? '✓' : '⚠️';
          return `<span class="quad-student-tag ${tagClass}">${icon} ${st.full_name} (${st.yaw}°)</span>`;
        }).join('');
      }
    }
  }
}

function showCycleNotification(notif) {
  const banner = document.getElementById('monitor-cycle-notification');
  const titleEl = document.getElementById('cycle-notif-title');
  const msgEl = document.getElementById('cycle-notif-message');
  const badgeEl = document.getElementById('cycle-notif-badge');
  const timeEl = document.getElementById('cycle-notif-time');
  const iconEl = document.getElementById('cycle-notif-icon');
  if (!banner) return;

  banner.style.display = 'block';
  if (titleEl) titleEl.innerText = notif.title || '5-Second Cycle Notification';
  if (msgEl) msgEl.innerText = notif.message || '';
  if (timeEl) timeEl.innerText = notif.timestamp || new Date().toLocaleTimeString();

  if (notif.has_alert) {
    banner.style.borderLeftColor = 'var(--danger)';
    if (badgeEl) {
      badgeEl.className = 'badge badge-danger';
      badgeEl.innerText = 'Attention Alert';
    }
    if (iconEl) {
      iconEl.style.background = 'rgba(244, 63, 94, 0.15)';
      iconEl.style.color = 'var(--danger)';
    }
    playAlertChime('NOT_ENGAGED');
  } else {
    banner.style.borderLeftColor = 'var(--success)';
    if (badgeEl) {
      badgeEl.className = 'badge badge-success';
      badgeEl.innerText = 'Class Attentive';
    }
    if (iconEl) {
      iconEl.style.background = 'rgba(16, 185, 129, 0.15)';
      iconEl.style.color = 'var(--success)';
    }
  }
}

function updateEngagementDashboard(telemetry) {
  if (!telemetry) return;

  // Update counts
  const attEl = document.getElementById('monitor-attentive-count');
  const disEl = document.getElementById('monitor-distracted-count');
  const notEngEl = document.getElementById('monitor-not-engaged-count');
  const provEl = document.getElementById('monitor-provisional-count');

  if (attEl) attEl.innerText = telemetry.engaged_count || telemetry.attentive_count || 0;
  if (disEl) disEl.innerText = telemetry.distracted_count || 0;
  if (notEngEl) notEngEl.innerText = telemetry.not_engaged_count || 0;
  if (provEl) provEl.innerText = telemetry.provisional_present_count || telemetry.total_students || 0;

  // Update 30-Seat Grid if present
  if (telemetry.cells) {
    for (let c of telemetry.cells) {
      const card = document.getElementById(`seat-card-${c.cell_id}`);
      if (!card) continue;

      const nameEl = document.getElementById(`seat-name-${c.cell_id}`);
      const rollEl = document.getElementById(`seat-roll-${c.cell_id}`);
      const yawEl = document.getElementById(`seat-yaw-${c.cell_id}`);
      const timerEl = document.getElementById(`seat-timer-${c.cell_id}`);

      card.className = 'seat-card';

      if (!c.is_occupied) {
        card.classList.add('seat-empty');
        if (nameEl) nameEl.innerText = "Empty";
        if (rollEl) rollEl.innerText = `Seat ${c.cell_id + 1}`;
        if (yawEl) yawEl.innerText = "0°";
        if (timerEl) timerEl.innerText = "0.0s";
      } else {
        if (nameEl) nameEl.innerText = c.full_name || "Identified Student";
        if (rollEl) rollEl.innerText = c.roll_no || `Roll #${c.cell_id + 1}`;
        if (yawEl) yawEl.innerText = `Δ ${Math.round(c.delta_yaw)}°`;

        if (c.status === 'NOT_ENGAGED') {
          card.classList.add('seat-not-engaged');
          if (timerEl) {
            timerEl.innerText = "5.0s";
            timerEl.style.color = "var(--danger)";
            timerEl.style.fontWeight = "bold";
          }
        } else {
          card.classList.add('seat-attentive');
          if (timerEl) {
            timerEl.innerText = "0.0s";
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
      const alertKey = `${alert.level}-${alert.seat_label}-${alert.timestamp}`;
      if (!lastAlertIds.has(alertKey)) {
        lastAlertIds.add(alertKey);
        playAlertChime(alert.level);
      }
    }
  }

  // Render Alert Feed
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
        <div style="font-size: 0.75rem; margin-top: 0.25rem;">Live notifications appear here every 5 seconds if a student is not engaged.</div>
      </div>
    `;
    if (badge) badge.innerText = "0 Alerts";
    return;
  }

  if (badge) badge.innerText = `${alerts.length} Alerts`;

  container.innerHTML = alerts.map(a => {
    const isRed = a.level === 'NOT_ENGAGED';
    const alertClass = isRed ? 'alert-red' : 'alert-amber';
    const levelLabel = isRed ? 'NOT ENGAGED' : 'ATTENTION NOTICE';
    const badgeClass = isRed ? 'badge-danger' : 'badge-warning';

    return `
      <div class="alert-feed-item ${alertClass}">
        <div class="alert-item-top">
          <span class="badge ${badgeClass}" style="font-size: 0.68rem; padding: 0.2rem 0.5rem;">${levelLabel}</span>
          <span class="alert-time">${a.timestamp || ''}</span>
        </div>
        <div class="alert-student-name">${a.full_name || 'Student'} (${a.roll_no || ''})</div>
        <div class="alert-message">In <strong>${a.seat_label || 'Classroom'}</strong> &bull; ${a.message || 'Head turned away from whiteboard'}</div>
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
'''

with open("app/static/app.js", "r", encoding="utf-8") as f:
    content = f.read()

start_marker = "function startEngagementCaptureLoop() {"
end_marker = "async function stopEngagementMonitoring() {"

start = content.find(start_marker)
end = content.find(end_marker, start)

if start != -1 and end != -1:
    new_content = content[:start] + replacement + "\n\n" + content[end:]
    with open("app/static/app.js", "w", encoding="utf-8") as f:
        f.write(new_content)
    print("SUCCESS: Replaced startEngagementCaptureLoop and 4-quadrant UI handlers in app.js")
else:
    print("FAILED TO LOCATE MARKERS:", start, end)

