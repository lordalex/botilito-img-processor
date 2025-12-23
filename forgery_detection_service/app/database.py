import os
import time
import json
import traceback
from sqlalchemy import create_engine, Column, String, Text, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from app.logger import get_logger

logger = get_logger("API.Database")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@db:5432/forgery_db")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Job(Base):
    __tablename__ = "job_queue"
    job_id = Column(String, primary_key=True)
    status = Column(String, default="queued")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    result = Column(JSONB, nullable=True)
    progress = Column(JSONB, nullable=True) # NEW: Detailed live status
    error = Column(Text, nullable=True)

def create_job(job_id: str):
    logger.debug(f"[L4] DB: Creating job {job_id}")
    db = SessionLocal()
    try:
        new_job = Job(job_id=job_id, status="queued", progress={"step": "Initialized", "percent": 0, "logs": []})
        db.add(new_job)
        db.commit()
    except Exception as e:
        logger.error(f"DB Create Error: {e}")
        db.rollback()
    finally:
        db.close()

def update_progress(job_id: str, step: str, percent: int, log_msg: str = None):
    """
    Updates the live progress field without changing status.
    """
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.job_id == job_id).first()
        if job:
            current = job.progress or {"logs": []}
            current["step"] = step
            current["percent"] = percent
            if log_msg:
                # Keep last 10 logs to avoid DB bloat
                logs = current.get("logs", [])
                logs.append(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {log_msg}")
                current["logs"] = logs[-10:]
            
            # Force update trigger
            job.progress = dict(current)
            db.commit()
    except Exception as e:
        logger.error(f"DB Progress Error: {e}")
    finally:
        db.close()

def update_job(job_id: str, status: str, result_data=None, error_msg=None):
    logger.debug(f"[L4] DB: Update {job_id} -> {status}")
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.job_id == job_id).first()
        if job:
            job.status = status
            if result_data: job.result = result_data
            if error_msg: job.error = error_msg
            db.commit()
    except Exception as e:
        logger.error(f"DB Update Error: {e}")
        db.rollback()
    finally:
        db.close()

def get_job_status(job_id: str):
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.job_id == job_id).first()
        if not job: return None
        return {
            "job_id": job.job_id,
            "status": job.status,
            "progress": job.progress, # Return live details
            "result": job.result,
            "error": job.error,
            "updated_at": str(job.updated_at)
        }
    finally:
        db.close()
