import numpy as np; import cv2; import asyncio; from concurrent.futures import ThreadPoolExecutor; from PIL import Image; from . import algorithms; from app.config import ALGO_PARAMS; from app.scene import analyze_scene_complexity; from app.logger import get_logger
logger=get_logger("Detector")
class ForgeryDetector:
    def __init__(self, iterations=1): self.iterations=iterations; self.executor=ThreadPoolExecutor(max_workers=1)
    def _run(self, name, func, *args):
        try:
            if not args: return name,None,None
            mods=args[-1]; real=args[:-1]; p=ALGO_PARAMS.get(name,ALGO_PARAMS["common"])
            h=func(*real,p=p,mods=mods)
            if h is None: return name,None,None
            rm=np.max(h); logger.info(f"[{name}] Raw:{rm:.3f}"); t=min(p.get("center",0.5)+mods.get("center_shift",0)+0.05,0.95)
            return name,h,(h>t).astype(np.uint8)*255
        except Exception as e: logger.error(f"{name} Fail: {e}"); return name,None,None
    async def process_image_async(self, ibytes, frames=None):
        n=np.frombuffer(ibytes,np.uint8); bgr=cv2.imdecode(n,cv2.IMREAD_COLOR)
        if bgr is None: raise ValueError("Decode Fail")
        rgb=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB); gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY); pil=Image.fromarray(rgb)
        mode,mods,stats=analyze_scene_complexity(gray); logger.info(f"Scene: {mode}")
        loop=asyncio.get_running_loop()
        tasks=[
            loop.run_in_executor(self.executor, self._run, 'slic', algorithms.run_slic_detection, rgb, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'ela', algorithms.run_ela_detection, pil, 90, mods),
            loop.run_in_executor(self.executor, self._run, 'noise', algorithms.run_noise_detection, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'ghosting', algorithms.run_dct_analysis, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'frequency', algorithms.run_frequency_analysis, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'clone', algorithms.run_copy_move_detection, bgr, mods)
        ]
        if frames: tasks.append(loop.run_in_executor(self.executor, self._run, 'temporal', algorithms.run_temporal_analysis, frames, mods))
        res=await asyncio.gather(*tasks); accum=np.zeros(gray.shape,float); ind=[]; valid=0
        for n,h,m in res:
            if h is None: continue
            if h.shape!=gray.shape: h=cv2.resize(h,(gray.shape[1],gray.shape[0])); m=cv2.resize(m,(gray.shape[1],gray.shape[0]))
            ind.append({'name':n,'score':float(np.max(h)),'heatmap':h,'mask':m})
            w=2.0 if n in ['clone','frequency'] else 1.0; accum+=(h*w); valid+=w
        if valid>0: accum/=valid
        accum=algorithms.sigmoid_normalize(accum,params={"sensitivity":5,"center":0.25},modifiers=mods)
        mask=(accum>0.5).astype(np.uint8)*255
        a=accum; a3=cv2.merge([a,a,a]); red=np.zeros_like(rgb); red[:]=[255,0,0]
        comp=(rgb.astype(float)*(1-a3)+red.astype(float)*a3).astype(np.uint8)
        return ind, accum, mask, comp, rgb, gray, {"mode":mode,**stats}
