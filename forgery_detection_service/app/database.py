import os, datetime
from sqlalchemy import create_engine, Column, String, Text, DateTime, JSON
from sqlalchemy.orm import sessionmaker, declarative_base
from app.logger import get_logger
logger=get_logger("DB")
DB_URL=os.getenv("DATABASE_URL")
engine=create_engine(DB_URL); SessionLocal=sessionmaker(bind=engine); Base=declarative_base()

class Job(Base): 
    __tablename__="job_queue"
    job_id=Column(String,primary_key=True); status=Column(String,default="queued")
    created_at=Column(DateTime,default=datetime.datetime.utcnow); updated_at=Column(DateTime,default=datetime.datetime.utcnow,onupdate=datetime.datetime.utcnow)
    result=Column(JSON); progress=Column(JSON); error=Column(Text)

def create_job(job_id):
    try:
        db=SessionLocal()
        db.add(Job(job_id=job_id))
        db.commit()
        db.close()
        logger.info(f"✅ Created job: {job_id}")
    except Exception as e:
        logger.error(f"❌ Failed to create job {job_id}: {e}")
        raise

def update_job(job_id, status, result_data=None, error_msg=None):
    try:
        db=SessionLocal()
        j=db.query(Job).filter_by(job_id=job_id).first()
        if j:
            j.status = status
            if result_data: j.result = result_data
            if error_msg: j.error = error_msg
            db.commit()
            logger.info(f"✅ Updated job {job_id} to status: {status}")
        else:
            logger.warning(f"⚠️ Job {job_id} not found in database")
        db.close()
    except Exception as e:
        logger.error(f"❌ Failed to update job {job_id}: {e}")
        try:
            db.close()
        except:
            pass

def update_progress(job_id,step,pct):
    try:
        db=SessionLocal()
        j=db.query(Job).filter_by(job_id=job_id).first()
        if j:
            j.progress={"step":step,"percent":pct}
            db.commit()
        db.close()
    except Exception as e:
        logger.error(f"❌ Failed to update progress for job {job_id}: {e}")

def get_job_status(job_id):
    try:
        db=SessionLocal()
        j=db.query(Job).filter_by(job_id=job_id).first()
        db.close()
        if j:
            return {"job_id":j.job_id,"status":j.status,"result":j.result,"progress":j.progress,"error":j.error}
        else:
            logger.warning(f"⚠️ Job {job_id} not found")
            return None
    except Exception as e:
        logger.error(f"❌ Failed to get status for job {job_id}: {e}")
        return None
