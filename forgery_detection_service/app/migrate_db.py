import os
import time
from sqlalchemy import create_engine, text

# Retry loop to wait for DB startup
def get_engine():
    url = os.getenv("DATABASE_URL", "postgresql://user:password@db:5432/forgery_db")
    for i in range(5):
        try:
            engine = create_engine(url)
            with engine.connect() as conn:
                pass
            return engine
        except Exception as e:
            print(f"Waiting for DB... ({e})")
            time.sleep(2)
    raise Exception("Could not connect to database")

def run_migration():
    print("🔄 Starting Schema Migration...")
    engine = get_engine()
    with engine.connect() as conn:
        try:
            # 1. Add 'progress' column
            conn.execute(text("ALTER TABLE job_queue ADD COLUMN IF NOT EXISTS progress JSONB;"))
            
            # 2. Add 'result' column (just in case)
            conn.execute(text("ALTER TABLE job_queue ADD COLUMN IF NOT EXISTS result JSONB;"))
            
            # 3. Add 'error' column (just in case)
            conn.execute(text("ALTER TABLE job_queue ADD COLUMN IF NOT EXISTS error TEXT;"))
            
            conn.commit()
            print("✅ Database Schema Patched Successfully.")
        except Exception as e:
            print(f"❌ Migration Failed: {e}")
            # Don't raise, just log. The column might exist or other issues.

if __name__ == "__main__":
    run_migration()
