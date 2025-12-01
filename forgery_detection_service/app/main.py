import base64
import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse
from app.detector import IterativeForgeryDetector

app = FastAPI()
detector = IterativeForgeryDetector(iterations=8) 

def to_b64(img):
    if len(img.shape) == 2: # Heatmap
        img = (img * 255).astype(np.uint8)
        img = cv2.applyColorMap(img, cv2.COLORMAP_JET)
    else: # RGB
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    _, buf = cv2.imencode('.png', img)
    return base64.b64encode(buf).decode('utf-8')

@app.post("/detect")
async def detect(file: UploadFile = File(...)):
    try:
        content = await file.read()
        _, prob_map, tampered_part = detector.process_image(content)
        
        score = float(np.max(prob_map))
        return {
            "verdict": "TAMPERED" if score > 0.75 else "CLEAN",
            "score": score,
            "heatmap": to_b64(prob_map),
            "tampered_region": to_b64(tampered_part)
        }
    except Exception as e:
        raise HTTPException(500, detail=str(e))
