"""
Scratch script to remove student personal names from unengaged notifications, alerts, board, and overlay.
"""

# 1. Update app/vision/grid_engagement_engine.py
engine_path = "app/vision/grid_engagement_engine.py"
with open(engine_path, "r", encoding="utf-8") as f:
    engine_code = f.read()

old_engine_block = '''            if not_engaged_students:
                # Prepare notification summarizing unengaged students
                unengaged_names = ", ".join([f"{s['full_name']} ({s['quadrant_label']})" for s in not_engaged_students])
                notification_title = f"Alert: {len(not_engaged_students)} Student(s) Not Engaged"
                notification_msg = f"In 5s scan: {unengaged_names} - head turned away from board."
                notification_level = "CRITICAL"

                for st in not_engaged_students:
                    alert_item = {
                        "level": "NOT_ENGAGED",
                        "student_id": st["student_id"],
                        "full_name": st["full_name"],
                        "roll_no": st["roll_no"],
                        "seat_label": st["quadrant_label"],
                        "grid_cell_id": int(st["quadrant_id"].replace("Q", "")),
                        "duration_sec": 5.0,  # 5-second snapshot cycle
                        "max_yaw_deg": st["delta_yaw"],
                        "timestamp": datetime.utcnow().strftime("%H:%M:%S"),
                        "message": f"{st['full_name']} ({st['roll_no']}) in {st['quadrant_label']} is NOT ENGAGED (Head turned {st['yaw']}°)"
                    }'''

new_engine_block = '''            if not_engaged_students:
                # Prepare notification summarizing unengaged students (no personal student names shown)
                quads_affected = sorted(list({s["quadrant_label"] for s in not_engaged_students}))
                quads_summary = ", ".join(quads_affected)
                notification_title = f"Alert: {len(not_engaged_students)} Student(s) Not Engaged"
                notification_msg = f"In 5s scan: {len(not_engaged_students)} student(s) not engaged in {quads_summary} (head turned away from board)."
                notification_level = "CRITICAL"

                for st in not_engaged_students:
                    alert_item = {
                        "level": "NOT_ENGAGED",
                        "student_id": st["student_id"],
                        "full_name": "Student Not Engaged",
                        "roll_no": "",
                        "seat_label": st["quadrant_label"],
                        "grid_cell_id": int(st["quadrant_id"].replace("Q", "")),
                        "duration_sec": 5.0,  # 5-second snapshot cycle
                        "max_yaw_deg": st["delta_yaw"],
                        "timestamp": datetime.utcnow().strftime("%H:%M:%S"),
                        "message": f"Student in {st['quadrant_label']} is NOT ENGAGED (Head turned {st['yaw']}°)"
                    }'''

if old_engine_block in engine_code:
    engine_code = engine_code.replace(old_engine_block, new_engine_block)
    with open(engine_path, "w", encoding="utf-8") as f:
        f.write(engine_code)
    print("SUCCESS: Updated grid_engagement_engine.py with anonymous unengaged alerts")
else:
    print("WARNING: Could not find old_engine_block in grid_engagement_engine.py")


# 2. Update app/static/app.js
app_js_path = "app/static/app.js"
with open(app_js_path, "r", encoding="utf-8") as f:
    js_code = f.read()

# Update overlay tag
old_tag = "const tagText = isEngaged ? `${st.full_name} (${st.yaw}°)` : `⚠️ NOT ENGAGED (${st.yaw}°)`;"
new_tag = "const tagText = isEngaged ? `Attentive (${st.yaw}°)` : `⚠️ NOT ENGAGED (${st.yaw}°)`;"

if old_tag in js_code:
    js_code = js_code.replace(old_tag, new_tag)
    print("SUCCESS: Updated canvas overlay tagText in app.js")
else:
    print("WARNING: Could not find old_tag in app.js")

# Update quadrant board student tag
old_quad_tag = 'return `<span class="quad-student-tag tag-engaged">✓ ${st.full_name}</span>`;'
new_quad_tag = 'return `<span class="quad-student-tag tag-engaged">✓ Attentive (${st.yaw}°)</span>`;'

if old_quad_tag in js_code:
    js_code = js_code.replace(old_quad_tag, new_quad_tag)
    print("SUCCESS: Updated quadrant board student tag in app.js")
else:
    print("WARNING: Could not find old_quad_tag in app.js")

# Update renderAlertFeed
old_feed_item = """  container.innerHTML = alerts.map(a => {
    const isRed = a.level === 'NOT_ENGAGED';
    const alertClass = isRed ? 'alert-red' : 'alert-amber';
    const levelLabel = isRed ? 'NOT ENGAGED' : 'ATTENTION NOTICE';
    const badgeClass = isRed ? 'badge-danger' : 'badge-warning';
    const displayName = isRed ? 'Student Not Engaged' : (a.full_name || 'Student');
    const rollDisplay = isRed ? '' : (a.roll_no ? `(${a.roll_no})` : '');

    return `
      <div class="alert-feed-item ${alertClass}">
        <div class="alert-item-top">
          <span class="badge ${badgeClass}" style="font-size: 0.68rem; padding: 0.2rem 0.5rem;">${levelLabel}</span>
          <span class="alert-time">${a.timestamp || ''}</span>
        </div>
        <div class="alert-student-name">${displayName} ${rollDisplay}</div>
        <div class="alert-message">In <strong>${a.seat_label || 'Classroom'}</strong> &bull; ${a.message || 'Head turned away from whiteboard'}</div>
      </div>
    `;
  }).join('');"""

new_feed_item = """  container.innerHTML = alerts.map(a => {
    const isRed = a.level === 'NOT_ENGAGED';
    const alertClass = isRed ? 'alert-red' : 'alert-amber';
    const levelLabel = isRed ? 'NOT ENGAGED' : 'ATTENTION NOTICE';
    const badgeClass = isRed ? 'badge-danger' : 'badge-warning';
    const displayName = isRed ? 'Student Not Engaged' : 'Attention Notice';

    return `
      <div class="alert-feed-item ${alertClass}">
        <div class="alert-item-top">
          <span class="badge ${badgeClass}" style="font-size: 0.68rem; padding: 0.2rem 0.5rem;">${levelLabel}</span>
          <span class="alert-time">${a.timestamp || ''}</span>
        </div>
        <div class="alert-student-name">${displayName}</div>
        <div class="alert-message">In <strong>${a.seat_label || 'Classroom'}</strong> &bull; ${a.message || 'Head turned away from whiteboard'}</div>
      </div>
    `;
  }).join('');"""

if old_feed_item in js_code:
    js_code = js_code.replace(old_feed_item, new_feed_item)
    print("SUCCESS: Updated renderAlertFeed in app.js")
else:
    print("WARNING: Could not find old_feed_item in app.js")

# Update seat names in updateEngagementDashboard
old_seat_occupancy = """      } else {
        if (nameEl) nameEl.innerText = c.full_name || "Identified Student";
        if (rollEl) rollEl.innerText = c.roll_no || `Roll #${c.cell_id + 1}`;
        if (yawEl) yawEl.innerText = `Δ ${Math.round(c.delta_yaw)}°`;

        if (c.status === 'NOT_ENGAGED') {
          card.classList.add('seat-not-engaged');
          if (nameEl) nameEl.innerText = "Student Not Engaged";
          if (rollEl) rollEl.innerText = `Seat ${c.cell_id + 1}`;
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
      }"""

new_seat_occupancy = """      } else {
        if (yawEl) yawEl.innerText = `Δ ${Math.round(c.delta_yaw)}°`;

        if (c.status === 'NOT_ENGAGED') {
          card.classList.add('seat-not-engaged');
          if (nameEl) nameEl.innerText = "Not Engaged";
          if (rollEl) rollEl.innerText = `Seat ${c.cell_id + 1}`;
          if (timerEl) {
            timerEl.innerText = "5.0s";
            timerEl.style.color = "var(--danger)";
            timerEl.style.fontWeight = "bold";
          }
        } else {
          card.classList.add('seat-attentive');
          if (nameEl) nameEl.innerText = "Attentive";
          if (rollEl) rollEl.innerText = `Seat ${c.cell_id + 1}`;
          if (timerEl) {
            timerEl.innerText = "0.0s";
            timerEl.style.color = "var(--success)";
            timerEl.style.fontWeight = "normal";
          }
        }
      }"""

if old_seat_occupancy in js_code:
    js_code = js_code.replace(old_seat_occupancy, new_seat_occupancy)
    print("SUCCESS: Updated seat occupancy in app.js")
else:
    print("WARNING: Could not find old_seat_occupancy in app.js")

with open(app_js_path, "w", encoding="utf-8") as f:
    f.write(js_code)


# 3. Update index.html
html_path = "app/static/index.html"
with open(html_path, "r", encoding="utf-8") as f:
    html_code = f.read()

old_html_str = "<span>5s &amp; 10s head-turn alert sidebar with student names &amp; roll numbers</span>"
new_html_str = "<span>5s Multithreaded 4-quadrant head-turn alerts (privacy-preserving mode)</span>"

if old_html_str in html_code:
    html_code = html_code.replace(old_html_str, new_html_str)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_code)
    print("SUCCESS: Updated index.html checklist")
else:
    print("WARNING: Could not find old_html_str in index.html")

