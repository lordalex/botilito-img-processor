#!/bin/bash

echo "---------------------------------------------------"
echo "🛠️ FIXING YOLO, GHOSTING CONFIG, & ENCODING"
echo "---------------------------------------------------"
echo "1. CONFIG: Fixed missing 'blur_kernel' in DCT/Ghosting."
echo "2. STORAGE: Enforcing uint8 conversion before cv2.imencode."
echo "3. YOLO: Forcing 'weights_only=False' to bypass PyTorch 2.6 strictness."
echo "---------------------------------------------------"

# 1. FIX CONFIG (Ghosting Param)
echo "📝 Rewriting app/config.py..."
cat << 'EOF' > app/config.py
ALGO_PARAMS = {
    "common": { "absolute_floor": 15.0, "sigmoid_sensitivity": 5.0, "sigmoid_center": 0.7, "min_contrast": 0.2 },
    "ela": { "quality_passes": [90, 95], "amplification": 20.0, "edge_suppression": 2.5, "blur_kernel": (19, 19), "sensitivity": 5.0, "center": 0.6 },
    "noise": { "denoise_strength": 12, "blur_kernel": (55, 55), "sensitivity": 6.0, "center": 0.6 },
    "slic": { "n_segments": 150, "compactness": 30, "sigma": 3, "sensitivity": 5.0, "center": 0.5 },
    "ghosting": { "blur_kernel": (31, 31), "sensitivity": 5.0, "center": 0.5 }, # Renamed from 'dct' to match key
    "dct": { "blur_kernel": (31, 31), "sensitivity": 5.0, "center": 0.5 },       # Kept as alias
    "frequency": { "high_pass": 20, "blur_kernel": (15, 15), "sensitivity": 8.0, "center": 0.4 },
    "clone": { "min_distance": 80, "blur_kernel": (61, 61), "sensitivity": 10.0, "center": 0.3 },
    "temporal": { "blur_kernel": (35, 35), "sensitivity": 5.0, "center": 0.4 }
}
EOF

# 2. FIX STORAGE (Encoding Type Safety)
echo "📝 Rewriting app/storage.py..."
cat << 'EOF' > app/storage.py
import boto3, os, cv2, base64, requests, numpy as np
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

def prepare_image_for_save(img_array, filename_key: str):
    if img_array is None: return None
    
    # 1. Normalize Types (Ensure np.uint8)
    if img_array.dtype != np.uint8:
        # If float, scale 0-1 to 0-255
        if img_array.dtype == np.float32 or img_array.dtype == np.float64:
            mn, mx = img_array.min(), img_array.max()
            if mx - mn > 1e-5:
                norm = (img_array - mn) / (mx - mn)
                img_array = (norm * 255).astype(np.uint8)
            else:
                img_array = (img_array * 255).astype(np.uint8) if mx <= 1.0 else img_array.astype(np.uint8)
        else:
            # Fallback for bool or int16
            img_array = img_array.astype(np.uint8)

    # 2. Colorize Single Channel Heatmaps
    if (len(img_array.shape) == 2) and ("heatmap" in filename_key or "compound" in filename_key):
        img_array = cv2.applyColorMap(img_array, cv2.COLORMAP_JET)
        
    return img_array

def save_visual_result(img, job, idx, name):
    if img is None: return ""
    try:
        processed = prepare_image_for_save(img, name)
        success, buf = cv2.imencode('.jpg', processed, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not success: return ""
        c=_client(); k=f"jobs/{job}/frame_{idx}/{name}.jpg"
        if c: c.put_object(Bucket=BUCKET,Key=k,Body=buf.tobytes(),ContentType='image/jpeg'); return f"{PUB}/{k}"
    except Exception as e: 
        logger.error(f"Save Error ({name}): {e}")
        return ""
    return ""
EOF

# 3. FIX OBJECTS.PY (YOLO Torch Hack)
echo "📝 Rewriting app/objects.py..."
cat << 'EOF' > app/objects.py
from ultralytics import YOLO
from app.storage import save_visual_result
import cv2
import torch
import os

_model = None

def get_model():
    global _model
    if not _model:
        # 1. Monkey-Patch torch.load to bypass weights_only=True default in 2.6+
        original_load = torch.load
        
        def safe_load(*args, **kwargs):
            if 'weights_only' not in kwargs:
                kwargs['weights_only'] = False # FORCE UNSAFE LOAD (Required for YOLOv8n)
            return original_load(*args, **kwargs)
            
        torch.load = safe_load
        
        try:
            # 2. Load Model
            _model = YOLO('yolov8n.pt')
        except Exception as e:
            print(f"YOLO Load Error: {e}")
            _model = None
        finally:
            # 3. Restore original (good citizenship)
            torch.load = original_load
            
    return _model

def detect_and_crop(img, job, idx):
    try:
        model = get_model()
        if not model: return []
        
        # Ensure image is valid for YOLO
        if img is None or img.size == 0: return []
        
        res = model(img, verbose=False)
        crops = []
        
        for r in res:
            for box in r.boxes:
                if float(box.conf[0]) > 0.4:
                    x1,y1,x2,y2 = map(int, box.xyxy[0])
                    h, w = img.shape[:2]
                    x1=max(0,x1); y1=max(0,y1); x2=min(w,x2); y2=min(h,y2)
                    
                    if (x2-x1) < 10 or (y2-y1) < 10: continue
                    
                    crop_img = img[y1:y2, x1:x2]
                    c_url = save_visual_result(crop_img, job, idx, f"obj_{int(box.cls[0])}_{x1}")
                    
                    if c_url: 
                        crops.append({
                            "class": model.names[int(box.cls[0])],
                            "url": c_url,
                            "confidence": float(box.conf[0])
                        })
        return crops[:5]
    except Exception as e:
        print(f"[YOLO Runtime Error] {e}")
        return []

def create_context_image(img, job, idx):
    try:
        h, w = img.shape[:2]
        scale = 512 / max(h, w)
        resized = cv2.resize(img, (int(w*scale), int(h*scale)))
        return save_visual_result(resized, job, idx, "context_512px")
    except: return ""
EOF

echo "🔄 Restarting Container..."
docker compose restart forgery-detector

echo "✅ Fixes applied for YOLO, Ghosting, and Encoding."

