#!/bin/bash

# ==============================================================================
# ROBUST FORGERY DETECTION SERVICE SETUP
# ==============================================================================
# This script builds the project structure, generates code, attempts to set up
# a local environment (gracefully skipping if it fails), and builds a Docker image.
# ==============================================================================

PROJECT_NAME="forgery_detection_service"
IMAGE_NAME="forgery-detector"
APP_DIR="$PROJECT_NAME/app"

# Helper function for status messages
log() { echo -e "\033[1;34m[INFO]\033[0m $1"; }
warn() { echo -e "\033[1;33m[WARN]\033[0m $1"; }
err()  { echo -e "\033[1;31m[ERR ]\033[0m $1"; }

# 1. Prepare Directory Structure
log "Creating project directories..."
mkdir -p "$APP_DIR"
touch "$APP_DIR/__init__.py"

# ==============================================================================
# 2. GENERATE FILES
# ==============================================================================

log "Generating requirements.txt..."
cat << 'EOF' > "$PROJECT_NAME/requirements.txt"
fastapi>=0.104.0
uvicorn>=0.24.0
python-multipart>=0.0.6
numpy>=1.26.0
scikit-image>=0.22.0
scikit-learn>=1.3.0
opencv-python-headless>=4.8.0
scipy>=1.11.0
EOF

log "Generating Core Logic (detector.py)..."
cat << 'EOF' > "$APP_DIR/detector.py"
import numpy as np
import cv2
import random
from skimage.feature import hog
from skimage.segmentation import slic
from skimage.util import img_as_float
from skimage import color
from scipy.spatial.distance import euclidean

class IterativeForgeryDetector:
    def __init__(self, iterations=10):
        self.iterations = iterations
        # Configuration Ranges for Permutation
        self.param_ranges = {
            'n_segments': (50, 250),
            'compactness': (5, 30),
            'sigma': (0.5, 1.5)
        }

    def get_features(self, image_gray):
        # 1. Gradient Magnitude
        dx = cv2.Sobel(image_gray, cv2.CV_64F, 1, 0, ksize=3)
        dy = cv2.Sobel(image_gray, cv2.CV_64F, 0, 1, ksize=3)
        grad_mag = np.sqrt(dx**2 + dy**2)
        
        # Robust normalization
        p5, p95 = np.percentile(grad_mag, 5), np.percentile(grad_mag, 95)
        grad_mag = np.clip((grad_mag - p5) / (p95 - p5 + 1e-8), 0, 1)

        # 2. HOG Energy
        _, hog_image = hog(image_gray, orientations=9, pixels_per_cell=(8, 8),
                           cells_per_block=(2, 2), visualize=True, block_norm='L2-Hys')
        
        p5, p95 = np.percentile(hog_image, 5), np.percentile(hog_image, 95)
        hog_image = np.clip((hog_image - p5) / (p95 - p5 + 1e-8), 0, 1)
        
        return grad_mag, hog_image

    def single_pass(self, image, gray_shape, grad_map, hog_map, params):
        segments = slic(img_as_float(image), 
                        n_segments=params['n_segments'], 
                        compactness=params['compactness'], 
                        sigma=params['sigma'],
                        start_label=1)
        
        unique_segments = np.unique(segments)
        segment_features = []
        seg_stats = {}

        # Profile Segments
        for seg_val in unique_segments:
            mask = (segments == seg_val)
            stats = [
                np.mean(grad_map[mask]), np.std(grad_map[mask]),
                np.mean(hog_map[mask]), np.std(hog_map[mask])
            ]
            segment_features.append(stats)
            seg_stats[seg_val] = stats
            
        segment_features = np.array(segment_features)
        
        # Calculate Deviation from Median
        global_center = np.median(segment_features, axis=0)
        heatmap_pass = np.zeros(gray_shape, dtype=float)
        
        dists = [euclidean(stats, global_center) for stats in segment_features]
        dists = np.array(dists)
        
        if dists.max() > 0:
            dists = (dists - dists.min()) / (dists.max() - dists.min())
        else:
            dists = np.zeros_like(dists)
            
        for i, seg_val in enumerate(unique_segments):
            heatmap_pass[segments == seg_val] = dists[i]
            
        return heatmap_pass

    def process_image(self, image_bytes):
        nparr = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if image is None: raise ValueError("Invalid image")
            
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        gray = color.rgb2gray(image_rgb)
        
        grad_map, hog_map = self.get_features(gray)
        accumulator = np.zeros(gray.shape, dtype=float)
        
        for _ in range(self.iterations):
            params = {
                'n_segments': random.randint(*self.param_ranges['n_segments']),
                'compactness': random.uniform(*self.param_ranges['compactness']),
                'sigma': random.uniform(*self.param_ranges['sigma'])
            }
            accumulator += self.single_pass(image_rgb, gray.shape, grad_map, hog_map, params)
            
        final_prob = accumulator / self.iterations
        final_prob = (final_prob - final_prob.min()) / (final_prob.max() - final_prob.min() + 1e-8)
        
        mask = final_prob > 0.75
        tampered_section = np.zeros_like(image_rgb)
        tampered_section[mask] = image_rgb[mask]
        
        return image_rgb, final_prob, tampered_section
EOF

log "Generating API Server (main.py)..."
cat << 'EOF' > "$APP_DIR/main.py"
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
EOF

log "Generating Dockerfile..."
cat << 'EOF' > "$PROJECT_NAME/Dockerfile"
FROM python:3.10-slim
WORKDIR /code

# Install system dependencies for OpenCV
RUN apt-get update && apt-get install -y \
    libglib2.0-0 libsm6 libxext6 libxrender-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
EOF

# ==============================================================================
# 3. LOCAL ENVIRONMENT SETUP (Fail-Safe)
# ==============================================================================
log "Setting up Local Virtual Environment..."
cd "$PROJECT_NAME" || exit

# Attempt to detect if venv is available
if ! python3 -m venv test_venv_check >/dev/null 2>&1; then
    warn "Python 'venv' module seems missing."
    if [ -x "$(command -v apt-get)" ]; then
        log "Attempting to install 'python3-venv' (requires sudo)..."
        if sudo apt-get update && sudo apt-get install -y python3-venv; then
            log "Dependency installed successfully."
        else
            warn "Could not install python3-venv. Skipping local setup."
            SKIP_LOCAL=1
        fi
    else
        warn "Package manager not found. Skipping local setup."
        SKIP_LOCAL=1
    fi
else
    rm -rf test_venv_check
fi

if [ -z "$SKIP_LOCAL" ]; then
    # Create venv
    if python3 -m venv venv; then
        source venv/bin/activate
        log "Installing Python dependencies (local)..."
        pip install --upgrade pip > /dev/null 2>&1
        pip install -r requirements.txt > /dev/null 2>&1
        
        # Create Run Script
        cat << 'EOF' > run_local.sh
#!/bin/bash
source venv/bin/activate
echo "Starting Local Server on port 8000..."
uvicorn app.main:app --reload --port 8000
EOF
        chmod +x run_local.sh
        log "Local environment setup complete."
    else
        warn "Failed to create virtual environment. Skipping."
    fi
fi

# ==============================================================================
# 4. BUILD DOCKER IMAGE (Independent Step)
# ==============================================================================
echo ""
log "Checking Docker availability..."

if command -v docker &> /dev/null; then
    log "Docker found. Building Image '$IMAGE_NAME'..."
    log "(This will take a moment, please wait)..."
    
    # Run build in foreground to catch errors
    if docker build -t "$IMAGE_NAME" .; then
        # Create Docker Run Script
        cat << EOF > run_docker.sh
#!/bin/bash
echo "Starting Docker Container on port 8000..."
docker run -p 8000:8000 $IMAGE_NAME
EOF
        chmod +x run_docker.sh
        log "Docker Build Complete."
    else
        err "Docker build failed. Check the output above."
    fi
else
    warn "Docker not found. Skipping Docker build."
fi

echo ""
echo "=========================================================="
echo "SETUP FINISHED"
echo "=========================================================="
echo "Project location: $PROJECT_NAME"
echo ""
if [ -f "run_local.sh" ]; then
    echo "1. Run Locally:   cd $PROJECT_NAME && ./run_local.sh"
else
    echo "1. Run Locally:   (Skipped due to missing env)"
fi
if [ -f "run_docker.sh" ]; then
    echo "2. Run Docker:    cd $PROJECT_NAME && ./run_docker.sh"
else
    echo "2. Run Docker:    (Skipped, check Docker installation)"
fi
echo "=========================================================="

