from ultralytics import YOLO
from app.storage import save_visual_result
from app.logger import get_logger
import cv2
import torch
import traceback

logger = get_logger("Objects")
_model = None

def get_model():
    global _model
    if not _model:
        logger.info("Initializing YOLO Model...")
        original_load = torch.load
        
        def safe_load(*args, **kwargs):
            if 'weights_only' not in kwargs:
                kwargs['weights_only'] = False
            return original_load(*args, **kwargs)
            
        torch.load = safe_load
        try:
            _model = YOLO('yolov8n.pt')
            logger.info("YOLO Model Loaded Successfully")
        except Exception as e:
            logger.critical(f"YOLO Load Error: {traceback.format_exc()}")
            _model = None
        finally:
            torch.load = original_load
    return _model

def detect_and_crop(img, job, idx):
    logger.debug(f"Starting Object Detection for job {job}...")
    try:
        model = get_model()
        if not model: 
            logger.error("Model not available.")
            return []
        
        if img is None or img.size == 0: 
            logger.warning("Input image for object detection is invalid.")
            return []
        
        # Run Inference
        logger.debug("Running YOLO inference...")
        res = model(img, verbose=False)
        logger.debug(f"Inference complete. Found {len(res)} result sets.")
        
        crops = []
        for r in res:
            logger.debug(f"Processing boxes: {len(r.boxes)}")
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
        logger.info(f"Object Detection Complete. Found {len(crops)} crops.")
        return crops[:5]
    except Exception as e:
        logger.error(f"[YOLO Runtime Error] {traceback.format_exc()}")
        return []

def create_context_image(img, job, idx):
    try:
        h, w = img.shape[:2]
        scale = 512 / max(h, w)
        resized = cv2.resize(img, (int(w*scale), int(h*scale)))
        return save_visual_result(resized, job, idx, "context_512px")
    except Exception as e:
        logger.error(f"Context Image Fail: {e}")
        return ""
