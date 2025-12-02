import numpy as np
import cv2
from skimage import color
from PIL import Image
from . import algorithms

class ForgeryDetector:
    def __init__(self, iterations=10):
        self.iterations = iterations
        self.pipeline = self.set_pipeline()

    def set_pipeline(self):
        """
        Defines the pipeline of forgery detection algorithms to run.
        """
        return [
            {'name': 'slic', 'function': algorithms.run_slic_detection, 'weight': 0.5},
            {'name': 'ela', 'function': algorithms.run_ela_detection, 'weight': 0.25},
            {'name': 'noise', 'function': algorithms.run_noise_detection, 'weight': 0.25},
        ]

    def process_image(self, image_bytes):
        nparr = np.frombuffer(image_bytes, np.uint8)
        image_cv = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if image_cv is None: raise ValueError("Invalid image")
            
        image_rgb = cv2.cvtColor(image_cv, cv2.COLOR_BGR2RGB)
        image_pil = Image.fromarray(image_rgb)
        gray = color.rgb2gray(image_rgb)
        
        individual_results = []
        accumulator = np.zeros(gray.shape, dtype=float)
        
        for step in self.pipeline:
            if step['name'] == 'slic':
                heatmap = step['function'](image_rgb, gray, self.iterations)
            elif step['name'] == 'ela':
                heatmap = step['function'](image_pil)
            elif step['name'] == 'noise':
                heatmap = step['function'](gray)
            else:
                continue
            
            score = float(np.max(heatmap))
            individual_results.append({
                'name': step['name'],
                'score': score,
                'heatmap': heatmap
            })
            
            accumulator += heatmap * step['weight']
            
        final_prob = accumulator
        final_prob = (final_prob - final_prob.min()) / (final_prob.max() - final_prob.min() + 1e-8)
        
        mask = final_prob > 0.75
        tampered_section = np.zeros_like(image_rgb)
        tampered_section[mask] = image_rgb[mask]
        
        return individual_results, final_prob, tampered_section


