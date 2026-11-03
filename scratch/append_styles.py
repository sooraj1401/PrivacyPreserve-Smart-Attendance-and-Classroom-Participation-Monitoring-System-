"""
Scratch script to append engagement monitoring styles to style.css
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

css_addition = '''

/* ==========================================================================
   Classroom Engagement Monitoring & 30-Seat Pixel Grid System
   ========================================================================== */

/* Stat Pills in Monitor Header */
.stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.35rem 0.75rem;
  border-radius: var(--radius-full);
  font-size: 0.82rem;
  font-weight: 600;
  border: 1px solid var(--border-color);
  background: var(--pastel-card-bg);
  transition: all var(--duration-fast) var(--ease-spring);
}

.stat-pill-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dot-green { background: #10b981; }
.dot-amber { background: #f59e0b; }
.dot-red { background: #f43f5e; }
.dot-blue { background: #3b82f6; }

.stat-pill-green { border-color: rgba(16, 185, 129, 0.3); background: rgba(16, 185, 129, 0.08); color: #047857; }
.stat-pill-amber { border-color: rgba(245, 158, 11, 0.3); background: rgba(245, 158, 11, 0.08); color: #b45309; }
.stat-pill-red { border-color: rgba(244, 63, 94, 0.3); background: rgba(244, 63, 94, 0.08); color: #be123c; }
.stat-pill-blue { border-color: rgba(59, 130, 246, 0.3); background: rgba(59, 130, 246, 0.08); color: #1d4ed8; }

[data-theme="dark"] .stat-pill-green { background: rgba(16, 185, 129, 0.15); color: #6ee7b7; border-color: rgba(16, 185, 129, 0.35); }
[data-theme="dark"] .stat-pill-amber { background: rgba(245, 158, 11, 0.15); color: #fde68a; border-color: rgba(245, 158, 11, 0.35); }
[data-theme="dark"] .stat-pill-red { background: rgba(244, 63, 94, 0.15); color: #fda4af; border-color: rgba(244, 63, 94, 0.35); }
[data-theme="dark"] .stat-pill-blue { background: rgba(59, 130, 246, 0.15); color: #93c5fd; border-color: rgba(59, 130, 246, 0.35); }

/* Engagement Class Selection Cards */
.engagement-classes-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 1.4rem;
}

.engagement-class-card {
  background: var(--pastel-card-bg);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-lg);
  padding: 1.4rem;
  box-shadow: var(--shadow-sm);
  cursor: pointer;
  transition: all var(--duration-fast) var(--ease-spring);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  text-align: left;
}

.engagement-class-card:hover {
  transform: translateY(-4px);
  box-shadow: var(--shadow-hover);
  border-color: var(--pastel-blue-400);
}

.class-card-icon {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, rgba(74, 136, 229, 0.12) 0%, rgba(53, 114, 212, 0.22) 100%);
  color: var(--pastel-blue-600);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 1rem;
}

.class-card-icon svg {
  width: 22px;
  height: 22px;
  stroke: currentColor;
  stroke-width: 2;
  fill: none;
}

.class-card-title {
  font-size: 1.15rem;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 0.3rem;
}

.class-card-meta {
  font-size: 0.82rem;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 1.2rem;
}

/* 30-Seat Interactive Grid (5 Rows x 6 Columns) */
.seat-grid-container {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 0.75rem;
}

@media (max-width: 900px) {
  .seat-grid-container {
    grid-template-columns: repeat(3, 1fr);
  }
}

.seat-card {
  background: var(--pastel-card-bg);
  border: 1.5px solid var(--border-color);
  border-radius: var(--radius-md);
  padding: 0.65rem 0.55rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-height: 86px;
  transition: all var(--duration-fast) var(--ease-spring);
  position: relative;
  overflow: hidden;
}

.seat-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.seat-label {
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.7rem;
  font-weight: 700;
  color: var(--text-muted);
}

.seat-status-pill {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.seat-student-name {
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.2;
}

.seat-roll-no {
  font-size: 0.68rem;
  font-family: 'JetBrains Mono', monospace;
  color: var(--text-muted);
}

.seat-metrics-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 0.68rem;
  font-family: 'JetBrains Mono', monospace;
  margin-top: auto;
  padding-top: 0.2rem;
  border-top: 1px dashed rgba(200, 215, 235, 0.4);
}

/* Seat Status Themes */
.seat-card.seat-attentive {
  border-color: rgba(16, 185, 129, 0.45);
  background: rgba(16, 185, 129, 0.04);
}
.seat-card.seat-attentive .seat-status-pill {
  background: #10b981;
  box-shadow: 0 0 6px rgba(16, 185, 129, 0.6);
}

.seat-card.seat-distracted {
  border-color: rgba(245, 158, 11, 0.7);
  background: rgba(245, 158, 11, 0.08);
}
.seat-card.seat-distracted .seat-status-pill {
  background: #f59e0b;
  box-shadow: 0 0 8px rgba(245, 158, 11, 0.8);
}

.seat-card.seat-not-engaged {
  border-color: #f43f5e;
  background: rgba(244, 63, 94, 0.12);
  animation: pulse-red-border 1.5s infinite;
}
.seat-card.seat-not-engaged .seat-status-pill {
  background: #f43f5e;
  box-shadow: 0 0 10px rgba(244, 63, 94, 1);
}

.seat-card.seat-empty {
  opacity: 0.6;
  border-style: dashed;
}
.seat-card.seat-empty .seat-status-pill {
  background: #94a3b8;
}

@keyframes pulse-red-border {
  0%, 100% {
    box-shadow: 0 0 0 0 rgba(244, 63, 94, 0.5);
  }
  50% {
    box-shadow: 0 0 0 4px rgba(244, 63, 94, 0);
  }
}

/* Alert Item Cards in Live Feed Sidebar */
.alert-feed-item {
  border-radius: var(--radius-md);
  padding: 0.75rem 0.9rem;
  border: 1px solid var(--border-color);
  animation: slide-in-top 0.25s var(--ease-spring);
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

@keyframes slide-in-top {
  from {
    opacity: 0;
    transform: translateY(-8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.alert-feed-item.alert-amber {
  background: rgba(245, 158, 11, 0.08);
  border-color: rgba(245, 158, 11, 0.35);
  color: #92400e;
}
.alert-feed-item.alert-red {
  background: rgba(244, 63, 94, 0.1);
  border-color: rgba(244, 63, 94, 0.45);
  color: #9f1239;
}

[data-theme="dark"] .alert-feed-item.alert-amber {
  background: rgba(245, 158, 11, 0.15);
  border-color: rgba(245, 158, 11, 0.4);
  color: #fde68a;
}
[data-theme="dark"] .alert-feed-item.alert-red {
  background: rgba(244, 63, 94, 0.2);
  border-color: rgba(244, 63, 94, 0.5);
  color: #fecdd3;
}

.alert-item-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.alert-student-name {
  font-weight: 700;
  font-size: 0.85rem;
}

.alert-time {
  font-size: 0.72rem;
  font-family: 'JetBrains Mono', monospace;
  opacity: 0.8;
}

.alert-message {
  font-size: 0.78rem;
  line-height: 1.35;
}

/* Attendance item row */
.roster-queue-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.45rem 0.65rem;
  border-radius: var(--radius-sm);
  background: var(--pastel-subtle);
  border: 1px solid var(--border-light);
  font-size: 0.8rem;
}

.roster-queue-item .item-name {
  font-weight: 600;
  color: var(--text-primary);
}

.roster-queue-item .item-roll {
  font-size: 0.72rem;
  font-family: 'JetBrains Mono', monospace;
  color: var(--text-muted);
}

[data-theme="dark"] .seat-card {
  background: var(--pastel-card-bg);
  border-color: var(--border-color);
}
[data-theme="dark"] .roster-queue-item {
  background: #17243c;
  border-color: #233758;
}
'''

with open('app/static/style.css', 'a', encoding='utf-8') as f:
    f.write(css_addition)

print("APPENDED STYLES TO style.css")

