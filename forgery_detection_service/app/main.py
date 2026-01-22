import uuid, os, shutil, json, datetime, traceback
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
    logger.info(f"🚀 STARTING PIPELINE for Job: {job_id}")
    db.update_job(job_id, "processing")
    files_to_cleanup=[]
    try:
        # --- INPUT PHASE ---
        logger.debug("Phase 1: Input Acquisition")
        
        input_file_path = None
        if local_path: 
            # This is a pre-uploaded file (e.g., from chunked upload)
            input_file_path = local_path
            files_to_cleanup.append(input_file_path)
        else:
            # Download from URL or decode Base64
            input_file_path = download_input(src, is_url)
            files_to_cleanup.append(input_file_path)
        
        # Now, read the preserved content from the file
        with open(input_file_path, 'rb') as f:
            content = f.read()

        logger.debug(f"Input acquired. Size: {len(content)} bytes")
        is_video = (content[:32].find(b'ftyp') != -1)
        
        if is_video:
            # --- VIDEO PHASE ---
            logger.debug("Phase 2: Video Processing")
            
            # Use the downloaded temp file directly
            tpath = input_file_path
            
            vid_url = upload_file(tpath, job_id, "original.mp4", "video/mp4")
            vmeta = extract_video_metadata(tpath, len(content))
            
            cap = cv2.VideoCapture(tpath); total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps = cap.get(cv2.CAP_PROP_FPS)
            cap.set(cv2.CAP_PROP_POS_FRAMES, total//2); ret, frame = cap.read(); cap.release()
            
            if ret:
                success, buf = cv2.imencode('.png', frame)
                # ANALYZE (bytes from the extracted frame)
                ind, acc, msk, cmp, src_bgr, _, scn, v_score = await detector.process_image_async(buf.tobytes())
                
                # ... (rest of video logic is the same)
                crops = detect_and_crop(src_bgr, job_id, 0)
                ctx_url = create_context_image(src_bgr, job_id, 0)
                
                src_url=save_visual_result(src_bgr,job_id,0,"source")
                cmp_url=save_visual_result(cmp,job_id,0,"compound")
                acc_url=save_visual_result((acc*255).astype(np.uint8),job_id,0,"heatmap")
                msk_url=save_visual_result(msk,job_id,0,"mask")

                insights=[{"algo":"Metadatos","type":"metadata","value":"Info","data":{**vmeta,**scn},"original":src_url}]
                insights.append({"algo":"OBJECTS","type":"metadata","value":f"{len(crops)}","data":{"crops":crops,"context_url":ctx_url}})
                for r in ind:
                    h=save_visual_result((r['heatmap']*255).astype(np.uint8),job_id,0,f"{r['name']}_hm")
                    m=save_visual_result(r['mask'],job_id,0,f"{r['name']}_mk")
                    insights.append({"algo":r['name'].upper(),"type":"classic_algo","value":r['score'],"heatmap":h,"mask":m})
                
                insights.append({"algo":"Veredicto","type":"classic_algo","value":v_score,"heatmap":acc_url,"mask":msk_url,"original":cmp_url})
                res = {"original_video_url": vid_url, "type": "video", "frames": [{"frame_index":0, "timestamp":"Mid", "original_frame":src_url, "insights":insights, "max_score":v_score}]}
                db.update_job(job_id, "completed", result_data=res)

        else: # IMAGE
            # --- IMAGE PHASE ---
            logger.debug("Phase 2: Image Processing")
            # CRITICAL: Extract metadata from the original, preserved byte content
            logger.debug("Extracting metadata BEFORE processing...")
            meta = extract_image_metadata(content, "input")
            logger.debug(f"EXIF Data Found: {meta.get('exif')}") # Explicit Log
            
            logger.debug("Running Detector Async...")
            ind, acc, msk, cmp, src_bgr, _, scn, v_score = await detector.process_image_async(content)
            
            logger.debug("Running Object Detection...")
            crops = detect_and_crop(src_bgr, job_id, 0)
            ctx_url = create_context_image(src_bgr, job_id, 0)
            
            logger.debug("Uploading Visual Results...")
            src_url=save_visual_result(src_bgr,job_id,0,"source")
            cmp_url=save_visual_result(cmp,job_id,0,"compound")
            acc_url=save_visual_result((acc*255).astype(np.uint8),job_id,0,"heatmap")
            msk_url=save_visual_result(msk,job_id,0,"mask")

            insights=[{"algo":"Metadatos","type":"metadata","value":"Info","data":{**meta,**scn},"original":src_url}]
            insights.append({"algo":"OBJECTS","type":"metadata","value":f"{len(crops)}","data":{"crops":crops,"context_url":ctx_url}})
            
            for r in ind:
                h=save_visual_result((r['heatmap']*255).astype(np.uint8),job_id,0,f"{r['name']}_hm")
                m=save_visual_result(r['mask'],job_id,0,f"{r['name']}_mk")
                insights.append({"algo":r['name'].upper(),"type":"classic_algo","value":r['score'],"heatmap":h,"mask":m})
            
            insights.append({"algo":"Veredicto","type":"classic_algo","value":v_score,"heatmap":acc_url,"mask":msk_url,"original":cmp_url})
            
            logger.info("Marking Job Completed in DB")
            db.update_job(job_id, "completed", result_data=[{"frame_index":0,"original_frame":src_url,"insights":insights,"max_score":v_score}])

    except Exception as e:
        err_msg = traceback.format_exc()
        logger.critical(f"❌ PIPELINE FAILURE: {err_msg}")
        db.update_job(job_id, "failed", error_msg=str(e))
    finally:
        # Cleanup ALL temp files created during the pipeline
        for f in files_to_cleanup: 
            if os.path.exists(f): 
                logger.debug(f"Cleaning up temp file: {f}")
                os.remove(f)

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
