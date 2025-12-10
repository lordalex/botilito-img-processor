import base64
import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from app.detector import ForgeryDetector
import os
import subprocess
import random
import logging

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

VIDEO_EXTENSIONS = ["mp4", "avi", "mov", "mkv"]

def to_b64(img):
    if len(img.shape) == 2: # Heatmap
        img = (img * 255).astype(np.uint8)
        img = cv2.applyColorMap(img, cv2.COLORMAP_JET)
    else: # RGB
        img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    _, buf = cv2.imencode('.png', img)
    return base64.b64encode(buf).decode('utf-8')

# Add logging configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@app.post("/detect")
async def detect(file: UploadFile = File(...)):
    try:
        filename = file.filename
        file_ext = filename.split(".")[-1].lower()
        content = await file.read()

        if file_ext in VIDEO_EXTENSIONS:
            # Handle video
            with open(filename, "wb") as f:
                f.write(content)

            # Get total frames
            ffprobe_cmd = f"ffprobe -v error -select_streams v:0 -show_entries stream=nb_frames -of default=noprint_wrappers=1:nokey=1 {filename}"
            total_frames_str = subprocess.check_output(ffprobe_cmd, shell=True).decode("utf-8").strip()
            if not total_frames_str: # Fallback for streams that don't have nb_frames
                ffprobe_cmd = f"ffprobe -v error -select_streams v:0 -count_packets -show_entries stream=nb_read_packets -of csv=p=0 {filename}"
                total_frames_str = subprocess.check_output(ffprobe_cmd, shell=True).decode("utf-8").strip()
            total_frames = int(total_frames_str)
            
            # Sample 15 random frames
            num_frames_to_sample = min(15, total_frames)
            frame_indices = sorted(random.sample(range(total_frames), num_frames_to_sample))

            results = []
            for i, frame_index in enumerate(frame_indices):
                # Extract frame
                frame_filename = f"frame_{i}.png"
                ffmpeg_cmd = f"ffmpeg -i {filename} -vf \"select=eq(n\,{frame_index})\" -vframes 1 {frame_filename}"
                subprocess.run(ffmpeg_cmd, shell=True, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                with open(frame_filename, "rb") as f_frame:
                    frame_content = f_frame.read()
                
                individual_results, prob_map, tampered_part = detector.process_image(frame_content)
                
                # Process individual results
                for result in individual_results:
                    result['heatmap'] = to_b64(result['heatmap'])

                score = float(np.max(prob_map))
                results.append({
                    "summary": {
                        "verdict": "TAMPERED" if score > 0.75 else "CLEAN",
                        "score": score,
                        "heatmap": to_b64(prob_map),
                        "tampered_region": to_b64(tampered_part)
                    },
                    "algorithms": individual_results,
                    "frame_index": frame_index
                })
                os.remove(frame_filename)
            
            os.remove(filename)
            return results

        else:
            # Handle image
            individual_results, prob_map, tampered_part = detector.process_image(content)
            
            # Process individual results
            for result in individual_results:
                result['heatmap'] = to_b64(result['heatmap'])

            score = float(np.max(prob_map))
            return [{
                "summary": {
                    "verdict": "TAMPERED" if score > 0.75 else "CLEAN",
                    "score": score,
                    "heatmap": to_b64(prob_map),
                    "tampered_region": to_b64(tampered_part)
                },
                "algorithms": individual_results
            }]
    except Exception as e:
        logger.error("Error processing file", exc_info=True)
        raise HTTPException(500, detail=str(e))