import boto3, os, cv2, base64, requests, uuid, numpy as np
from app.logger import get_logger
import traceback
import shutil

logger = get_logger("Storage")

R2_ACC=os.getenv("R2_ACCOUNT_ID")
R2_KEY=os.getenv("R2_ACCESS_KEY_ID")
R2_SEC=os.getenv("R2_SECRET_ACCESS_KEY")
BUCKET=os.getenv("R2_BUCKET_NAME")
PUB=os.getenv("R2_PUBLIC_URL")

# Local Storage (Fallback)
LOCAL_DIR = None
LOCAL_URL = None

def set_local_storage(dir_path, url_base):
    global LOCAL_DIR, LOCAL_URL
    LOCAL_DIR = dir_path
    LOCAL_URL = url_base
    logger.info(f"Local storage configured: {LOCAL_DIR} ({LOCAL_URL})")

def _client():
    if not R2_ACC or not R2_KEY: return None
    try:
        return boto3.client('s3', 
            endpoint_url=f"https://{R2_ACC}.r2.cloudflarestorage.com", 
            aws_access_key_id=R2_KEY, 
            aws_secret_access_key=R2_SEC
        )
    except: return None

def download_input(src, is_url):
    temp_path = f"/tmp/{uuid.uuid4()}"
    try:
        if is_url:
            r = requests.get(src, timeout=60)
            r.raise_for_status()
            with open(temp_path, "wb") as f: f.write(r.content)
        else:
            # Handle Data URI or raw base64
            if "base64," in src: src = src.split("base64,")[1]
            with open(temp_path, "wb") as f: f.write(base64.b64decode(src))
        return temp_path
    except Exception as e:
        logger.error(f"Download Error: {e}")
        return temp_path # Return path even if empty/fail, pipeline checks content

def upload_file(path, job, name, ctype="application/octet-stream"):
    c = _client()
    if c:
        k = f"jobs/{job}/{name}"
        try:
            with open(path,"rb") as f: c.put_object(Bucket=BUCKET, Key=k, Body=f, ContentType=ctype)
            return f"{PUB}/{k}"
        except: pass
    
    # Fallback to local
    if LOCAL_DIR:
        dest_dir = os.path.join(LOCAL_DIR, job)
        os.makedirs(dest_dir, exist_ok=True)
        dest_path = os.path.join(dest_dir, name)
        shutil.copy2(path, dest_path)
        return f"{LOCAL_URL}/{job}/{name}"
    
    return ""

def prepare_image_for_save(img_array, filename_key: str):
    """Prepares an image array for saving by normalizing and applying colormaps."""
    if img_array is None: return None

    # Convert to uint8 if needed
    if img_array.dtype != np.uint8:
        if img_array.dtype == np.float32 or img_array.dtype == np.float64:
            # Normalize float images
            mn, mx = img_array.min(), img_array.max()
            if mx - mn > 1e-5:
                norm = (img_array - mn) / (mx - mn)
                img_array = (norm * 255).astype(np.uint8)
            else:
                # If range is small, check if values are 0-1 or already in 0-255
                img_array = (img_array * 255).astype(np.uint8) if mx <= 1.0 else img_array.astype(np.uint8)
        else:
            img_array = img_array.astype(np.uint8)

    # Apply colormap to grayscale heatmaps and compound images for better visualization
    if (len(img_array.shape) == 2) and ("heatmap" in filename_key or "compound" in filename_key):
        img_array = cv2.applyColorMap(img_array, cv2.COLORMAP_JET)

    return img_array

def save_visual_result(img, job, idx, name):
    if img is None: return ""

    # Prepare the image for saving (normalization and colormap)
    processed = prepare_image_for_save(img, name)
    if processed is None: return ""

    success, buf = cv2.imencode('.jpg', processed, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not success: return ""
    
    c = _client()
    if c:
        k = f"jobs/{job}/frame_{idx}/{name}.jpg"
        try:
            c.put_object(Bucket=BUCKET, Key=k, Body=buf.tobytes(), ContentType='image/jpeg')
            return f"{PUB}/{k}"
        except: pass

    # Fallback to local
    if LOCAL_DIR:
        dest_dir = os.path.join(LOCAL_DIR, job, f"frame_{idx}")
        os.makedirs(dest_dir, exist_ok=True)
        filename = f"{name}.jpg"
        dest_path = os.path.join(dest_dir, filename)
        with open(dest_path, "wb") as f:
            f.write(buf)
        return f"{LOCAL_URL}/{job}/frame_{idx}/{filename}"

    return ""