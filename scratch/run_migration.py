import sys
import os
sys.path.insert(0, os.path.abspath("."))
from app.database import init_db
init_db()
print("init_db completed successfully!")
