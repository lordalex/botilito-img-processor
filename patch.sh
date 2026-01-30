cat << 'EOF' > fix_video_url.sh
#!/bin/bash

# Ensure we are in the correct directory
if [ -d "forgery_detection_service" ]; then
    echo "📂 Entering directory: forgery_detection_service"
    cd forgery_detection_service
fi

# Check if docker-compose.yml exists here
if [ ! -f "docker-compose.yml" ]; then
    echo "❌ Error: docker-compose.yml not found in $(pwd)"
    exit 1
fi

echo "---------------------------------------------------"
echo "🎥 FIXING VIDEO URL IN METADATA RESPONSE"
echo "---------------------------------------------------"

# Overwrite app/main.py
cat << 'PYTHON_EOF' > app/main.py
import uuid, os, shutil, json, datetime, traceback, base64
from fastapi import FastAPI, BackgroundTasks, UploadFile, File, Form, HTTPException
from fastapi.responses import Response, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from app.detector import ForgeryDetector
from app.metadata import extract_image_metadata, extract_video_metadata
from app.objects import detect_and_crop, create_context_image, analyze_object_crops
from app.storage import upload_file, save_visual_result, download_input, set_local_storage
import app.database as db
from app.logger import get_logger
import cv2
import numpy as np

logger = get_logger("Main")
app = FastAPI()

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# SETUP LOCAL STATIC STORAGE (Fallback for R2)
STATIC_DIR = "/tmp/static_uploads"
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
set_local_storage(STATIC_DIR, "http://localhost:8000/static")

detector = ForgeryDetector(iterations=5)
UPLOAD_DIR = "/tmp/uploads"; TEMP_DIR = "/tmp"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@app.on_event("startup")
def startup(): 
    try: import app.migrate_db as m; m.run_migration()
    except: pass

def to_b64(img):
    if img is None: return ""
    if img.dtype != np.uint8:
        if img.max() <= 1.0: img = (img * 255).astype(np.uint8)
        else: img = img.astype(np.uint8)
    if len(img.shape) == 2: img = cv2.applyColorMap(img, cv2.COLORMAP_JET)
    success, buf = cv2.imencode('.png', img)
    return base64.b64encode(buf).decode('utf-8') if success else ""

async def pipeline(job_id, src, is_url, local_path=None):
    logger.info(f"🚀 STARTING PIPELINE for Job: {job_id}")
    db.update_job(job_id, "processing")
    files_to_cleanup=[]
    try:
        # --- INPUT PHASE ---
        input_file_path = None
        if local_path: 
            input_file_path = local_path
            files_to_cleanup.append(input_file_path)
        else:
            input_file_path = download_input(src, is_url)
            files_to_cleanup.append(input_file_path)
        
        with open(input_file_path, 'rb') as f:
            content = f.read()

        logger.info(f"Input acquired. Size: {len(content)} bytes.")
        
        is_video = (content[:32].find(b'ftyp') != -1)
        
        if is_video:
            logger.info("🎬 Processing VIDEO input")
            tpath = input_file_path
            # Upload original video and get URL
            vid_url = upload_file(tpath, job_id, "original.mp4", "video/mp4")
            vmeta = extract_video_metadata(tpath, len(content))

            logger.info("📹 Extracting middle frame from video...")
            cap = cv2.VideoCapture(tpath); total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps = cap.get(cv2.CAP_PROP_FPS)
            cap.set(cv2.CAP_PROP_POS_FRAMES, total//2); ret, frame = cap.read(); cap.release()

            if ret:
                logger.info("✅ Frame extracted, processing...")
                success, buf = cv2.imencode('.png', frame)

                logger.info("🔬 Running forgery detection algorithms...")
                ind, acc, msk, cmp, src_bgr, _, scn, v_score = await detector.process_image_async(buf.tobytes())

                logger.info("🎯 Running object detection (YOLO)...")
                crops = detect_and_crop(src_bgr, job_id, 0)

                logger.info("🖼️ Creating context image...")
                ctx_url = create_context_image(src_bgr, job_id, 0)

                if crops:
                    logger.info("🔬 Running YOLO series...")
                    analyzed_crops = await analyze_object_crops(crops, src_bgr, job_id, 0, detector)
                else:
                    analyzed_crops = []

                logger.info("💾 Saving visual results...")
                src_url=save_visual_result(src_bgr,job_id,0,"source")
                cmp_url=save_visual_result(cmp,job_id,0,"compound")
                acc_url=save_visual_result((acc*255).astype(np.uint8),job_id,0,"heatmap")
                msk_url=save_visual_result(msk,job_id,0,"mask")

                logger.info("📦 Building insights...")
                # FIX: Use vid_url here instead of src_url so metadata points to the video file
                insights=[{"algo":"Metadatos","type":"metadata","value":"Info","data":{**vmeta,**scn},"original":vid_url}]
                
                insights.append({
                    "algo":"OBJECTS",
                    "type":"metadata",
                    "value":f"{len(crops)}",
                    "data":{
                        "crops": analyzed_crops if crops else [],
                        "context_url":ctx_url,
                        "analyzed": len(analyzed_crops) if crops else 0
                    }
                })
                for r in ind:
                    h=save_visual_result((r['heatmap']*255).astype(np.uint8),job_id,0,f"{r['name']}_hm")
                    m=save_visual_result(r['mask'],job_id,0,f"{r['name']}_mk")
                    insights.append({"algo":r['name'].upper(),"type":"classic_algo","value":r['score'],"heatmap":h,"mask":m})

                insights.append({"algo":"Veredicto","type":"classic_algo","value":v_score,"heatmap":acc_url,"mask":msk_url,"original":cmp_url})
                
                res = {
                    "original_video_url": vid_url, 
                    "type": "video", 
                    "frames": [
                        {
                            "frame_index":0, 
                            "timestamp":"Mid", 
                            "original_frame":src_url, 
                            "insights":insights, 
                            "max_score":v_score
                        }
                    ]
                }

                logger.info("💾 Updating database...")
                db.update_job(job_id, "completed", result_data=res)
                logger.info(f"🎉 Video job {job_id} COMPLETED successfully!")

        else: # IMAGE
            logger.info("📊 Extracting metadata...")
            meta = extract_image_metadata(content, "input")

            logger.info("🔬 Running forgery detection algorithms...")
            ind, acc, msk, cmp, src_bgr, _, scn, v_score = await detector.process_image_async(content)

            logger.info("🎯 Running object detection (YOLO)...")
            crops = detect_and_crop(src_bgr, job_id, 0)

            logger.info("🖼️ Creating context image...")
            ctx_url = create_context_image(src_bgr, job_id, 0)

            if crops:
                logger.info("🔬 Running YOLO series...")
                analyzed_crops = await analyze_object_crops(crops, src_bgr, job_id, 0, detector)
            else:
                analyzed_crops = []

            logger.info("💾 Saving visual results...")
            src_url=save_visual_result(src_bgr,job_id,0,"source")
            cmp_url=save_visual_result(cmp,job_id,0,"compound")
            acc_url=save_visual_result((acc*255).astype(np.uint8),job_id,0,"heatmap")
            msk_url=save_visual_result(msk,job_id,0,"mask")

            logger.info("📦 Building insights...")
            insights=[{"algo":"Metadatos","type":"metadata","value":"Info","data":{**meta,**scn},"original":src_url}]
            insights.append({
                "algo":"OBJECTS",
                "type":"metadata",
                "value":f"{len(crops)}",
                "data":{
                    "crops": analyzed_crops if crops else [],
                    "context_url":ctx_url,
                    "analyzed": len(analyzed_crops) if crops else 0
                }
            })

            for r in ind:
                h=save_visual_result((r['heatmap']*255).astype(np.uint8),job_id,0,f"{r['name']}_hm")
                m=save_visual_result(r['mask'],job_id,0,f"{r['name']}_mk")
                insights.append({"algo":r['name'].upper(),"type":"classic_algo","value":r['score'],"heatmap":h,"mask":m})

            insights.append({"algo":"Veredicto","type":"classic_algo","value":v_score,"heatmap":acc_url,"mask":msk_url,"original":cmp_url})

            logger.info("💾 Updating database...")
            db.update_job(job_id, "completed", result_data=[{"frame_index":0,"original_frame":src_url,"insights":insights,"max_score":v_score}])
            logger.info(f"🎉 Job {job_id} COMPLETED successfully!")

    except Exception as e:
        err_msg = traceback.format_exc()
        logger.critical(f"❌ PIPELINE FAILURE: {err_msg}")
        db.update_job(job_id, "failed", error_msg=str(e))
    finally:
        for f in files_to_cleanup: 
            if os.path.exists(f): os.remove(f)

# --- ENDPOINTS ---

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

@app.post("/detect")
async def detect_endpoint(file: UploadFile = File(...)):
    content = await file.read()
    ind, acc, msk, cmp, src_bgr, _, scn, v_score = await detector.process_image_async(content)
    summary = {
        "verdict": "Fake" if v_score > 0.5 else "Real",
        "score": float(v_score),
        "heatmap": to_b64(acc),
        "tampered_region": to_b64(cmp)
    }
    algos = []
    for r in ind:
        algos.append({"name": r['name'], "score": r['score'], "heatmap": to_b64(r['heatmap'])})
    return [{"frame_index": 0, "summary": summary, "algorithms": algos, "metadata": scn}]
PYTHON_EOF

echo "🔄 Rebuilding container to apply changes..."
docker compose down -v
docker compose build forgery-detector
docker compose up -d

echo "✅ Fix applied. Video uploads will now link correctly in metadata results."
EOF
chmod +x fix_video_url.sh
./fix_video_url.sh

