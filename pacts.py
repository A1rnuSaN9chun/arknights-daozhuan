"""Read the top covenant strip independently of the icon order."""
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np

@lru_cache(maxsize=1)
def templates():
    with np.load(Path(__file__).with_name('pacts.npz'),allow_pickle=False) as data:
        return dict(data)

def names():
    return [name for name in templates() if not name.isdigit()]

def strip_rect(w,h):
    return 0,round(126*h/1077),w,round(181*h/1077)-round(126*h/1077)

def number(patch):
    if patch.shape!=(22,48):return None
    for threshold in (138,150,159,120,178,110):
        mask=(patch>threshold).astype(np.uint8)
        _,index,stats,_=cv.connectedComponentsWithStats(mask)
        boxes=sorted((a,b,w,h,j) for j,(a,b,w,h,n) in enumerate(stats[1:],1)
                     if n>=16 and 10<=h<=18 and 3<=w<=14)
        if not 1<=len(boxes)<=3:continue
        if abs(boxes[0][0]+boxes[-1][0]+boxes[-1][2]-48)>6:continue
        if any(n>=10 and h>=7 and j not in [box[-1] for box in boxes]
               for j,(_,_,w,h,n) in enumerate(stats[1:],1)):continue
        if any(abs(b[0]-a[0]-12)>4 for a,b in zip(boxes,boxes[1:])):continue
        result=0
        for a,b,w,h,j in boxes:
            digit=cv.resize(((index[b:b+h,a:a+w]==j)*255).astype(np.uint8),(12,16)).astype('float32')
            diff=[np.abs(templates()[str(k)]-digit).mean(axis=(1,2)).min() for k in range(10)]
            first,second=np.argsort(diff)[:2]
            if diff[first]>49 or diff[second]-diff[first]<5:break
            result=result*10+int(first)
        else:return result
    return None

def read(strip):
    if strip is None or strip.size==0:return {}
    band=cv.resize(strip,(1915,55),interpolation=cv.INTER_LINEAR).min(axis=2)
    labels=[((band[26:54]>k)*255).astype(np.uint8) for k in (146,125,105)]
    levels={}
    for name in names():
        t=templates()[name]
        for label in labels:
            _,score,_,(left,top)=cv.minMaxLoc(cv.matchTemplate(label,t,cv.TM_CCOEFF_NORMED))
            if score>=.63:break
        if score<.63:continue
        x=left+t.shape[1]//2
        y=top+2
        level=number(band[y:y+22,x-24:x+24])
        if level is not None:levels[name]=level
    return levels
