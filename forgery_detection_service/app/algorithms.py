import numpy as np; import cv2; from skimage.segmentation import slic; from skimage.util import img_as_float; from skimage import graph; from scipy.spatial.distance import euclidean; from PIL import Image; import io; import pywt; from app.config import ALGO_PARAMS

def sigmoid_normalize(heatmap, params=None, raw_max=None, modifiers=None):
    if heatmap is None: return np.zeros((10,10), float)
    if not modifiers: modifiers={"floor_mult":1,"suppression_mult":1,"center_shift":0}
    d=ALGO_PARAMS["common"]; sens=params.get("sensitivity",5) if params else 5
    floor=d["absolute_floor"]*modifiers["floor_mult"]; center=d["sigmoid_center"]+modifiers["center_shift"]
    heatmap=np.nan_to_num(heatmap,0); 
    if raw_max is not None and raw_max<floor: return np.zeros_like(heatmap)
    heatmap=np.maximum(heatmap-(np.median(heatmap)*modifiers["suppression_mult"]),0)
    mn,mx=np.percentile(heatmap,5),np.percentile(heatmap,99)
    if (mx-mn)<d["min_contrast"]: return np.zeros_like(heatmap)
    norm=np.clip((heatmap-mn)/(mx-mn),0,1)
    return 1/(1+np.exp(-sens*(norm-center)))

def run_slic_detection(rgb,gray,p=None,mods=None):
    if not p: p=ALGO_PARAMS["slic"]
    try:
        segs=slic(img_as_float(rgb),n_segments=p["n_segments"],compactness=p["compactness"],sigma=p["sigma"],start_label=1)
        lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB); u=np.unique(segs)
        if len(u)<2: return np.zeros_like(gray,float)
        vals=np.zeros((u.max()+1,3)); 
        for s in u: vals[s]=np.mean(lab[segs==s],axis=0)
        rag=graph.RAG(segs); h=np.zeros(gray.shape,float)
        for n in rag.nodes:
            if n==0: continue
            diffs=[np.linalg.norm(vals[n]-vals[x])/(np.linalg.norm(vals[n])+np.linalg.norm(vals[x])+1e-5) for x in rag.neighbors(n)]
            if diffs: h[segs==n]=np.mean(diffs)
        return sigmoid_normalize(h,p,modifiers=mods)
    except: return np.zeros_like(gray,float)

def run_ela_detection(pil,q=90,p=None,mods=None):
    if not p: p=ALGO_PARAMS["ela"]
    def diff(q):
        b=io.BytesIO(); c=Image.new(pil.mode,pil.size); c.paste(pil); c.save(b,'JPEG',quality=q); b.seek(0); r=Image.open(b)
        o=pil.convert('RGB'); r=r.convert('RGB')
        return np.mean(np.abs(np.array(o).astype(float)-np.array(r).astype(float)), axis=2)
    try:
        accum=np.zeros_like(np.array(pil.convert('L')),float)
        for q in p["quality_passes"]: accum+=diff(q)
        avg=accum/len(p["quality_passes"]); raw=np.max(avg)
        g=np.array(pil.convert('L')).astype(float); gx=cv2.Sobel(g,cv2.CV_64F,1,0); gy=cv2.Sobel(g,cv2.CV_64F,0,1); e=np.sqrt(gx**2+gy**2)
        ew=p["edge_suppression"]*(np.mean(avg)/(np.mean(e)+1e-5))
        sup=np.maximum(avg-(e*ew),0)
        return sigmoid_normalize(cv2.GaussianBlur(sup,p["blur_kernel"],0)*p["amplification"]*5, p, raw_max=raw*p["amplification"], modifiers=mods)
    except: return np.zeros((pil.size[1],pil.size[0]),float)

def run_noise_detection(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["noise"]
    d=cv2.fastNlMeansDenoising(g,None,p["denoise_strength"],7,21)
    res=cv2.absdiff(g,d).astype(float)
    mu=cv2.blur(g.astype(float),(25,25)); mu2=cv2.blur(g.astype(float)**2,(25,25)); std=np.sqrt(np.abs(mu2-mu**2))
    norm=res/(std+30.0); feat=cv2.GaussianBlur(norm,p["blur_kernel"],0)
    return sigmoid_normalize(feat,p,raw_max=np.max(feat)*100,modifiers=mods)

def run_frequency_analysis(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["frequency"]
    if mods and mods.get("floor_mult",1)>1.5: return np.zeros_like(g,float)
    f=np.fft.fft2(g.astype(float)); s=np.fft.fftshift(f); m=20*np.log(np.abs(s)+1e-5)
    r,c=g.shape; cr,cc=r//2,c//2; mask=p["high_pass"]; m[cr-mask:cr+mask,cc-mask:cc+mask]=0
    b=cv2.GaussianBlur(m,(5,5),0); std=np.std(b); score=1.0 if std>0 and (np.max(b)/std)>7.0 else 0.0
    return sigmoid_normalize(np.full(g.shape,score*255,float),p,modifiers=mods)

def run_dct_analysis(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["dct"]
    h,w=g.shape; hc,wc=(h//8)*8,(w//8)*8; g=g[:hc,:wc]
    rd=np.abs(g[8:,:]-g[:-8,:]); cd=np.abs(g[:,8:]-g[:,:-8])
    gm=np.zeros_like(g,float); gm[8:,:]+=rd; gm[:,8:]+=cd
    return sigmoid_normalize(cv2.GaussianBlur(gm,p["blur_kernel"],0),p,raw_max=np.max(gm),modifiers=mods)

def run_border_artifact_detection(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["borders"]
    edges=cv2.Canny(g,p["canny_low"],p["canny_high"])
    artifacts=cv2.absdiff(g,cv2.medianBlur(g,3)).astype(float)
    kernel=np.ones((p["dilation"],p["dilation"]),np.uint8)
    mask=cv2.dilate(edges,kernel).astype(float)/255.0
    focused=artifacts*mask
    return sigmoid_normalize(cv2.GaussianBlur(focused,p["blur_kernel"],0),p,raw_max=np.max(focused),modifiers=mods)

def run_copy_move_detection(img,p=None,mods=None):
    if not p: p=ALGO_PARAMS["clone"]
    orb=cv2.ORB_create(nfeatures=1500,scoreType=cv2.ORB_FAST_SCORE)
    kp,des=orb.detectAndCompute(img,None); h=np.zeros(img.shape[:2],float)
    if des is None or len(des)<5: return h
    try:
        matches=cv2.BFMatcher(cv2.NORM_HAMMING,crossCheck=False).knnMatch(des,des,k=2); count=0
        for m,n in matches:
            if m.distance<0.7*n.distance:
                p1,p2=kp[m.queryIdx].pt,kp[m.trainIdx].pt
                if euclidean(p1,p2)>p["min_distance"]:
                    cv2.line(h,(int(p1[0]),int(p1[1])),(int(p2[0]),int(p2[1])),1,2)
                    cv2.circle(h,(int(p1[0]),int(p1[1])),20,1,-1); cv2.circle(h,(int(p2[0]),int(p2[1])),20,1,-1)
                    count+=1
        if count<4: return np.zeros_like(h)
        return sigmoid_normalize(cv2.GaussianBlur(h,p["blur_kernel"],0),p,modifiers=mods)
    except: return h

def run_noise_clone_detection(g,p=None,mods=None):
    if not p: p=ALGO_PARAMS["clone_noise"]
    noise=cv2.absdiff(g,cv2.medianBlur(g,7))
    noise=cv2.normalize(noise,None,0,255,cv2.NORM_MINMAX)
    orb=cv2.ORB_create(nfeatures=2000,scoreType=cv2.ORB_FAST_SCORE)
    kp,des=orb.detectAndCompute(noise,None); h=np.zeros(g.shape,float)
    if des is None or len(des)<10: return h
    try:
        matches=cv2.BFMatcher(cv2.NORM_HAMMING,crossCheck=False).knnMatch(des,des,k=2)
        pts=[]
        for m,n in matches:
            if m.distance<0.75*n.distance:
                p1,p2=kp[m.queryIdx].pt,kp[m.trainIdx].pt
                if euclidean(p1,p2)>p["min_distance"]: pts.extend([p1,p2])
        if len(pts)<10: return h
        for pt in pts: cv2.circle(h,(int(pt[0]),int(pt[1])),5,1.0,-1)
        return sigmoid_normalize(cv2.GaussianBlur(h,p["blur_kernel"],0),p,raw_max=np.max(h),modifiers=mods)
    except: return h

def run_segmented_consistency(rgb,gray,p=None,mods=None):
    if not p: p=ALGO_PARAMS["segment_analysis"]
    try:
        segs=slic(img_as_float(rgb),n_segments=p["n_segments"],compactness=p["compactness"],sigma=p["sigma"],start_label=1)
        u=np.unique(segs); h=np.zeros(gray.shape,float)
        for s in u:
            mask=(segs==s).astype(np.uint8); pts=cv2.findNonZero(mask)
            if pts is None: continue
            x,y,w,h_rect=cv2.boundingRect(pts)
            # Add small padding
            x=max(0,x-2); y=max(0,y-2); w=min(gray.shape[1]-x,w+4); h_rect=min(gray.shape[0]-y,h_rect+4)
            if w<5 or h_rect<5: continue
            
            roi_g=gray[y:y+h_rect,x:x+w]
            roi_p=Image.fromarray(rgb[y:y+h_rect,x:x+w])
            
            # Run local checks
            # Use default params for sub-checks but disable sigmoid (raw)
            # We can't easily disable sigmoid in current func sig without changing them.
            # But the functions return normalized 0-1. That's fine.
            # We'll take the max response.
            
            s1=np.max(run_noise_detection(roi_g,mods=mods))
            s2=np.max(run_ela_detection(roi_p,90,mods=mods))
            
            score=max(s1,s2)
            h[segs==s]=score
            
        return sigmoid_normalize(cv2.GaussianBlur(h,p["blur_kernel"],0),p,raw_max=np.max(h),modifiers=mods)
    except: return np.zeros_like(gray,float)

def run_temporal_analysis(frames,p=None,mods=None):
    if not p: p=ALGO_PARAMS["temporal"]
    if len(frames)<3: return None
    idx=len(frames)//2; tgt=cv2.cvtColor(frames[idx],cv2.COLOR_BGR2GRAY); acc=np.zeros_like(tgt,float); valid=0
    for i in range(len(frames)):
        if i==idx: continue
        acc+=cv2.absdiff(tgt,cv2.cvtColor(frames[i],cv2.COLOR_BGR2GRAY)); valid+=1
    return sigmoid_normalize(cv2.GaussianBlur(acc/valid,p["blur_kernel"],0),p,modifiers=mods) if valid>0 else None
