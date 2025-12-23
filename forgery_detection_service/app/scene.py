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
