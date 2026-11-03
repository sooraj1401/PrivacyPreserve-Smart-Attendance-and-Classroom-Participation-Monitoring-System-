"""Add Live 30-Seat Monitor button to Teacher Period Toolbar in index.html"""
with open('app/static/index.html', 'r', encoding='utf-8') as f:
    c = f.read()

target = '''<button class="btn btn-primary" onclick="loadTeacherPeriodRoster()" style="align-items: center; gap: 0.4rem;">
<svg viewBox="0 0 24 24"><polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path></svg>
<span>Refresh Period</span>
</button>'''

replacement = '''<button class="btn btn-primary" onclick="loadTeacherPeriodRoster()" style="align-items: center; gap: 0.4rem;">
<svg viewBox="0 0 24 24"><polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path></svg>
<span>Refresh Period</span>
</button>

<button class="btn btn-secondary" onclick="openEngagementMonitor(document.getElementById('teacher-class').value, document.getElementById('teacher-section').value, document.getElementById('teacher-subject').value)" style="align-items: center; gap: 0.4rem;" title="Launch Live 30-Seat Pixel Grid Attention Monitor">
<svg viewBox="0 0 24 24" style="width: 15px; height: 15px;"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
<span>Live 30-Seat Monitor</span>
</button>'''

if target in c:
    c = c.replace(target, replacement, 1)
    with open('app/static/index.html', 'w', encoding='utf-8') as f:
        f.write(c)
    print('SUCCESS')
else:
    print('NOT FOUND')

