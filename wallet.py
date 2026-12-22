"""Recognize the small amber balance in the shop's lower right corner."""
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np

def wallet_rect(w,h):
    return tuple(round(v*scale) for v,scale in ((1720,w/1915),(800,h/1077),(143,w/1915),(38,h/1077)))

def glyphs(image):
    im=cv.resize(image,(143,38),interpolation=cv.INTER_LINEAR)
    b,g,r=cv.split(im)
    # The three diamonds to the left distinguish money from price tags.
    if np.mean(((r>172)&(g>120)&(r.astype(int)-b>50))[9:28,33:57])<.31:
        return []
    field=g[4:33,60:111]
    if np.ptp(field)<70 or field.max()<140:return []
    _,mask=cv.threshold(field,0,255,cv.THRESH_BINARY+cv.THRESH_OTSU)
    _,labels,stats,_=cv.connectedComponentsWithStats(mask)
    parts=[]
    for i,(x,y,w,h,n) in enumerate(stats[1:],1):
        if n<9:continue
        if not (14<=h<=25 and 4<=w<=21 and n>=34 and 11<=y+h/2<=17 and x>0 and x+w<51):
            return []
        char=(labels[y:y+h,x:x+w]==i).astype(np.float32)
        parts.append((x,w,cv.resize(char,(18,24),interpolation=cv.INTER_LINEAR)))
    parts.sort(key=lambda part:part[0])
    if not 1<=len(parts)<=2:return []
    if abs((parts[0][0]+parts[-1][0]+parts[-1][1])/2-25)>4:return []
    return parts

@lru_cache(maxsize=1)
def references():
    data=Path(__file__).with_name('digits.png').read_bytes()
    return cv.imdecode(np.frombuffer(data,np.uint8),0).reshape(10,24,18).astype(np.float32)/255

def shop_price(view,x):
    """Read a paid offer on the normalized board, including dimmed prices."""
    badge=min((344,489,635,781,926,1072),key=lambda b:abs(b-34-x))
    if abs(badge-34-x)>60:return None
    crop=view[538:556,badge-8:badge+9,1]
    if crop.shape!=(18,17) or np.ptp(crop)<75:return None
    mask=cv.threshold(crop,0,255,cv.THRESH_BINARY+cv.THRESH_OTSU)[1]
    _,labels,stats,_=cv.connectedComponentsWithStats(mask)
    for i,(u,v,w,h,n) in enumerate(stats[1:],1):
        if not (1<=v<=4 and 10<=h<=14 and 4<=w<=12 and n>=22 and abs(u+w/2-8)<3):continue
        digit=(labels[v:v+h,u:u+w]==i).astype(np.float32)
        glyph=cv.resize(digit,(18,24),interpolation=cv.INTER_LINEAR)
        diff=np.mean(np.abs(references()-glyph),axis=(1,2))
        first,other=np.argsort(diff)[:2]
        if 1<=first<=4 and diff[first]<.215 and diff[other]-diff[first]>.045:return int(first)
    return None

def read_gold(image):
    total=0
    parts=glyphs(image)
    if not parts:return None
    for idx,(_,w,patch) in enumerate(parts):
        distances=np.mean(np.abs(references()-patch),axis=(1,2))
        first,nextbest=np.argsort(distances)[:2]
        if distances[first]>.21 or distances[nextbest]-distances[first]<.045:return None
        if (first==1 and w>12) or (first!=1 and w<10):return None
        if len(parts)>1 and not idx and first==0:return None
        total=total*10+int(first)
    return total
