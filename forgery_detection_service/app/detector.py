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
