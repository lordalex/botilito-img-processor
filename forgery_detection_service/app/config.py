ALGO_PARAMS = {
    "common": { "absolute_floor": 15.0, "sigmoid_sensitivity": 5.0, "sigmoid_center": 0.7, "min_contrast": 0.2 },
    "ela": { "quality_passes": [90, 95], "amplification": 20.0, "edge_suppression": 2.5, "blur_kernel": (19, 19), "sensitivity": 5.0, "center": 0.6 },
    "noise": { "denoise_strength": 12, "blur_kernel": (55, 55), "sensitivity": 6.0, "center": 0.6 },
    "slic": { "n_segments": 150, "compactness": 30, "sigma": 3, "sensitivity": 5.0, "center": 0.5 },
    "ghosting": { "blur_kernel": (31, 31), "sensitivity": 5.0, "center": 0.5 }, # Renamed from 'dct' to match key
    "dct": { "blur_kernel": (31, 31), "sensitivity": 5.0, "center": 0.5 },       # Kept as alias
    "frequency": { "high_pass": 20, "blur_kernel": (15, 15), "sensitivity": 8.0, "center": 0.4 },
    "clone": { "min_distance": 80, "blur_kernel": (61, 61), "sensitivity": 10.0, "center": 0.3 },
    "clone_noise": { "min_distance": 50, "blur_kernel": (41, 41), "sensitivity": 8.0, "center": 0.4 },
    "segment_analysis": { "n_segments": 50, "compactness": 20, "sigma": 1, "blur_kernel": (15, 15), "sensitivity": 5.0, "center": 0.5 },
    "borders": { "canny_low": 50, "canny_high": 150, "dilation": 3, "blur_kernel": (15, 15), "sensitivity": 5.0, "center": 0.5 },
    "temporal": { "blur_kernel": (35, 35), "sensitivity": 5.0, "center": 0.4 }
}
