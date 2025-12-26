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
