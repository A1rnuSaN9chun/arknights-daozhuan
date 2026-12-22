from pathlib import Path
import cv2 as cv,numpy as np
cv.setNumThreads(2)

def gray(im):
    return cv.cvtColor(im,cv.COLOR_BGRA2GRAY) if im.ndim==3 else im

def decode(data):
    a=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_GRAYSCALE)
    if a is None or min(a.shape)<12 or a.std()<7:
        raise ValueError("图片太小或缺少细节，请截取清晰的头像和卡名")
    return a

def resize(im,scale):
    return cv.resize(im,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA if scale<1 else cv.INTER_LINEAR)

def match(shop,targets):
    high=-1.0
    for name,t in targets:
        _,score,_,(x,y)=cv.minMaxLoc(cv.matchTemplate(shop,t,cv.TM_CCOEFF_NORMED))
        if score>high:
            high=score
            best=(score,name,(x,y,t.shape[1],t.shape[0]))
    return best

def similar(a,b):
    return float(cv.matchTemplate(a,b,cv.TM_CCOEFF_NORMED)[0,0])

def centered(p,w,h):
    return p[0]-w//2,p[1]-h//2,w,h

def inside(rect,w,h):
    x,y,r,s=rect
    return x>=0 and y>=0 and r>0 and s>0 and x+r<=w and y+s<=h

def cut(image,rect):
    x,y,w,h=rect
    return image[y:y+h,x:x+w]
