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
