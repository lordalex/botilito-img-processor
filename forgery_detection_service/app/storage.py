import boto3, os, cv2, base64, requests, numpy as np, shutil, uuid
import traceback
from app.logger import get_logger

logger = get_logger("Storage")

R2_ACC=os.getenv("R2_ACCOUNT_ID")
R2_KEY=os.getenv("R2_ACCESS_KEY_ID")
R2_SEC=os.getenv("R2_SECRET_ACCESS_KEY")
BUCKET=os.getenv("R2_BUCKET_NAME")
PUB=os.getenv("R2_PUBLIC_URL")
TEMP_DIR = "/tmp"

def _client():
    if not R2_ACC or not R2_KEY:
        logger.warning("Missing R2 Credentials!")
        return None
    try:
        return boto3.client('s3', 
            endpoint_url=f"https://{R2_ACC}.r2.cloudflarestorage.com", 
            aws_access_key_id=R2_KEY, 
            aws_secret_access_key=R2_SEC
        )
    except Exception as e:
        logger.error(f"Failed to create S3 Client: {e}")
        return None

def download_input(src, is_url): 
    """
    Downloads input and saves it to a temporary file to preserve metadata.
    Returns the file path.
    """
    temp_file_path = os.path.join(TEMP_DIR, str(uuid.uuid4()))
    try:
        if is_url:
            logger.debug(f"Streaming download from URL: {src}")
            with requests.get(src, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(temp_file_path, 'wb') as f:
                    shutil.copyfileobj(r.raw, f)
            logger.debug(f"Downloaded to temp file: {temp_file_path}")
            return temp_file_path
        else:
            logger.debug("Decoding Base64 to temp file.")
            content = base64.b64decode(src.split(',',1)[1] if ',' in src else src)
            with open(temp_file_path, 'wb') as f:
                f.write(content)
            return temp_file_path
    except Exception as e:
        logger.error(f"Download Input Failed: {traceback.format_exc()}")
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)
        raise e

def upload_file(path, job, name, ctype="application/octet-stream"):
    logger.debug(f"Uploading file: {name} for job {job}")
    c = _client()
    if not c: return ""
    k = f"jobs/{job}/{name}"
    try: 
        with open(path,"rb") as f: 
            c.put_object(Bucket=BUCKET, Key=k, Body=f, ContentType=ctype)
        url = f"{PUB}/{k}"
        logger.debug(f"Upload success: {url}")
        return url
    except Exception as e: 
        logger.error(f"Upload Failed ({name}): {e}")
        return ""

def prepare_image_for_save(img_array, filename_key: str):
    if img_array is None: return None
    if img_array.dtype != np.uint8:
        if img_array.dtype == np.float32 or img_array.dtype == np.float64:
            mn, mx = img_array.min(), img_array.max()
            if mx - mn > 1e-5:
                norm = (img_array - mn) / (mx - mn)
                img_array = (norm * 255).astype(np.uint8)
            else:
                img_array = (img_array * 255).astype(np.uint8) if mx <= 1.0 else img_array.astype(np.uint8)
        else:
            img_array = img_array.astype(np.uint8)
    if (len(img_array.shape) == 2) and ("heatmap" in filename_key or "compound" in filename_key):
        img_array = cv2.applyColorMap(img_array, cv2.COLORMAP_JET)
    return img_array

def save_visual_result(img, job, idx, name):
    if img is None: 
        logger.warning(f"Skipping save: Image {name} is None")
        return ""
    try:
        processed = prepare_image_for_save(img, name)
        success, buf = cv2.imencode('.jpg', processed, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not success: 
            logger.error(f"Encoding failed for {name}")
            return ""
        
        c = _client()
        if not c: return ""
        
        k = f"jobs/{job}/frame_{idx}/{name}.jpg"
        c.put_object(Bucket=BUCKET, Key=k, Body=buf.tobytes(), ContentType='image/jpeg')
        return f"{PUB}/{k}"
    except Exception as e: 
        logger.error(f"Save Visual Error ({name}): {traceback.format_exc()}")
        return ""
