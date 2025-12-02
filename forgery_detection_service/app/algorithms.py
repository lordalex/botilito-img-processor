import numpy as np
import cv2
import random
from skimage.feature import hog
from skimage.segmentation import slic
from skimage.util import img_as_float
from skimage import color
from scipy.spatial.distance import euclidean
from PIL import Image, ImageChops, ImageEnhance
import io
import pywt

def run_slic_detection(image_rgb, gray, iterations=10):
    """
    Iterative SLIC-based forgery detection.
    This is the original detection algorithm.
    """
    param_ranges = {
        'n_segments': (50, 250),
        'compactness': (5, 30),
        'sigma': (0.5, 1.5)
    }

    grad_map, hog_map = get_splicing_features(gray)
    accumulator = np.zeros(gray.shape, dtype=float)

    for _ in range(iterations):
        params = {
            'n_segments': random.randint(*param_ranges['n_segments']),
            'compactness': random.uniform(*param_ranges['compactness']),
            'sigma': random.uniform(*param_ranges['sigma'])
        }
        accumulator += slic_pass(image_rgb, gray.shape, grad_map, hog_map, params)

    final_prob = accumulator / iterations
    return (final_prob - final_prob.min()) / (final_prob.max() - final_prob.min() + 1e-8)

def get_splicing_features(image_gray):
    dx = cv2.Sobel(image_gray, cv2.CV_64F, 1, 0, ksize=3)
    dy = cv2.Sobel(image_gray, cv2.CV_64F, 0, 1, ksize=3)
    grad_mag = np.sqrt(dx**2 + dy**2)
    
    p5, p95 = np.percentile(grad_mag, 5), np.percentile(grad_mag, 95)
    grad_mag = np.clip((grad_mag - p5) / (p95 - p5 + 1e-8), 0, 1)

    _, hog_image = hog(image_gray, orientations=9, pixels_per_cell=(8, 8),
                       cells_per_block=(2, 2), visualize=True, block_norm='L2-Hys')
    
    p5, p95 = np.percentile(hog_image, 5), np.percentile(hog_image, 95)
    hog_image = np.clip((hog_image - p5) / (p95 - p5 + 1e-8), 0, 1)
    
    return grad_mag, hog_image

def slic_pass(image, gray_shape, grad_map, hog_map, params):
    segments = slic(img_as_float(image), 
                    n_segments=params['n_segments'], 
                    compactness=params['compactness'], 
                    sigma=params['sigma'],
                    start_label=1)
    
    unique_segments = np.unique(segments)
    segment_features = []

    for seg_val in unique_segments:
        mask = (segments == seg_val)
        stats = [
            np.mean(grad_map[mask]), np.std(grad_map[mask]),
            np.mean(hog_map[mask]), np.std(hog_map[mask])
        ]
        segment_features.append(stats)
        
    segment_features = np.array(segment_features)
    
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

def run_ela_detection(image_pil, quality=90):
    """
    Error Level Analysis (ELA) forgery detection.
    """
    buffer = io.BytesIO()
    image_pil.save(buffer, 'JPEG', quality=quality)
    buffer.seek(0)
    temp_image = Image.open(buffer)
    
    ela_image = ImageChops.difference(image_pil, temp_image)
    
    extrema = ela_image.getextrema()
    max_diff = max([ex[1] for ex in extrema])
    if max_diff == 0: max_diff = 1
    
    scale = 255.0 / max_diff
    ela_image = ImageEnhance.Brightness(ela_image).enhance(scale)
    
    ela_np = np.array(ela_image)
    if len(ela_np.shape) == 3 and ela_np.shape[2] == 3:
        ela_gray = cv2.cvtColor(ela_np, cv2.COLOR_RGB2GRAY)
    else:
        ela_gray = ela_np

    return (ela_gray - ela_gray.min()) / (ela_gray.max() - ela_gray.min() + 1e-8)

def run_noise_detection(gray):
    """
    Wavelet-based noise analysis.
    """
    coeffs2 = pywt.dwt2(gray, 'haar')
    LL, (LH, HL, HH) = coeffs2
    
    # Normalize the high-frequency components
    LH = (LH - LH.min()) / (LH.max() - LH.min() + 1e-8)
    HL = (HL - HL.min()) / (HL.max() - HL.min() + 1e-8)
    HH = (HH - HH.min()) / (HH.max() - HH.min() + 1e-8)
    
    # Combine the high-frequency components to create a noise map
    noise_map = (LH + HL + HH) / 3.0
    
    # Resize to original image size
    noise_map_full = cv2.resize(noise_map, (gray.shape[1], gray.shape[0]))
    
    return noise_map_full
