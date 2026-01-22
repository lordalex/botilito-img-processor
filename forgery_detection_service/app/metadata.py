import json, io, subprocess
from PIL import Image, ExifTags
def _clean(v): 
    if isinstance(v,bytes): 
        try: return v.decode('utf-8','ignore').strip().replace('\x00','')
        except: return "binary"
    return str(v).strip().replace('\x00','')
def extract_image_metadata(cnt, fname):
    meta={"filename":fname,"size":len(cnt),"software_detected":False,"exif":{}}
    try:
        p=Image.open(io.BytesIO(cnt)); meta.update({"width":p.width,"height":p.height,"format":p.format})
        exif=p._getexif() or {result: "No se encontro metadata EXIF en el archivo"}
        print (exif)
        for k,v in exif.items():
            key=ExifTags.TAGS.get(k,k); val=_clean(v); meta["exif"][str(key)]=val
            if "adobe" in val.lower() or "photoshop" in val.lower(): meta["software_detected"]=True
    except: pass
    return meta
def extract_video_metadata(path, sz):
    m={"filename":path,"size":sz}; 
    try: 
        o=subprocess.check_output(f"ffprobe -v quiet -print_format json -show_format -show_streams \"{path}\"",shell=True).decode('utf-8','ignore').replace('\x00','')
        d=json.loads(o); m.update(d.get("format",{}))
    except: pass
    return m
