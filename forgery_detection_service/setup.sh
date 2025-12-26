#!/bin/bash

echo "---------------------------------------------------"
echo "🏭 RECONSTRUCTING IMAGE NODE (FIXED DEPS)"
echo "---------------------------------------------------"

# 1. PREPARE DIRECTORY
rm -rf app
mkdir -p app

# 2. REQUIREMENTS
cat << 'EOF' > requirements.txt
fastapi==0.95.1
uvicorn==0.22.0
sqlalchemy==2.0.12
psycopg2-binary==2.9.6
python-multipart==0.0.6
requests==2.28.2
boto3==1.26.115
numpy==1.24.3
opencv-python-headless==4.7.0.72
scikit-image==0.20.0
scipy==1.10.1
Pillow==9.5.0
pywavelets==1.4.1
ultralytics==8.0.196
EOF

# 3. DOCKERFILE (Fixed Package Name)
cat << 'EOF' > Dockerfile
FROM python:3.10-slim

# Install system dependencies for OpenCV & YOLO
# 'libgl1' replaces 'libgl1-mesa-glx' in newer Debian versions
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    wget \
    gnupg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

CMD ["sh", "-c", "python3 -m app.migrate_db && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
EOF

# 4. DOCKER COMPOSE
cat << 'EOF' > docker-compose.yml
services:
  forgery-detector:
    build: .
    ports: ["8000:8000"]
    environment:
      - DATABASE_URL=${DATABASE_URL:-postgresql://postgres:postgres@db:5432/forgery_db}
      - R2_ACCOUNT_ID=${R2_ACCOUNT_ID}
      - R2_ACCESS_KEY_ID=${R2_ACCESS_KEY_ID}
      - R2_SECRET_ACCESS_KEY=${R2_SECRET_ACCESS_KEY}
      - R2_BUCKET_NAME=${R2_BUCKET_NAME}
      - R2_PUBLIC_URL=${R2_PUBLIC_URL}
    depends_on: [db]
    volumes:
      - /tmp/uploads:/tmp/uploads

  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: ${DB_PASSWORD:-postgres}
      POSTGRES_DB: forgery_db
    volumes: [postgres_data:/var/lib/postgresql/data]
    
volumes:
  postgres_data:
EOF

# 5. CONFIG
cat << 'EOF' > app/config.py
ALGO_PARAMS = {
    "common": { "absolute_floor": 15.0, "sigmoid_sensitivity": 5.0, "sigmoid_center": 0.7, "min_contrast": 0.2 },
    "ela": { "quality_passes": [90, 95], "amplification": 20.0, "edge_suppression": 2.5, "blur_kernel": (19, 19), "sensitivity": 5.0, "center": 0.6 },
    "noise": { "denoise_strength": 12, "blur_kernel": (55, 55), "sensitivity": 6.0, "center": 0.6 },
    "slic": { "n_segments": 150, "compactness": 30, "sigma": 3, "sensitivity": 5.0, "center": 0.5 },
    "dct": { "blur_kernel": (31, 31), "sensitivity": 5.0, "center": 0.5 },
    "frequency": { "high_pass": 20, "blur_kernel": (15, 15), "sensitivity": 8.0, "center": 0.4 },
    "clone": { "min_distance": 80, "blur_kernel": (61, 61), "sensitivity": 10.0, "center": 0.3 },
    "temporal": { "blur_kernel": (35, 35), "sensitivity": 5.0, "center": 0.4 }
}
EOF

# 6. SCENE ANALYSIS
cat << 'EOF' > app/scene.py
import cv2
import numpy as np
from skimage.measure import shannon_entropy

def analyze_scene_complexity(gray_image):
    entropy = shannon_entropy(gray_image)
    edges = cv2.Canny(gray_image, 100, 200)
    edge_density = np.count_nonzero(edges) / (edges.size + 1e-5)
    
    mode = "standard"
    modifiers = {"floor_mult": 1.0, "suppression_mult": 1.0, "center_shift": 0.0}

    if entropy > 7.0 or edge_density > 0.15: # Nature
        mode = "nature"
        modifiers = {"floor_mult": 3.0, "suppression_mult": 2.0, "center_shift": 0.15}
    elif entropy < 5.5 and edge_density < 0.05: # Synthetic
        mode = "synthetic"
        modifiers = {"floor_mult": 0.5, "suppression_mult": 0.5, "center_shift": -0.1}

    return mode, modifiers, {"entropy": entropy, "edge_density": edge_density}
EOF

# 7. UTILITIES
cat << 'EOF' > app/logger.py
import logging, sys
def get_logger(name):
    l=logging.getLogger(name); l.setLevel(logging.INFO); h=logging.StreamHandler(sys.stdout); h.setFormatter(logging.Formatter('%(asctime)s-%(name)s-%(message)s')); l.addHandler(h); return l
EOF
cat << 'EOF' > app/database.py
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
def update_job(job_id,s,res=None,err=None): db=SessionLocal();j=db.query(Job).filter_by(job_id=job_id).first(); (j.status,j.result,j.error)=(s,res,err) if j else None; db.commit(); db.close()
def update_progress(job_id,step,pct): db=SessionLocal();j=db.query(Job).filter_by(job_id=job_id).first(); j.progress={"step":step,"percent":pct} if j else None; db.commit(); db.close()
def get_job_status(job_id): db=SessionLocal();j=db.query(Job).filter_by(job_id=job_id).first();db.close(); return {"job_id":j.job_id,"status":j.status,"result":j.result,"progress":j.progress,"error":j.error} if j else None
EOF
cat << 'EOF' > app/migrate_db.py
from app.database import Base,engine;import time
if __name__=="__main__":
    for _ in range(5):
        try:Base.metadata.create_all(bind=engine);print("DB Ready");break
        except:time.sleep(2)
EOF

# 8. STORAGE (R2)
cat << 'EOF' > app/storage.py
import boto3, os, cv2, base64, requests
from app.logger import get_logger
logger=get_logger("Storage")
R2_ACC=os.getenv("R2_ACCOUNT_ID"); R2_KEY=os.getenv("R2_ACCESS_KEY_ID"); R2_SEC=os.getenv("R2_SECRET_ACCESS_KEY"); BUCKET=os.getenv("R2_BUCKET_NAME"); PUB=os.getenv("R2_PUBLIC_URL")
def _client(): return boto3.client('s3', endpoint_url=f"https://{R2_ACC}.r2.cloudflarestorage.com", aws_access_key_id=R2_KEY, aws_secret_access_key=R2_SEC) if R2_ACC else None
def download_input(src, is_url): 
    if is_url: return requests.get(src, timeout=60).content
    return base64.b64decode(src.split(',',1)[1] if ',' in src else src)
def upload_file(path, job, name, ctype="application/octet-stream"):
    c=_client(); k=f"jobs/{job}/{name}"
    try: 
        with open(path,"rb") as f: c.put_object(Bucket=BUCKET,Key=k,Body=f,ContentType=ctype)
        return f"{PUB}/{k}"
    except: return ""
def save_visual_result(img, job, idx, name):
    if img is None: return ""
    success, buf = cv2.imencode('.jpg', img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not success: return ""
    c=_client(); k=f"jobs/{job}/frame_{idx}/{name}.jpg"
    try: c.put_object(Bucket=BUCKET,Key=k,Body=buf.tobytes(),ContentType='image/jpeg'); return f"{PUB}/{k}"
    except: return ""
EOF

# 9. OBJECT DETECTION
cat << 'EOF' > app/objects.py
from ultralytics import YOLO
from app.storage import save_visual_result
import cv2
_model=None
def get_model(): global _model; _model = YOLO('yolov8n.pt') if not _model else _model; return _model
def detect_and_crop(img, job, idx):
    model=get_model(); res=model(img, verbose=False)
    crops=[]
    for r in res:
        for box in r.boxes:
            if float(box.conf[0])>0.4:
                x1,y1,x2,y2=map(int,box.xyxy[0])
                c_url=save_visual_result(img[y1:y2, x1:x2], job, idx, f"obj_{int(box.cls[0])}_{x1}")
                if c_url: crops.append({"class":model.names[int(box.cls[0])],"url":c_url})
    return crops[:5]
def create_context_image(img, job, idx):
    h,w=img.shape[:2]; s=512/max(h,w)
    return save_visual_result(cv2.resize(img,(int(w*s),int(h*s))), job, idx, "context_512px")
EOF

# 10. ALGORITHMS
cat << 'EOF' > app/algorithms.py
import numpy as np; import cv2; from skimage.segmentation import slic; from skimage.util import img_as_float; from skimage import graph; from scipy.spatial.distance import euclidean; from PIL import Image; import io; import pywt; from app.config import ALGO_PARAMS

def sigmoid_normalize(heatmap, params=None, raw_max=None, modifiers=None):
    if heatmap is None: return np.zeros((10,10), float)
    if not modifiers: modifiers={"floor_mult":1,"suppression_mult":1,"center_shift":0}
    d=ALGO_PARAMS["common"]; sens=params.get("sensitivity",5) if params else 5
    floor=d["absolute_floor"]*modifiers["floor_mult"]; center=d["sigmoid_center"]+modifiers["center_shift"]
    heatmap=np.nan_to_num(heatmap,0); 
    if raw_max is not None and raw_max<floor: return np.zeros_like(heatmap)
    heatmap=np.maximum(heatmap-(np.median(heatmap)*modifiers["suppression_mult"]),0)
    mn,mx=np.percentile(heatmap,5),np.percentile(heatmap,99)
    if (mx-mn)<d["min_contrast"]: return np.zeros_like(heatmap)
    norm=np.clip((heatmap-mn)/(mx-mn),0,1)
    return 1/(1+np.exp(-sens*(norm-center)))

def run_slic_detection(rgb,gray,p=None,mods=None):
    if not p: p=ALGO_PARAMS["slic"]
    try:
        segs=slic(img_as_float(rgb),n_segments=p["n_segments"],compactness=p["compactness"],sigma=p["sigma"],start_label=1)
        lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB); u=np.unique(segs)
        if len(u)<2: return np.zeros_like(gray,float)
        vals=np.zeros((u.max()+1,3)); 
        for s in u: vals[s]=np.mean(lab[segs==s],axis=0)
        rag=graph.RAG(segs); h=np.zeros(gray.shape,float)
        for n in rag.nodes:
            if n==0: continue
            diffs=[np.linalg.norm(vals[n]-vals[x])/(np.linalg.norm(vals[n])+np.linalg.norm(vals[x])+1e-5) for x in rag.neighbors(n)]
            if diffs: h[segs==n]=np.mean(diffs)
        return sigmoid_normalize(h,p,modifiers=mods)
    except: return np.zeros_like(gray,float)

def run_ela_detection(pil,q=90,p=None,mods=None):
    if not p: p=ALGO_PARAMS["ela"]
    def diff(q):
        b=io.BytesIO(); c=Image.new(pil.mode,pil.size); c.paste(pil); c.save(b,'JPEG',quality=q); b.seek(0); r=Image.open(b)
        o=pil.convert('RGB'); r=r.convert('RGB')
        return np.mean(np.abs(np.array(o).astype(float)-np.array(r).astype(float)), axis=2)
    try:
        accum=np.zeros_like(np.array(pil.convert('L')),float)
        for q in p["quality_passes"]: accum+=diff(q)
        avg=accum/len(p["quality_passes"]); raw=np.max(avg)
        g=np.array(pil.convert('L')).astype(float); gx=cv2.Sobel(g,cv2.CV_64F,1,0); gy=cv2.Sobel(g,cv2.CV_64F,0,1); e=np.sqrt(gx**2+gy**2)
        ew=p["edge_suppression"]*(np.mean(avg)/(np.mean(e)+1e-5))
        sup=np.maximum(avg-(e*ew),0)
        return sigmoid_normalize(cv2.GaussianBlur(sup,p["blur_kernel"],0)*p["amplification"]*5, p, raw_max=raw*p["amplification"], modifiers=mods)
    except: return np.zeros((pil.size[1],pil.size[0]),float)

def run_noise_detection(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["noise"]
    d=cv2.fastNlMeansDenoising(g,None,p["denoise_strength"],7,21)
    res=cv2.absdiff(g,d).astype(float)
    mu=cv2.blur(g.astype(float),(25,25)); mu2=cv2.blur(g.astype(float)**2,(25,25)); std=np.sqrt(np.abs(mu2-mu**2))
    norm=res/(std+30.0); feat=cv2.GaussianBlur(norm,p["blur_kernel"],0)
    return sigmoid_normalize(feat,p,raw_max=np.max(feat)*100,modifiers=mods)

def run_frequency_analysis(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["frequency"]
    if mods and mods.get("floor_mult",1)>1.5: return np.zeros_like(g,float)
    f=np.fft.fft2(g.astype(float)); s=np.fft.fftshift(f); m=20*np.log(np.abs(s)+1e-5)
    r,c=g.shape; cr,cc=r//2,c//2; mask=p["high_pass"]; m[cr-mask:cr+mask,cc-mask:cc+mask]=0
    b=cv2.GaussianBlur(m,(5,5),0); std=np.std(b); score=1.0 if std>0 and (np.max(b)/std)>7.0 else 0.0
    return sigmoid_normalize(np.full(g.shape,score*255,float),p,modifiers=mods)

def run_dct_analysis(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["dct"]
    h,w=g.shape; hc,wc=(h//8)*8,(w//8)*8; g=g[:hc,:wc]
    rd=np.abs(g[8:,:]-g[:-8,:]); cd=np.abs(g[:,8:]-g[:,:-8])
    gm=np.zeros_like(g,float); gm[8:,:]+=rd; gm[:,8:]+=cd
    return sigmoid_normalize(cv2.GaussianBlur(gm,p["blur_kernel"],0),p,raw_max=np.max(gm),modifiers=mods)

def run_copy_move_detection(img,p=None,mods=None):
    if not p: p=ALGO_PARAMS["clone"]
    orb=cv2.ORB_create(nfeatures=1500,scoreType=cv2.ORB_FAST_SCORE)
    kp,des=orb.detectAndCompute(img,None); h=np.zeros(img.shape[:2],float)
    if des is None or len(des)<5: return h
    try:
        matches=cv2.BFMatcher(cv2.NORM_HAMMING,crossCheck=False).knnMatch(des,des,k=2); count=0
        for m,n in matches:
            if m.distance<0.7*n.distance:
                p1,p2=kp[m.queryIdx].pt,kp[m.trainIdx].pt
                if euclidean(p1,p2)>p["min_distance"]:
                    cv2.line(h,(int(p1[0]),int(p1[1])),(int(p2[0]),int(p2[1])),1,2)
                    cv2.circle(h,(int(p1[0]),int(p1[1])),20,1,-1); cv2.circle(h,(int(p2[0]),int(p2[1])),20,1,-1)
                    count+=1
        if count<4: return np.zeros_like(h)
        return sigmoid_normalize(cv2.GaussianBlur(h,p["blur_kernel"],0),p,modifiers=mods)
    except: return h

def run_temporal_analysis(frames,p=None,mods=None):
    if not p: p=ALGO_PARAMS["temporal"]
    if len(frames)<3: return None
    idx=len(frames)//2; tgt=cv2.cvtColor(frames[idx],cv2.COLOR_BGR2GRAY); acc=np.zeros_like(tgt,float); valid=0
    for i in range(len(frames)):
        if i==idx: continue
        acc+=cv2.absdiff(tgt,cv2.cvtColor(frames[i],cv2.COLOR_BGR2GRAY)); valid+=1
    return sigmoid_normalize(cv2.GaussianBlur(acc/valid,p["blur_kernel"],0),p,modifiers=mods) if valid>0 else None
EOF

# 11. DETECTOR
echo "📝 Writing app/detector.py..."
cat << 'EOF' > app/detector.py
import numpy as np; import cv2; import asyncio; from concurrent.futures import ThreadPoolExecutor; from PIL import Image; from . import algorithms; from app.config import ALGO_PARAMS; from app.scene import analyze_scene_complexity; from app.logger import get_logger
logger=get_logger("Detector")
class ForgeryDetector:
    def __init__(self, iterations=1): self.iterations=iterations; self.executor=ThreadPoolExecutor(max_workers=1)
    def _run(self, name, func, *args):
        try:
            if not args: return name,None,None
            mods=args[-1]; real=args[:-1]; p=ALGO_PARAMS.get(name,ALGO_PARAMS["common"])
            h=func(*real,p=p,mods=mods)
            if h is None: return name,None,None
            rm=np.max(h); logger.info(f"[{name}] Raw:{rm:.3f}"); t=min(p.get("center",0.5)+mods.get("center_shift",0)+0.05,0.95)
            return name,h,(h>t).astype(np.uint8)*255
        except Exception as e: logger.error(f"{name} Fail: {e}"); return name,None,None
    async def process_image_async(self, ibytes, frames=None):
        n=np.frombuffer(ibytes,np.uint8); bgr=cv2.imdecode(n,cv2.IMREAD_COLOR)
        if bgr is None: raise ValueError("Decode Fail")
        rgb=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB); gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY); pil=Image.fromarray(rgb)
        mode,mods,stats=analyze_scene_complexity(gray); logger.info(f"Scene: {mode}")
        loop=asyncio.get_running_loop()
        tasks=[
            loop.run_in_executor(self.executor, self._run, 'slic', algorithms.run_slic_detection, rgb, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'ela', algorithms.run_ela_detection, pil, 90, mods),
            loop.run_in_executor(self.executor, self._run, 'noise', algorithms.run_noise_detection, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'ghosting', algorithms.run_dct_analysis, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'frequency', algorithms.run_frequency_analysis, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'clone', algorithms.run_copy_move_detection, bgr, mods)
        ]
        if frames: tasks.append(loop.run_in_executor(self.executor, self._run, 'temporal', algorithms.run_temporal_analysis, frames, mods))
        res=await asyncio.gather(*tasks); accum=np.zeros(gray.shape,float); ind=[]; valid=0
        for n,h,m in res:
            if h is None: continue
            if h.shape!=gray.shape: h=cv2.resize(h,(gray.shape[1],gray.shape[0])); m=cv2.resize(m,(gray.shape[1],gray.shape[0]))
            ind.append({'name':n,'score':float(np.max(h)),'heatmap':h,'mask':m})
            w=2.0 if n in ['clone','frequency'] else 1.0; accum+=(h*w); valid+=w
        if valid>0: accum/=valid
        accum=algorithms.sigmoid_normalize(accum,params={"sensitivity":5,"center":0.25},modifiers=mods)
        mask=(accum>0.5).astype(np.uint8)*255
        a=accum; a3=cv2.merge([a,a,a]); red=np.zeros_like(rgb); red[:]=[255,0,0]
        comp=(rgb.astype(float)*(1-a3)+red.astype(float)*a3).astype(np.uint8)
        return ind, accum, mask, comp, rgb, gray, {"mode":mode,**stats}
EOF

# 12. METADATA
echo "📝 Writing app/metadata.py..."
cat << 'EOF' > app/metadata.py
import json, io, subprocess
from PIL import Image, ExifTags
def _clean(v): 
    if isinstance(v,bytes): 
        try: return v.decode('utf-8','ignore').strip().replace('\x00','')
        except: return "binary"
    return str(v).strip().replace('\x00','')
def extract_image_metadata(cnt, fname):
    meta={"filename":fname,"size":len(cnt),"software_detected":False,"exif":{}}
    try:
        p=Image.open(io.BytesIO(cnt)); meta.update({"width":p.width,"height":p.height,"format":p.format})
        exif=p._getexif() or {}
        for k,v in exif.items():
            key=ExifTags.TAGS.get(k,k); val=_clean(v); meta["exif"][str(key)]=val
            if "adobe" in val.lower() or "photoshop" in val.lower(): meta["software_detected"]=True
    except: pass
    return meta
def extract_video_metadata(path, sz):
    m={"filename":path,"size":sz}; 
    try: 
        o=subprocess.check_output(f"ffprobe -v quiet -print_format json -show_format -show_streams \"{path}\"",shell=True).decode('utf-8','ignore').replace('\x00','')
        d=json.loads(o); m.update(d.get("format",{}))
    except: pass
    return m
EOF

# 13. MAIN API
echo "📝 Writing app/main.py..."
cat << 'EOF' > app/main.py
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
EOF

echo "🔄 Rebuilding Container..."
docker compose down -v
docker compose build --no-cache forgery-detector

echo "✅ Image Node Reconstructed."

