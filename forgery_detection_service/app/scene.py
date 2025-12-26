import cv2
import numpy as np
from skimage.measure import shannon_entropy

def analyze_scene_complexity(gray_image):
    entropy = shannon_entropy(gray_image)
    edges = cv2.Canny(gray_image, 100, 200)
    edge_density = np.count_nonzero(edges) / (edges.size + 1e-5)
    
    mode = "standard"
    modifiers = {"floor_mult": 1.0, "suppression_mult": 1.0, "center_shift": 0.0}

    if entropy > 7.0 or edge_density > 0.15: # Nature
        mode = "nature"
        modifiers = {"floor_mult": 3.0, "suppression_mult": 2.0, "center_shift": 0.15}
    elif entropy < 5.5 and edge_density < 0.05: # Synthetic
        mode = "synthetic"
        modifiers = {"floor_mult": 0.5, "suppression_mult": 0.5, "center_shift": -0.1}

    return mode, modifiers, {"entropy": entropy, "edge_density": edge_density}
