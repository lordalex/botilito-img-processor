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
            loop.run_in_executor(self.executor, self._run, 'borders', algorithms.run_border_artifact_detection, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'clone', algorithms.run_copy_move_detection, bgr, mods),
            loop.run_in_executor(self.executor, self._run, 'clone_noise', algorithms.run_noise_clone_detection, gray, mods),
            loop.run_in_executor(self.executor, self._run, 'segment_analysis', algorithms.run_segmented_consistency, rgb, gray, mods)
        ]
        if frames: tasks.append(loop.run_in_executor(self.executor, self._run, 'temporal', algorithms.run_temporal_analysis, frames, mods))
        res=await asyncio.gather(*tasks); accum=np.zeros(gray.shape,float); ind=[]; 
        scalar_score_accum=0.0; scalar_weight_sum=0.0
        for n,h,m in res:
            if h is None: continue
            if h.shape!=gray.shape: h=cv2.resize(h,(gray.shape[1],gray.shape[0])); m=cv2.resize(m,(gray.shape[1],gray.shape[0]))
            ind.append({'name':n,'score':float(np.max(h)),'heatmap':h,'mask':m})
            w=2.0 if n in ['clone','frequency','clone_noise','segment_analysis'] else 1.0
            accum=np.maximum(accum,h) # Use MAX for final heatmap
            scalar_score_accum+=(np.max(h)*w)
            scalar_weight_sum+=w
        
        verdict_score = (scalar_score_accum/scalar_weight_sum) if scalar_weight_sum > 0 else 0.0

        # Permutations of Average (Leave-One-Out)
        orig_len=len(ind)
        if orig_len>1:
            for i in range(orig_len):
                excl=ind[i]; sub_acc=np.zeros(gray.shape,float); sub_val=0
                for j in range(orig_len):
                    if i==j: continue
                    item=ind[j]; w=2.0 if item['name'] in ['clone','frequency','clone_noise','segment_analysis'] else 1.0
                    sub_acc+=(item['heatmap']*w); sub_val+=w
                if sub_val>0: sub_acc/=sub_val
                sub_norm=algorithms.sigmoid_normalize(sub_acc,params={"sensitivity":5,"center":0.25},modifiers=mods)
                ind.append({'name':f"no_{excl['name']}",'score':float(np.max(sub_norm)),'heatmap':sub_norm,'mask':(sub_norm>0.5).astype(np.uint8)*255})

        accum=algorithms.sigmoid_normalize(accum,params={"sensitivity":5,"center":0.25},modifiers=mods)
        mask=(accum>0.5).astype(np.uint8)*255
        a=accum; a3=cv2.merge([a,a,a]); red=np.zeros_like(rgb); red[:]=[255,0,0]
        comp=cv2.cvtColor((rgb.astype(float)*(1-a3)+red.astype(float)*a3).astype(np.uint8), cv2.COLOR_RGB2BGR)
        return ind, accum, mask, comp, bgr, gray, {"mode":mode,**stats}, verdict_score
