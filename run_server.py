"""
Offline Edge Server Startup Script.
Launches FastAPI with Uvicorn on 0.0.0.0:8000 for local classroom LAN access.
"""

import sys
import uvicorn
from app.config import settings
from app.database import init_db
from app.main import seed_default_accounts

def main():
    print("=" * 70)
    print(" PRIVACY-PRESERVING SMART ATTENDANCE & ATTENTION MONITORING SYSTEM")
    print(" 100% Offline Edge AI Architecture | Intel Core i3 (8th Gen) Optimized")
    print("=" * 70)
    print(f"[*] Base Directory: {settings.BASE_DIR}")
    print(f"[*] Database Path:  {settings.DB_PATH}")
    print(f"[*] FAISS Index:    {settings.FAISS_INDEX_PATH}")
    print(f"[*] Camera Frame:   {settings.FRAME_WIDTH}x{settings.FRAME_HEIGHT} @ {settings.TARGET_FPS} FPS")
    print(f"[*] Storage Budget: Strict {settings.MAX_STORAGE_GB} GB cap (Zero raw video persistence)")
    print("-" * 70)

    # Initialize schema and seed accounts
    print("[*] Initializing SQLite database schema...")
    init_db()
    print("[*] Seeding default accounts, roster, and active lecture quiz...")
    seed_default_accounts()

    print("\n[+] Edge Server is starting...")
    print("    - Local Dashboard:     http://localhost:8000")
    print("    - Teacher Center:      http://localhost:8000 (Tab: Teacher)")
    print("    - Admin Console:       http://localhost:8000 (Tab: Administrator)")
    print("    - Student LAN Portal:  http://localhost:8000 (Tab: Student)")
    print("    - API Documentation:   http://localhost:8000/docs")
    print("=" * 70 + "\n")

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True, log_level="info")

if __name__ == "__main__":
    main()
