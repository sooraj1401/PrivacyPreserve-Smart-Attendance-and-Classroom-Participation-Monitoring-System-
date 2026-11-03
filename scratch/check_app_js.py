"""
Update app.js for 5-Second 4-Quadrant Multithreaded Snapshot Capture Cycle & Notifications
"""
import sys

with open("app/static/app.js", "r", encoding="utf-8") as f:
    code = f.read()

# Find start of engagement capture loop
start_func = code.find("function startEngagementCaptureLoop()")
end_func = code.find("// Synthesize alert sound offline", start_func)
if end_func == -1:
    end_func = code.find("function stopEngagementMonitoring()", start_func)

print("Found loop range:", start_func, end_func)

