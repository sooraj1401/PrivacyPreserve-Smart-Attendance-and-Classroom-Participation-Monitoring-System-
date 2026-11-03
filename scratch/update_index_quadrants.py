"""
Update panel-engagement-monitor in index.html for 5-Second 4-Quadrant Multithreaded System
"""
import sys

with open("app/static/index.html", "r", encoding="utf-8") as f:
    content = f.read()

# Replace monitor header badge and pills
target_header = '''<span class="badge badge-success" id="monitor-live-badge">● LIVE 4 FPS (Volatile RAM)</span>
<span class="badge badge-muted" id="monitor-session-id">Session #1</span>'''

repl_header = '''<span class="badge badge-success" id="monitor-live-badge">● 5s SNAPSHOT CYCLE (RAM Purged)</span>
<span class="badge badge-primary" id="monitor-countdown-badge">Next Photo: <strong id="monitor-countdown-sec">5s</strong></span>
<span class="badge badge-muted" id="monitor-session-id">Session #1</span>'''

if target_header in content:
    content = content.replace(target_header, repl_header, 1)

# Add 5-second cycle notification banner and 4-quadrant board
target_monitor = '''<!-- Main 2-Column Split Monitoring Layout -->
<div class="monitor-workspace-grid" style="display: grid; grid-template-columns: 1fr 360px; gap: 1.4rem; align-items: start;">'''

repl_monitor = '''<!-- Real-Time 5-Second Cycle Notification Banner -->
<div id="monitor-cycle-notification" class="card" style="display: none; margin-bottom: 1.2rem; padding: 0.9rem 1.4rem; border-left: 5px solid var(--danger); transition: all 0.3s ease;">
  <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.8rem;">
    <div style="display: flex; align-items: center; gap: 0.75rem;">
      <div id="cycle-notif-icon" style="width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: rgba(244, 63, 94, 0.15); color: var(--danger);">
        <svg viewBox="0 0 24 24" style="width: 18px; height: 18px; stroke: currentColor;"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>
      </div>
      <div>
        <div id="cycle-notif-title" style="font-weight: 700; font-size: 0.95rem; color: var(--text-primary);">5-Second Cycle Notification</div>
        <div id="cycle-notif-message" style="font-size: 0.82rem; color: var(--text-secondary); margin-top: 0.15rem;">Analyzing classroom quadrants...</div>
      </div>
    </div>
    <div style="display: flex; align-items: center; gap: 0.6rem;">
      <span class="badge badge-danger" id="cycle-notif-badge">Attention Required</span>
      <span style="font-size: 0.72rem; color: var(--text-muted); font-family: monospace;" id="cycle-notif-time">11:25:00</span>
    </div>
  </div>
</div>

<!-- Main 2-Column Split Monitoring Layout -->
<div class="monitor-workspace-grid" style="display: grid; grid-template-columns: 1fr 360px; gap: 1.4rem; align-items: start;">'''

if target_monitor in content:
    content = content.replace(target_monitor, repl_monitor, 1)

# Add 4-Quadrant Status Board inside the left column
target_quadrant_insert = '''<!-- Interactive 30-Seat Classroom Grid (5 Rows x 6 Columns) -->
<div class="card">'''

repl_quadrant_insert = '''<!-- 4-Quadrant Multithreaded Status Board -->
<div class="card" style="margin-bottom: 1.4rem;">
<div class="card-header" style="display: flex; justify-content: space-between; align-items: center; padding: 0.8rem 1.2rem;">
<h4 style="font-size: 0.95rem; font-weight: 700; display: flex; align-items: center; gap: 0.45rem;">
<svg viewBox="0 0 24 24" style="width: 16px; height: 16px;"><rect x="3" y="3" width="8" height="8"></rect><rect x="13" y="3" width="8" height="8"></rect><rect x="3" y="13" width="8" height="8"></rect><rect x="13" y="13" width="8" height="8"></rect></svg>
<span>4-Quadrant Multithreaded Traversal (Processed Simultaneously)</span>
</h4>
<span class="badge badge-primary">Multithreaded Concurrent Analysis</span>
</div>

<div class="card-body" style="padding: 1.2rem;">
<div class="quadrant-board-grid" style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 1rem;">

<!-- Quadrant 1 -->
<div class="quadrant-card" id="quad-card-Q1">
<div class="quad-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.4rem;">
<span style="font-weight: 700; font-size: 0.88rem; color: var(--text-primary);">Q1: Top-Left</span>
<span class="badge badge-success" id="quad-badge-Q1">All Engaged</span>
</div>
<div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 0.5rem;" id="quad-meta-Q1">0 Students Detected</div>
<div id="quad-students-Q1" style="display: flex; flex-wrap: wrap; gap: 0.35rem; min-height: 32px;">
<span style="font-size: 0.75rem; color: var(--text-muted); font-style: italic;">No faces in Q1</span>
</div>
</div>

<!-- Quadrant 2 -->
<div class="quadrant-card" id="quad-card-Q2">
<div class="quad-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.4rem;">
<span style="font-weight: 700; font-size: 0.88rem; color: var(--text-primary);">Q2: Top-Right</span>
<span class="badge badge-success" id="quad-badge-Q2">All Engaged</span>
</div>
<div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 0.5rem;" id="quad-meta-Q2">0 Students Detected</div>
<div id="quad-students-Q2" style="display: flex; flex-wrap: wrap; gap: 0.35rem; min-height: 32px;">
<span style="font-size: 0.75rem; color: var(--text-muted); font-style: italic;">No faces in Q2</span>
</div>
</div>

<!-- Quadrant 3 -->
<div class="quadrant-card" id="quad-card-Q3">
<div class="quad-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.4rem;">
<span style="font-weight: 700; font-size: 0.88rem; color: var(--text-primary);">Q3: Bottom-Left</span>
<span class="badge badge-success" id="quad-badge-Q3">All Engaged</span>
</div>
<div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 0.5rem;" id="quad-meta-Q3">0 Students Detected</div>
<div id="quad-students-Q3" style="display: flex; flex-wrap: wrap; gap: 0.35rem; min-height: 32px;">
<span style="font-size: 0.75rem; color: var(--text-muted); font-style: italic;">No faces in Q3</span>
</div>
</div>

<!-- Quadrant 4 -->
<div class="quadrant-card" id="quad-card-Q4">
<div class="quad-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.4rem;">
<span style="font-weight: 700; font-size: 0.88rem; color: var(--text-primary);">Q4: Bottom-Right</span>
<span class="badge badge-success" id="quad-badge-Q4">All Engaged</span>
</div>
<div style="font-size: 0.78rem; color: var(--text-muted); margin-bottom: 0.5rem;" id="quad-meta-Q4">0 Students Detected</div>
<div id="quad-students-Q4" style="display: flex; flex-wrap: wrap; gap: 0.35rem; min-height: 32px;">
<span style="font-size: 0.75rem; color: var(--text-muted); font-style: italic;">No faces in Q4</span>
</div>
</div>

</div>
</div>
</div>

<!-- Interactive 30-Seat Classroom Grid (5 Rows x 6 Columns) -->
<div class="card">'''

if target_quadrant_insert in content:
    content = content.replace(target_quadrant_insert, repl_quadrant_insert, 1)

with open("app/static/index.html", "w", encoding="utf-8") as f:
    f.write(content)

print("SUCCESS: Updated index.html with 4-Quadrant Board and Notification Banner")

