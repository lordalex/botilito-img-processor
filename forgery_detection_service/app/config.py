ALGO_PARAMS = {
    "common": {
        "absolute_floor": 5.0,      # Lowered (was 15) to catch cleaner synthetic signals
        "sigmoid_sensitivity": 5.0, 
        "sigmoid_center": 0.6,      # Lowered (was 0.7) slightly
        "min_contrast": 0.1,        # More sensitive to subtle variations
        "median_suppression": 0.5   # NEW: Only subtract 50% of background noise
    },
    
    "ela": {
        "quality_passes": [90, 95],
        "amplification": 25.0,      # Boosted amplification
        "edge_suppression": 1.5,    # Reduced suppression slightly
        "blur_kernel": (15, 15),
        "sensitivity": 5.0,
        "center": 0.5
    },
    
    "noise": {
        "denoise_strength": 7,      # Lowered to capture fine digital grain
        "blur_kernel": (35, 35),
        "sensitivity": 6.0,
        "center": 0.5
    },
    
    "slic": {
        "n_segments": 300,          # More segments for digital edges
        "compactness": 20,
        "sigma": 1,
        "sensitivity": 6.0,
        "center": 0.4
    },
    
    "dct": {
        "blur_kernel": (21, 21),
        "sensitivity": 5.0,
        "center": 0.5
    },
    
    "clone": {
        "min_distance": 80,
        "blur_kernel": (61, 61),
        "sensitivity": 10.0,
        "center": 0.3
    },
    
    "frequency": {                  # NEW: For Synthetic/AI Detection
        "high_pass": 20,            # Filter out low freq (structure)
        "blur_kernel": (15, 15),
        "sensitivity": 8.0,
        "center": 0.4
    },
    
    "temporal": {
        "blur_kernel": (35, 35),
        "sensitivity": 5.0,
        "center": 0.4
    }
}
