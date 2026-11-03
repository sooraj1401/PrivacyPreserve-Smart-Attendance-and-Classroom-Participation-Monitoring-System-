"""
Scratch script to inject the Engagement Checker and Live Monitor sections into index.html
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

replacement = '''<!-- 3 Portal Entrance Options Grid -->
<div class="landing-portal-grid">

<!-- Box 1: Student Engagement Checker (Live 30-Seat Classroom Monitoring) -->
<div class="card landing-portal-card" style="display: flex; flex-direction: column; justify-content: space-between; border: 2px solid var(--pastel-blue-300);">
<div>
<div class="card-header" style="border-bottom: 1px solid var(--border-color); padding-bottom: 0.9rem;">
<h3 style="font-size: 1.15rem; display: flex; align-items: center; gap: 0.5rem; color: var(--pastel-blue-700);">
<svg viewBox="0 0 24 24" style="stroke: var(--pastel-blue-600);"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
<span>Student Engagement Checker</span>
</h3>
<span class="badge badge-primary">Live 30-Seat Grid</span>
</div>
<div class="card-body" style="padding: 1.6rem;">

<div class="kiosk-preview-hero" style="background: linear-gradient(135deg, rgba(74, 136, 229, 0.08) 0%, rgba(53, 114, 212, 0.14) 100%);">
<div class="kiosk-preview-icon" style="background: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%);">
<svg viewBox="0 0 24 24"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>
</div>
<div class="kiosk-preview-title" style="font-weight: 700; font-size: 1.05rem; color: var(--text-primary);">Real-Time Classroom Attention &amp; Grid</div>
</div>

<div class="feature-checklist">
<div class="feature-check-item">
<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>30-Seat perspective pixel grid with 4 FPS edge tracking</span>
</div>
<div class="feature-check-item">
<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>5s &amp; 10s head-turn alert sidebar with student names &amp; roll numbers</span>
</div>
<div class="feature-check-item">
<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>100% Offline volatile RAM processing (zero video saved to disk)</span>
</div>
</div>

<button type="button" class="btn btn-primary btn-block" onclick="openEngagementClasses()" style="font-size: 0.95rem; padding: 0.85rem; font-weight: 700; margin-top: 1.1rem; box-shadow: 0 4px 14px rgba(74, 136, 229, 0.35);">
Open Student Engagement Checker
</button>
</div>
</div>
</div>

<!-- Box 2: Staff & Faculty Role-Based Login -->
<div class="card landing-portal-card" style="display: flex; flex-direction: column; justify-content: space-between;">
<div>
<div class="card-header" style="border-bottom: 1px solid var(--border-color); padding-bottom: 0.9rem;">
<h3 style="font-size: 1.15rem; display: flex; align-items: center; gap: 0.5rem;">
<svg viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
<span>Staff &amp; Faculty Sign In</span>
</h3>
<span class="badge badge-primary">Role-Based Access</span>
</div>
<div class="card-body" style="padding: 1.6rem;">

<form id="unified-login-form" onsubmit="handleUnifiedLogin(event)">
<div class="form-group">
<label class="form-label" for="unified-username">Username or ID *</label>
<input type="text" id="unified-username" class="form-input" placeholder="Enter username or ID" required autocomplete="username">
</div>

<div class="form-group">
<label class="form-label" for="unified-password">Password *</label>
<input type="password" id="unified-password" class="form-input" placeholder="Enter password" required autocomplete="current-password">
</div>

<button type="submit" class="btn btn-primary btn-block" id="btn-unified-login" style="margin-top: 1.4rem; padding: 0.8rem; font-weight: 700;">
Sign In to Portal
</button>
</form>

<div id="unified-login-alert" class="alert-box alert-danger" style="display: none; margin-top: 1rem;"></div>

</div>
</div>
</div>

<!-- Box 3: Student Portal Box on the Side -->
<div class="card landing-portal-card" style="display: flex; flex-direction: column; justify-content: space-between;">
<div>
<div class="card-header" style="border-bottom: 1px solid var(--border-color); padding-bottom: 0.9rem;">
<h3 style="font-size: 1.15rem; display: flex; align-items: center; gap: 0.5rem;">
<svg viewBox="0 0 24 24"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path><circle cx="12" cy="13" r="4"></circle></svg>
<span>Student Portal (Kiosk)</span>
</h3>
<span class="badge badge-success">Classroom Camera</span>
</div>
<div class="card-body" style="padding: 1.6rem;">

<div class="kiosk-preview-hero">
<div class="kiosk-preview-icon">
<svg viewBox="0 0 24 24"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path><circle cx="12" cy="13" r="4"></circle></svg>
</div>
<div class="kiosk-preview-title" style="font-weight: 700; font-size: 1.05rem; color: var(--text-primary);">Live Facial Biometric Check-In</div>
</div>

<div class="feature-checklist">
<div class="feature-check-item">
<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>Instant notification on successful match</span>
</div>
<div class="feature-check-item">
<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>One check-in per day (duplicate check-in prevention)</span>
</div>
<div class="feature-check-item">
<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>Feeds verified status directly to the teacher's class roster</span>
</div>
</div>

<button type="button" class="btn btn-primary btn-block" onclick="launchStudentKioskFromLanding()" style="font-size: 0.95rem; padding: 0.85rem; font-weight: 700; margin-top: 1.1rem;">
Open Student Portal &amp; Camera
</button>
</div>
</div>
</div>

</div>
</section>

<!-- ======================================================== -->
<!-- PORTAL: STUDENT ENGAGEMENT CHECKER - CLASS SELECTION     -->
<!-- ======================================================== -->
<section id="panel-engagement-classes" class="tab-panel">
<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 2rem; flex-wrap: wrap; gap: 1rem;">
<button class="btn btn-secondary btn-sm" onclick="switchPortal('landing')" style="display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.5rem 1rem; font-weight: 600;">
<svg viewBox="0 0 24 24" style="width: 15px; height: 15px;"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>
<span>Back to Home</span>
</button>
<div style="text-align: right;">
<span class="badge badge-primary">30-Student Pixel Grid</span>
</div>
</div>

<div class="page-intro" style="text-align: center; max-width: 680px; margin: 0 auto 2rem auto;">
<h2 style="font-size: 1.6rem; font-weight: 800; color: var(--text-primary); letter-spacing: -0.02em;">Select Classroom for Live Engagement Monitoring</h2>
<p style="color: var(--text-muted); font-size: 0.95rem; margin-top: 0.4rem;">Choose a classroom below to connect to its live camera feed, calibrate the 30-seat perspective grid, and start real-time attention tracking.</p>
</div>

<!-- Class Cards Selection Grid -->
<div id="engagement-classes-list" class="engagement-classes-grid" style="display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 1.4rem; max-width: 1040px; margin: 0 auto 3rem auto;">
<!-- Injected dynamically via fetchEngagementClasses() -->
</div>
</section>

<!-- ======================================================== -->
<!-- PORTAL: LIVE 30-STUDENT ENGAGEMENT MONITOR & ALERT FEED  -->
<!-- ======================================================== -->
<section id="panel-engagement-monitor" class="tab-panel">

<!-- Live Session Top Control Bar -->
<div class="card" style="margin-bottom: 1.4rem; padding: 1rem 1.4rem; border-left: 4px solid var(--pastel-blue-500);">
<div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 1rem;">

<div style="display: flex; align-items: center; gap: 1rem;">
<button class="btn btn-secondary btn-sm" onclick="backToEngagementClasses()" style="display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.45rem 0.9rem; font-weight: 600;">
<svg viewBox="0 0 24 24" style="width: 14px; height: 14px;"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>
<span>Back to Classes</span>
</button>
<div>
<h3 id="monitor-class-title" style="font-size: 1.2rem; font-weight: 700; color: var(--text-primary);">Class 10 - Section A</h3>
<div style="display: flex; align-items: center; gap: 0.6rem; margin-top: 0.2rem;">
<span class="badge badge-success" id="monitor-live-badge">● LIVE 4 FPS (Volatile RAM)</span>
<span class="badge badge-muted" id="monitor-session-id">Session #1</span>
</div>
</div>
</div>

<!-- Real-time Count Badges -->
<div style="display: flex; align-items: center; gap: 0.8rem; flex-wrap: wrap;">
<div class="stat-pill stat-pill-green" title="Students looking forward / engaged">
<span class="stat-pill-dot dot-green"></span>
<span class="stat-pill-label">Attentive:</span>
<span class="stat-pill-val" id="monitor-attentive-count">0</span>
</div>

<div class="stat-pill stat-pill-amber" title="Head turned away between 5.0s and 10.0s">
<span class="stat-pill-dot dot-amber"></span>
<span class="stat-pill-label">Distracted:</span>
<span class="stat-pill-val" id="monitor-distracted-count">0</span>
</div>

<div class="stat-pill stat-pill-red" title="Head turned away >= 10.0s">
<span class="stat-pill-dot dot-red"></span>
<span class="stat-pill-label">Not Engaged:</span>
<span class="stat-pill-val" id="monitor-not-engaged-count">0</span>
</div>

<div class="stat-pill stat-pill-blue" title="Auto-identified in seats">
<span class="stat-pill-dot dot-blue"></span>
<span class="stat-pill-label">Provisional:</span>
<span class="stat-pill-val" id="monitor-provisional-count">0</span>
</div>
</div>

<!-- Actions Toolbar -->
<div style="display: flex; align-items: center; gap: 0.6rem;">
<button class="btn btn-secondary btn-sm" onclick="calibrateRestingAngles()" title="Calibrate student resting yaw angles looking at whiteboard">
<svg viewBox="0 0 24 24" style="width: 14px; height: 14px;"><circle cx="12" cy="12" r="10"></circle><path d="M12 2v20M2 12h20"></path></svg>
<span>Calibrate Seats</span>
</button>

<button class="btn btn-secondary btn-sm" onclick="toggleCameraSource()" id="btn-camera-toggle" title="Switch between webcam and simulation">
<svg viewBox="0 0 24 24" style="width: 14px; height: 14px;"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path><circle cx="12" cy="13" r="4"></circle></svg>
<span id="label-camera-source">Webcam</span>
</button>

<button class="btn btn-success btn-sm" onclick="verifyProvisionalAttendance()" title="Confirm provisional students to verified present">
<svg viewBox="0 0 24 24" style="width: 14px; height: 14px;"><polyline points="20 6 9 17 4 12"></polyline></svg>
<span>Verify Attendance</span>
</button>

<button class="btn btn-danger btn-sm" onclick="stopEngagementMonitoring()" title="Stop monitoring session">
<svg viewBox="0 0 24 24" style="width: 14px; height: 14px;"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect></svg>
<span>Stop Feed</span>
</button>
</div>

</div>
</div>

<!-- Main 2-Column Split Monitoring Layout -->
<div class="monitor-workspace-grid" style="display: grid; grid-template-columns: 1fr 360px; gap: 1.4rem; align-items: start;">

<!-- Left Column: Live Camera Box + 30-Seat Interactive Grid -->
<div style="display: flex; flex-direction: column; gap: 1.4rem;">

<!-- Live Camera Video Box with Perspective Overlay Canvas -->
<div class="card" style="overflow: hidden; padding: 0;">
<div class="card-header" style="padding: 0.8rem 1.2rem; display: flex; justify-content: space-between; align-items: center;">
<h4 style="font-size: 0.95rem; font-weight: 700; display: flex; align-items: center; gap: 0.45rem;">
<svg viewBox="0 0 24 24" style="width: 16px; height: 16px;"><polygon points="23 7 16 12 23 17 23 7"></polygon><rect x="1" y="5" width="15" height="14" rx="2" ry="2"></rect></svg>
<span>Classroom Live Feed (Webcam / CCTV Ready)</span>
</h4>
<span style="font-size: 0.78rem; font-family: 'JetBrains Mono', monospace; color: var(--text-muted);" id="monitor-fps-indicator">4.0 FPS | 960x540</span>
</div>

<div class="camera-monitor-viewport" style="position: relative; width: 100%; aspect-ratio: 16/9; background: #0b101b; display: flex; align-items: center; justify-content: center; overflow: hidden;">
<!-- HTML5 Video Element (Webcam Stream) -->
<video id="engagement-video" autoplay playsinline muted style="width: 100%; height: 100%; object-fit: contain;"></video>
<!-- HTML5 Canvas Overlay (Draws 5x6 perspective lines, seat labels, face boxes) -->
<canvas id="engagement-canvas" style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none;"></canvas>

<!-- Initializing / Offline Overlay -->
<div id="engagement-camera-overlay" style="position: absolute; inset: 0; background: rgba(11, 16, 27, 0.88); display: flex; flex-direction: column; align-items: center; justify-content: center; color: #fff; z-index: 10;">
<div class="spinner-pastel" style="margin-bottom: 0.9rem;"></div>
<div style="font-weight: 600; font-size: 0.95rem;">Connecting to Camera Feed...</div>
<div style="font-size: 0.8rem; color: #94a3b8; margin-top: 0.2rem;">Capturing in volatile RAM (0 bytes written to disk)</div>
</div>
</div>
</div>

<!-- Interactive 30-Seat Classroom Grid (5 Rows x 6 Columns) -->
<div class="card">
<div class="card-header" style="display: flex; justify-content: space-between; align-items: center; padding: 0.8rem 1.2rem;">
<h4 style="font-size: 0.95rem; font-weight: 700; display: flex; align-items: center; gap: 0.45rem;">
<svg viewBox="0 0 24 24" style="width: 16px; height: 16px;"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
<span>30-Seat Spatial Pixel Grid (5 Rows × 6 Columns)</span>
</h4>
<div style="display: flex; align-items: center; gap: 0.7rem; font-size: 0.78rem;">
<span style="display: flex; align-items: center; gap: 0.3rem;"><span style="width: 9px; height: 9px; border-radius: 50%; background: #10b981;"></span> Attentive</span>
<span style="display: flex; align-items: center; gap: 0.3rem;"><span style="width: 9px; height: 9px; border-radius: 50%; background: #f59e0b;"></span> Distracted &gt;5s</span>
<span style="display: flex; align-items: center; gap: 0.3rem;"><span style="width: 9px; height: 9px; border-radius: 50%; background: #f43f5e;"></span> Not Engaged &gt;10s</span>
</div>
</div>

<div class="card-body" style="padding: 1.2rem;">
<!-- 5x6 Seat Grid Container -->
<div id="seat-grid-container" class="seat-grid-container" style="display: grid; grid-template-columns: repeat(6, 1fr); gap: 0.75rem;">
<!-- Injected dynamically: 30 cells -->
</div>
</div>
</div>

</div>

<!-- Right Column: Live Alert Sidebar + Attendance Verification -->
<div style="display: flex; flex-direction: column; gap: 1.4rem;">

<!-- Live Engagement Alert Feed (Side Bar Alerting WHO is Distracted/Not Engaged) -->
<div class="card" style="display: flex; flex-direction: column; height: 500px;">
<div class="card-header" style="display: flex; justify-content: space-between; align-items: center; padding: 0.8rem 1.2rem;">
<h4 style="font-size: 0.95rem; font-weight: 700; display: flex; align-items: center; gap: 0.45rem; color: var(--danger);">
<svg viewBox="0 0 24 24" style="width: 16px; height: 16px; stroke: var(--danger);"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>
<span>Live Alert Feed</span>
</h4>
<span class="badge badge-danger" id="sidebar-alert-badge">0 Alerts</span>
</div>

<!-- Alert list scroll area -->
<div id="engagement-alerts-feed" style="flex: 1; overflow-y: auto; padding: 0.9rem; display: flex; flex-direction: column; gap: 0.7rem;">
<div class="empty-alerts-placeholder" style="text-align: center; color: var(--text-muted); font-size: 0.85rem; padding: 3rem 1rem;">
<svg viewBox="0 0 24 24" style="width: 32px; height: 32px; stroke: var(--text-light); margin-bottom: 0.6rem;"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>
<div>All Seated Students Attentive</div>
<div style="font-size: 0.75rem; margin-top: 0.25rem;">Live alerts appear here if a student turns away &gt;5s or &gt;10s.</div>
</div>
</div>

</div>

<!-- One-Click Attendance Verification Panel -->
<div class="card">
<div class="card-header" style="display: flex; justify-content: space-between; align-items: center; padding: 0.8rem 1.2rem;">
<h4 style="font-size: 0.95rem; font-weight: 700; display: flex; align-items: center; gap: 0.45rem;">
<svg viewBox="0 0 24 24" style="width: 16px; height: 16px;"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><polyline points="16 11 18 13 22 9"></polyline></svg>
<span>Smart Attendance Queue</span>
</h4>
<button class="btn btn-primary btn-sm" onclick="verifyProvisionalAttendance()" style="font-size: 0.78rem; padding: 0.35rem 0.75rem;">
Verify All
</button>
</div>

<div class="card-body" style="padding: 1rem; max-height: 250px; overflow-y: auto;">
<div id="monitor-attendance-roster" style="display: flex; flex-direction: column; gap: 0.5rem;">
<!-- Injected dynamically -->
<div style="font-size: 0.82rem; color: var(--text-muted); text-align: center; padding: 1rem;">No provisional students yet.</div>
</div>
</div>
</div>

</div>

</div>

</section>
'''

with open('app/static/index.html', 'r', encoding='utf-8') as f:
    content = f.read()

start = content.find('<!-- 2 Portal Entrance Options Grid -->')
end_marker = '<!-- ======================================================== -->\n<!-- PORTAL 1: ADMINISTRATOR PORTAL'
end = content.find(end_marker, start)

if start != -1 and end != -1:
    new_content = content[:start] + replacement + '\n\n' + content[end:]
    with open('app/static/index.html', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print('SUCCESSFULLY UPDATED index.html')
else:
    print('FAIL: start=', start, 'end=', end)

