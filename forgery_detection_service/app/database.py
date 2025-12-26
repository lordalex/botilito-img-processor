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

def create_job(job_id): db=SessionLocal();db.add(Job(job_id=job_id));db.commit();db.close()

# FIX: Rename args to be explicit and match callers
def update_job(job_id, status, result_data=None, error_msg=None): 
    db=SessionLocal()
    j=db.query(Job).filter_by(job_id=job_id).first()
    if j:
        j.status = status
        if result_data: j.result = result_data
        if error_msg: j.error = error_msg
        db.commit()
    db.close()

def update_progress(job_id,step,pct): db=SessionLocal();j=db.query(Job).filter_by(job_id=job_id).first(); j.progress={"step":step,"percent":pct} if j else None; db.commit(); db.close()
def get_job_status(job_id): db=SessionLocal();j=db.query(Job).filter_by(job_id=job_id).first();db.close(); return {"job_id":j.job_id,"status":j.status,"result":j.result,"progress":j.progress,"error":j.error} if j else None
