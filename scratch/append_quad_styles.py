"""
Append 4-quadrant styling to style.css
"""
styles = '''

/* ==========================================================================
   4-Quadrant Multithreaded Status Board & 5-Second Cycle Notifications
   ========================================================================== */

.quadrant-board-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 1rem;
}

@media (max-width: 768px) {
  .quadrant-board-grid {
    grid-template-columns: 1fr;
  }
}

.quadrant-card {
  background: var(--pastel-card-bg);
  border: 1.5px solid var(--border-color);
  border-radius: var(--radius-md);
  padding: 1rem;
  transition: all var(--duration-fast) var(--ease-spring);
  box-shadow: var(--shadow-xs);
  display: flex;
  flex-direction: column;
}

.quadrant-card.quad-alert {
  border-color: rgba(244, 63, 94, 0.7);
  background: rgba(244, 63, 94, 0.05);
  animation: pulse-red-border 2s infinite;
}

.quad-student-tag {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.55rem;
  border-radius: var(--radius-xs);
  font-size: 0.75rem;
  font-weight: 600;
  transition: all var(--duration-fast) var(--ease-spring);
}

.quad-student-tag.tag-engaged {
  background: rgba(16, 185, 129, 0.1);
  color: #047857;
  border: 1px solid rgba(16, 185, 129, 0.3);
}

.quad-student-tag.tag-unengaged {
  background: rgba(244, 63, 94, 0.15);
  color: #be123c;
  border: 1px solid rgba(244, 63, 94, 0.4);
  animation: pulse-red-border 1.5s infinite;
}

[data-theme="dark"] .quad-student-tag.tag-engaged {
  background: rgba(16, 185, 129, 0.2);
  color: #6ee7b7;
  border-color: rgba(16, 185, 129, 0.4);
}

[data-theme="dark"] .quad-student-tag.tag-unengaged {
  background: rgba(244, 63, 94, 0.25);
  color: #fda4af;
  border-color: rgba(244, 63, 94, 0.5);
}

[data-theme="dark"] .quadrant-card {
  background: var(--pastel-card-bg);
  border-color: var(--border-color);
}
'''

with open("app/static/style.css", "a", encoding="utf-8") as f:
    f.write(styles)

print("SUCCESS: Appended 4-quadrant styles to style.css")

