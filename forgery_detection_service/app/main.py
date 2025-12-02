import base64
import cv2
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from app.detector import ForgeryDetector

app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods
    allow_headers=["*"],  # Allows all headers
)

detector = ForgeryDetector(iterations=8) 

class DetectionRequest(BaseModel):
    image: str

def to_b64(img):
    if len(img.shape) == 2: # Heatmap
        img = (img * 255).astype(np.uint8)
        img = cv2.applyColorMap(img, cv2.COLORMAP_JET)
    else: # RGB
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    _, buf = cv2.imencode('.png', img)
    return base64.b64encode(buf).decode('utf-8')

import logging

# ... (imports)

# Add logging configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ... (FastAPI app and middleware)

@app.post("/detect")
async def detect(request: DetectionRequest):
    try:
        content = base64.b64decode(request.image)
        individual_results, prob_map, tampered_part = detector.process_image(content)
        
        # Process individual results
        for result in individual_results:
            result['heatmap'] = to_b64(result['heatmap'])

        score = float(np.max(prob_map))
        return {
            "summary": {
                "verdict": "TAMPERED" if score > 0.75 else "CLEAN",
                "score": score,
                "heatmap": to_b64(prob_map),
                "tampered_region": to_b64(tampered_part)
            },
            "algorithms": individual_results
        }
    except Exception as e:
        logger.error("Error processing image", exc_info=True)
        raise HTTPException(500, detail=str(e))
