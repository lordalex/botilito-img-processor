import boto3
import os
import cv2
import base64
import time
import numpy as np
from botocore.exceptions import ClientError
from app.logger import get_logger

logger = get_logger("API.Storage")

def get_env_var(key, default=None):
    val = os.getenv(key, "")
    if val is None or val.strip() == "": return default
    return val

R2_ACCOUNT_ID = get_env_var("R2_ACCOUNT_ID")
R2_ACCESS_KEY_ID = get_env_var("R2_ACCESS_KEY_ID")
R2_SECRET_ACCESS_KEY = get_env_var("R2_SECRET_ACCESS_KEY")
R2_BUCKET_NAME = get_env_var("R2_BUCKET_NAME")
R2_PUBLIC_URL = get_env_var("R2_PUBLIC_URL", "https://MISSING_R2_PUBLIC_URL")
if R2_PUBLIC_URL.endswith("/"): R2_PUBLIC_URL = R2_PUBLIC_URL[:-1]

_s3_client = None

def _get_client():
    global _s3_client
    if _s3_client: return _s3_client
    if not (R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY and R2_ACCOUNT_ID): return None
    try:
        _s3_client = boto3.client(
            's3', endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
            aws_access_key_id=R2_ACCESS_KEY_ID, aws_secret_access_key=R2_SECRET_ACCESS_KEY,
            region_name="auto"
        )
        return _s3_client
    except Exception: return None

def download_input(source: str, is_url: bool) -> bytes:
    try:
        if is_url:
            import requests
            resp = requests.get(source, timeout=30)
            resp.raise_for_status()
            return resp.content
        else:
            _, b64data = source.split(',', 1) if ',' in source else ("", source)
            return base64.b64decode(b64data)
    except Exception as e:
        raise RuntimeError(f"Download failed: {e}")

def prepare_image_for_save(img_array, filename_key: str):
    if img_array is None: return None
    if img_array.dtype != np.uint8:
        mn, mx = img_array.min(), img_array.max()
        norm = (img_array - mn) / (mx - mn) if mx - mn > 1e-5 else img_array
        img_array = (norm * 255).astype(np.uint8)
    if (len(img_array.shape) == 2 or (len(img_array.shape) == 3 and img_array.shape[2] == 1)) and ("heatmap" in filename_key or "compound" in filename_key):
        img_array = cv2.applyColorMap(img_array, cv2.COLORMAP_JET)
    return img_array

def save_visual_result(img_array, job_id: str, frame_idx: int, filename_key: str) -> str:
    if img_array is None: return ""
    try:
        processed_img = prepare_image_for_save(img_array, filename_key)
        success, buf = cv2.imencode('.jpg', processed_img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if not success: return ""
        img_bytes = buf.tobytes()
    except Exception: return ""

    client = _get_client()
    if client and R2_BUCKET_NAME:
        key = f"jobs/{job_id}/frame_{frame_idx}/{filename_key}.jpg"
        try:
            client.put_object(Bucket=R2_BUCKET_NAME, Key=key, Body=img_bytes, ContentType='image/jpeg')
            return f"{R2_PUBLIC_URL}/{key.lstrip('/')}"
        except Exception: return ""
    else:
        return "data:image/jpeg;base64," + base64.b64encode(img_bytes).decode('utf-8')

def upload_file(file_path: str, job_id: str, remote_name: str, content_type: str = "application/octet-stream") -> str:
    client = _get_client()
    if not client or not R2_BUCKET_NAME: return ""
    key = f"jobs/{job_id}/{remote_name}"
    try:
        with open(file_path, "rb") as f:
            client.put_object(Bucket=R2_BUCKET_NAME, Key=key, Body=f, ContentType=content_type)
        return f"{R2_PUBLIC_URL}/{key.lstrip('/')}"
    except Exception as e:
        logger.error(f"Upload File Error: {e}")
        return ""
