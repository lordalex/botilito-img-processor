import json
import os
import subprocess
import logging
from PIL import Image, ExifTags
from PIL.ExifTags import TAGS
from typing import Dict, Any
import io

logger = logging.getLogger("API.Metadata")

EDITING_SIGS = ["photoshop", "gimp", "paint", "adobe", "canva", "picasa", "lightroom", "editor", "snapseed"]

def _safe_str(val):
    """
    Sanitizes strings for PostgreSQL JSONB compatibility.
    Removes NULL bytes (\x00) which cause transaction failures.
    Recursively handles bytes, ints, and floats.
    """
    if val is None: return None
    
    # 1. Handle Bytes -> String (ignoring errors)
    if isinstance(val, bytes):
        try:
            val = val.decode('utf-8', errors='ignore')
        except:
            return "<binary_data>"
            
    # 2. Handle Numbers
    if isinstance(val, (int, float)):
        return val

    # 3. Handle String Cleaning
    val_str = str(val).strip()
    
    # FATAL FIX: PostgreSQL JSONB cannot store \u0000
    if "\x00" in val_str:
        val_str = val_str.replace("\x00", "")
        
    return val_str

def extract_image_metadata(image_content: bytes, filename: str) -> Dict[str, Any]:
    file_size = len(image_content)
    meta = {
        "filename": filename,
        "size_bytes": file_size,
        "width": 0, "height": 0, "format": "UNKNOWN",
        "software_detected": False,
        "software_name": None,
        "exif": {}
    }

    try:
        image_pil = Image.open(io.BytesIO(image_content))
        meta["width"] = image_pil.width
        meta["height"] = image_pil.height
        meta["format"] = image_pil.format or "UNKNOWN"
        
        exif_data = {}

        # 1. Try Standard _getexif
        try:
            raw_exif = image_pil._getexif()
            if raw_exif:
                for tag, value in raw_exif.items():
                    decoded = TAGS.get(tag, tag)
                    if decoded == "GPSInfo": continue 
                    # SANITIZE VALUE
                    exif_data[str(decoded)] = _safe_str(value)
        except Exception: pass

        # 2. Try getexif()
        if not exif_data:
            try:
                raw_exif = image_pil.getexif()
                if raw_exif:
                    for tag, value in raw_exif.items():
                        decoded = TAGS.get(tag, tag)
                        exif_data[str(decoded)] = _safe_str(value)
            except Exception: pass

        meta["exif"] = exif_data

        # 3. Check Software
        software_tags = [exif_data.get("Software"), exif_data.get("ProcessingSoftware"), exif_data.get("ImageDescription")]
        for tag_val in software_tags:
            if tag_val:
                val_lower = str(tag_val).lower()
                for tool in EDITING_SIGS:
                    if tool in val_lower:
                        meta["software_detected"] = True
                        meta["software_name"] = tag_val
                        break
        
        # 4. Header Scan
        if not meta["software_detected"]:
            header = image_content[:4096].decode('latin-1', errors='ignore').lower()
            footer = image_content[-4096:].decode('latin-1', errors='ignore').lower()
            combined = header + footer
            for tool in EDITING_SIGS:
                if tool in combined:
                    meta["software_detected"] = True
                    meta["software_name"] = f"Found '{tool}' in file structure"
                    break

    except Exception as e:
        logger.warning(f"Metadata Error: {e}")
        meta["error"] = str(e)

    return meta

def extract_video_metadata(filepath: str, file_size: int) -> Dict[str, Any]:
    meta = { "filename": os.path.basename(filepath), "filesize": file_size, "codec": "unknown" }
    try:
        cmd = f"ffprobe -v quiet -print_format json -show_format -show_streams \"{filepath}\""
        output = subprocess.check_output(cmd, shell=True).decode('utf-8', errors='ignore')
        
        # SANITIZE OUTPUT just in case ffprobe returns nulls
        output = output.replace("\x00", "") 
        
        data = json.loads(output)
        
        if "format" in data:
            meta.update(data["format"])
        
        if "streams" in data:
            for s in data["streams"]:
                if s.get("codec_type") == "video":
                    meta["width"] = s.get("width")
                    meta["height"] = s.get("height")
                    meta["codec"] = s.get("codec_name")
                    meta["fps"] = s.get("r_frame_rate")
                    break
    except Exception as e:
        meta["error"] = str(e)
    return meta
