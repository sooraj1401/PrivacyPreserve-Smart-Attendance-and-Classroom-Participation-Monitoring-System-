/**
 * Clean & Modern Frontend Controller
 * Smart Classroom Monitoring & Attendance Edge System
 */

// Global State & Session
let currentUser = null;
let currentPortal = 'landing';
let currentAdminPage = 'landing';
let mediaStream = null;
let capturedBlob = null;
let allStudentsCache = [];

// Teacher & Student State
let isSessionActive = false;
let activeSessionId = null;
let currentStudentQuiz = null;
let quizStartTime = null;
let quizTimerInterval = null;
let ws = null;

// ==========================================
// THEME CONTROLLER (LIGHT / DARK THEME)
// ==========================================
function initTheme() {
  try {
    const saved = localStorage.getItem('smart_classroom_theme');
    const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    const theme = saved || (prefersDark ? 'dark' : 'light');
    document.documentElement.setAttribute('data-theme', theme);
    updateThemeUI(theme);
  } catch (e) {
    updateThemeUI(document.documentElement.getAttribute('data-theme') || 'light');
  }
}

function toggleTheme() {
  const currentTheme = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', newTheme);
  try {
    localStorage.setItem('smart_classroom_theme', newTheme);
  } catch (e) {}
  updateThemeUI(newTheme);
}

function updateThemeUI(theme) {
  const label = document.getElementById('theme-toggle-text');
  const btn = document.getElementById('btn-theme-toggle');
  if (label) {
    label.innerText = theme === 'dark' ? 'Light Mode' : 'Dark Mode';
  }
  if (btn) {
    btn.title = theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode';
  }
}

// Initialize on DOM load
document.addEventListener('DOMContentLoaded', () => {
  // Always start on the 1st landing page on every startup / tab open
  currentUser = null;
  currentTeacher = null;
  try {
    const savedTheme = localStorage.getItem('smart_classroom_theme');
    localStorage.clear();
    sessionStorage.clear();
    if (savedTheme) {
      localStorage.setItem('smart_classroom_theme', savedTheme);
    }
  } catch (e) {}

  initTheme();
  updateHeaderAuthUI();
  switchPortal('landing');
});

// ==========================================
// UNIFIED ROLE-BASED LOGIN & SESSION HANDLERS
// ==========================================
function updateHeaderAuthUI() {
  const btnLogout = document.getElementById('btn-header-logout');
  if (currentUser && currentUser.username) {
    if (btnLogout) btnLogout.style.display = 'inline-flex';
  } else {
    if (btnLogout) btnLogout.style.display = 'none';
  }
}

function quickFillLogin(username, password) {
  const u = document.getElementById('unified-username');
  const p = document.getElementById('unified-password');
  if (u) u.value = username;
  if (p) p.value = password;
}

async function handleUnifiedLogin(e) {
  e.preventDefault();
  const username = document.getElementById('unified-username').value.trim();
  const password = document.getElementById('unified-password').value;
  const alertBox = document.getElementById('unified-login-alert');
  const btn = document.getElementById('btn-unified-login');

  btn.disabled = true;
  btn.innerText = 'Signing in...';
  alertBox.style.display = 'none';

  try {
    const res = await fetch('/api/auth/unified-login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    const data = await res.json();

    if (res.ok && data.status === 'success') {
      currentUser = data;
      try {
        sessionStorage.setItem('smart_class_user', JSON.stringify(data));
        if (data.access_token) {
          sessionStorage.setItem('smart_class_token', data.access_token);
        }
        if (data.role === 'teacher') {
          currentTeacher = data;
          sessionStorage.setItem('smart_class_teacher', JSON.stringify(data));
        }
      } catch (e) {}

      updateHeaderAuthUI();

      // Clear password field
      document.getElementById('unified-password').value = '';

      // Auto role redirect
      if (data.role === 'admin') {
        switchPortal('admin');
        openAdminPage('landing');
        fetchHubBadges();
      } else if (data.role === 'teacher') {
        switchPortal('teacher');
      } else {
        switchPortal('student');
      }
    } else {
      alertBox.style.display = 'block';
      alertBox.innerHTML = `<strong>Sign In Failed:</strong> ${data.detail || 'Incorrect username or password. (Default: 1234)'}`;
    }
  } catch (err) {
    alertBox.style.display = 'block';
    alertBox.innerHTML = `<strong>Network Error:</strong> ${err.message || err}`;
  } finally {
    btn.disabled = false;
    btn.innerText = 'Sign In';
  }
}

async function handleUnifiedLogout() {
  try {
    await fetch('/api/auth/logout', { method: 'POST' });
  } catch (e) {
    // ignore network errors on logout
  }
  try {
    localStorage.clear();
    sessionStorage.clear();
  } catch (e) {}
  currentUser = null;
  currentTeacher = null;
  updateHeaderAuthUI();
  switchPortal('landing');
}

function launchStudentKioskFromLanding() {
  switchPortal('student');
}

function exitKioskToLanding() {
  stopKioskCamera();
  if (currentUser) {
    if (currentUser.role === 'admin') {
      switchPortal('admin');
    } else {
      switchPortal('teacher');
    }
  } else {
    switchPortal('landing');
  }
}

// Credentials Change Modal Handlers
function openCredentialsModal() {
  if (!currentUser) return;
  const modal = document.getElementById('modal-credentials');
  const alertBox = document.getElementById('credentials-alert');
  if (alertBox) alertBox.style.display = 'none';
  const curUserEl = document.getElementById('setting-current-username');
  if (curUserEl) curUserEl.value = currentUser.username;
  document.getElementById('setting-new-username').value = '';
  document.getElementById('setting-current-password').value = '';
  document.getElementById('setting-new-password').value = '';
  document.getElementById('setting-confirm-password').value = '';
  if (modal) modal.style.display = 'flex';
}

function closeCredentialsModal() {
  const modal = document.getElementById('modal-credentials');
  if (modal) modal.style.display = 'none';
}

async function handleUpdateCredentials(e) {
  e.preventDefault();
  const currentPass = document.getElementById('setting-current-password').value;
  const newUsername = document.getElementById('setting-new-username').value.trim();
  const newPass = document.getElementById('setting-new-password').value;
  const confirmPass = document.getElementById('setting-confirm-password').value;
  const alertBox = document.getElementById('credentials-alert');
  const btn = document.getElementById('btn-save-credentials');

  if (newPass !== confirmPass) {
    alertBox.className = 'alert-box alert-danger';
    alertBox.style.display = 'block';
    alertBox.innerText = 'New passwords do not match. Please re-enter.';
    return;
  }

  btn.disabled = true;
  btn.innerText = 'Saving...';

  try {
    const res = await fetch('/api/auth/update-credentials', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Role': currentUser ? currentUser.role : 'admin',
        'X-Teacher-Username': currentUser ? currentUser.username : ''
      },
      body: JSON.stringify({
        current_password: currentPass,
        new_username: newUsername || null,
        new_password: newPass || null
      })
    });
    const data = await res.json();

    if (res.ok && data.status === 'success') {
      alertBox.className = 'alert-box alert-success';
      alertBox.style.display = 'block';
      alertBox.innerHTML = `<strong>Success!</strong> Credentials updated successfully.`;

      if (data.username) {
        currentUser.username = data.username;
        localStorage.setItem('smart_class_user', JSON.stringify(currentUser));
        updateHeaderAuthUI();
      }

      setTimeout(() => {
        closeCredentialsModal();
      }, 1500);
    } else {
      alertBox.className = 'alert-box alert-danger';
      alertBox.style.display = 'block';
      alertBox.innerText = data.detail || 'Could not update credentials.';
    }
  } catch (err) {
    alertBox.className = 'alert-box alert-danger';
    alertBox.style.display = 'block';
    alertBox.innerText = 'Network error: ' + err;
  } finally {
    btn.disabled = false;
    btn.innerText = 'Save New Credentials';
  }
}

// ==========================================
// PORTAL SWITCHING
// ==========================================
function switchPortal(portal) {
  // If not authenticated and trying to access admin or teacher, redirect to landing
  if ((portal === 'admin' || portal === 'teacher') && (!currentUser || currentUser.role !== portal)) {
    portal = 'landing';
  }

  currentPortal = portal;
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.portal-btn').forEach(b => b.classList.remove('active'));

  const targetPanel = document.getElementById(`panel-${portal}`);
  const targetBtn = document.getElementById(`tab-btn-${portal}`);
  if (targetPanel) targetPanel.classList.add('active');
  if (targetBtn) targetBtn.classList.add('active');

  if (portal === 'landing') {
    stopKioskCamera();
    stopCamera();
    if (typeof stopEngagementMonitoring === 'function' && activeEngagementSessionId) {
      stopEngagementMonitoring();
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else if (portal === 'admin') {
    stopKioskCamera();
    openAdminPage(currentAdminPage || 'landing');
  } else if (portal === 'teacher') {
    stopKioskCamera();
    stopCamera();
    initTeacherPortal();
  } else if (portal === 'student') {
    stopCamera();
    loadTodayAttendance();
    startKioskCamera();
  }
}

// ==========================================
// CAMERA CAPTURE LOGIC (ADMIN ENROLLMENT)
// ==========================================
async function startCamera() {
  const video = document.getElementById('webcam-video');
  const placeholder = document.getElementById('camera-placeholder');
  const preview = document.getElementById('captured-photo-preview');
  const readyBadge = document.getElementById('photo-ready-badge');

  placeholder.style.display = 'none';
  preview.style.display = 'none';
  readyBadge.style.display = 'none';
  video.style.display = 'block';

  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      audio: false
    });
    video.srcObject = mediaStream;

    document.getElementById('btn-open-camera').style.display = 'none';
    document.getElementById('btn-capture-photo').style.display = 'inline-flex';
    document.getElementById('btn-stop-camera').style.display = 'inline-flex';
    document.getElementById('btn-retake-photo').style.display = 'none';
  } catch (err) {
    console.error('Camera access error:', err);
    alert('Unable to access webcam: ' + (err.message || err) + '\nYou can also click "Upload Photo" to select a photo file.');
    stopCamera();
  }
}

function stopCamera() {
  if (mediaStream) {
    mediaStream.getTracks().forEach(t => t.stop());
    mediaStream = null;
  }
  const video = document.getElementById('webcam-video');
  const placeholder = document.getElementById('camera-placeholder');
  const preview = document.getElementById('captured-photo-preview');

  video.style.display = 'none';
  if (!capturedBlob) {
    placeholder.style.display = 'flex';
    preview.style.display = 'none';
  }

  document.getElementById('btn-open-camera').style.display = 'inline-flex';
  document.getElementById('btn-capture-photo').style.display = 'none';
  document.getElementById('btn-stop-camera').style.display = 'none';
}

function capturePhoto() {
  const video = document.getElementById('webcam-video');
  const canvas = document.getElementById('photo-capture-canvas');
  const preview = document.getElementById('captured-photo-preview');
  const readyBadge = document.getElementById('photo-ready-badge');

  if (!video || !video.videoWidth) {
    alert('Camera feed is still starting up. Please wait 1 second and click Capture.');
    return;
  }

  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  canvas.toBlob((blob) => {
    capturedBlob = blob;
    preview.src = URL.createObjectURL(blob);
    preview.style.display = 'block';
    video.style.display = 'none';
    readyBadge.style.display = 'flex';

    // Stop active camera stream after capturing snapshot
    if (mediaStream) {
      mediaStream.getTracks().forEach(t => t.stop());
      mediaStream = null;
    }

    document.getElementById('btn-open-camera').style.display = 'none';
    document.getElementById('btn-capture-photo').style.display = 'none';
    document.getElementById('btn-stop-camera').style.display = 'none';
    document.getElementById('btn-retake-photo').style.display = 'inline-flex';
  }, 'image/jpeg', 0.95);
}

function retakePhoto() {
  capturedBlob = null;
  document.getElementById('captured-photo-preview').style.display = 'none';
  document.getElementById('photo-ready-badge').style.display = 'none';
  startCamera();
}

function handleFallbackFileSelected(e) {
  const file = e.target.files[0];
  if (!file) return;
  capturedBlob = file;

  const preview = document.getElementById('captured-photo-preview');
  const placeholder = document.getElementById('camera-placeholder');
  const video = document.getElementById('webcam-video');
  const readyBadge = document.getElementById('photo-ready-badge');

  stopCamera();
  placeholder.style.display = 'none';
  video.style.display = 'none';
  preview.src = URL.createObjectURL(file);
  preview.style.display = 'block';
  readyBadge.style.display = 'flex';

  document.getElementById('btn-open-camera').style.display = 'inline-flex';
  document.getElementById('btn-retake-photo').style.display = 'none';
}

// Auto-suggest Roll Number based on Class & Section
function suggestRollNumber() {
  const cls = document.getElementById('enroll-class').value;
  const sec = document.getElementById('enroll-section').value;
  const rollInput = document.getElementById('enroll-roll');

  const matching = allStudentsCache.filter(s =>
    String(s.student_class || '10') === String(cls) &&
    String(s.section || 'A').toUpperCase() === String(sec).toUpperCase()
  );
  const nextNum = String(matching.length + 1).padStart(2, '0');

  // Fill default format if empty or matching default pattern
  if (!rollInput.value || /^\d+[A-C]-\d+$/.test(rollInput.value)) {
    rollInput.value = `${cls}${sec}-${nextNum}`;
  }
}

// ==========================================
// ADMIN: ENROLLMENT FORM SUBMISSION
// ==========================================
async function handleEnrollmentSubmit(e) {
  e.preventDefault();
  const name = document.getElementById('enroll-name').value.trim();
  const studentClass = document.getElementById('enroll-class').value;
  const section = document.getElementById('enroll-section').value;
  const roll = document.getElementById('enroll-roll').value.trim();
  const consent = document.getElementById('enroll-consent').checked;

  if (!capturedBlob) {
    alert('Please open the camera and capture a photo of the student (or choose a photo file) before saving.');
    return;
  }

  const resultBox = document.getElementById('enrollment-result');
  const submitBtn = document.getElementById('btn-submit-enroll');
  resultBox.style.display = 'block';
  resultBox.className = 'alert-box';
  resultBox.innerHTML = '<strong>Processing...</strong> Extracting 5 facial landmarks in RAM and storing 512-D vector in FAISS...';
  submitBtn.disabled = true;
  submitBtn.innerText = 'Enrolling Student...';

  const formData = new FormData();
  formData.append('full_name', name);
  formData.append('student_class', studentClass);
  formData.append('section', section);
  formData.append('roll_no', roll);
  formData.append('batch_id', '2025-2026');
  formData.append('course_id', `Class-${studentClass}`);
  formData.append('consent_verified', consent);
  formData.append('files', capturedBlob, 'student_face.jpg');

  try {
    const res = await fetch('/api/admin/enroll', {
      method: 'POST',
      headers: { 'X-Role': 'admin' },
      body: formData
    });
    const data = await res.json();
    if (res.ok) {
      resultBox.className = 'alert-box alert-success';
      resultBox.innerHTML = `
        <div>
          <strong>Student Enrolled Successfully!</strong><br>
          Enrolled <strong>${data.full_name}</strong> (Class ${studentClass}-${section}, Roll: ${data.roll_no}) with biometric vector #${data.faiss_vector_id}.<br>
          <span style="font-size: 0.78rem; color: #047857;">Zero media persistence: 0 bytes of images saved to disk.</span>
        </div>
      `;

      // Clear input and camera state
      document.getElementById('enroll-name').value = '';
      capturedBlob = null;
      document.getElementById('captured-photo-preview').style.display = 'none';
      document.getElementById('photo-ready-badge').style.display = 'none';
      document.getElementById('camera-placeholder').style.display = 'flex';
      document.getElementById('btn-open-camera').style.display = 'inline-flex';
      document.getElementById('btn-retake-photo').style.display = 'none';

      await loadStudentsList();
      fetchHubBadges();
      suggestRollNumber();
    } else {
      resultBox.className = 'alert-box alert-danger';
      resultBox.innerHTML = `<strong>Enrollment Failed:</strong> ${data.detail || 'Face could not be detected. Please ensure the student is looking directly at the camera.'}`;
    }
  } catch (err) {
    resultBox.className = 'alert-box alert-danger';
    resultBox.innerHTML = `<strong>Network Error:</strong> ${err.message || err}`;
  } finally {
    submitBtn.disabled = false;
    submitBtn.innerText = 'Save Student & Enroll';
  }
}

// ==========================================
// ADMIN: STUDENT DIRECTORY (CLASS & SECTION WISE)
// ==========================================
async function loadStudentsList() {
  const classFilter = document.getElementById('filter-class').value;
  const sectionFilter = document.getElementById('filter-section').value;
  const search = document.getElementById('filter-search').value.trim();

  let url = '/api/admin/students?';
  const params = [];
  if (classFilter !== 'ALL') params.push(`student_class=${encodeURIComponent(classFilter)}`);
  if (sectionFilter !== 'ALL') params.push(`section=${encodeURIComponent(sectionFilter)}`);
  if (search) params.push(`search=${encodeURIComponent(search)}`);
  url += params.join('&');

  try {
    const [studentsRes, summaryRes] = await Promise.all([
      fetch(url, { headers: { 'X-Role': 'admin' } }),
      fetch('/api/admin/classes-summary', { headers: { 'X-Role': 'admin' } })
    ]);

    const students = await studentsRes.json();
    const summary = await summaryRes.json();

    if (Array.isArray(students)) {
      renderStudentsTable(students);
    }

    if (summary) {
      document.getElementById('stat-total-students').innerText = summary.total_students || 0;
      document.getElementById('stat-enrolled-students').innerText = summary.total_enrolled || 0;
      document.getElementById('roster-count-badge').innerText = `${students.length} Students`;
      const badgeHub = document.getElementById('hub-badge-students');
      if (badgeHub) badgeHub.innerText = `${summary.total_students || 0} Registered`;
      renderClassPills(summary.groups || []);
    }

    // Keep global cache when unfiltered
    if (classFilter === 'ALL' && sectionFilter === 'ALL' && !search) {
      allStudentsCache = students;
    }
  } catch (err) {
    console.error('Error fetching students:', err);
  }
}

function applyStudentFilters() {
  loadStudentsList();
}

function renderClassPills(groups) {
  const container = document.getElementById('class-pills-container');
  if (!container) return;
  container.innerHTML = '';

  const currentClass = document.getElementById('filter-class').value;
  const currentSection = document.getElementById('filter-section').value;

  // "All" Pill
  const allPill = document.createElement('button');
  const isAllActive = currentClass === 'ALL' && currentSection === 'ALL';
  allPill.className = `class-pill ${isAllActive ? 'active' : ''}`;
  allPill.innerHTML = `All Classes <span class="count">${groups.reduce((acc, g) => acc + g.total, 0)}</span>`;
  allPill.onclick = () => {
    document.getElementById('filter-class').value = 'ALL';
    document.getElementById('filter-section').value = 'ALL';
    loadStudentsList();
  };
  container.appendChild(allPill);

  groups.forEach(g => {
    const pill = document.createElement('button');
    const isActive = currentClass === g.class && currentSection === g.section;
    pill.className = `class-pill ${isActive ? 'active' : ''}`;
    pill.innerHTML = `Class ${g.class}-${g.section} <span class="count">${g.total}</span>`;
    pill.onclick = () => {
      document.getElementById('filter-class').value = g.class;
      document.getElementById('filter-section').value = g.section;
      loadStudentsList();
    };
    container.appendChild(pill);
  });
}

function renderStudentsTable(students) {
  const tbody = document.getElementById('students-table-body');
  tbody.innerHTML = '';

  if (students.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 2.5rem;">
          No students found for current selection.
        </td>
      </tr>
    `;
    return;
  }

  students.forEach(s => {
    const tr = document.createElement('tr');
    const badgeHtml = s.is_enrolled_biometric
      ? '<span class="badge badge-success">Enrolled</span>'
      : '<span class="badge badge-muted">Pending</span>';

    tr.innerHTML = `
      <td style="font-weight: 600; font-family: monospace;">${s.roll_no}</td>
      <td><strong>${s.full_name}</strong></td>
      <td>Class ${s.student_class || '10'}</td>
      <td>Section ${s.section || 'A'}</td>
      <td>${badgeHtml}</td>
      <td style="text-align: right;">
        <button class="btn btn-danger btn-sm" onclick="deleteStudent(${s.student_id}, '${s.full_name}')" title="Delete Student">
          Delete
        </button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

async function deleteStudent(studentId, name) {
  if (!confirm(`Are you sure you want to remove student "${name}"?`)) return;

  try {
    const res = await fetch(`/api/admin/students/${studentId}`, {
      method: 'DELETE',
      headers: { 'X-Role': 'admin' }
    });
    if (res.ok) {
      loadStudentsList();
      fetchHubBadges();
    } else {
      alert('Failed to delete student.');
    }
  } catch (err) {
    alert('Error: ' + err);
  }
}

async function fetchStorageStats() {
  try {
    const res = await fetch('/api/admin/system-health', {
      headers: { 'X-Role': 'admin' }
    });
    const data = await res.json();
    if (data.storage) {
      document.getElementById('stat-storage-used').innerText = `${data.storage.total_used_mb} MB / 5 GB`;
    }
  } catch (err) {
    console.warn('Could not query storage:', err);
  }
}

// ==========================================
// ADMIN: LANDING HUBS NAVIGATION (LANDING vs STUDENTS vs TEACHERS)
// ==========================================
function openAdminPage(page) {
  currentAdminPage = page;
  const landingView = document.getElementById('admin-landing-view');
  const secStudents = document.getElementById('admin-section-students');
  const secTeachers = document.getElementById('admin-section-teachers');
  const secSub = document.getElementById('admin-section-substitution');
  const cardStudents = document.getElementById('hub-card-students');
  const cardTeachers = document.getElementById('hub-card-teachers');
  const cardSub = document.getElementById('hub-card-substitution');

  if (page === 'students') {
    if (landingView) landingView.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'none';
    if (secSub) secSub.style.display = 'none';
    if (secStudents) secStudents.style.display = 'block';

    if (cardStudents) cardStudents.classList.add('active');
    if (cardTeachers) cardTeachers.classList.remove('active');
    if (cardSub) cardSub.classList.remove('active');

    loadStudentsList();
    fetchStorageStats();
    suggestRollNumber();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else if (page === 'teachers') {
    if (landingView) landingView.style.display = 'none';
    if (secStudents) secStudents.style.display = 'none';
    if (secSub) secSub.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'block';

    if (cardStudents) cardStudents.classList.remove('active');
    if (cardTeachers) cardTeachers.classList.add('active');
    if (cardSub) cardSub.classList.remove('active');

    stopCamera();
    loadAdminTeachersList();
    loadAdminTeacherAttendance();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else if (page === 'substitution') {
    if (landingView) landingView.style.display = 'none';
    if (secStudents) secStudents.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'none';
    if (secSub) secSub.style.display = 'block';

    if (cardStudents) cardStudents.classList.remove('active');
    if (cardTeachers) cardTeachers.classList.remove('active');
    if (cardSub) cardSub.classList.add('active');

    stopCamera();
    initSubstitutionPage();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else {
    // page === 'landing' (Default boxes view)
    if (secStudents) secStudents.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'none';
    if (secSub) secSub.style.display = 'none';
    if (landingView) landingView.style.display = 'block';

    if (cardStudents) cardStudents.classList.remove('active');
    if (cardTeachers) cardTeachers.classList.remove('active');
    if (cardSub) cardSub.classList.remove('active');

    stopCamera();
    fetchHubBadges();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
}

function backToAdminLanding() {
  openAdminPage('landing');
}

function switchAdminHub(hub) {
  openAdminPage(hub);
}

async function fetchHubBadges() {
  try {
    const [summaryRes, teachersRes, ttRes] = await Promise.all([
      fetch('/api/admin/classes-summary', { headers: { 'X-Role': 'admin' } }),
      fetch('/api/admin/teachers', { headers: { 'X-Role': 'admin' } }),
      fetch('/api/substitution/timetable', { headers: { 'X-Role': 'admin' } })
    ]);

    if (summaryRes.ok) {
      const summary = await summaryRes.json();
      const badgeStudents = document.getElementById('hub-badge-students');
      if (badgeStudents) {
        badgeStudents.innerText = `${summary.total_students || 0} Registered`;
      }
    }

    if (teachersRes.ok) {
      const teachers = await teachersRes.json();
      const badgeTeachers = document.getElementById('hub-badge-teachers');
      if (badgeTeachers && Array.isArray(teachers)) {
        badgeTeachers.innerText = `${teachers.length} Registered`;
      }
    }

    if (ttRes.ok) {
      const tt = await ttRes.json();
      const badgeSub = document.getElementById('hub-badge-substitution');
      if (badgeSub) {
        badgeSub.innerText = `${tt.total || 0} Slots`;
      }
    }
  } catch (err) {
    console.warn('Could not update hub badges:', err);
  }
}

// ==========================================
// ADMIN: TEACHER REGISTRATION & DIRECTORY
// ==========================================
async function loadAdminTeachersList() {
  const searchInput = document.getElementById('filter-teachers-search');
  const search = searchInput ? searchInput.value.trim() : '';

  let url = '/api/admin/teachers';
  if (search) {
    url += `?search=${encodeURIComponent(search)}`;
  }

  try {
    const res = await fetch(url, {
      headers: { 'X-Role': 'admin' }
    });
    const teachers = await res.json();

    if (Array.isArray(teachers)) {
      const badgeHub = document.getElementById('hub-badge-teachers');
      if (badgeHub) badgeHub.innerText = `${teachers.length} Registered`;

      const statTotal = document.getElementById('admin-stat-total-teachers');
      if (statTotal) statTotal.innerText = teachers.length;

      let totalClassesCount = 0;
      teachers.forEach(t => {
        totalClassesCount += (t.classes ? t.classes.length : 0);
      });
      const statClasses = document.getElementById('admin-stat-total-classes');
      if (statClasses) statClasses.innerText = totalClassesCount;

      const badgeCount = document.getElementById('admin-teachers-count-badge');
      if (badgeCount) badgeCount.innerText = `${teachers.length} Teachers`;

      renderAdminTeachersTable(teachers);
    }
  } catch (err) {
    console.error('Error fetching admin teachers list:', err);
  }
}

function renderAdminTeachersTable(teachers) {
  const tbody = document.getElementById('admin-teachers-table-body');
  if (!tbody) return;
  tbody.innerHTML = '';

  if (teachers.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="4" style="text-align: center; color: var(--text-muted); padding: 2.5rem;">
          No teachers registered yet.<br>Use the form on the left to register a new teacher and assign classes.
        </td>
      </tr>
    `;
    return;
  }

  teachers.forEach(t => {
    const tr = document.createElement('tr');

    let classesHtml = '';
    if (t.classes && t.classes.length > 0) {
      classesHtml = t.classes.map(c =>
        `<span class="class-assigned-pill">Class ${c.student_class}-${c.section} &bull; ${c.subject_name}</span>`
      ).join('');
    } else {
      classesHtml = '<span style="color: var(--text-muted); font-size: 0.8rem;">No classes assigned</span>';
    }

    tr.innerHTML = `
      <td style="font-family: monospace; font-weight: 700; color: var(--primary);">${t.identifier || t.username}</td>
      <td>
        <strong>${t.full_name}</strong>
        ${t.created_at ? `<br><small style="color: var(--text-muted); font-size: 0.74rem;">Registered: ${t.created_at}</small>` : ''}
      </td>
      <td>${classesHtml}</td>
      <td style="text-align: right;">
        <button class="btn btn-danger btn-sm" onclick="deleteAdminTeacher(${t.user_id}, '${t.full_name.replace(/'/g, "\\'")}')" title="Remove Faculty">
          Delete
        </button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function addAdminTeacherClassRow() {
  const container = document.getElementById('admin-teacher-classes-list');
  if (!container) return;
  const div = document.createElement('div');
  div.className = 'dynamic-class-row';
  div.innerHTML = `
    <select class="form-select admin-row-class">
      <option value="1">Class 1</option>
      <option value="2">Class 2</option>
      <option value="3">Class 3</option>
      <option value="4">Class 4</option>
      <option value="5">Class 5</option>
      <option value="6">Class 6</option>
      <option value="7">Class 7</option>
      <option value="8">Class 8</option>
      <option value="9">Class 9</option>
      <option value="10" selected>Class 10</option>
      <option value="11">Class 11</option>
      <option value="12">Class 12</option>
    </select>
    <select class="form-select admin-row-section">
      <option value="A" selected>Sec A</option>
      <option value="B">Sec B</option>
      <option value="C">Sec C</option>
    </select>
    <input type="text" class="form-input admin-row-subject" placeholder="Subject" value="General" required>
    <button type="button" class="btn btn-secondary btn-sm" onclick="removeAdminTeacherClassRow(this)" title="Remove" style="padding: 0.35rem 0.5rem;">&times;</button>
  `;
  container.appendChild(div);
}

function removeAdminTeacherClassRow(btn) {
  const rows = document.querySelectorAll('#admin-teacher-classes-list .dynamic-class-row');
  if (rows.length <= 1) {
    alert('At least one class must be assigned to the teacher.');
    return;
  }
  btn.closest('.dynamic-class-row').remove();
}

async function handleAdminTeacherRegister(e) {
  e.preventDefault();
  const name = document.getElementById('admin-tch-name').value.trim();
  const username = document.getElementById('admin-tch-id').value.trim();
  const password = document.getElementById('admin-tch-pass').value;
  const resultBox = document.getElementById('admin-teacher-result');
  const btnSubmit = document.getElementById('btn-submit-teacher-reg');

  const rows = document.querySelectorAll('#admin-teacher-classes-list .dynamic-class-row');
  const assigned_classes = [];
  rows.forEach(r => {
    const cls = r.querySelector('.admin-row-class').value;
    const sec = r.querySelector('.admin-row-section').value;
    const sub = r.querySelector('.admin-row-subject').value.trim() || 'General';
    assigned_classes.push({ student_class: cls, section: sec, subject_name: sub });
  });

  if (assigned_classes.length === 0) {
    alert('Please assign at least one class.');
    return;
  }

  btnSubmit.disabled = true;
  btnSubmit.innerText = 'Registering Teacher...';
  resultBox.style.display = 'block';
  resultBox.className = 'alert-box';
  resultBox.innerHTML = 'Registering teacher and binding assigned classes...';

  try {
    const res = await fetch('/api/admin/teachers', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Role': 'admin'
      },
      body: JSON.stringify({
        username: username,
        full_name: name,
        password: password,
        identifier: username,
        assigned_classes: assigned_classes
      })
    });
    const data = await res.json();

    if (res.ok && data.status === 'success') {
      resultBox.className = 'alert-box alert-success';
      resultBox.innerHTML = `
        <strong>Teacher Registered Successfully!</strong><br>
        Registered <strong>${data.teacher.full_name}</strong> (ID: ${data.teacher.username}) with ${data.teacher.classes_count} assigned classes.<br>
        <span style="font-size: 0.8rem; color: #065f46;">The teacher can now log into the Teacher Portal using ID <strong>${data.teacher.username}</strong>.</span>
      `;

      // Clear input fields
      document.getElementById('admin-tch-name').value = '';
      document.getElementById('admin-tch-id').value = '';
      document.getElementById('admin-tch-pass').value = '';

      loadAdminTeachersList();
      loadAdminTeacherAttendance();
      fetchHubBadges();
    } else {
      resultBox.className = 'alert-box alert-danger';
      resultBox.innerHTML = `<strong>Registration Failed:</strong> ${data.detail || 'Could not register teacher.'}`;
    }
  } catch (err) {
    resultBox.className = 'alert-box alert-danger';
    resultBox.innerHTML = `<strong>Network Error:</strong> ${err.message || err}`;
  } finally {
    btnSubmit.disabled = false;
    btnSubmit.innerText = 'Register Teacher & Save';
  }
}

async function deleteAdminTeacher(userId, name) {
  if (!confirm(`Are you sure you want to remove teacher "${name}" and all their class assignments?`)) return;

  try {
    const res = await fetch(`/api/admin/teachers/${userId}`, {
      method: 'DELETE',
      headers: { 'X-Role': 'admin' }
    });
    if (res.ok) {
      loadAdminTeachersList();
      loadAdminTeacherAttendance();
      fetchHubBadges();
    } else {
      const data = await res.json();
      alert('Failed to remove teacher: ' + (data.detail || 'Server error'));
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

// ==========================================
// ADMIN: DAILY TEACHER ATTENDANCE MANAGEMENT
// ==========================================
async function loadAdminTeacherAttendance() {
  const tbody = document.getElementById('admin-teacher-attendance-body');
  const dateInput = document.getElementById('admin-tatt-date');
  if (!tbody) return;

  if (dateInput && !dateInput.value) {
    const now = new Date();
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, '0');
    const dd = String(now.getDate()).padStart(2, '0');
    dateInput.value = `${yyyy}-${mm}-${dd}`;
  }

  const dateVal = dateInput ? dateInput.value : '';
  const url = dateVal
    ? `/api/admin/teacher-attendance?attendance_date=${encodeURIComponent(dateVal)}`
    : '/api/admin/teacher-attendance';

  try {
    const res = await fetch(url, { headers: { 'X-Role': 'admin' } });
    if (!res.ok) return;
    const data = await res.json();
    const summary = data.summary || {};

    const pEl = document.getElementById('admin-tatt-present');
    const lEl = document.getElementById('admin-tatt-leave');
    const aEl = document.getElementById('admin-tatt-absent');
    const uEl = document.getElementById('admin-tatt-unmarked');
    if (pEl) pEl.innerText = `${summary.present || 0} Present`;
    if (lEl) lEl.innerText = `${summary.on_leave || 0} On Leave`;
    if (aEl) aEl.innerText = `${summary.absent || 0} Absent`;
    if (uEl) uEl.innerText = `${summary.not_marked || 0} Not Marked`;

    const teachers = data.teachers || [];
    tbody.innerHTML = '';
    if (teachers.length === 0) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 2rem;">
            No registered teachers found.
          </td>
        </tr>
      `;
      return;
    }

    teachers.forEach(t => {
      const badge = getTeacherAttendanceBadge(t.status);
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-family: monospace; font-weight: 700; color: var(--primary);">${t.identifier || t.username}</td>
        <td><strong>${t.full_name}</strong></td>
        <td><span class="badge ${badge.cls}">${badge.label}</span></td>
        <td style="font-size: 0.85rem; color: var(--text-secondary);">${t.check_in_time || '—'}</td>
        <td style="font-size: 0.84rem; color: var(--text-muted);">${t.reason || '—'}</td>
        <td style="text-align: right; white-space: nowrap;">
          <button class="btn btn-success btn-sm" onclick="adminMarkTeacherAttendance(${t.user_id}, 'PRESENT')">Present</button>
          <button class="btn btn-warning btn-sm" onclick="adminMarkTeacherAttendance(${t.user_id}, 'ON_LEAVE')">Leave</button>
          <button class="btn btn-danger btn-sm" onclick="adminMarkTeacherAttendance(${t.user_id}, 'ABSENT')">Absent</button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error('Error loading admin teacher attendance:', err);
  }
}

async function adminMarkTeacherAttendance(teacherId, statusValue) {
  const dateInput = document.getElementById('admin-tatt-date');
  const reasonInput = document.getElementById('admin-tatt-reason');
  const attendance_date = dateInput && dateInput.value ? dateInput.value : null;
  const reason = reasonInput && reasonInput.value.trim() ? reasonInput.value.trim() : null;

  try {
    const res = await fetch('/api/admin/teacher-attendance', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Role': 'admin' },
      body: JSON.stringify({
        teacher_id: teacherId,
        status: statusValue,
        attendance_date,
        reason
      })
    });
    const data = await res.json();
    if (res.ok && data.status === 'success') {
      loadAdminTeacherAttendance();
    } else {
      alert('Failed to update teacher attendance: ' + (data.detail || 'Server error'));
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

// ==========================================
// ADMIN: TIMETABLE & INTELLIGENT SUBSTITUTION
// ==========================================
function getTodayIsoDate() {
  const now = new Date();
  const yyyy = now.getFullYear();
  const mm = String(now.getMonth() + 1).padStart(2, '0');
  const dd = String(now.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

async function initSubstitutionPage() {
  const dateInput = document.getElementById('sub-date-input');
  if (dateInput && !dateInput.value) {
    dateInput.value = getTodayIsoDate();
  }
  await populateSubstitutionTeacherDropdowns();
  await Promise.all([
    loadSubstitutionDashboard(),
    loadTimetableDirectory(),
    loadTeacherSkillsList()
  ]);
}

async function populateSubstitutionTeacherDropdowns() {
  try {
    const res = await fetch('/api/admin/teachers', { headers: { 'X-Role': 'admin' } });
    if (!res.ok) return;
    const teachers = await res.json();
    ['tt-teacher', 'skill-teacher'].forEach(selId => {
      const sel = document.getElementById(selId);
      if (!sel) return;
      const prev = sel.value;
      sel.innerHTML = '';
      if (!Array.isArray(teachers) || teachers.length === 0) {
        sel.innerHTML = '<option value="">No registered teachers</option>';
        return;
      }
      teachers.forEach(t => {
        const opt = document.createElement('option');
        opt.value = t.user_id;
        opt.innerText = `${t.full_name} (${t.identifier || t.username})`;
        sel.appendChild(opt);
      });
      if (prev) sel.value = prev;
    });
  } catch (err) {
    console.warn('Could not load teachers for timetable dropdown:', err);
  }
}

async function loadSubstitutionDashboard() {
  const dateInput = document.getElementById('sub-date-input');
  const dayOverrideEl = document.getElementById('sub-day-override');
  const dateVal = dateInput && dateInput.value ? dateInput.value : getTodayIsoDate();
  const dayOverride = dayOverrideEl ? dayOverrideEl.value : '';

  let needsUrl = `/api/substitution/needs?date=${encodeURIComponent(dateVal)}`;
  if (dayOverride) needsUrl += `&day_override=${encodeURIComponent(dayOverride)}`;

  try {
    const [needsRes, schedRes] = await Promise.all([
      fetch(needsUrl, { headers: { 'X-Role': 'admin' } }),
      fetch(`/api/substitution/schedule?date=${encodeURIComponent(dateVal)}`, { headers: { 'X-Role': 'admin' } })
    ]);

    if (needsRes.ok) {
      const data = await needsRes.json();
      const summary = data.summary || {};
      const dayBadge = document.getElementById('sub-day-badge');
      if (dayBadge) dayBadge.innerText = `${data.day_of_week} • ${data.date}`;

      const absEl = document.getElementById('sub-stat-absent');
      const uncEl = document.getElementById('sub-stat-uncovered');
      const covEl = document.getElementById('sub-stat-covered');
      if (absEl) absEl.innerText = summary.absent_teachers_count || 0;
      if (uncEl) uncEl.innerText = summary.uncovered || 0;
      if (covEl) covEl.innerText = summary.covered || 0;

      renderSubstitutionNeedsTable(data);
    }

    if (schedRes.ok) {
      const sched = await schedRes.json();
      renderSubstitutionScheduleTable(sched);
    }
  } catch (err) {
    console.error('Error loading substitution dashboard:', err);
  }
}

function renderSubstitutionNeedsTable(data) {
  const tbody = document.getElementById('sub-needs-table-body');
  if (!tbody) return;
  const needs = data.needs || [];

  if (needs.length === 0) {
    const absCount = (data.absent_teachers || []).length;
    tbody.innerHTML = `
      <tr>
        <td colspan="5" style="text-align: center; color: var(--text-muted); padding: 2rem;">
          ${absCount === 0
            ? `No teachers are marked Absent or On Leave for <strong>${data.date}</strong>.`
            : `No timetable classes found on <strong>${data.day_of_week}</strong> for absent teachers.`}
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = '';
  needs.forEach(item => {
    const tr = document.createElement('tr');
    const candidates = item.candidates || [];
    let selectorHtml = '';
    let actionHtml = '';

    if (item.is_covered && item.assigned_substitution) {
      const sub = item.assigned_substitution;
      selectorHtml = `
        <span class="badge badge-success">Assigned: ${sub.substitute_name}</span>
        <div style="font-size: 0.76rem; color: var(--text-muted); margin-top: 0.25rem;">${sub.match_reason || ''}</div>
      `;
      actionHtml = `
        <button class="btn btn-danger btn-sm" onclick="cancelSubstitutionAssignment(${sub.substitution_id})">Cancel</button>
      `;
    } else if (candidates.length === 0) {
      selectorHtml = `<span class="badge badge-danger">No conflict-free free teacher available</span>`;
      actionHtml = `<span style="font-size: 0.78rem; color: var(--text-muted);">—</span>`;
    } else {
      const optionsHtml = candidates.map((c, idx) => {
        const matchTag = c.subject_match ? '★ Subject Match' : 'Available';
        return `<option value="${c.teacher_id}">${idx === 0 ? '[Best] ' : ''}${c.full_name} — Score ${c.score} (${matchTag}, ${c.attendance_status})</option>`;
      }).join('');
      const bestReason = candidates[0].reason || '';
      selectorHtml = `
        <select class="form-select" id="sub-candidate-select-${item.slot_id}" style="min-width: 260px;">
          ${optionsHtml}
        </select>
        <div style="font-size: 0.75rem; color: var(--text-muted); margin-top: 0.25rem;">${bestReason}</div>
      `;
      actionHtml = `
        <button class="btn btn-primary btn-sm" onclick="assignSelectedSubstitute(${item.slot_id})">Assign</button>
      `;
    }

    tr.innerHTML = `
      <td>
        <strong>${item.period_number}</strong><br>
        <small style="color: var(--text-muted);">${item.start_time} - ${item.end_time}</small>
      </td>
      <td>
        <strong>Class ${item.student_class}-${item.section}</strong><br>
        <span style="font-size: 0.85rem; color: var(--primary);">${item.subject_name}</span>
      </td>
      <td>
        <strong>${item.absent_teacher_name}</strong><br>
        <span class="badge ${item.absent_status === 'ON_LEAVE' ? 'badge-warning' : 'badge-danger'}" style="font-size: 0.7rem;">${item.absent_status}</span>
      </td>
      <td>${selectorHtml}</td>
      <td style="text-align: right; white-space: nowrap;">${actionHtml}</td>
    `;
    tbody.appendChild(tr);
  });
}

function renderSubstitutionScheduleTable(schedData) {
  const tbody = document.getElementById('sub-schedule-table-body');
  const badge = document.getElementById('sub-schedule-count-badge');
  const list = schedData.schedule || [];
  if (badge) badge.innerText = `${list.length} Assigned`;
  if (!tbody) return;

  if (list.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="7" style="text-align: center; color: var(--text-muted); padding: 2rem;">
          No substitutions assigned for ${schedData.date || 'selected date'}.
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = '';
  list.forEach(s => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong>${s.period_number}</strong><br><small style="color: var(--text-muted);">${s.start_time} - ${s.end_time}</small></td>
      <td>Class ${s.student_class}-${s.section}</td>
      <td>${s.subject_name}</td>
      <td>${s.absent_teacher_name}</td>
      <td><strong style="color: #047857;">${s.substitute_teacher_name}</strong></td>
      <td style="font-size: 0.78rem; color: var(--text-muted); max-width: 280px;">Score ${s.match_score} • ${s.match_reason}</td>
      <td style="text-align: right;">
        <button class="btn btn-danger btn-sm" onclick="cancelSubstitutionAssignment(${s.substitution_id})">Cancel</button>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

async function assignSelectedSubstitute(slotId) {
  const sel = document.getElementById(`sub-candidate-select-${slotId}`);
  const dateInput = document.getElementById('sub-date-input');
  const feedback = document.getElementById('sub-feedback-box');
  if (!sel || !sel.value) return;

  const substitution_date = dateInput && dateInput.value ? dateInput.value : getTodayIsoDate();
  try {
    const res = await fetch('/api/substitution/assign', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Role': 'admin' },
      body: JSON.stringify({
        slot_id: slotId,
        substitute_teacher_id: Number(sel.value),
        substitution_date
      })
    });
    const data = await res.json();
    if (feedback) {
      feedback.style.display = 'block';
      feedback.className = res.ok ? 'alert-box alert-success' : 'alert-box alert-danger';
      feedback.innerText = res.ok ? data.message : (data.detail || 'Could not assign substitute.');
    }
    if (res.ok) loadSubstitutionDashboard();
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function autoAssignAllSubstitutes() {
  const dateInput = document.getElementById('sub-date-input');
  const dayOverrideEl = document.getElementById('sub-day-override');
  const feedback = document.getElementById('sub-feedback-box');
  const dateVal = dateInput && dateInput.value ? dateInput.value : getTodayIsoDate();
  const dayOverride = dayOverrideEl ? dayOverrideEl.value : '';

  let url = `/api/substitution/auto-assign?date=${encodeURIComponent(dateVal)}`;
  if (dayOverride) url += `&day_override=${encodeURIComponent(dayOverride)}`;

  try {
    const res = await fetch(url, { method: 'POST', headers: { 'X-Role': 'admin' } });
    const data = await res.json();
    if (feedback) {
      feedback.style.display = 'block';
      feedback.className = res.ok ? 'alert-box alert-success' : 'alert-box alert-danger';
      feedback.innerText = res.ok
        ? `Auto-assigned ${data.assigned_count} conflict-free substitute(s). Unresolved: ${data.unresolvable_count}.`
        : (data.detail || 'Auto-assign failed.');
    }
    loadSubstitutionDashboard();
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function cancelSubstitutionAssignment(substitutionId) {
  try {
    const res = await fetch(`/api/substitution/assign/${substitutionId}`, {
      method: 'DELETE',
      headers: { 'X-Role': 'admin' }
    });
    if (res.ok) {
      loadSubstitutionDashboard();
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function loadTimetableDirectory() {
  const tbody = document.getElementById('admin-timetable-body');
  const dayFilter = document.getElementById('filter-tt-day');
  const clsFilter = document.getElementById('filter-tt-class');
  if (!tbody) return;

  let url = '/api/substitution/timetable?';
  if (dayFilter && dayFilter.value) url += `day_of_week=${encodeURIComponent(dayFilter.value)}&`;
  if (clsFilter && clsFilter.value) url += `student_class=${encodeURIComponent(clsFilter.value)}&`;

  try {
    const res = await fetch(url, { headers: { 'X-Role': 'admin' } });
    if (!res.ok) return;
    const data = await res.json();
    const slots = data.slots || [];

    const statEl = document.getElementById('sub-stat-slots');
    const badgeEl = document.getElementById('tt-count-badge');
    const hubBadge = document.getElementById('hub-badge-substitution');
    if (statEl && !(dayFilter && dayFilter.value) && !(clsFilter && clsFilter.value)) statEl.innerText = slots.length;
    if (badgeEl) badgeEl.innerText = `${slots.length} Slots`;
    if (hubBadge && !(dayFilter && dayFilter.value) && !(clsFilter && clsFilter.value)) hubBadge.innerText = `${slots.length} Slots`;

    if (slots.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 2rem;">No timetable slots match the selected filter.</td></tr>';
      return;
    }

    tbody.innerHTML = '';
    slots.forEach(s => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${s.day_of_week}</strong></td>
        <td>${s.period_number}<br><small style="color: var(--text-muted);">${s.start_time} - ${s.end_time}</small></td>
        <td>Class ${s.student_class}-${s.section}${s.room_number ? `<br><small style="color: var(--text-muted);">${s.room_number}</small>` : ''}</td>
        <td>${s.subject_name}</td>
        <td>${s.teacher_name}</td>
        <td style="text-align: right;">
          <button class="btn btn-danger btn-sm" onclick="deleteTimetableSlot(${s.slot_id})">Delete</button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error('Error loading timetable directory:', err);
  }
}

async function handleCreateTimetableSlot(e) {
  e.preventDefault();
  const resultBox = document.getElementById('tt-slot-result');
  const payload = {
    day_of_week: document.getElementById('tt-day').value,
    period_number: document.getElementById('tt-period').value,
    student_class: document.getElementById('tt-class').value,
    section: document.getElementById('tt-section').value,
    subject_name: document.getElementById('tt-subject').value.trim(),
    room_number: document.getElementById('tt-room').value.trim() || null,
    teacher_id: Number(document.getElementById('tt-teacher').value)
  };

  try {
    const res = await fetch('/api/substitution/timetable', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Role': 'admin' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (resultBox) {
      resultBox.style.display = 'block';
      resultBox.className = res.ok ? 'alert-box alert-success' : 'alert-box alert-danger';
      resultBox.innerText = res.ok ? data.message : (data.detail || 'Could not add timetable slot.');
    }
    if (res.ok) {
      loadTimetableDirectory();
      loadSubstitutionDashboard();
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function deleteTimetableSlot(slotId) {
  if (!confirm('Delete this timetable slot?')) return;
  try {
    const res = await fetch(`/api/substitution/timetable/${slotId}`, {
      method: 'DELETE',
      headers: { 'X-Role': 'admin' }
    });
    if (res.ok) {
      loadTimetableDirectory();
      loadSubstitutionDashboard();
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function loadTeacherSkillsList() {
  const box = document.getElementById('teacher-skills-summary');
  if (!box) return;
  try {
    const res = await fetch('/api/substitution/skills', { headers: { 'X-Role': 'admin' } });
    if (!res.ok) return;
    const data = await res.json();
    const teachers = data.teachers || [];
    box.innerHTML = teachers.map(t => {
      const explicitPills = (t.skills || []).map(sk =>
        `<span class="badge badge-primary" style="font-size: 0.72rem;">${sk.subject_name} (${sk.proficiency_level})</span>`
      ).join(' ');
      const classSubs = (t.assigned_subjects || []).map(s =>
        `<span class="badge badge-muted" style="font-size: 0.72rem;">${s}</span>`
      ).join(' ');
      return `
        <div style="padding: 0.55rem 0.75rem; border: 1px solid var(--border-color); border-radius: 8px; font-size: 0.82rem;">
          <strong>${t.full_name}</strong>: ${explicitPills || ''} ${classSubs || ''}
        </div>
      `;
    }).join('');
  } catch (err) {
    console.warn('Could not load teacher skills:', err);
  }
}

async function handleAddTeacherSkill(e) {
  e.preventDefault();
  const payload = {
    teacher_id: Number(document.getElementById('skill-teacher').value),
    subject_name: document.getElementById('skill-subject').value.trim(),
    proficiency_level: document.getElementById('skill-level').value
  };
  try {
    const res = await fetch('/api/substitution/skills', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Role': 'admin' },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      document.getElementById('skill-subject').value = '';
      loadTeacherSkillsList();
      loadSubstitutionDashboard();
    } else {
      const data = await res.json();
      alert(data.detail || 'Failed to save skill.');
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

// ==========================================
// TEACHER PORTAL: AUTHENTICATION, CLASSES & ATTENDANCE
// ==========================================
let currentTeacher = null;
let selectedTeacherClass = null;
let currentTeacherSessionId = null;

function initTeacherPortal() {
  const saved = sessionStorage.getItem('smart_class_teacher');
  if (saved) {
    try {
      currentTeacher = JSON.parse(saved);
    } catch (e) {
      currentTeacher = null;
    }
  }

  const authContainer = document.getElementById('teacher-auth-container');
  const dashContainer = document.getElementById('teacher-dashboard-container');

  if (currentTeacher && currentTeacher.user_id) {
    if (authContainer) authContainer.style.display = 'none';
    if (dashContainer) dashContainer.style.display = 'block';
    const nameEl = document.getElementById('teacher-display-name');
    const idEl = document.getElementById('teacher-display-id');
    if (nameEl) nameEl.innerText = currentTeacher.full_name || currentTeacher.username;
    if (idEl) idEl.innerText = currentTeacher.identifier || currentTeacher.username;
    loadTeacherClasses();
    loadMyTeacherAttendance();
    loadMyTeacherSchedule();
  } else {
    if (authContainer) authContainer.style.display = 'block';
    if (dashContainer) dashContainer.style.display = 'none';
    const alertBox = document.getElementById('teacher-login-alert');
    if (alertBox) alertBox.style.display = 'none';
  }
}

function redirectToTeacherRegistration() {
  if (currentUser && currentUser.role === 'admin') {
    switchPortal('admin');
    openAdminPage('teachers');
  } else {
    alert('Teacher registration requires Administrator privileges. Please sign in with Administrator credentials (default: admin / 1234).');
    switchPortal('landing');
  }
}

function switchTeacherAuthTab(tab) {
  // Legacy stub - registration handled via Administrator Hub
}

async function fetchRegisteredTeachersList() {
  try {
    const res = await fetch('/api/teacher/list');
    const teachers = await res.json();
    const select = document.getElementById('login-teacher-select');
    if (!select) return;

    select.innerHTML = '<option value="">-- Choose registered teacher --</option>';
    if (Array.isArray(teachers)) {
      teachers.forEach(t => {
        const opt = document.createElement('option');
        opt.value = t.username;
        opt.innerText = `${t.full_name} (${t.identifier || t.username}) • ${t.classes_count} Classes`;
        select.appendChild(opt);
      });
    }
  } catch (err) {
    console.warn('Could not fetch teachers list:', err);
  }
}

function fillTeacherLoginSelect() {
  const val = document.getElementById('login-teacher-select').value;
  if (val) {
    document.getElementById('login-teacher-id').value = val;
    if (val === 'teacher') {
      document.getElementById('login-teacher-pass').value = 'teacher123';
    } else {
      document.getElementById('login-teacher-pass').value = '';
    }
  }
}

async function handleTeacherLogin(e) {
  e.preventDefault();
  const username = document.getElementById('login-teacher-id').value.trim();
  const password = document.getElementById('login-teacher-pass').value;
  const alertBox = document.getElementById('teacher-login-alert');

  try {
    const res = await fetch('/api/teacher/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    const data = await res.json();

    if (res.ok && data.status === 'success') {
      currentTeacher = data.teacher;
      try {
        sessionStorage.setItem('smart_class_teacher', JSON.stringify(currentTeacher));
        if (data.access_token) {
          sessionStorage.setItem('smart_class_token', data.access_token);
        }
      } catch (e) {}
      initTeacherPortal();
    } else {
      alertBox.style.display = 'block';
      alertBox.innerText = data.detail || 'Login failed. Please check Teacher ID & Password.';
    }
  } catch (err) {
    alertBox.style.display = 'block';
    alertBox.innerText = 'Network error: ' + err;
  }
}

function handleTeacherLogout() {
  try {
    sessionStorage.removeItem('smart_class_teacher');
    sessionStorage.removeItem('smart_class_token');
    localStorage.clear();
  } catch (e) {}
  currentTeacher = null;
  selectedTeacherClass = null;
  currentTeacherSessionId = null;
  handleUnifiedLogout();
}

function addTeacherClassRow() {
  const container = document.getElementById('reg-classes-list');
  const div = document.createElement('div');
  div.className = 'dynamic-class-row';
  div.innerHTML = `
    <select class="form-select reg-row-class">
      <option value="1">Class 1</option>
      <option value="2">Class 2</option>
      <option value="3">Class 3</option>
      <option value="4">Class 4</option>
      <option value="5">Class 5</option>
      <option value="6">Class 6</option>
      <option value="7">Class 7</option>
      <option value="8">Class 8</option>
      <option value="9">Class 9</option>
      <option value="10" selected>Class 10</option>
      <option value="11">Class 11</option>
      <option value="12">Class 12</option>
    </select>
    <select class="form-select reg-row-section">
      <option value="A" selected>Sec A</option>
      <option value="B">Sec B</option>
      <option value="C">Sec C</option>
    </select>
    <input type="text" class="form-input reg-row-subject" placeholder="Subject (e.g. Science)" value="General" required>
    <button type="button" class="btn btn-secondary btn-sm" onclick="removeTeacherClassRow(this)" title="Remove" style="padding: 0.35rem 0.5rem;">&times;</button>
  `;
  container.appendChild(div);
}

function removeTeacherClassRow(btn) {
  const rows = document.querySelectorAll('#reg-classes-list .dynamic-class-row');
  if (rows.length <= 1) {
    alert('At least one class must be assigned to the teacher.');
    return;
  }
  btn.closest('.dynamic-class-row').remove();
}

async function handleTeacherRegister(e) {
  e.preventDefault();
  const fullName = document.getElementById('reg-teacher-name').value.trim();
  const teacherId = document.getElementById('reg-teacher-id').value.trim();
  const password = document.getElementById('reg-teacher-pass').value;
  const alertBox = document.getElementById('teacher-register-alert');

  const rows = document.querySelectorAll('#reg-classes-list .dynamic-class-row');
  const assigned_classes = [];
  rows.forEach(r => {
    const cls = r.querySelector('.reg-row-class').value;
    const sec = r.querySelector('.reg-row-section').value;
    const sub = r.querySelector('.reg-row-subject').value.trim() || 'General';
    assigned_classes.push({ student_class: cls, section: sec, subject_name: sub });
  });

  if (assigned_classes.length === 0) {
    alert('Please add at least one class you handle.');
    return;
  }

  try {
    const res = await fetch('/api/teacher/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: teacherId,
        full_name: fullName,
        password: password,
        identifier: teacherId,
        assigned_classes: assigned_classes
      })
    });
    const data = await res.json();

    if (res.ok && data.status === 'success') {
      currentTeacher = data.teacher;
      localStorage.setItem('smart_class_teacher', JSON.stringify(currentTeacher));
      if (data.access_token) {
        localStorage.setItem('smart_class_token', data.access_token);
      }
      alert(`Teacher registered successfully! Welcome, ${data.teacher.full_name}.`);
      initTeacherPortal();
    } else {
      alertBox.className = 'alert-box alert-danger';
      alertBox.style.display = 'block';
      alertBox.innerText = data.detail || 'Registration failed.';
    }
  } catch (err) {
    alertBox.className = 'alert-box alert-danger';
    alertBox.style.display = 'block';
    alertBox.innerText = 'Network error: ' + err;
  }
}

function getTeacherRequestHeaders(extraHeaders = {}) {
  const headers = { 'X-Role': 'teacher', ...extraHeaders };
  if (currentTeacher && currentTeacher.user_id) {
    headers['X-Teacher-Id'] = String(currentTeacher.user_id);
    headers['X-Teacher-Username'] = currentTeacher.username;
  }
  return headers;
}

function getTeacherAttendanceBadge(status) {
  if (status === 'PRESENT') return { cls: 'badge-success', label: 'PRESENT' };
  if (status === 'ON_LEAVE') return { cls: 'badge-warning', label: 'ON LEAVE' };
  if (status === 'ABSENT') return { cls: 'badge-danger', label: 'ABSENT' };
  return { cls: 'badge-muted', label: 'NOT MARKED' };
}

async function loadMyTeacherAttendance() {
  const dateBadge = document.getElementById('teacher-att-date-badge');
  const statusBadge = document.getElementById('teacher-att-status-badge');
  const summaryText = document.getElementById('teacher-att-summary-text');
  const reasonInput = document.getElementById('teacher-att-reason');
  const historyBox = document.getElementById('teacher-att-history');
  if (!statusBadge) return;

  try {
    const res = await fetch('/api/teacher/my-attendance', { headers: getTeacherRequestHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    const today = data.today || {};
    const badge = getTeacherAttendanceBadge(today.status);

    if (dateBadge) dateBadge.innerText = today.attendance_date || 'Today';
    statusBadge.className = `badge ${badge.cls}`;
    statusBadge.innerText = badge.label;

    if (summaryText) {
      if (today.status === 'PRESENT') {
        summaryText.innerHTML = `Checked in as <strong>Present</strong>${today.check_in_time ? ` at <strong>${today.check_in_time}</strong>` : ''}.${today.reason ? ` Note: ${today.reason}` : ''}`;
      } else if (today.status === 'ABSENT' || today.status === 'ON_LEAVE') {
        summaryText.innerHTML = `Marked <strong>${badge.label}</strong> today.${today.reason ? ` Reason: ${today.reason}` : ''} (Eligible for substitute assignment.)`;
      } else {
        summaryText.innerText = 'Please mark your daily attendance status (used for class readiness & substitution scheduling).';
      }
    }

    if (reasonInput && today.reason && !reasonInput.value) {
      reasonInput.value = today.reason;
    }

    if (historyBox) {
      const history = data.history || [];
      if (history.length === 0) {
        historyBox.innerHTML = '<span style="font-size: 0.78rem; color: var(--text-muted);">No prior attendance history recorded yet.</span>';
      } else {
        historyBox.innerHTML = '<span style="font-size: 0.78rem; color: var(--text-muted); margin-right: 0.35rem; align-self: center;">Recent:</span>' +
          history.map(h => {
            const b = getTeacherAttendanceBadge(h.status);
            return `<span class="badge ${b.cls}" style="font-size: 0.72rem;" title="${h.reason || ''}">${h.attendance_date}: ${b.label}${h.check_in_time ? ' (' + h.check_in_time + ')' : ''}</span>`;
          }).join('');
      }
    }
  } catch (err) {
    console.warn('Could not load teacher attendance:', err);
  }
}

async function markMyTeacherAttendance(statusValue) {
  const reasonInput = document.getElementById('teacher-att-reason');
  const feedback = document.getElementById('teacher-att-feedback');
  const btnPresent = document.getElementById('btn-teacher-mark-present');
  const btnLeave = document.getElementById('btn-teacher-mark-leave');
  const reason = reasonInput ? reasonInput.value.trim() : '';

  if (feedback) {
    feedback.style.display = 'none';
  }
  if (btnPresent) btnPresent.disabled = true;
  if (btnLeave) btnLeave.disabled = true;

  try {
    const res = await fetch('/api/teacher/mark-attendance', {
      method: 'POST',
      headers: getTeacherRequestHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ status: statusValue, reason: reason || null })
    });

    let data = {};
    try {
      data = await res.json();
    } catch (e) {}

    if (res.ok && data.status === 'success') {
      if (feedback) {
        feedback.className = statusValue === 'ON_LEAVE' ? 'alert-box alert-warning' : 'alert-box alert-success';
        feedback.style.display = 'block';
        feedback.innerText = statusValue === 'ON_LEAVE'
          ? `${data.message || 'Marked On Leave.'} Your scheduled classes for today are now flagged for substitute assignment.`
          : (data.message || `Attendance marked as ${statusValue}.`);
      }
      await Promise.all([
        loadMyTeacherAttendance(),
        loadMyTeacherSchedule()
      ]);
    } else if (feedback) {
      feedback.className = 'alert-box alert-danger';
      feedback.style.display = 'block';
      feedback.innerText = data.detail || `Could not update attendance (HTTP ${res.status}).`;
    }
  } catch (err) {
    if (feedback) {
      feedback.className = 'alert-box alert-danger';
      feedback.style.display = 'block';
      feedback.innerText = 'Network error: ' + (err.message || err);
    }
  } finally {
    if (btnPresent) btnPresent.disabled = false;
    if (btnLeave) btnLeave.disabled = false;
  }
}

async function loadMyTeacherSchedule() {
  const dayBadge = document.getElementById('teacher-schedule-day-badge');
  const dutiesBox = document.getElementById('teacher-substitute-duties-box');
  const regularBox = document.getElementById('teacher-regular-schedule-box');
  if (!dutiesBox || !regularBox) return;

  try {
    const res = await fetch('/api/substitution/my-schedule', { headers: getTeacherRequestHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    if (dayBadge) dayBadge.innerText = `${data.day_of_week} • ${data.date}`;

    const duties = data.substitute_duties || [];
    if (duties.length > 0) {
      dutiesBox.innerHTML = duties.map(d => `
        <div class="alert-box alert-warning" style="margin-bottom: 0.5rem; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.6rem;">
          <div>
            <strong>SUBSTITUTE DUTY • ${d.period_number} (${d.start_time}-${d.end_time})</strong>:
            Class ${d.student_class}-${d.section} &bull; ${d.subject_name}
            <span style="font-size: 0.8rem;">(Covering for ${d.covering_for})</span>
          </div>
          <button type="button" class="btn btn-primary btn-sm" onclick="selectTeacherClass('${d.student_class}', '${d.section}', '${d.subject_name}')">
            Take Attendance
          </button>
        </div>
      `).join('');
    } else {
      dutiesBox.innerHTML = '<span style="font-size: 0.82rem; color: var(--text-muted);">No substitute duties assigned for today.</span>';
    }

    const regular = data.regular_slots || [];
    if (regular.length > 0) {
      regularBox.innerHTML = '<span style="font-size: 0.8rem; color: var(--text-muted); align-self: center; margin-right: 0.35rem;">Regular Timetable:</span>' +
        regular.map(s => `
          <span class="badge badge-muted" style="font-size: 0.76rem;">
            ${s.period_number} (${s.start_time}): Class ${s.student_class}-${s.section} &bull; ${s.subject_name}
          </span>
        `).join('');
    } else {
      regularBox.innerHTML = '<span style="font-size: 0.8rem; color: var(--text-muted);">No regular timetable slots scheduled for today.</span>';
    }
  } catch (err) {
    console.warn('Could not load teacher schedule:', err);
  }
}

async function loadTeacherClasses() {
  const container = document.getElementById('teacher-class-cards-container');
  if (!container) return;

  document.getElementById('teacher-classes-view').style.display = 'block';
  document.getElementById('teacher-period-view').style.display = 'none';
  const partView = document.getElementById('teacher-participation-view');
  if (partView) partView.style.display = 'none';

  container.innerHTML = `
    <div style="grid-column: 1 / -1; text-align: center; color: var(--text-muted); padding: 3rem;">
      Loading assigned classes...
    </div>
  `;

  try {
    const headers = getTeacherRequestHeaders();

    const res = await fetch('/api/teacher/my-classes', { headers });
    const data = await res.json();

    if (!res.ok) {
      container.innerHTML = `<div style="grid-column: 1 / -1; color: #ef4444; padding: 2rem; text-align: center;">Error: ${data.detail || 'Failed to load classes'}</div>`;
      return;
    }

    const classes = data.classes || [];
    if (classes.length === 0) {
      container.innerHTML = `
        <div style="grid-column: 1 / -1; text-align: center; color: var(--text-muted); padding: 3rem;">
          No classes currently assigned to your account.<br>
          Please register classes or contact Administrator.
        </div>
      `;
      return;
    }

    container.innerHTML = '';
    classes.forEach(c => {
      const card = document.createElement('div');
      card.className = 'teacher-class-card';
      card.innerHTML = `
        <div>
          <div class="class-card-header">
            <div class="class-card-title">Class ${c.student_class}-${c.section}</div>
            <span class="badge badge-success">Assigned</span>
          </div>
          <div class="class-card-subject">${c.subject_name}</div>

          <div class="class-card-stats">
            <div class="class-stat-row">
              <span style="color: var(--text-muted);">Enrolled Students:</span>
              <strong>${c.total_students}</strong>
            </div>
            <div class="class-stat-row">
              <span style="color: var(--text-muted);">Morning Kiosk Check-ins:</span>
              <strong style="color: #2563eb;">${c.morning_present} Present Today</strong>
            </div>
          </div>
        </div>

        <button class="btn btn-primary btn-block" onclick="selectTeacherClass('${c.student_class}', '${c.section}', '${c.subject_name}')">
          Take Attendance
        </button>
      `;
      container.appendChild(card);
    });
  } catch (err) {
    container.innerHTML = `<div style="grid-column: 1 / -1; color: #ef4444; padding: 2rem; text-align: center;">Network error: ${err}</div>`;
  }
}

function selectTeacherClass(studentClass, section, subjectName) {
  selectedTeacherClass = {
    student_class: studentClass,
    section: section,
    subject_name: subjectName
  };

  document.getElementById('teacher-class').value = `Class ${studentClass}`;
  document.getElementById('teacher-section').value = `Section ${section}`;
  document.getElementById('teacher-subject').value = subjectName;
  document.getElementById('period-active-banner').innerText = `Currently Taking: Class ${studentClass}-${section} • ${subjectName}`;

  document.getElementById('teacher-classes-view').style.display = 'none';
  document.getElementById('teacher-period-view').style.display = 'block';
  const partView = document.getElementById('teacher-participation-view');
  if (partView) partView.style.display = 'none';

  loadTeacherPeriodRoster();
}

function backToTeacherClasses() {
  selectedTeacherClass = null;
  loadTeacherClasses();
}

// ==========================================
// TEACHER: ACADEMIC PARTICIPATION & QUIZZES
// ==========================================
let quizQuestionCounter = 0;

function openTeacherParticipationView() {
  document.getElementById('teacher-classes-view').style.display = 'none';
  document.getElementById('teacher-period-view').style.display = 'none';
  const partView = document.getElementById('teacher-participation-view');
  if (partView) partView.style.display = 'block';

  const builder = document.getElementById('quiz-builder-questions');
  if (builder && builder.children.length === 0) {
    addQuizQuestionBlock();
  }
  loadTeacherParticipationSummary();
  loadTeacherQuizAnalytics();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function addQuizQuestionBlock() {
  const container = document.getElementById('quiz-builder-questions');
  if (!container) return;
  if (container.children.length >= 5) {
    alert('Maximum 5 questions per quick comprehension quiz.');
    return;
  }
  quizQuestionCounter += 1;
  const qNum = container.children.length + 1;
  const div = document.createElement('div');
  div.className = 'quiz-builder-item';
  div.style.cssText = 'padding: 0.85rem; border: 1px solid var(--border-color); border-radius: 10px; background: var(--bg-subtle);';
  div.innerHTML = `
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.45rem;">
      <strong style="font-size: 0.82rem;">Question ${qNum}</strong>
      <button type="button" class="btn btn-secondary btn-sm" onclick="removeQuizQuestionBlock(this)" style="padding: 0.15rem 0.45rem; font-size: 0.72rem;">Remove</button>
    </div>
    <input type="text" class="form-input qb-prompt" placeholder="Enter MCQ question..." required style="margin-bottom: 0.5rem;">
    <div class="form-grid-2" style="gap: 0.45rem; margin-bottom: 0.45rem;">
      <input type="text" class="form-input qb-opt-0" placeholder="Option A" required>
      <input type="text" class="form-input qb-opt-1" placeholder="Option B" required>
      <input type="text" class="form-input qb-opt-2" placeholder="Option C" required>
      <input type="text" class="form-input qb-opt-3" placeholder="Option D" required>
    </div>
    <div style="display: flex; align-items: center; gap: 0.5rem;">
      <label style="font-size: 0.78rem; font-weight: 600;">Correct Answer:</label>
      <select class="form-select qb-correct" style="width: auto; padding: 0.25rem 0.6rem;">
        <option value="0">Option A</option>
        <option value="1">Option B</option>
        <option value="2">Option C</option>
        <option value="3">Option D</option>
      </select>
    </div>
  `;
  container.appendChild(div);
}

function removeQuizQuestionBlock(btn) {
  const container = document.getElementById('quiz-builder-questions');
  if (!container || container.children.length <= 1) {
    alert('At least 1 question is required.');
    return;
  }
  btn.closest('.quiz-builder-item').remove();
}

async function handlePublishTeacherQuiz(e) {
  e.preventDefault();
  const title = document.getElementById('quiz-title-input').value.trim();
  const duration = Number(document.getElementById('quiz-duration-input').value || 15);
  const resultBox = document.getElementById('quiz-publish-result');
  const blocks = document.querySelectorAll('#quiz-builder-questions .quiz-builder-item');

  const questions = [];
  blocks.forEach((blk, idx) => {
    questions.push({
      id: idx + 1,
      question: blk.querySelector('.qb-prompt').value.trim(),
      options: [
        blk.querySelector('.qb-opt-0').value.trim(),
        blk.querySelector('.qb-opt-1').value.trim(),
        blk.querySelector('.qb-opt-2').value.trim(),
        blk.querySelector('.qb-opt-3').value.trim()
      ],
      correct_idx: Number(blk.querySelector('.qb-correct').value)
    });
  });

  try {
    const res = await fetch('/api/quiz/create', {
      method: 'POST',
      headers: getTeacherRequestHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ title, duration_minutes: duration, questions })
    });
    const data = await res.json();
    if (resultBox) {
      resultBox.style.display = 'block';
      if (res.ok && data.status === 'published') {
        resultBox.className = 'alert-box alert-success';
        resultBox.innerHTML = `Published <strong>${data.title}</strong>! Share 6-Digit LAN PIN: <strong style="font-size: 1.1rem; font-family: monospace;">${data.active_pin}</strong>`;
        loadTeacherQuizAnalytics();
      } else {
        resultBox.className = 'alert-box alert-danger';
        resultBox.innerText = data.detail || 'Failed to publish quiz.';
      }
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function loadTeacherQuizAnalytics() {
  const box = document.getElementById('teacher-quiz-analytics-box');
  const listBox = document.getElementById('teacher-quiz-list-box');
  if (!box) return;

  try {
    const [analyticsRes, listRes] = await Promise.all([
      fetch('/api/quiz/active-analytics', { headers: getTeacherRequestHeaders() }),
      fetch('/api/quiz/list', { headers: getTeacherRequestHeaders() })
    ]);

    if (analyticsRes.ok) {
      const a = await analyticsRes.json();
      if (!a.has_quiz) {
        box.innerHTML = '<div style="color: var(--text-muted); font-size: 0.85rem;">No quizzes published yet.</div>';
      } else {
        const statsHtml = (a.question_stats || []).map((q, i) => `
          <div style="margin-top: 0.45rem; font-size: 0.8rem;">
            <div style="display: flex; justify-content: space-between;">
              <span>Q${i + 1}: ${q.question}</span>
              <strong>${q.accuracy_pct}%</strong>
            </div>
            <div style="height: 6px; background: var(--bg-subtle); border-radius: 99px; overflow: hidden; margin-top: 0.2rem;">
              <div style="height: 100%; width: ${q.accuracy_pct}%; background: var(--primary);"></div>
            </div>
          </div>
        `).join('');

        box.innerHTML = `
          <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.4rem; margin-bottom: 0.5rem;">
            <strong>${a.title}</strong>
            <span class="badge badge-primary">PIN: ${a.active_pin}</span>
          </div>
          <div style="font-size: 0.83rem; color: var(--text-secondary); margin-bottom: 0.6rem;">
            Submissions: <strong>${a.total_submissions}</strong> &bull; Avg Comprehension: <strong>${a.average_score_pct}%</strong>
          </div>
          ${statsHtml}
        `;
      }
    }

    if (listRes && listRes.ok && listBox) {
      const lData = await listRes.json();
      const quizzes = lData.quizzes || [];
      listBox.innerHTML = quizzes.slice(0, 5).map(q => `
        <div style="display: flex; justify-content: space-between; align-items: center; font-size: 0.79rem; padding: 0.4rem 0.6rem; border: 1px solid var(--border-color); border-radius: 8px;">
          <span><strong>${q.title}</strong> (PIN: <code>${q.active_pin}</code> &bull; ${q.submissions} resp)</span>
          <button type="button" class="btn btn-sm ${q.is_active ? 'btn-success' : 'btn-secondary'}" style="padding: 0.15rem 0.5rem; font-size: 0.72rem;" onclick="toggleTeacherQuizStatus(${q.quiz_id})">
            ${q.is_active ? 'Active' : 'Closed'}
          </button>
        </div>
      `).join('');
    }
  } catch (err) {
    console.warn('Error loading quiz analytics:', err);
  }
}

async function toggleTeacherQuizStatus(quizId) {
  try {
    const res = await fetch(`/api/quiz/${quizId}/toggle`, {
      method: 'POST',
      headers: getTeacherRequestHeaders()
    });
    if (res.ok) loadTeacherQuizAnalytics();
  } catch (err) {}
}

async function loadTeacherParticipationSummary() {
  const cls = document.getElementById('filter-part-class')?.value || '';
  const sec = document.getElementById('filter-part-section')?.value || '';
  const tbody = document.getElementById('teacher-participation-tbody');
  if (!tbody) return;

  let url = '/api/quiz/participation-summary?';
  if (cls) url += `student_class=${encodeURIComponent(cls)}&`;
  if (sec) url += `section=${encodeURIComponent(sec)}`;

  try {
    const res = await fetch(url, { headers: getTeacherRequestHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    const s = data.summary || {};

    const idxEl = document.getElementById('part-stat-index');
    const attEl = document.getElementById('part-stat-attendance');
    const qzEl = document.getElementById('part-stat-quiz');
    const rskEl = document.getElementById('part-stat-risk');
    const bdgEl = document.getElementById('part-student-count-badge');
    if (idxEl) idxEl.innerText = `${s.avg_participation_score || 0}%`;
    if (attEl) attEl.innerText = `${s.avg_attendance_pct || 0}%`;
    if (qzEl) qzEl.innerText = `${s.avg_quiz_score_pct || 0}%`;
    if (rskEl) rskEl.innerText = s.at_risk_count || 0;
    if (bdgEl) bdgEl.innerText = `${s.total_students || 0} Students`;

    const students = data.students || [];
    if (students.length === 0) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; color: var(--text-muted); padding: 2rem;">No students match selected filter.</td></tr>';
      return;
    }

    tbody.innerHTML = students.map(st => {
      const bandCls = st.band === 'EXCELLENT' ? 'badge-success' : (st.band === 'GOOD' ? 'badge-primary' : (st.band === 'MODERATE' ? 'badge-warning' : 'badge-danger'));
      return `
        <tr>
          <td style="font-family: monospace; font-weight: 700;">${st.roll_no}</td>
          <td><strong>${st.full_name}</strong></td>
          <td>Class ${st.student_class}-${st.section}</td>
          <td>${st.attendance_pct}% ${st.is_shortage ? '<span class="badge badge-danger" style="font-size: 0.66rem;">&lt;75%</span>' : ''}</td>
          <td>${st.attention_score_pct}% <small style="color: var(--text-muted);">(${st.attention_alerts_count} alerts)</small></td>
          <td>${st.avg_quiz_score_pct}% <small style="color: var(--text-muted);">(${st.quizzes_completed}/${st.total_quizzes})</small></td>
          <td><strong>${st.participation_score}%</strong></td>
          <td><span class="badge ${bandCls}">${st.band}</span></td>
        </tr>
      `;
    }).join('');
  } catch (err) {
    console.error('Error loading participation summary:', err);
  }
}

async function loadTeacherPeriodRoster() {
  if (!selectedTeacherClass) return;

  const cls = selectedTeacherClass.student_class;
  const sec = selectedTeacherClass.section;
  const period = document.getElementById('teacher-period').value;
  const subject = document.getElementById('teacher-subject').value.trim() || selectedTeacherClass.subject_name;

  const titleEl = document.getElementById('period-header-title');
  if (titleEl) {
    titleEl.innerHTML = `Class ${cls}-${sec} &bull; ${period} (${subject}) Verification`;
  }

  const tbody = document.getElementById('period-roster-body');
  if (tbody) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 2.5rem;">
          Loading roster and cross-referencing morning kiosk check-ins...
        </td>
      </tr>
    `;
  }

  try {
    const headers = { 'X-Role': 'teacher' };
    if (currentTeacher && currentTeacher.user_id) {
      headers['X-Teacher-Id'] = String(currentTeacher.user_id);
    }

    const res = await fetch(`/api/teacher/period-roster?student_class=${encodeURIComponent(cls)}&section=${encodeURIComponent(sec)}&period_number=${encodeURIComponent(period)}&subject_name=${encodeURIComponent(subject)}`, {
      headers: headers
    });
    const data = await res.json();

    if (!res.ok) {
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #ef4444; padding: 2rem;">Error: ${data.detail || 'Failed to load roster'}</td></tr>`;
      }
      return;
    }

    currentTeacherSessionId = data.session_id;

    // Update Summary Stats
    if (data.summary) {
      document.getElementById('period-stat-total').innerText = data.summary.total_students || 0;
      document.getElementById('period-stat-morning').innerText = data.summary.morning_present || 0;
      document.getElementById('period-stat-verified').innerText = data.summary.period_verified || 0;
      document.getElementById('period-stat-absent').innerText = data.summary.period_absent || 0;
    }

    renderPeriodRosterTable(data.roster || []);
  } catch (err) {
    console.error('Error fetching period roster:', err);
    if (tbody) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: #ef4444; padding: 2rem;">Network Error: ${err.message || err}</td></tr>`;
    }
  }
}

function renderPeriodRosterTable(roster) {
  const tbody = document.getElementById('period-roster-body');
  if (!tbody) return;
  tbody.innerHTML = '';

  if (roster.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" style="text-align: center; color: var(--text-muted); padding: 2.5rem;">
          No students enrolled in Class ${selectedTeacherClass ? selectedTeacherClass.student_class + '-' + selectedTeacherClass.section : ''}.<br>
          You can enroll students in the Administrator Portal.
        </td>
      </tr>
    `;
    return;
  }

  roster.forEach(s => {
    const tr = document.createElement('tr');

    // Morning Kiosk badge
    let morningHtml = '';
    if (s.morning_kiosk && s.morning_kiosk.is_present) {
      morningHtml = `<span class="badge badge-success" title="Checked in at morning kiosk">Present (${s.morning_kiosk.time})</span>`;
    } else {
      morningHtml = `<span class="badge badge-muted" title="Not checked in at morning kiosk">Not Checked In</span>`;
    }

    // Period status badge
    let periodHtml = '';
    const isPresent = s.period_status === 'VERIFIED_PRESENT';
    const isAbsent = s.period_status === 'ABSENT';

    if (isPresent) {
      periodHtml = `<span class="badge badge-success">Verified Present</span>` +
        (s.verified_time ? `<br><small style="color: var(--text-muted); font-size: 0.74rem;">at ${s.verified_time}</small>` : '');
    } else if (isAbsent) {
      periodHtml = `<span class="badge badge-danger">Absent</span>` +
        (s.verified_time ? `<br><small style="color: var(--text-muted); font-size: 0.74rem;">at ${s.verified_time}</small>` : '');
    } else {
      periodHtml = `<span class="badge badge-warning">Pending</span>`;
    }

    // Action toggle buttons: Present vs Absent
    const actionHtml = `
      <div style="display: flex; gap: 0.4rem; justify-content: flex-end;">
        <button class="btn btn-sm ${isPresent ? 'btn-success' : 'btn-secondary'}"
                style="padding: 0.25rem 0.65rem; font-size: 0.78rem;"
                onclick="togglePeriodStudent(${s.student_id}, 'VERIFIED_PRESENT')">
          Present
        </button>
        <button class="btn btn-sm ${isAbsent ? 'btn-danger' : 'btn-secondary'}"
                style="padding: 0.25rem 0.65rem; font-size: 0.78rem;"
                onclick="togglePeriodStudent(${s.student_id}, 'ABSENT')">
          Absent
        </button>
      </div>
    `;

    tr.innerHTML = `
      <td style="font-family: monospace; font-weight: 600;">${s.roll_no}</td>
      <td><strong>${s.full_name}</strong></td>
      <td>Class ${s.student_class}-${s.section}</td>
      <td>${morningHtml}</td>
      <td>${periodHtml}</td>
      <td style="text-align: right;">${actionHtml}</td>
    `;
    tbody.appendChild(tr);
  });
}

async function togglePeriodStudent(studentId, newStatus) {
  if (!currentTeacherSessionId) {
    alert('Please load a period first.');
    return;
  }

  try {
    const headers = {
      'Content-Type': 'application/json',
      'X-Role': 'teacher'
    };
    if (currentTeacher && currentTeacher.user_id) {
      headers['X-Teacher-Id'] = String(currentTeacher.user_id);
    }

    const res = await fetch('/api/teacher/period-toggle-student', {
      method: 'POST',
      headers: headers,
      body: JSON.stringify({
        session_id: currentTeacherSessionId,
        student_id: studentId,
        status: newStatus
      })
    });

    if (res.ok) {
      loadTeacherPeriodRoster();
    } else {
      const data = await res.json();
      alert('Failed to update period status: ' + (data.detail || 'Server error'));
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function bulkVerifyPeriodAction(action) {
  if (!currentTeacherSessionId) {
    alert('Please load a period first.');
    return;
  }

  let confirmMsg = '';
  if (action === 'verify_morning_kiosk') {
    confirmMsg = 'Verify all students who checked in at the morning kiosk as PRESENT for this period, and others as ABSENT?';
  } else if (action === 'verify_all') {
    confirmMsg = 'Mark ALL students in this class as PRESENT for this period?';
  } else {
    confirmMsg = 'Reset all students to ABSENT for this period?';
  }

  if (!confirm(confirmMsg)) return;

  try {
    const headers = {
      'Content-Type': 'application/json',
      'X-Role': 'teacher'
    };
    if (currentTeacher && currentTeacher.user_id) {
      headers['X-Teacher-Id'] = String(currentTeacher.user_id);
    }

    const res = await fetch('/api/teacher/period-verify-bulk', {
      method: 'POST',
      headers: headers,
      body: JSON.stringify({
        session_id: currentTeacherSessionId,
        action: action
      })
    });

    const data = await res.json();
    if (res.ok) {
      loadTeacherPeriodRoster();
    } else {
      alert('Bulk action failed: ' + (data.detail || 'Server error'));
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

// ==========================================
// STUDENT CLASSROOM ATTENDANCE KIOSK LOGIC
// ==========================================
let kioskMediaStream = null;
let kioskScanInterval = null;
let isKioskCooldown = false;
let isScanInFlight = false;

async function startKioskCamera() {
  const video = document.getElementById('kiosk-webcam-video');
  const placeholder = document.getElementById('kiosk-placeholder');
  const guide = document.getElementById('face-target-guide');
  const overlay = document.getElementById('kiosk-scan-status-overlay');

  try {
    kioskMediaStream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      audio: false
    });
    video.srcObject = kioskMediaStream;

    placeholder.style.display = 'none';
    video.style.display = 'block';
    guide.style.display = 'flex';
    overlay.style.display = 'flex';
    overlay.innerHTML = '<span>Scanning for Face...</span>';

    document.getElementById('btn-kiosk-start').style.display = 'none';
    document.getElementById('btn-kiosk-scan').style.display = 'inline-flex';
    document.getElementById('btn-kiosk-stop').style.display = 'inline-flex';

    // Start auto-scanning every 1.5 seconds
    if (kioskScanInterval) clearInterval(kioskScanInterval);
    kioskScanInterval = setInterval(autoScanKioskFrame, 1500);

    loadTodayAttendance();
  } catch (err) {
    console.error('Kiosk camera error:', err);
    alert('Unable to access webcam for Attendance Kiosk: ' + (err.message || err));
    stopKioskCamera();
  }
}

function stopKioskCamera() {
  if (kioskScanInterval) {
    clearInterval(kioskScanInterval);
    kioskScanInterval = null;
  }
  if (kioskMediaStream) {
    kioskMediaStream.getTracks().forEach(t => t.stop());
    kioskMediaStream = null;
  }

  const video = document.getElementById('kiosk-webcam-video');
  const placeholder = document.getElementById('kiosk-placeholder');
  const guide = document.getElementById('face-target-guide');
  const overlay = document.getElementById('kiosk-scan-status-overlay');
  const successBanner = document.getElementById('kiosk-success-banner');
  const alreadyBanner = document.getElementById('kiosk-already-banner');

  if (video) video.style.display = 'none';
  if (placeholder) placeholder.style.display = 'flex';
  if (guide) guide.style.display = 'none';
  if (overlay) overlay.style.display = 'none';
  if (successBanner) successBanner.style.display = 'none';
  if (alreadyBanner) alreadyBanner.style.display = 'none';

  const btnStart = document.getElementById('btn-kiosk-start');
  const btnScan = document.getElementById('btn-kiosk-scan');
  const btnStop = document.getElementById('btn-kiosk-stop');
  if (btnStart) btnStart.style.display = 'inline-flex';
  if (btnScan) btnScan.style.display = 'none';
  if (btnStop) btnStop.style.display = 'none';
}

function triggerManualKioskScan() {
  autoScanKioskFrame(true);
}

async function autoScanKioskFrame(force = false) {
  if (isScanInFlight) return;
  if (isKioskCooldown && !force) return;

  const video = document.getElementById('kiosk-webcam-video');
  const canvas = document.getElementById('kiosk-capture-canvas');
  if (!video || !video.videoWidth || video.paused || video.ended) return;

  isScanInFlight = true;
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  canvas.toBlob(async (blob) => {
    if (!blob) {
      isScanInFlight = false;
      return;
    }

    const formData = new FormData();
    formData.append('file', blob, 'kiosk_frame.jpg');

    try {
      const res = await fetch('/api/student/mark-face-attendance', {
        method: 'POST',
        headers: { 'X-Role': 'student' },
        body: formData
      });
      const data = await res.json();

      if (res.ok && data.status === 'matched') {
        handleKioskMatchSuccess(data);
      } else if (res.ok && data.status === 'already_marked') {
        handleKioskAlreadyMarked(data);
      } else if (data.status === 'unrecognized') {
        showKioskAlert(data.message || 'Face not recognized in registered student biometrics.');
      }
    } catch (err) {
      console.warn('Kiosk frame scan failed:', err);
    } finally {
      isScanInFlight = false;
    }
  }, 'image/jpeg', 0.90);
}

function handleKioskMatchSuccess(data) {
  // Play subtle audio confirmation chime
  playSuccessChime();

  // Populate prominent success card
  const banner = document.getElementById('kiosk-success-banner');
  const alreadyBanner = document.getElementById('kiosk-already-banner');
  const alertBox = document.getElementById('kiosk-alert-banner');
  if (alreadyBanner) alreadyBanner.style.display = 'none';
  if (alertBox) alertBox.style.display = 'none';

  document.getElementById('kiosk-student-status').innerText = 'Attendance Marked!';
  document.getElementById('kiosk-student-name').innerText = data.full_name;
  document.getElementById('kiosk-student-details').innerText = `Class ${data.student_class} (Section ${data.section}) • Roll No: ${data.roll_no}`;
  document.getElementById('kiosk-timestamp').innerText = `Verified at ${data.timestamp} • Match Confidence: ${(data.confidence * 100).toFixed(0)}%`;

  banner.style.display = 'flex';

  // Add to sidebar attendees list
  prependTodayAttendee(data);

  // Activate cooldown for 4 seconds so student can step away
  isKioskCooldown = true;
  const overlay = document.getElementById('kiosk-scan-status-overlay');
  let countdown = 4;

  const timer = setInterval(() => {
    if (countdown > 0) {
      overlay.innerHTML = `<span style="color: #10b981;">${data.full_name} verified • Next in ${countdown}s</span>`;
      countdown--;
    } else {
      clearInterval(timer);
      isKioskCooldown = false;
      overlay.innerHTML = '<span>Scanning for Face...</span>';
      // Fade out success banner
      setTimeout(() => {
        if (!isKioskCooldown) {
          banner.style.display = 'none';
        }
      }, 2000);
    }
  }, 1000);
}

function handleKioskAlreadyMarked(data) {
  const banner = document.getElementById('kiosk-success-banner');
  const alreadyBanner = document.getElementById('kiosk-already-banner');
  const alertBox = document.getElementById('kiosk-alert-banner');
  if (banner) banner.style.display = 'none';
  if (alertBox) alertBox.style.display = 'none';

  if (alreadyBanner) {
    document.getElementById('kiosk-already-name').innerText = data.full_name;
    document.getElementById('kiosk-already-details').innerText = `Class ${data.student_class} (Section ${data.section}) • Roll No: ${data.roll_no}`;
    document.getElementById('kiosk-already-timestamp').innerText = `Recorded at ${data.timestamp} • Present for today`;
    alreadyBanner.style.display = 'flex';
  }

  // Activate brief cooldown for 3 seconds so camera does not spam requests
  isKioskCooldown = true;
  const overlay = document.getElementById('kiosk-scan-status-overlay');
  let countdown = 3;

  const timer = setInterval(() => {
    if (countdown > 0) {
      overlay.innerHTML = `<span style="color: #38bdf8;">${data.full_name} already recorded • Next in ${countdown}s</span>`;
      countdown--;
    } else {
      clearInterval(timer);
      isKioskCooldown = false;
      overlay.innerHTML = '<span>Scanning for Face...</span>';
      // Fade out already marked banner
      setTimeout(() => {
        if (!isKioskCooldown && alreadyBanner) {
          alreadyBanner.style.display = 'none';
        }
      }, 2000);
    }
  }, 1000);
}

function showKioskAlert(msg) {
  const alertBox = document.getElementById('kiosk-alert-banner');
  const alertText = document.getElementById('kiosk-alert-text');
  if (alertBox && alertText) {
    alertText.innerText = msg;
    alertBox.style.display = 'flex';
    setTimeout(() => {
      alertBox.style.display = 'none';
    }, 2500);
  }
}

async function loadTodayAttendance() {
  try {
    const res = await fetch('/api/student/today-attendance', {
      headers: { 'X-Role': 'student' }
    });
    const records = await res.json();
    const list = document.getElementById('today-attendees-list');
    const badge = document.getElementById('today-verified-count');

    if (!Array.isArray(records) || records.length === 0) {
      list.innerHTML = `
        <div style="text-align: center; color: var(--text-muted); padding: 2rem 0; font-size: 0.85rem;">
          No attendance marked yet.<br>Step in front of the camera to check in.
        </div>
      `;
      badge.innerText = '0 Present';
      return;
    }

    badge.innerText = `${records.length} Present`;
    list.innerHTML = '';
    records.forEach(r => {
      const item = createAttendeeElement(r);
      list.appendChild(item);
    });
  } catch (err) {
    console.warn('Could not load today attendance:', err);
  }
}

function prependTodayAttendee(data) {
  const list = document.getElementById('today-attendees-list');
  const badge = document.getElementById('today-verified-count');

  // Remove empty placeholder if present
  if (list.querySelector('.text-muted') || list.innerText.includes('No attendance marked')) {
    list.innerHTML = '';
  }

  const item = createAttendeeElement({
    full_name: data.full_name,
    student_class: data.student_class,
    section: data.section,
    roll_no: data.roll_no,
    time: data.timestamp
  });
  list.prepend(item);

  // Update badge count
  const count = list.querySelectorAll('.attendee-item').length;
  badge.innerText = `${count} Present`;
}

function createAttendeeElement(data) {
  const div = document.createElement('div');
  div.className = 'attendee-item';
  div.innerHTML = `
    <div class="attendee-info">
      <strong>${data.full_name}</strong>
      <span>Class ${data.student_class}-${data.section} &bull; ${data.roll_no}</span>
    </div>
    <div class="attendee-time">${data.time}</div>
  `;
  return div;
}

function playSuccessChime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
    osc.frequency.setValueAtTime(880, ctx.currentTime + 0.12); // A5
    gain.gain.setValueAtTime(0.18, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch (e) {
    // Audio synthesis fallback
  }
}

// ==========================================
// STUDENT LAN PORTAL: QUIZ & PERSONAL PARTICIPATION
// ==========================================
async function handleStudentFetchQuiz(e) {
  e.preventDefault();
  const roll_no = document.getElementById('stu-quiz-roll').value.trim();
  const pin = document.getElementById('stu-quiz-pin').value.trim();
  const feedback = document.getElementById('student-quiz-feedback');
  const container = document.getElementById('student-quiz-container');

  if (feedback) feedback.style.display = 'none';
  if (container) container.style.display = 'none';
  if (quizTimerInterval) clearInterval(quizTimerInterval);

  try {
    const res = await fetch('/api/student/quiz/fetch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ roll_no, pin })
    });
    const data = await res.json();

    if (!res.ok) {
      if (feedback) {
        feedback.className = 'alert-box alert-danger';
        feedback.style.display = 'block';
        feedback.innerText = data.detail || 'Could not load quiz.';
      }
      return;
    }

    if (data.already_submitted) {
      if (feedback) {
        feedback.className = 'alert-box alert-success';
        feedback.style.display = 'block';
        feedback.innerHTML = `Already submitted <strong>${data.title}</strong> &bull; Score: <strong>${data.score_pct}%</strong>`;
      }
      return;
    }

    currentStudentQuiz = { ...data, roll_no };
    quizStartTime = Date.now();
    const timerBadge = document.getElementById('student-quiz-timer-badge');
    if (timerBadge) {
      timerBadge.innerText = '0s';
      quizTimerInterval = setInterval(() => {
        const sec = Math.floor((Date.now() - quizStartTime) / 1000);
        timerBadge.innerText = `${sec}s`;
      }, 1000);
    }

    const qHtml = (data.questions || []).map((q, idx) => `
      <div style="padding: 0.75rem; border: 1px solid var(--border-color); border-radius: 8px; margin-bottom: 0.75rem;">
        <div style="font-weight: 600; font-size: 0.88rem; margin-bottom: 0.45rem;">${idx + 1}. ${q.question}</div>
        ${(q.options || []).map((opt, optIdx) => `
          <label style="display: flex; align-items: center; gap: 0.45rem; font-size: 0.84rem; margin-bottom: 0.25rem; cursor: pointer;">
            <input type="radio" name="stu-q-${q.id}" value="${optIdx}" required>
            <span>${opt}</span>
          </label>
        `).join('')}
      </div>
    `).join('');

    if (container) {
      container.style.display = 'block';
      container.innerHTML = `
        <div style="font-weight: 700; margin-bottom: 0.6rem;">${data.title} (${data.student_name})</div>
        <form onsubmit="handleStudentSubmitQuiz(event)">
          ${qHtml}
          <button type="submit" class="btn btn-success btn-block">Submit Quiz Answers</button>
        </form>
      `;
    }
  } catch (err) {
    if (feedback) {
      feedback.className = 'alert-box alert-danger';
      feedback.style.display = 'block';
      feedback.innerText = 'Network error: ' + err;
    }
  }
}

async function handleStudentSubmitQuiz(e) {
  e.preventDefault();
  if (!currentStudentQuiz) return;
  const feedback = document.getElementById('student-quiz-feedback');
  const container = document.getElementById('student-quiz-container');
  const answers = {};

  (currentStudentQuiz.questions || []).forEach(q => {
    const checked = document.querySelector(`input[name="stu-q-${q.id}"]:checked`);
    if (checked) answers[String(q.id)] = Number(checked.value);
  });

  const elapsedSec = quizStartTime ? Math.round((Date.now() - quizStartTime) / 1000) : 0;
  if (quizTimerInterval) clearInterval(quizTimerInterval);

  try {
    const res = await fetch('/api/student/quiz/submit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        quiz_id: currentStudentQuiz.quiz_id,
        roll_no: currentStudentQuiz.roll_no,
        answers,
        completion_time_sec: elapsedSec
      })
    });
    const data = await res.json();
    if (res.ok && data.status === 'success') {
      if (container) container.style.display = 'none';
      if (feedback) {
        feedback.className = 'alert-box alert-success';
        feedback.style.display = 'block';
        feedback.innerHTML = `Quiz Submitted! Score: <strong>${data.score_pct}%</strong> (${data.correct_count}/${data.total_questions} correct in ${data.completion_time_sec}s)`;
      }
      const partRoll = document.getElementById('stu-part-roll');
      if (partRoll && !partRoll.value) partRoll.value = currentStudentQuiz.roll_no;
      currentStudentQuiz = null;
    } else if (feedback) {
      feedback.className = 'alert-box alert-danger';
      feedback.style.display = 'block';
      feedback.innerText = data.detail || 'Submission failed.';
    }
  } catch (err) {
    alert('Network error: ' + err);
  }
}

async function handleStudentCheckParticipation(e) {
  e.preventDefault();
  const rollNo = document.getElementById('stu-part-roll').value.trim();
  const box = document.getElementById('student-participation-result');
  if (!rollNo || !box) return;

  try {
    const res = await fetch(`/api/student/my-participation?roll_no=${encodeURIComponent(rollNo)}`);
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = `<div class="alert-box alert-danger">${data.detail || 'Student not found.'}</div>`;
      return;
    }
    const bandCls = data.band === 'EXCELLENT' ? 'badge-success' : (data.band === 'GOOD' ? 'badge-primary' : (data.band === 'MODERATE' ? 'badge-warning' : 'badge-danger'));
    const historyHtml = (data.quiz_history || []).length > 0
      ? data.quiz_history.map(q => `<div style="font-size: 0.78rem; padding: 0.3rem 0; border-bottom: 1px solid var(--border-color);">${q.title}: <strong>${q.score_pct}%</strong></div>`).join('')
      : '<div style="font-size: 0.78rem; color: var(--text-muted);">No quizzes completed yet.</div>';

    box.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.65rem;">
        <strong>${data.full_name} (${data.roll_no})</strong>
        <span class="badge ${bandCls}">${data.band} (${data.participation_score}%)</span>
      </div>
      <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.5rem; margin-bottom: 0.75rem;">
        <div style="padding: 0.5rem; border: 1px solid var(--border-color); border-radius: 8px; text-align: center;">
          <div style="font-size: 0.72rem; color: var(--text-muted);">Attendance</div>
          <strong>${data.attendance_pct}%</strong>
        </div>
        <div style="padding: 0.5rem; border: 1px solid var(--border-color); border-radius: 8px; text-align: center;">
          <div style="font-size: 0.72rem; color: var(--text-muted);">Attention</div>
          <strong>${data.attention_score_pct}%</strong>
        </div>
        <div style="padding: 0.5rem; border: 1px solid var(--border-color); border-radius: 8px; text-align: center;">
          <div style="font-size: 0.72rem; color: var(--text-muted);">Quiz Avg</div>
          <strong>${data.avg_quiz_score_pct}%</strong>
        </div>
      </div>
      ${data.is_shortage ? '<div class="alert-box alert-danger" style="margin-bottom: 0.6rem;">Attendance Shortage Warning: Below 75%</div>' : ''}
      <div style="font-weight: 600; font-size: 0.8rem; margin-bottom: 0.3rem;">Quiz History</div>
      ${historyHtml}
    `;
  } catch (err) {
    box.innerHTML = `<div class="alert-box alert-danger">Network error: ${err}</div>`;
  }
}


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
let objectScanInterval = null;
let latestEngagementTelemetry = null;
let latestObjectDetections = [];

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

    const objBadge = document.getElementById('monitor-object-detector-badge');
    if (objBadge) {
      objBadge.className = data.object_detector_ready ? 'badge badge-success' : 'badge badge-warning';
      objBadge.innerText = data.object_detector_ready ? 'Phone AI: YOLOv8n Ready' : 'Phone AI: Standby';
      objBadge.title = data.object_detector_status || '';
    }
    loadSessionObjectAlerts(data.session_id);

    // Render initial attendance roster
    renderAttendanceSummary(data.attendance_summary);

    // Launch camera
    await startEngagementCamera();

    // Start 5s engagement capture loop + fast 800ms live phone scan loop
    startEngagementCaptureLoop();
    startObjectScanLoop();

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
        latestEngagementTelemetry = telemetry;
        latestObjectDetections = telemetry.object_detections || [];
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
      const tagText = isEngaged ? `Attentive (${st.yaw}°)` : `⚠️ NOT ENGAGED (${st.yaw}°)`;
      ctx.font = 'bold 11px Plus Jakarta Sans, sans-serif';
      const textWidth = ctx.measureText(tagText).width;

      ctx.fillStyle = isEngaged ? 'rgba(16, 185, 129, 0.9)' : 'rgba(244, 63, 94, 0.95)';
      ctx.fillRect(box[0], Math.max(0, box[1] - 20), textWidth + 12, 20);

      ctx.fillStyle = '#ffffff';
      ctx.fillText(tagText, box[0] + 6, Math.max(14, box[1] - 5));
    }
  }

  // 4. Draw Detected Prohibited Objects (e.g. Mobile Phones)
  const objDetections = (telemetry && telemetry.object_detections !== undefined)
    ? telemetry.object_detections
    : latestObjectDetections;
  if (objDetections) {
    for (let obj of objDetections) {
      const box = obj.bbox;
      if (!box || box.length < 4) continue;

      const bw = box[2] - box[0];
      const bh = box[3] - box[1];
      ctx.strokeStyle = '#f59e0b';
      ctx.lineWidth = 3;
      ctx.fillStyle = 'rgba(245, 158, 11, 0.20)';
      ctx.fillRect(box[0], box[1], bw, bh);
      ctx.strokeRect(box[0], box[1], bw, bh);

      const pct = Math.round((obj.confidence || 0) * 100);
      const labelText = `📱 ${(obj.label || 'cell phone').toUpperCase()} (${pct}%)`;
      ctx.font = 'bold 11px Plus Jakarta Sans, sans-serif';
      const tw = ctx.measureText(labelText).width;
      ctx.fillStyle = 'rgba(217, 119, 6, 0.95)';
      ctx.fillRect(box[0], Math.max(0, box[1] - 20), tw + 12, 20);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(labelText, box[0] + 6, Math.max(14, box[1] - 5));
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
          if (!isEng) {
            return `<span class="quad-student-tag tag-unengaged">⚠️ Not Engaged (${st.yaw}°)</span>`;
          }
          return `<span class="quad-student-tag tag-engaged">✓ Attentive (${st.yaw}°)</span>`;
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

  const phoneCountEl = document.getElementById('monitor-phone-count');
  if (phoneCountEl) {
    phoneCountEl.innerText = telemetry.phone_detections_count || (telemetry.recent_object_alerts ? telemetry.recent_object_alerts.length : 0);
  }
  const objBadge = document.getElementById('monitor-object-detector-badge');
  if (objBadge && typeof telemetry.object_detector_ready === 'boolean') {
    objBadge.className = telemetry.object_detector_ready ? 'badge badge-success' : 'badge badge-warning';
    objBadge.innerText = telemetry.object_detector_ready ? 'Phone AI: YOLOv8n Ready' : 'Phone AI: Standby';
  }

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
  if (telemetry.recent_object_alerts) {
    renderObjectAlertsFeed(telemetry.recent_object_alerts);
  }
  if (telemetry.new_object_alerts && telemetry.new_object_alerts.length > 0) {
    playAlertChime('NOT_ENGAGED');
  }
}

async function loadSessionObjectAlerts(sessionId) {
  if (!sessionId) return;
  try {
    const res = await fetch(`/api/engagement/objects/alerts?session_id=${encodeURIComponent(sessionId)}&limit=20`);
    if (!res.ok) return;
    const data = await res.json();
    renderObjectAlertsFeed(data.alerts || []);
  } catch (err) {
    console.warn('Could not load object alerts:', err);
  }
}

function renderObjectAlertsFeed(alerts) {
  const container = document.getElementById('object-alerts-feed');
  const badge = document.getElementById('sidebar-phone-badge');
  const phoneCountEl = document.getElementById('monitor-phone-count');
  if (badge) badge.innerText = `${(alerts || []).length} Detected`;
  if (phoneCountEl) phoneCountEl.innerText = (alerts || []).length;
  if (!container) return;

  if (!alerts || alerts.length === 0) {
    container.innerHTML = `
      <div style="text-align: center; color: var(--text-muted); font-size: 0.82rem; padding: 1.5rem 0.5rem;">
        No mobile phones detected in classroom zones.
      </div>
    `;
    return;
  }

  container.innerHTML = alerts.map(a => {
    const pct = Math.round((a.confidence || 0) * 100);
    const ackHtml = a.teacher_acknowledged
      ? '<span class="badge badge-success" style="font-size: 0.66rem;">Acknowledged</span>'
      : (a.detection_id ? `<button class="btn btn-secondary btn-sm" style="padding: 0.18rem 0.5rem; font-size: 0.7rem;" onclick="acknowledgeObjectAlert(${a.detection_id})">Acknowledge</button>` : '');
    return `
      <div class="alert-feed-item alert-amber">
        <div class="alert-item-top">
          <span class="badge badge-warning" style="font-size: 0.68rem; padding: 0.2rem 0.5rem;">📱 ${(a.object_label || 'cell phone').toUpperCase()} (${pct}%)</span>
          <span class="alert-time">${a.timestamp || ''}</span>
        </div>
        <div class="alert-message" style="display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; margin-top: 0.35rem;">
          <span>Zone: <strong>${a.seat_zone || 'Classroom'}</strong></span>
          ${ackHtml}
        </div>
      </div>
    `;
  }).join('');
}

async function acknowledgeObjectAlert(detectionId) {
  try {
    const res = await fetch(`/api/engagement/objects/alerts/${detectionId}/acknowledge`, {
      method: 'POST',
      headers: getTeacherRequestHeaders()
    });
    if (res.ok && activeEngagementSessionId) {
      loadSessionObjectAlerts(activeEngagementSessionId);
    }
  } catch (err) {
    console.warn('Error acknowledging object alert:', err);
  }
}

async function simulatePhoneDetection() {
  if (!activeEngagementSessionId) {
    alert('Start a live monitoring session first.');
    return;
  }
  try {
    const res = await fetch('/api/engagement/objects/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: activeEngagementSessionId })
    });
    if (res.ok) {
      const telemetry = await res.json();
      updateEngagementDashboard(telemetry);
      draw4QuadrantOverlay(telemetry);
      if (telemetry.notification) {
        showCycleNotification(telemetry.notification);
      }
    }
  } catch (err) {
    console.error('Simulate phone detection failed:', err);
  }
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


function startObjectScanLoop() {
  if (objectScanInterval) clearInterval(objectScanInterval);

  const video = document.getElementById('engagement-video');
  const offscreen = document.createElement('canvas');
  offscreen.width = 960;
  offscreen.height = 540;
  const offCtx = offscreen.getContext('2d');
  let isObjectScanInFlight = false;

  objectScanInterval = setInterval(async () => {
    if (!activeEngagementSessionId || !engagementUseWebcam || !video || video.readyState < 2) {
      return;
    }
    if (isObjectScanInFlight) return;
    isObjectScanInFlight = true;

    try {
      offCtx.drawImage(video, 0, 0, 960, 540);
      let frameBase64 = offscreen.toDataURL('image/jpeg', 0.60);
      offCtx.clearRect(0, 0, 960, 540);

      const res = await fetch('/api/engagement/objects/scan-frame', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: activeEngagementSessionId,
          frame_base64: frameBase64,
          student_class: activeEngagementClass,
          section: activeEngagementSection
        })
      });
      frameBase64 = null;

      if (res.ok) {
        const data = await res.json();
        latestObjectDetections = data.object_detections || [];
        const baseTelemetry = latestEngagementTelemetry ? { ...latestEngagementTelemetry } : {};
        baseTelemetry.object_detections = latestObjectDetections;
        draw4QuadrantOverlay(baseTelemetry);

        const phoneCountEl = document.getElementById('monitor-phone-count');
        if (phoneCountEl) {
          phoneCountEl.innerText = data.phone_detections_count || (data.recent_object_alerts ? data.recent_object_alerts.length : 0);
        }
        if (data.recent_object_alerts) {
          renderObjectAlertsFeed(data.recent_object_alerts);
        }
        if (data.new_object_alerts && data.new_object_alerts.length > 0) {
          playAlertChime('NOT_ENGAGED');
        }
      }
    } catch (err) {
      console.warn('Fast object scan error:', err);
    } finally {
      isObjectScanInFlight = false;
    }
  }, 800);
}

async function stopEngagementMonitoring() {
  if (engagementCaptureInterval) {
    clearInterval(engagementCaptureInterval);
    engagementCaptureInterval = null;
  }
  if (objectScanInterval) {
    clearInterval(objectScanInterval);
    objectScanInterval = null;
  }
  latestEngagementTelemetry = null;
  latestObjectDetections = [];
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
