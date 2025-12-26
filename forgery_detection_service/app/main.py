import uuid, os, shutil, json, datetime
from fastapi import FastAPI, BackgroundTasks, UploadFile, File, Form, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from app.detector import ForgeryDetector
from app.metadata import extract_image_metadata, extract_video_metadata
from app.objects import detect_and_crop, create_context_image
from app.storage import upload_file, save_visual_result, download_input
import app.database as db
from app.logger import get_logger
import cv2
import numpy as np

logger = get_logger("Main")
app = FastAPI()
detector = ForgeryDetector(iterations=5)
UPLOAD_DIR = "/tmp/uploads"; TEMP_DIR = "/tmp"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@app.on_event("startup")
def startup(): 
    try: import app.migrate_db as m; m.run_migration()
    except: pass

async def pipeline(job_id, src, is_url, local_path=None):
    db.update_job(job_id, "processing")
    files=[]
    try:
        if local_path: 
            tpath=local_path; files.append(tpath)
            with open(tpath,"rb") as f: content=f.read()
        else:
            content=download_input(src, is_url)
        
        is_video = (content[:32].find(b'ftyp') != -1)
        
        if is_video:
            if not local_path: 
                tpath=os.path.join(TEMP_DIR,f"{job_id}.mp4"); files.append(tpath)
                with open(tpath,"wb") as f: f.write(content)
            
            vid_url = upload_file(tpath, job_id, "original.mp4", "video/mp4")
            vmeta = extract_video_metadata(tpath, len(content))
            
            # Simple frame extraction (middle)
            cap = cv2.VideoCapture(tpath); total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps = cap.get(cv2.CAP_PROP_FPS)
            cap.set(cv2.CAP_PROP_POS_FRAMES, total//2); ret, frame = cap.read(); cap.release()
            
            if ret:
                success, buf = cv2.imencode('.png', frame)
                # Analyze single representative frame for now
                ind, acc, msk, cmp, rgb, _, scn = await detector.process_image_async(buf.tobytes())
                crops = detect_and_crop(rgb, job_id, 0); ctx_url = create_context_image(rgb, job_id, 0)
                
                # Uploads
                src_url=save_visual_result(rgb,job_id,0,"source")
                cmp_url=save_visual_result(cmp,job_id,0,"compound")
                acc_url=save_visual_result(acc,job_id,0,"heatmap")
                msk_url=save_visual_result(msk,job_id,0,"mask")

                insights=[{"algo":"Metadatos","type":"metadata","value":"Info","data":{**vmeta,**scn},"original":src_url}]
                insights.append({"algo":"OBJECTS","type":"metadata","value":f"{len(crops)}","data":{"crops":crops,"context_url":ctx_url}})
                
                for r in ind:
                    h=save_visual_result(r['heatmap'],job_id,0,f"{r['name']}_hm")
                    m=save_visual_result(r['mask'],job_id,0,f"{r['name']}_mk")
                    insights.append({"algo":r['name'].upper(),"type":"classic_algo","value":r['score'],"heatmap":h,"mask":m})
                
                score=float(np.max(acc))
                insights.append({"algo":"Veredicto","type":"classic_algo","value":score,"heatmap":acc_url,"mask":msk_url,"original":cmp_url})
                
                res = {"original_video_url": vid_url, "type": "video", "frames": [{"frame_index":0, "timestamp":"Mid", "original_frame":src_url, "insights":insights, "max_score":score}]}
                db.update_job(job_id, "completed", result_data=res)

        else: # IMAGE
            meta = extract_image_metadata(content, "input")
            ind, acc, msk, cmp, rgb, _, scn = await detector.process_image_async(content)
            crops = detect_and_crop(rgb, job_id, 0); ctx_url = create_context_image(rgb, job_id, 0)
            
            src_url=save_visual_result(rgb,job_id,0,"source")
            cmp_url=save_visual_result(cmp,job_id,0,"compound")
            acc_url=save_visual_result(acc,job_id,0,"heatmap")
            msk_url=save_visual_result(msk,job_id,0,"mask")

            insights=[{"algo":"Metadatos","type":"metadata","value":"Info","data":{**meta,**scn},"original":src_url}]
            insights.append({"algo":"OBJECTS","type":"metadata","value":f"{len(crops)}","data":{"crops":crops,"context_url":ctx_url}})
            
            for r in ind:
                h=save_visual_result(r['heatmap'],job_id,0,f"{r['name']}_hm")
                m=save_visual_result(r['mask'],job_id,0,f"{r['name']}_mk")
                insights.append({"algo":r['name'].upper(),"type":"classic_algo","value":r['score'],"heatmap":h,"mask":m})
            
            score=float(np.max(acc))
            insights.append({"algo":"Veredicto","type":"classic_algo","value":score,"heatmap":acc_url,"mask":msk_url,"original":cmp_url})
            
            db.update_job(job_id, "completed", result_data=[{"frame_index":0,"original_frame":src_url,"insights":insights,"max_score":score}])

    except Exception as e:
        logger.error(f"Pipeline Fail: {e}")
        db.update_job(job_id, "failed", error_msg=str(e))
    finally:
        for f in files: 
            if os.path.exists(f): os.remove(f)

class InitUpload(BaseModel): filename:str; total_chunks:int; total_size:int; file_hash:str
class Finalize(BaseModel): upload_id:str; file_hash:str
class Payload(BaseModel): input_data:str; is_url:bool=False

@app.post("/upload/init")
async def init(p: InitUpload):
    uid=str(uuid.uuid4()); d=os.path.join(UPLOAD_DIR,uid); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d,"meta.json"),"w") as f: json.dump(p.dict(),f)
    return {"upload_id":uid,"status":"ready"}

@app.post("/upload/chunk")
async def chunk(upload_id:str=Form(...), chunk_index:int=Form(...), chunk_data:UploadFile=File(...)):
    with open(os.path.join(UPLOAD_DIR,upload_id,f"part_{chunk_index}"),"wb") as f: shutil.copyfileobj(chunk_data.file,f)
    return {"status":"received"}

@app.post("/upload/complete")
async def complete(bg: BackgroundTasks, p: Finalize):
    d=os.path.join(UPLOAD_DIR,p.upload_id); final=os.path.join(TEMP_DIR,f"{p.upload_id}.dat")
    try:
        with open(os.path.join(d,"meta.json")) as f: m=json.load(f)
        with open(final,"wb") as out:
            for i in range(m["total_chunks"]):
                with open(os.path.join(d,f"part_{i}"),"rb") as part: shutil.copyfileobj(part,out)
        shutil.rmtree(d); job_id=str(uuid.uuid4()); db.create_job(job_id)
        bg.add_task(pipeline, job_id, "", False, final)
        return {"job_id":job_id,"status":"queued"}
    except Exception as e: return Response(str(e),500)

@app.post("/submit_job")
async def submit(bg: BackgroundTasks, p: Payload):
    job_id=str(uuid.uuid4()); db.create_job(job_id)
    bg.add_task(pipeline, job_id, p.input_data, p.is_url)
    return {"job_id":job_id,"status":"queued"}

@app.get("/status/{job_id}")
async def status(job_id:str):
    s=db.get_job_status(job_id); 
    if not s: raise HTTPException(404,"Not found")
    return Response(json.dumps(s), media_type="application/json")
