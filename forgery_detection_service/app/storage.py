import boto3, os, cv2, base64, requests, numpy as np
from app.logger import get_logger
logger=get_logger("Storage")
R2_ACC=os.getenv("R2_ACCOUNT_ID"); R2_KEY=os.getenv("R2_ACCESS_KEY_ID"); R2_SEC=os.getenv("R2_SECRET_ACCESS_KEY"); BUCKET=os.getenv("R2_BUCKET_NAME"); PUB=os.getenv("R2_PUBLIC_URL")
def _client(): return boto3.client('s3', endpoint_url=f"https://{R2_ACC}.r2.cloudflarestorage.com", aws_access_key_id=R2_KEY, aws_secret_access_key=R2_SEC) if R2_ACC else None
def download_input(src, is_url): 
    if is_url: return requests.get(src, timeout=60).content
    return base64.b64decode(src.split(',',1)[1] if ',' in src else src)
def upload_file(path, job, name, ctype="application/octet-stream"):
    c=_client(); k=f"jobs/{job}/{name}"
    try: 
        with open(path,"rb") as f: c.put_object(Bucket=BUCKET,Key=k,Body=f,ContentType=ctype)
        return f"{PUB}/{k}"
    except: return ""

def prepare_image_for_save(img_array, filename_key: str):
    if img_array is None: return None
    
    # 1. Normalize Types (Ensure np.uint8)
    if img_array.dtype != np.uint8:
        # If float, scale 0-1 to 0-255
        if img_array.dtype == np.float32 or img_array.dtype == np.float64:
            mn, mx = img_array.min(), img_array.max()
            if mx - mn > 1e-5:
                norm = (img_array - mn) / (mx - mn)
                img_array = (norm * 255).astype(np.uint8)
            else:
                img_array = (img_array * 255).astype(np.uint8) if mx <= 1.0 else img_array.astype(np.uint8)
        else:
            # Fallback for bool or int16
            img_array = img_array.astype(np.uint8)

    # 2. Colorize Single Channel Heatmaps
    if (len(img_array.shape) == 2) and ("heatmap" in filename_key or "compound" in filename_key):
        img_array = cv2.applyColorMap(img_array, cv2.COLORMAP_JET)
        
    return img_array

def save_visual_result(img, job, idx, name):
    if img is None: return ""
    try:
        processed = prepare_image_for_save(img, name)
        success, buf = cv2.imencode('.jpg', processed, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not success: return ""
        c=_client(); k=f"jobs/{job}/frame_{idx}/{name}.jpg"
        if c: c.put_object(Bucket=BUCKET,Key=k,Body=buf.tobytes(),ContentType='image/jpeg'); return f"{PUB}/{k}"
    except Exception as e: 
        logger.error(f"Save Error ({name}): {e}")
        return ""
    return ""
