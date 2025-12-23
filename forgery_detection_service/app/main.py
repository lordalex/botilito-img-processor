import uuid
import os
import subprocess
import random
import asyncio
import gc
import json
import shutil
import traceback
import hashlib
import glob
import numpy as np
import cv2
import datetime
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.detector import ForgeryDetector
from app.metadata import extract_image_metadata, extract_video_metadata
import app.database as db
import app.storage as storage
from app.logger import get_logger

logger = get_logger("API.Main")

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

UPLOAD_DIR = "/tmp/uploads"
TEMP_DIR = "/tmp"
os.makedirs(UPLOAD_DIR, exist_ok=True)

detector = ForgeryDetector(iterations=5)

DESCRIPTIONS = {
    "slic": "Inconsistencia de textura.",
    "ela": "Niveles de compresión JPEG.",
    "noise": "Patrones de ruido de sensor.",
    "ghosting": "Desalineación de bloques.",
    "clone": "Regiones duplicadas.",
    "frequency": "Artefactos de Frecuencia (Synthetic/AI).",
    "temporal": "Anomalías de movimiento (Cortes/Warps)."
}

def cleanup_stale_files():
    try:
        if os.path.exists(UPLOAD_DIR): shutil.rmtree(UPLOAD_DIR); os.makedirs(UPLOAD_DIR)
        for p in ["*.png", "*.jpg", "*.mp4", "*.dat", "*.img"]:
            for f in glob.glob(os.path.join(TEMP_DIR, p)):
                try: os.remove(f)
                except: pass
    except: pass

def calculate_file_hash(filepath: str) -> str:
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for byte_block in iter(lambda: f.read(65536), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def create_insight(algo, itype, val, desc, hm_url, mk_url, orig_url, data=None):
    return {
        "algo": algo, "type": itype, "value": val, "description": desc,
        "heatmap": hm_url, "mask": mk_url, "original": orig_url, "data": data
    }

@app.on_event("startup")
def startup_events():
    try:
        import app.migrate_db as m
        m.run_migration()
    except: pass
    cleanup_stale_files()

async def analyze_frame_video(job_id, idx, tpath, vmeta, timestamp_str):
    frame_pat = os.path.join(TEMP_DIR, f"{job_id}_{idx}_%d.png")
    start_f = max(0, idx - 3)
    end_f = idx + 3
    generated_files = []

    try:
        db.update_progress(job_id, f"Analyzing {timestamp_str}", 0, f"Extracting temporal window...")
        cmd = f"ffmpeg -i \"{tpath}\" -vf \"select='between(n,{start_f},{end_f})',setpts=N/FRAME_RATE/TB\" -vsync 0 \"{frame_pat}\" -y"
        subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        window_frames = []
        for i in range(1, 9): 
            fp = frame_pat % i
            if os.path.exists(fp):
                generated_files.append(fp)
                img = cv2.imread(fp)
                if img is not None: window_frames.append(img)

        if not window_frames: return None
        target_img = window_frames[len(window_frames) // 2]
        success, buf = cv2.imencode('.png', target_img)
        target_img_bytes = buf.tobytes()

        db.update_progress(job_id, f"Analyzing {timestamp_str}", 0, "Running algorithms...")
        ind_res, accum, g_mask, compound, raw_rgb, curr_gray = await detector.process_image_async(target_img_bytes, extra_frames=window_frames)
        
        db.update_progress(job_id, f"Analyzing {timestamp_str}", 0, "Uploading...")
        src_url = storage.save_visual_result(raw_rgb, job_id, idx, "source")
        compound_url = storage.save_visual_result(compound, job_id, idx, "compound_overlay")
        accum_url = storage.save_visual_result(accum, job_id, idx, "global_heatmap")
        mask_url = storage.save_visual_result(g_mask, job_id, idx, "global_mask")

        insights = []
        for r in ind_res:
            h_url = storage.save_visual_result(r['heatmap'], job_id, idx, f"{r['name']}_heatmap")
            m_url = storage.save_visual_result(r['mask'], job_id, idx, f"{r['name']}_mask")
            insights.append(create_insight(r['name'].upper(), "classic_algo", r['score'], DESCRIPTIONS.get(r['name'], ""), h_url, m_url, ""))
        
        score = float(np.max(accum))
        insights.append(create_insight("Veredicto Compuesto", "classic_algo", score, "Proyección Máxima.", accum_url, mask_url, compound_url, data={"overlay": compound_url}))
        
        return {
            "frame_index": idx, 
            "timestamp": timestamp_str,
            "original_frame": src_url, 
            "insights": insights, 
            "max_score": score
        }

    except Exception as e:
        logger.error(f"Frame {idx} Error: {e}")
        return None
    finally:
        for p in generated_files:
            if os.path.exists(p): os.remove(p)

async def pipeline_task(job_id: str, input_source: str, is_url: bool, local_file_path: str = None):
    db.update_job(job_id, "processing")
    db.update_progress(job_id, "Initializing", 5, "Loading input file...")
    files_to_clean = []
    
    try:
        content = b""
        tpath = ""
        original_video_url = ""

        if local_file_path:
            tpath = local_file_path
            files_to_clean.append(tpath)
            # Upload video to R2
            db.update_progress(job_id, "Uploading", 10, "Archiving source video...")
            original_video_url = storage.upload_file(tpath, job_id, "original_video.mp4", "video/mp4")
            with open(tpath, "rb") as f: content = f.read()
        else:
            content = storage.download_input(input_source, is_url)
            original_video_url = input_source if is_url else ""
        
        head = content[:32]
        is_video = (b'ftyp' in head[4:12] or head.startswith(b'\x1a\x45\xdf\xa3'))
        
        if is_video:
            if not local_file_path:
                tpath = os.path.join(TEMP_DIR, f"{job_id}.mp4")
                with open(tpath, "wb") as f: f.write(content)
                files_to_clean.append(tpath)
            
            del content
            gc.collect()

            db.update_progress(job_id, "Metadata", 15, "Extracting metadata...")
            vmeta = extract_video_metadata(tpath, 0)
            
            try:
                cmd = f"ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames,r_frame_rate -of default=noprint_wrappers=1:nokey=1 \"{tpath}\""
                out = subprocess.check_output(cmd, shell=True).decode().split()
                total, fps_str = int(out[0]), out[1]
                if '/' in fps_str:
                    num, den = map(float, fps_str.split('/'))
                    fps = num / den
                else:
                    fps = float(fps_str)
            except: total, fps = 100, 30.0
            
            n = int(np.clip((total/fps)/10, 3, 15))
            seg = total // n
            indices = [random.randint(max(1, i*seg), min(total-1, (i+1)*seg)) for i in range(n)]
            
            results = []
            for i, idx in enumerate(sorted(indices)):
                percent = 20 + int((i / len(indices)) * 70)
                seconds = idx / fps if fps > 0 else 0
                time_str = str(datetime.timedelta(seconds=int(seconds)))
                
                db.update_progress(job_id, f"Processing {time_str}", percent, f"Analyzing frame {i+1}/{len(indices)}...")
                res = await analyze_frame_video(job_id, idx, tpath, vmeta, time_str)
                if res: 
                    if len(results) == 0:
                        res['insights'].insert(0, create_insight("Metadatos", "metadata", "Video Info", "Propiedades del archivo", "", "", "", data=vmeta))
                    results.append(res)
                gc.collect()

            db.update_progress(job_id, "Finalizing", 95, "Aggregation complete.")
            db.update_job(job_id, "completed", result_data={
                "original_video_url": original_video_url,
                "type": "video",
                "frames": results
            })

        else:
            db.update_progress(job_id, "Analyzing", 30, "Analyzing image...")
            meta = extract_image_metadata(content, "input")
            
            ind_res, accum, g_mask, compound, raw_rgb, _ = await detector.process_image_async(content)
            
            db.update_progress(job_id, "Uploading", 80, "Saving results...")
            src_url = storage.save_visual_result(raw_rgb, job_id, 0, "source")
            comp_url = storage.save_visual_result(compound, job_id, 0, "compound")
            acc_url = storage.save_visual_result(accum, job_id, 0, "heatmap")
            msk_url = storage.save_visual_result(g_mask, job_id, 0, "mask")
            
            insights = [create_insight("Metadatos", "metadata", "Info", "Detalles", "", "", src_url, data=meta)]
            for r in ind_res:
                h_url = storage.save_visual_result(r['heatmap'], job_id, 0, f"{r['name']}_heatmap")
                m_url = storage.save_visual_result(r['mask'], job_id, 0, f"{r['name']}_mask")
                insights.append(create_insight(r['name'].upper(), "classic_algo", r['score'], DESCRIPTIONS.get(r['name'], ""), h_url, m_url, ""))
            
            score = float(np.max(accum))
            insights.append(create_insight("Veredicto", "classic_algo", score, "Final", acc_url, msk_url, comp_url, data={"overlay": comp_url}))
            
            db.update_job(job_id, "completed", result_data=[{
                "frame_index": 0, "original_frame": src_url, "insights": insights, "max_score": score
            }])

    except Exception as e:
        full_err = traceback.format_exc()
        logger.error(f"[{job_id}] CRITICAL FAIL: {full_err}")
        db.update_job(job_id, "failed", error_msg=full_err)
    finally:
        for p in files_to_clean:
            if os.path.exists(p):
                try: os.remove(p)
                except: pass
        gc.collect()

class InitUpload(BaseModel):
    filename: str
    total_chunks: int
    total_size: int
    file_hash: str

class FinalizeUpload(BaseModel):
    upload_id: str
    file_hash: str

@app.post("/upload/init")
async def init_upload(payload: InitUpload):
    upload_id = str(uuid.uuid4())
    session_dir = os.path.join(UPLOAD_DIR, upload_id)
    os.makedirs(session_dir, exist_ok=True)
    with open(os.path.join(session_dir, "meta.json"), "w") as f: json.dump(payload.dict(), f)
    return {"upload_id": upload_id, "status": "ready"}

@app.post("/upload/chunk")
async def upload_chunk(upload_id: str = Form(...), chunk_index: int = Form(...), chunk_data: UploadFile = File(...)):
    session_dir = os.path.join(UPLOAD_DIR, upload_id)
    if not os.path.exists(session_dir): raise HTTPException(404, "Session not found")
    chunk_path = os.path.join(session_dir, f"part_{chunk_index}")
    with open(chunk_path, "wb") as f: shutil.copyfileobj(chunk_data.file, f)
    return {"status": "received", "chunk_index": chunk_index}

@app.post("/upload/complete")
async def complete_upload(bg: BackgroundTasks, payload: FinalizeUpload):
    session_dir = os.path.join(UPLOAD_DIR, payload.upload_id)
    if not os.path.exists(session_dir): raise HTTPException(404, "Session not found")
    final_path = os.path.join(TEMP_DIR, f"{payload.upload_id}_merged.dat")
    try:
        with open(os.path.join(session_dir, "meta.json"), "r") as f: meta = json.load(f)
        with open(final_path, "wb") as outfile:
            for i in range(meta["total_chunks"]):
                part_path = os.path.join(session_dir, f"part_{i}")
                if not os.path.exists(part_path): raise HTTPException(400, f"Missing chunk {i}")
                with open(part_path, "rb") as infile: shutil.copyfileobj(infile, outfile)
        
        computed = calculate_file_hash(final_path)
        if computed != payload.file_hash:
            os.remove(final_path); shutil.rmtree(session_dir)
            raise HTTPException(400, "Hash mismatch.")

        shutil.rmtree(session_dir)
        job_id = str(uuid.uuid4())
        db.create_job(job_id)
        bg.add_task(pipeline_task, job_id, "", False, final_path)
        return {"job_id": job_id, "status": "queued"}
    except HTTPException as he: raise he
    except Exception as e:
        if os.path.exists(final_path): os.remove(final_path)
        raise HTTPException(500, f"Merge Error: {e}")

class Payload(BaseModel):
    input_data: str
    is_url: bool = False

@app.post("/submit_job")
async def submit_job(bg: BackgroundTasks, payload: Payload):
    job_id = str(uuid.uuid4())
    db.create_job(job_id)
    bg.add_task(pipeline_task, job_id, payload.input_data, payload.is_url)
    return {"job_id": job_id, "status": "queued"}

@app.get("/status/{job_id}")
async def check_status(job_id: str):
    job = db.get_job_status(job_id)
    if not job: raise HTTPException(404, detail="Job not found")
    return Response(content=json.dumps(job), media_type="application/json")
