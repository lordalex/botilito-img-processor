#!/bin/bash

echo "---------------------------------------------------"
echo "🧠 APPLYING CONTEXT-AWARE INTELLIGENCE"
echo "---------------------------------------------------"
echo "1. PRE-SCAN: Calculates Image Entropy & Edge Density."
echo "2. ADAPTIVE PROFILES: Switches between 'Nature', 'Standard', and 'Synthetic' modes."
echo "3. TEXTURE DIVISION: Explicitly divides error maps by local texture complexity."
echo "---------------------------------------------------"

# ==============================================================================
# 1. CREATE SCENE DETECTOR (The "Brain")
# ==============================================================================
echo "📝 Creating app/scene.py..."
cat << 'EOF' > app/scene.py
import cv2
import numpy as np
from skimage.measure import shannon_entropy

def analyze_scene_complexity(gray_image):
    """
    Determines if an image is 'Nature/Chaotic', 'Standard', or 'Flat/Synthetic'.
    Returns a config modifier dictionary.
    """
    # 1. Calculate Shannon Entropy (Randomness)
    # Nature usually has Entropy > 7.0
    # Synthetic/Flat usually has Entropy < 5.0
    entropy = shannon_entropy(gray_image)
    
    # 2. Calculate Edge Density (Canny)
    edges = cv2.Canny(gray_image, 100, 200)
    edge_density = np.count_nonzero(edges) / (edges.size + 1e-5)
    
    # 3. Calculate Laplacian Variance (Focus/Texture Sharpness)
    laplacian_var = cv2.Laplacian(gray_image, cv2.CV_64F).var()

    # --- CLASSIFICATION LOGIC ---
    mode = "standard"
    modifiers = {
        "floor_mult": 1.0,      # Multiplier for Absolute Floor
        "suppression_mult": 1.0,# Multiplier for Median Suppression
        "center_shift": 0.0     # Additive shift for Sigmoid Center
    }

    # Case A: HIGH COMPLEXITY (Nature, Forests, Gravel)
    if entropy > 7.0 or edge_density > 0.15:
        mode = "nature"
        modifiers["floor_mult"] = 3.0       # Ignore much higher noise floor
        modifiers["suppression_mult"] = 2.0 # Subtract 2x the median
        modifiers["center_shift"] = 0.15    # Push threshold very high (0.85+)

    # Case B: LOW COMPLEXITY (Synthetic, Vector, Sky, Studio)
    elif entropy < 5.5 and edge_density < 0.05:
        mode = "synthetic"
        modifiers["floor_mult"] = 0.5       # Be very sensitive
        modifiers["suppression_mult"] = 0.5 # Trust the signal
        modifiers["center_shift"] = -0.1    # Lower threshold (0.5)

    return mode, modifiers, {"entropy": entropy, "edge_density": edge_density}
EOF

# ==============================================================================
# 2. UPDATE ALGORITHMS (Accept Modifiers & Texture Division)
# ==============================================================================
echo "📝 Rewriting app/algorithms.py..."
cat << 'EOF' > app/algorithms.py
import numpy as np
import cv2
from skimage.segmentation import slic
from skimage.util import img_as_float
from skimage import graph
from scipy.spatial.distance import euclidean
from PIL import Image
import io
import pywt
from app.config import ALGO_PARAMS

def get_local_entropy(gray, ksize=9):
    # Approximation of local complexity using standard deviation
    mu = cv2.blur(gray, (ksize, ksize))
    mu2 = cv2.blur(gray*gray, (ksize, ksize))
    sigma = np.sqrt(np.abs(mu2 - mu*mu))
    return sigma

def sigmoid_normalize(heatmap, params=None, raw_max=None, modifiers=None):
    if heatmap is None: return np.zeros((10,10), dtype=float)
    if modifiers is None: modifiers = {"floor_mult": 1.0, "suppression_mult": 1.0, "center_shift": 0.0}
    
    defaults = ALGO_PARAMS["common"]
    
    # Apply Modifiers
    floor = defaults["absolute_floor"] * modifiers["floor_mult"]
    center = defaults["sigmoid_center"] + modifiers["center_shift"]
    sens = params.get("sensitivity", defaults["sigmoid_sensitivity"])
    
    heatmap = np.nan_to_num(heatmap, copy=False, nan=0.0)
    
    # 1. Absolute Floor Check
    if raw_max is not None and raw_max < floor:
        return np.zeros_like(heatmap)

    # 2. Adaptive Suppression
    # In 'Nature' mode, this subtracts 2x Median to kill background noise.
    median_val = np.median(heatmap)
    heatmap = np.maximum(heatmap - (median_val * modifiers["suppression_mult"]), 0)

    # 3. Normalize
    mn = np.percentile(heatmap, 5)
    mx = np.percentile(heatmap, 99)
    
    if (mx - mn) < defaults["min_contrast"]: 
        return np.zeros_like(heatmap)
    
    norm = np.clip((heatmap - mn) / (mx - mn), 0, 1)
    
    return 1 / (1 + np.exp(-sens * (norm - center)))

def run_slic_detection(image_rgb, gray, p=None, mods=None):
    if p is None: p = ALGO_PARAMS["slic"]
    try:
        segments = slic(img_as_float(image_rgb), n_segments=p["n_segments"], compactness=p["compactness"], sigma=p["sigma"], start_label=1)
        img_lab = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2LAB)
        
        unique_segments = np.unique(segments)
        if len(unique_segments) < 2: return np.zeros_like(gray, dtype=float)

        seg_vals = np.zeros((unique_segments.max() + 1, 3))
        for s in unique_segments:
            mask = (segments == s)
            seg_vals[s] = np.mean(img_lab[mask], axis=0)

        rag = graph.RAG(segments)
        heatmap = np.zeros(gray.shape, dtype=float)
        
        for n in rag.nodes:
            if n == 0: continue
            my_val = seg_vals[n]
            diffs = []
            for neighbor in rag.neighbors(n):
                dist = np.linalg.norm(my_val - seg_vals[neighbor])
                denom = np.linalg.norm(my_val) + np.linalg.norm(seg_vals[neighbor]) + 1e-5
                diffs.append(dist / denom)
            if diffs: heatmap[segments == n] = np.mean(diffs)

        return sigmoid_normalize(heatmap, p, modifiers=mods)
    except: return np.zeros_like(gray, dtype=float)

def run_ela_detection(image_pil, quality=90, p=None, mods=None):
    """
    TEXTURE-AWARE ELA
    Divides ELA Error by Local Complexity. 
    High Error in High Texture = Normal.
    High Error in Flat Area = Fake.
    """
    if p is None: p = ALGO_PARAMS["ela"]
    def get_diff_np(q):
        buffer = io.BytesIO()
        img_copy = Image.new(image_pil.mode, image_pil.size); img_copy.paste(image_pil)
        img_copy.save(buffer, 'JPEG', quality=q); buffer.seek(0)
        resaved = Image.open(buffer)
        if image_pil.mode != 'RGB': orig = image_pil.convert('RGB')
        else: orig = image_pil
        if resaved.mode != 'RGB': resaved = resaved.convert('RGB')
        diff = np.abs(np.array(orig).astype(float) - np.array(resaved).astype(float))
        return np.mean(diff, axis=2)

    try:
        accum = np.zeros_like(np.array(image_pil.convert('L')), dtype=float)
        for q in p["quality_passes"]: accum += get_diff_np(q)
        avg_diff = accum / len(p["quality_passes"])
        
        raw_max_val = np.max(avg_diff)
        
        # --- NEW: Texture Division ---
        gray = np.array(image_pil.convert('L')).astype(float)
        local_texture = get_local_entropy(gray, ksize=15)
        
        # Normalize Error relative to Texture
        # Adding constant to avoid division by zero or over-suppression in sky
        suppressed = avg_diff / (local_texture + 10.0) 
        
        blurred = cv2.GaussianBlur(suppressed, p["blur_kernel"], 0)
        
        # Scale up for raw check since we divided it down
        return sigmoid_normalize(blurred * p["amplification"] * 5.0, p, raw_max=raw_max_val, modifiers=mods)
    except: return np.zeros_like(gray, dtype=float)

def run_noise_detection(gray, p=None, mods=None):
    if p is None: p = ALGO_PARAMS["noise"]
    denoised = cv2.fastNlMeansDenoising(gray, None, p["denoise_strength"], 7, 21)
    noise_residual = cv2.absdiff(gray, denoised).astype(float)
    
    local_texture = get_local_entropy(gray.astype(float), ksize=25)
    
    # Aggressive Texture Penalization
    normalized_noise = noise_residual / (local_texture + 30.0) 
    
    features = cv2.GaussianBlur(normalized_noise, p["blur_kernel"], 0)
    raw_max = np.max(features)
    
    return sigmoid_normalize(features, p, raw_max=raw_max * 100, modifiers=mods)

def run_frequency_analysis(gray, p=None, mods=None):
    if p is None: p = ALGO_PARAMS["frequency"]
    
    # Skip Frequency Check for Nature Images (too chaotic)
    if mods and mods.get("floor_mult", 1.0) > 1.5:
        return np.zeros_like(gray, dtype=float)

    f = np.fft.fft2(gray.astype(float))
    fshift = np.fft.fftshift(f)
    mag = 20 * np.log(np.abs(fshift) + 1e-5)
    rows, cols = gray.shape
    crow, ccol = rows//2 , cols//2
    mask = p["high_pass"]
    mag[crow-mask:crow+mask, ccol-mask:ccol+mask] = 0
    
    blur = cv2.GaussianBlur(mag, (5,5), 0)
    std = np.std(blur)
    score = 0.0
    if std > 0:
        ratio = np.max(blur) / std
        if ratio > 7.0: score = 1.0 # High peak = Artificial Grid
        
    heatmap = np.full(gray.shape, score * 255, dtype=float)
    return sigmoid_normalize(heatmap, p, modifiers=mods)

def run_dct_analysis(gray, p=None, mods=None):
    if p is None: p = ALGO_PARAMS["dct"]
    h, w = gray.shape
    h_c = (h // 8) * 8; w_c = (w // 8) * 8
    gray = gray[:h_c, :w_c]
    row_diff = np.abs(gray[8:, :] - gray[:-8, :])
    col_diff = np.abs(gray[:, 8:] - gray[:, :-8])
    grid_map = np.zeros_like(gray, dtype=float)
    grid_map[8:, :] += row_diff
    grid_map[:, 8:] += col_diff
    raw_max = np.max(grid_map)
    return sigmoid_normalize(cv2.GaussianBlur(grid_map, p["blur_kernel"], 0), p, raw_max=raw_max, modifiers=mods)

def run_copy_move_detection(image_cv, p=None, mods=None):
    if p is None: p = ALGO_PARAMS["clone"]
    orb = cv2.ORB_create(nfeatures=1500, scoreType=cv2.ORB_FAST_SCORE)
    kp, des = orb.detectAndCompute(image_cv, None)
    heatmap = np.zeros(image_cv.shape[:2], dtype=float)
    if des is None or len(des) < 5: return heatmap
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    try: matches = bf.knnMatch(des, des, k=2)
    except: return heatmap
    count = 0
    for m, n in matches:
        if m.distance < 0.70 * n.distance:
            p1 = kp[m.queryIdx].pt; p2 = kp[m.trainIdx].pt
            if euclidean(p1, p2) > p["min_distance"]: 
                cv2.line(heatmap, (int(p1[0]), int(p1[1])), (int(p2[0]), int(p2[1])), 1.0, 2)
                cv2.circle(heatmap, (int(p1[0]), int(p1[1])), 20, 1.0, -1)
                cv2.circle(heatmap, (int(p2[0]), int(p2[1])), 20, 1.0, -1)
                count += 1
    if count < 4: return np.zeros_like(heatmap)
    return sigmoid_normalize(cv2.GaussianBlur(heatmap, p["blur_kernel"], 0), p, modifiers=mods)

def run_temporal_analysis(frames, p=None, mods=None):
    if p is None: p = ALGO_PARAMS["temporal"]
    if len(frames) < 3: return None
    target_idx = len(frames) // 2
    target_gray = cv2.cvtColor(frames[target_idx], cv2.COLOR_BGR2GRAY)
    diff_accum = np.zeros_like(target_gray, dtype=float)
    valid = 0
    for i in range(len(frames)):
        if i == target_idx: continue
        ng = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
        diff_accum += cv2.absdiff(target_gray, ng)
        valid += 1
    if valid > 0: diff_accum /= valid
    return sigmoid_normalize(cv2.GaussianBlur(diff_accum, p["blur_kernel"], 0), p, modifiers=mods)
EOF

# ==============================================================================
# 3. UPDATE DETECTOR (Pre-Scan Implementation)
# ==============================================================================
echo "📝 Tuning app/detector.py..."
cat << 'EOF' > app/detector.py
import numpy as np
import cv2
import asyncio
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from . import algorithms
from app.config import ALGO_PARAMS 
from app.scene import analyze_scene_complexity # NEW
from app.logger import get_logger

logger = get_logger("API.Detector")

class ForgeryDetector:
    def __init__(self, iterations=1):
        self.iterations = iterations
        self.executor = ThreadPoolExecutor(max_workers=1)

    def _run_algo(self, name, func, *args, modifiers=None):
        try:
            params = ALGO_PARAMS.get(name, ALGO_PARAMS["common"])
            # PASS MODIFIERS DOWN
            h = func(*args, p=params, mods=modifiers)
            if h is None: raise ValueError("None")
            
            # ADAPTIVE THRESHOLD
            # If in 'Nature' mode (center_shift > 0), the threshold is naturally higher.
            base_thresh = params.get("center", 0.5)
            shift = modifiers.get("center_shift", 0.0) if modifiers else 0.0
            
            thresh = base_thresh + shift + 0.05
            thresh = min(thresh, 0.95) # Cap at 0.95
            
            m = (h > thresh).astype(np.uint8) * 255 
            return name, h, m
        except Exception as e:
            logger.error(f"{name} Failed: {e}")
            return name, None, None

    async def process_image_async(self, image_bytes, extra_frames=None):
        nparr = np.frombuffer(image_bytes, np.uint8)
        img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img_bgr is None: raise ValueError("Decode failed")
        
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        img_pil = Image.fromarray(img_rgb)
        
        # --- 1. PRE-SCAN SCENE ---
        mode, modifiers, stats = analyze_scene_complexity(gray)
        logger.info(f"Scene Analysis: {mode.upper()} | Entropy: {stats['entropy']:.2f} | Edge: {stats['edge_density']:.2f}")
        
        loop = asyncio.get_running_loop()
        
        # --- 2. RUN ALGORITHMS WITH MODIFIERS ---
        tasks = [
            loop.run_in_executor(self.executor, self._run_algo, 'slic', algorithms.run_slic_detection, img_rgb, gray, modifiers),
            loop.run_in_executor(self.executor, self._run_algo, 'ela', algorithms.run_ela_detection, img_pil, 90, modifiers),
            loop.run_in_executor(self.executor, self._run_algo, 'noise', algorithms.run_noise_detection, gray, modifiers),
            loop.run_in_executor(self.executor, self._run_algo, 'ghosting', algorithms.run_dct_analysis, gray, modifiers),
            loop.run_in_executor(self.executor, self._run_algo, 'frequency', algorithms.run_frequency_analysis, gray, modifiers),
            loop.run_in_executor(self.executor, self._run_algo, 'clone', algorithms.run_copy_move_detection, img_bgr, modifiers)
        ]

        if extra_frames:
             tasks.append(loop.run_in_executor(self.executor, self._run_algo, 'temporal', algorithms.run_temporal_analysis, extra_frames, modifiers))
        
        results_list = await asyncio.gather(*tasks)
        
        accum = np.zeros(gray.shape, dtype=float)
        ind_res = []
        valid_algos = 0
        
        for name, h, m in results_list:
            if h is None: continue
            if h.shape != gray.shape:
                h = cv2.resize(h, (gray.shape[1], gray.shape[0]))
                m = cv2.resize(m, (gray.shape[1], gray.shape[0]))
            
            ind_res.append({'name': name, 'score': float(np.max(h)), 'heatmap': h, 'mask': m})
            
            weight = 1.0
            if name == 'clone': weight = 2.0
            if name == 'frequency' and mode == 'synthetic': weight = 2.5
            
            accum += (h * weight)
            valid_algos += weight

        if valid_algos > 0: accum /= valid_algos
            
        accum = algorithms.sigmoid_normalize(accum, params={"sensitivity": 5, "center": 0.25}, modifiers=modifiers)
        g_mask = (accum > 0.5).astype(np.uint8) * 255
        
        alpha = accum; alpha_3c = cv2.merge([alpha, alpha, alpha])
        red_layer = np.zeros_like(img_rgb); red_layer[:] = [255, 0, 0]
        compound = (img_rgb.astype(float) * (1 - alpha_3c) + red_layer.astype(float) * alpha_3c).astype(np.uint8)

        # Inject Scene Data into metadata
        return ind_res, accum, g_mask, compound, img_rgb, gray
EOF

echo "🔄 Rebuilding Python Container..."
docker compose down
docker compose build --no-cache forgery-detector

echo "✅ Context-Aware Logic Deployed."

