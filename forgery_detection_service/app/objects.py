from ultralytics import YOLO
from app.storage import save_visual_result
from app.logger import get_logger
import cv2
import torch
import traceback
import numpy as np

logger = get_logger("Objects")
_model = None

def get_model():
    global _model
    if not _model:
        logger.info("Initializing YOLO Model...")
        original_load = torch.load
        
        def safe_load(*args, **kwargs):
            if 'weights_only' not in kwargs:
                kwargs['weights_only'] = False
            return original_load(*args, **kwargs)
            
        torch.load = safe_load
        try:
            _model = YOLO('yolov8n.pt')
            logger.info("YOLO Model Loaded Successfully")
        except Exception as e:
            logger.critical(f"YOLO Load Error: {traceback.format_exc()}")
            _model = None
        finally:
            torch.load = original_load
    return _model

def detect_and_crop(img, job, idx):
    logger.info(f"🔍 Starting Object Detection for job {job}...")
    try:
        model = get_model()
        if not model:
            logger.warning("⚠️ YOLO Model not available, skipping object detection")
            return []

        if img is None or img.size == 0:
            logger.warning("⚠️ Input image for object detection is invalid")
            return []

        # Run Inference
        logger.info("Running YOLO inference...")
        res = model(img, verbose=False)
        logger.info(f"✅ YOLO inference complete. Found {len(res)} result sets")

        crops = []
        for r in res:
            logger.debug(f"Processing boxes: {len(r.boxes)}")
            for box in r.boxes:
                try:
                    if float(box.conf[0]) > 0.4:
                        x1,y1,x2,y2 = map(int, box.xyxy[0])
                        h, w = img.shape[:2]
                        x1=max(0,x1); y1=max(0,y1); x2=min(w,x2); y2=min(h,y2)

                        if (x2-x1) < 10 or (y2-y1) < 10: continue

                        crop_img = img[y1:y2, x1:x2]
                        c_url = save_visual_result(crop_img, job, idx, f"obj_{int(box.cls[0])}_{x1}")

                        if c_url:
                            crops.append({
                                "class": model.names[int(box.cls[0])],
                                "url": c_url,
                                "confidence": float(box.conf[0]),
                                "bbox": [x1, y1, x2, y2]  # Store bbox for later analysis
                            })
                except Exception as box_err:
                    logger.warning(f"Error processing box: {box_err}")
                    continue

        logger.info(f"✅ Object Detection Complete. Found {len(crops)} crops")
        return crops[:5]
    except Exception as e:
        logger.error(f"❌ YOLO Runtime Error: {traceback.format_exc()}")
        return []

def create_context_image(img, job, idx):
    try:
        h, w = img.shape[:2]
        scale = 512 / max(h, w)
        resized = cv2.resize(img, (int(w*scale), int(h*scale)))
        return save_visual_result(resized, job, idx, "context_512px")
    except Exception as e:
        logger.error(f"Context Image Fail: {e}")
        return ""

async def analyze_object_crops(crops_data, original_img, job_id, frame_idx, detector):
    """
    Run all forgery detection algorithms on each cropped YOLO object.

    Args:
        crops_data: List of crop dictionaries with 'class', 'url', 'confidence', 'bbox'
        original_img: Original BGR image
        job_id: Job identifier
        frame_idx: Frame index
        detector: ForgeryDetector instance

    Returns:
        List of crop analyses with forgery detection results
    """
    logger.info(f"🔬 Analyzing {len(crops_data)} object crops with forgery algorithms...")

    analyzed_crops = []

    for idx, crop_info in enumerate(crops_data):
        try:
            bbox = crop_info.get('bbox')
            if not bbox:
                logger.warning(f"Crop {idx} missing bbox, skipping analysis")
                analyzed_crops.append(crop_info)
                continue

            # Extract crop from original image
            x1, y1, x2, y2 = bbox
            crop_img_bgr = original_img[y1:y2, x1:x2]

            if crop_img_bgr.size == 0:
                logger.warning(f"Crop {idx} is empty, skipping analysis")
                analyzed_crops.append(crop_info)
                continue

            logger.debug(f"Analyzing crop {idx+1}/{len(crops_data)}: {crop_info['class']} ({x2-x1}x{y2-y1})")

            # Convert crop to bytes for processing
            success, crop_bytes = cv2.imencode('.png', crop_img_bgr)
            if not success:
                logger.warning(f"Failed to encode crop {idx}")
                analyzed_crops.append(crop_info)
                continue

            # Run forgery detection on the crop
            try:
                ind, acc, msk, cmp, src_bgr, _, scn, v_score = await detector.process_image_async(
                    crop_bytes.tobytes()
                )

                # Save crop analysis results
                crop_name_base = f"obj_{idx}_{crop_info['class']}"
                crop_acc_url = save_visual_result(
                    (acc*255).astype(np.uint8),
                    job_id, frame_idx,
                    f"{crop_name_base}_heatmap"
                )
                crop_msk_url = save_visual_result(
                    msk,
                    job_id, frame_idx,
                    f"{crop_name_base}_mask"
                )
                crop_cmp_url = save_visual_result(
                    cmp,
                    job_id, frame_idx,
                    f"{crop_name_base}_compound"
                )

                # Build algorithm results for this crop
                crop_algos = []
                for r in ind:
                    crop_algos.append({
                        "name": r['name'].upper(),
                        "score": r['score']
                    })

                # Add analysis results to crop info
                analyzed_crop = {
                    **crop_info,
                    "analysis": {
                        "verdict_score": float(v_score),
                        "verdict": "Suspicious" if v_score > 0.5 else "Clean",
                        "heatmap": crop_acc_url,
                        "mask": crop_msk_url,
                        "compound": crop_cmp_url,
                        "algorithms": crop_algos,
                        "scene": scn
                    }
                }

                analyzed_crops.append(analyzed_crop)
                logger.debug(f"✅ Crop {idx+1} analyzed: verdict_score={v_score:.3f}")

            except Exception as analysis_err:
                logger.error(f"Error analyzing crop {idx}: {analysis_err}")
                analyzed_crops.append(crop_info)

        except Exception as e:
            logger.error(f"Error processing crop {idx}: {traceback.format_exc()}")
            analyzed_crops.append(crop_info)

    logger.info(f"✅ Completed analysis of {len(analyzed_crops)} crops")
    return analyzed_crops
