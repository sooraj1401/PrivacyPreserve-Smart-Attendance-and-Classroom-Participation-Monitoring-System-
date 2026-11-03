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
  const cardStudents = document.getElementById('hub-card-students');
  const cardTeachers = document.getElementById('hub-card-teachers');

  if (page === 'students') {
    if (landingView) landingView.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'none';
    if (secStudents) secStudents.style.display = 'block';

    if (cardStudents) cardStudents.classList.add('active');
    if (cardTeachers) cardTeachers.classList.remove('active');

    loadStudentsList();
    fetchStorageStats();
    suggestRollNumber();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else if (page === 'teachers') {
    if (landingView) landingView.style.display = 'none';
    if (secStudents) secStudents.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'block';

    if (cardStudents) cardStudents.classList.remove('active');
    if (cardTeachers) cardTeachers.classList.add('active');

    stopCamera();
    loadAdminTeachersList();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else {
    // page === 'landing' (Default 2 boxes view)
    if (secStudents) secStudents.style.display = 'none';
    if (secTeachers) secTeachers.style.display = 'none';
    if (landingView) landingView.style.display = 'block';

    if (cardStudents) cardStudents.classList.remove('active');
    if (cardTeachers) cardTeachers.classList.remove('active');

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
    const [summaryRes, teachersRes] = await Promise.all([
      fetch('/api/admin/classes-summary', { headers: { 'X-Role': 'admin' } }),
      fetch('/api/admin/teachers', { headers: { 'X-Role': 'admin' } })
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

async function loadTeacherClasses() {
  const container = document.getElementById('teacher-class-cards-container');
  if (!container) return;

  document.getElementById('teacher-classes-view').style.display = 'block';
  document.getElementById('teacher-period-view').style.display = 'none';

  container.innerHTML = `
    <div style="grid-column: 1 / -1; text-align: center; color: var(--text-muted); padding: 3rem;">
      Loading assigned classes...
    </div>
  `;

  try {
    const headers = { 'X-Role': 'teacher' };
    if (currentTeacher && currentTeacher.user_id) {
      headers['X-Teacher-Id'] = String(currentTeacher.user_id);
      headers['X-Teacher-Username'] = currentTeacher.username;
    }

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

  loadTeacherPeriodRoster();
}

function backToTeacherClasses() {
  selectedTeacherClass = null;
  loadTeacherClasses();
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
      const tagText = isEngaged ? `Attentive (${st.yaw}°)` : `⚠️ NOT ENGAGED (${st.yaw}°)`;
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
