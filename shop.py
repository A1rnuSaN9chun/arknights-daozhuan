"""Recognition for the 16:9 shop, reward row and reserve bench."""
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np
from vision import gray,cut,match

W,H=1277,718
SLOTS=tuple(round(235+80.6*i) for i in range(10))
REWARDS=(747,892,1038)

@lru_cache(maxsize=1)
def atlas():
    with np.load(Path(__file__).with_name('shop.npz'),allow_pickle=False) as z:
        return dict(z)

def locate(im,key,rect):
    x,y,w,h=rect
    t=atlas()[key]
    crop=cut(im,rect)
    if not crop.size:return -1,(0,0)
    patch=gray(crop)
    if min(patch.shape[:2])<1 or patch.shape[0]<t.shape[0] or patch.shape[1]<t.shape[1]:return -1,(0,0)
    _,s,_,(a,b)=cv.minMaxLoc(cv.matchTemplate(patch,t,cv.TM_CCOEFF_NORMED))
    return s,(x+a+t.shape[1]//2,y+b+t.shape[0]//2)

def free_cards(im):
    # The first three offers disappear together. The remaining three cost zero.
    dark=im[560:611,252:658]
    if dark.size==0 or np.mean(gray(dark)<78)<.82:return False
    n=0
    for cx in REWARDS:
        score,(x,y)=locate(im,'zero',(cx+10,526,49,40))
        if score<.65:continue
        b,g,r=cv.split(im[y-10:y+10,x-10:x+10])
        if np.count_nonzero((g>113)&(b>99)&(r.astype(int)+24<g))>=13:n+=1
    return n>=2

def ranks(im):
    band=gray(im[384:424])
    result={}
    for j in range(7):
        tpl=atlas()['rank'+str(j)]
        corr=cv.matchTemplate(band,tpl,cv.TM_CCOEFF_NORMED)
        for i,cx in enumerate(SLOTS):
            left=cx-27-tpl.shape[1]//2-7
            zone=corr[:,left:left+15]
            if zone.size and zone.max()>.69 and zone.max()>result.get(i,(0,None))[0]:
                result[i]=(float(zone.max()),j)
    return {i:k for i,(_,k) in result.items()}

def elites(im):
    return {i for i,cx in enumerate(SLOTS)
            if locate(im,'infinity',(cx-18,379,40,36))[0]>.76}

def new_reserve(before,after):
    changed=set(after)-set(before)
    # A newly selected card must have appeared alone, with other occupants unchanged.
    if len(changed)!=1 or any(after.get(i)!=v for i,v in before.items()):return None
    return next(iter(changed))

def arrival(before,occupied,after):
    # A skill effect or a fading panel can hide unrelated old badges.
    # Require one new badge AND a changed body at the same seat.
    added=ranks(after).keys()-occupied.keys()
    if len(added)!=1:return None
    i=next(iter(added))
    if compare_slots(before,after,i)>.46:return None
    x=SLOTS[i]
    crop=lambda im:gray(im[417:489,x-22:x+22])
    if cv.absdiff(crop(before),crop(after)).mean()<22:return None
    return i

def coins(im):
    # Score each position separately. The most similar shape may be a helmet.
    found=[]
    for cx in SLOTS:
        if cx+30>im.shape[1]:continue
        best=None
        for key,dy,minimum in [('coin',4,.64),('coin_open',0,.62),('coin_detail',0,.66),
                               ('coin_hat',0,.72)]:
            if key=='coin_hat' and best:break
            score,(x,y)=locate(im,key,(cx-27,378,54,46))
            y+=dy
            if score<minimum or abs(y-402)>7 or abs(cx-x)>12:continue
            b,g,r=cv.split(im[y-10:y+7,x-11:x+11])
            if np.mean((r>145)&(g>94)&(r.astype(int)-b>62))<.39:continue
            if best is None or score>best[0]:best=(score,(x,y))
        if best:found.append(best[1])
    return found

def coin(im):
    return next(iter(coins(im)),None)

def red_reward(im,x):
    score,(cx,cy)=locate(im,'leftover',(x-34,404,68,92))
    if score<.74 or abs(cx-x)>12:return False
    b,g,r=cv.split(im[417:448,cx-22:cx+22])
    return np.mean((r>109)&(r.astype(int)-g>65)&(r.astype(int)-b>45))>.18

def gold_jian(im,x):
    # Match both poses, then measure the glow on the face and chest.
    # The blonde hair and orange VI badge are also present on normal copies.
    if x<48 or x+32>im.shape[1]:return False
    if locate(im,'rank3',(x-47,383,40,42))[0]<.69:return False
    score,(cx,cy)=max(locate(im,k,(x-31,394,62,87)) for k in ('jian','elite_jian'))
    if score<.7 or abs(cx-x)>9:return False
    b,g,r=cv.split(im[cy-18:cy+22,cx-22:cx+22])
    lit=(r>232)&(g>181)&(b<206)
    warm=(r>220)&(g>169)&(b<132)
    return (np.count_nonzero(lit)>92 and np.count_nonzero(warm)>70
            and np.count_nonzero(lit[18:])>30)

def golden_chest(im,x):
    b,g,r=cv.split(im[411:475,x-23:x+23])
    light=(r>231)&(g>166)&(b<212)&(r.astype(int)-b>44)
    return np.count_nonzero(light)>130 and np.count_nonzero(light[23:46])>72

def gold_logos(im,x):
    # Logos has a dark coat. The bright core is small, but the reflected
    # amber light covers the chest. Exclude the terrain and coin above.
    if x<48 or x+32>im.shape[1]:return False
    if locate(im,'rank3',(x-47,383,40,42))[0]<.69:return False
    score,(cx,cy)=locate(im,'elite_logos',(x-31,394,62,91))
    if score<.70 or abs(cx-x)>9:return False
    b,g,r=cv.split(im[cy-7:cy+19,cx-16:cx+16])
    warmth=r.astype(int)-b
    return warmth.mean()>22 and np.count_nonzero((r>157)&(g>115)&(warmth>42))>105

def gold_shu(im,x):
    if x<48 or x+32>im.shape[1]:return False
    if max(locate(im,k,(x-47,383,40,42))[0] for k in ('rank1','rank4'))<.69:return False
    return locate(im,'shu_unit',(x-32,395,64,100))[0]>.64 and golden_chest(im,x)

def gold_swire(im,x):
    if x<48 or x+32>im.shape[1]:return False
    if locate(im,'rank2',(x-47,383,40,42))[0]<.69:return False
    b,g,r=cv.split(im[418:479,x-22:x+22])
    if r.mean()<128 or np.mean(r<60)>.22:return False
    if np.count_nonzero((r>235)&(g>186)&(b<200))<100:return False
    return max(locate(im,k,(x-31,405,62,87))[0] for k in ('swire','swire_gold'))>.70

def idle_elites(im,enabled,occupied):
    # Recognizable reserve sprites + persistent golden tint. A portrait
    # alone also matches the unpromoted copy on the same bench.
    result={}
    for i,x in enumerate(SLOTS):
        if i not in occupied:continue
        if x+32>im.shape[1]:continue
        if '锏' in enabled and gold_jian(im,x):
            result[i]='锏'
            continue
        if occupied[i]==3 and '逻各斯' in enabled and gold_logos(im,x):
            result[i]='逻各斯'
            continue
        if occupied[i] in (1,4) and '黍' in enabled and gold_shu(im,x):
            result[i]='黍'
            continue
        if occupied[i]==2 and '诗怀雅' in enabled and gold_swire(im,x):
            result[i]='诗怀雅'
            continue
        b,g,r=cv.split(im[418:479,x-22:x+22])
        bright=np.count_nonzero((r>235)&(g>186)&(b<200))
        if bright<100:continue
        if '雪猎' in enabled and occupied[i]==0 and r.mean()>=158 and np.mean(r<60)<=.032:
            if max(locate(im,k,(x-31,405,62,87))[0] for k in ('snow','elite_snow'))>.70:
                result[i]='雪猎'
    return result

# Atlas rank IDs describe the badge artwork, not the numerical rarity.
PAIR_SPRITES={
    '逻各斯':('logos_unit',(3,)), '黍':('shu_unit',(1,4)),
    '锏':('jian',(3,)), '诗怀雅':('swire',(2,)), '雪猎':('snow',(0,)),
}

def ordinary_pair(im,name,seats):
    """Return a stable pair identity. Only nonnegative IDs are reserve slots."""
    if name not in PAIR_SPRITES:return None
    key,tiers=PAIR_SPRITES[name]
    promoted=elites(im)|idle_elites(im,{name},seats).keys()
    found=[]
    for i,x in enumerate(SLOTS):
        if seats.get(i) not in tiers or i in promoted or golden_chest(im,x):continue
        score,(cx,cy)=locate(im,key,(x-31,394,62,100))
        if score>=.78 and abs(cx-x)<=9 and abs(cy-440)<=10:found.append(i)
    if len(found)>=2:return tuple(found) if len(found)==2 else None
    # A deployed copy may complete the pair. Require a matching badge as
    # well as the sprite. Never turn a field coordinate into a click target.
    field=gray(im[115:380,360:1110])
    candidates=[]
    for scale in (.80,.84,.88,.92,.96):
        tpl=cv.resize(atlas()[key],None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
        scores=cv.matchTemplate(field,tpl,cv.TM_CCOEFF_NORMED)
        for y,x in zip(*np.where(scores>=.82)):
            cx,cy=int(x)+360+tpl.shape[1]//2,int(y)+115+tpl.shape[0]//2
            if any(abs(cx-u)<33 and abs(cy-v)<33 for u,v in candidates):continue
            area=(cx-43,cy-54,39,39)
            if max(locate(im,'rank'+str(t),area)[0] for t in tiers)<.74:continue
            if locate(im,'infinity',(cx-18,cy-54,40,39))[0]>.72:continue
            b,g,r=cv.split(im[cy-20:cy+26,cx-18:cx+18])
            if np.mean((r>231)&(g>166)&(b<212)&(r.astype(int)-b>44))>.06:continue
            candidates.append((cx,cy))
    if len(found)+len(candidates)!=2:return None
    return tuple(found+sorted(-1-round(cx/20)-100*round(cy/20) for cx,cy in candidates))

def holding_coin(im):
    return locate(im,'asset',(6,189,113,48))[0]>.68

def empty_popup(im,cx):
    # Only release with the cyan empty-slot reticle directly above the hovered unit.
    if not holding_coin(im):return False
    s,(x,y)=locate(im,'empty',(cx-65,476,135,92))
    if s<.71 or min(abs(x-cx-26),abs(x-cx+26))>14:return False
    b,g,r=cv.split(im[y-21:y+21,x-21:x+21])
    return np.count_nonzero((g>110)&(b>108)&(r.astype(int)+26<g))>125

def sell_button(im,slot):
    # The camera can center a selected reserve, so its screen position
    # changes. The caller checks the unit under the button before selling.
    s,(a,b)=max(locate(im,k,(112,288,1054,104)) for k in ('sell','other_sell'))
    if s<.78 or abs(b-341)>25:return None
    blue,green,red=cv.split(im[b-4:b+20,a-32:a+32])
    if np.mean((red>148)&(green>95)&(blue<125))<.48:return None
    # Verify the dark "出售" caption rather than relying on a blue HP
    # bar whose visible length depends on the selected unit.
    label=atlas()['sell'][31:47,13:54]
    area=gray(im[b+1:b+29,a-28:a+28])
    if cv.minMaxLoc(cv.matchTemplate(area,label,cv.TM_CCOEFF_NORMED))[1]<.69:return None
    return (a,b)

def same_selected_unit(before,detail,slot,button):
    x=SLOTS[slot]
    bx,by=button
    tpl=gray(before[416:486,x-21:x+21])
    search=gray(detail[by+57:by+162,bx-39:bx+39])
    if search.shape[0]<70 or search.shape[1]<42:return False
    if cv.minMaxLoc(cv.matchTemplate(search,tpl,cv.TM_CCOEFF_NORMED))[1]>.58:return True
    # The legs can still be obscured by the summoning effect. Only
    # accept a partial portrait together with its matching rank badge.
    rank=ranks(before).get(slot)
    if rank is None:return False
    if locate(detail,'rank'+str(rank),(bx-47,by+40,40,45))[0]<.74:return False
    head=gray(before[415:454,x-19:x+19])
    region=gray(detail[by+61:by+127,bx-29:bx+29])
    return cv.minMaxLoc(cv.matchTemplate(region,head,cv.TM_CCOEFF_NORMED))[1]>.71

@lru_cache(maxsize=120)
def render_name(name):
    from PIL import ImageFont
    import os
    fonts=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'
    images=[]
    for family in ('msyh.ttc','msyhbd.ttc','simhei.ttf'):
        try:font=ImageFont.truetype(str(fonts/family),40)
        except OSError:continue
        mask=font.getmask(name,mode='L')
        a=np.array(mask,dtype=np.uint8).reshape(mask.size[::-1])
        x,y,w,h=cv.boundingRect(a)
        if w and h:images.append(a[y:y+h,x:x+w])
    return images

def panel_matches(im,name):
    name=name.strip()
    if not 1<=len(name)<=7:return False
    panel=gray(im[194:227,11:160])
    x,y,w,h=cv.boundingRect((panel>145).astype(np.uint8))
    if not 11<h<27 or abs(w/h-len(name))>.48:return False
    if name in ('锏','逻各斯','黍','缪尔赛思'):
        key={'锏':'jian_name','逻各斯':'logos_name','黍':'shu_name','缪尔赛思':'muelsyse_name_detail'}[name]
        glyph=cv.resize(atlas()[key],(w,h),interpolation=cv.INTER_AREA)
        if cv.matchTemplate(panel[y:y+h,x:x+w],glyph,cv.TM_CCOEFF_NORMED)[0,0]>.66:
            return True
    for img in render_name(name):
        t=cv.resize(img,(w,h),interpolation=cv.INTER_AREA)
        if cv.matchTemplate(t,panel[y:y+h,x:x+w],cv.TM_CCOEFF_NORMED)[0,0]>.56:
            return True
    return False

def refresh_visible(im):
    # At zero gold the button can dim. Check the label, not the yellow fill.
    return locate(im,'refresh_label',(1180,461,80,47))[0]>.74

def refill_slots(im,locked):
    """Prefer lower tiers. The protected cards carry V and VI badges."""
    eligible=[]
    for i,rank in ranks(im).items():
        if i in locked or rank==3:continue  # VI copies are kept for the merge
        x=SLOTS[i]
        if gold_logos(im,x) or locate(im,'logos_unit',(x-31,394,62,91))[0]>.64:continue
        if locate(im,'shu_unit',(x-32,395,64,100))[0]>.67:continue
        priority=0 if rank in (0,2,5,6) else 1
        eligible.append((priority,i))
    return [i for _,i in sorted(eligible)]

def refill_allowed(im,rank):
    # Read the actual detail, even if a protected card is disabled in the shop.
    if rank==3:return False
    panel=gray(im[194:227,11:160])
    x,y,w,h=cv.boundingRect((panel>145).astype(np.uint8))
    if not 11<h<27 or not 0<=x<16 or w<10 or x+w>=panel.shape[1]:return False
    if any(panel_matches(im,name) for name in ('黍','逻各斯')):return False
    for key,count in [('shu_name',1),('logos_name',3)]:
        if abs(w/h-count)>.65:continue
        glyph=cv.resize(atlas()[key],(w,h),interpolation=cv.INTER_AREA)
        if cv.matchTemplate(panel[y:y+h,x:x+w],glyph,cv.TM_CCOEFF_NORMED)[0,0]>.40:return False
    # Conservative fallback when fonts differ: same tier and name length.
    if rank in (1,4) and w/h<1.65:return False
    return True

MUEL='缪尔赛思'
OWNED='已有六星'
MUEL_NAMES={MUEL,'缪尔塞斯','缪尔赛斯','缪尔塞思'}

def reward_signature(im,i):
    # Only the face and printed name, independent of card column and price.
    cx=REWARDS[i]
    score,(zx,zy)=locate(im,'zero',(cx+10,526,49,40))
    if score<.65 or im.shape[0]<zy+145 or im.shape[1]<zx+33:return None
    face=gray(im[zy+17:zy+75,zx-40:zx+30])
    text=gray(im[zy+123:zy+144,zx-74:zx+21])
    return np.vstack([cv.resize(face,(40,30),interpolation=cv.INTER_AREA),
                      cv.resize(text,(40,10),interpolation=cv.INTER_AREA)])

def reward_key(im,i,history):
    signature=reward_signature(im,i)
    if signature is None or signature[:30].std()<6:return None
    for key in history:
        other=np.frombuffer(bytes.fromhex(key),np.uint8).reshape(40,40)
        face=cv.minMaxLoc(cv.matchTemplate(other[:30],signature[2:28,2:-2],cv.TM_CCOEFF_NORMED))[1]
        label=cv.minMaxLoc(cv.matchTemplate(other[30:],signature[31:39,2:-2],cv.TM_CCOEFF_NORMED))[1]
        if face>.90 or (signature[31:39,2:-2].std()>8 and (label>.90 or (face>.73 and label>.70))):return key
    return signature.tobytes().hex()

def new_reward_row(previous,current):
    changed=0
    for i in range(3):
        first=reward_signature(previous,i)
        second=reward_signature(current,i)
        if first is None or second is None or second[:30].std()<8:continue
        if cv.minMaxLoc(cv.matchTemplate(first[:30],second[2:28,2:-2],cv.TM_CCOEFF_NORMED))[1]<.60:
            changed+=1
    return changed>=2

def priority_reward(im,excluded=()):
    # Anchor each offer on its cyan zero. The gold highlight extends into
    # the lower name strip, unlike warm portrait art or a featured badge.
    named=[]
    lit=[]
    for i,cx in enumerate(REWARDS):
        if i in excluded:continue
        score,(zx,zy)=locate(im,'zero',(cx+10,526,49,40))
        if score<.65:continue
        x=zx-33
        y=zy-544
        if locate(im,'six_badge',(x-69,535+y,48,41))[0]<.78:continue
        face=locate(im,'muelsyse_face',(x-19,550+y,94,86))[0]
        label=locate(im,'muelsyse_name',(x-53,659+y,89,39))[0]
        if face>.85 or label>.85 or (face>.72 and label>.69):
            named.append((max(face,label),MUEL,i))
        if im.shape[0]<689+y or im.shape[1]<x+62:continue
        b,g,r=cv.split(im[634+y:687+y,x-62:x+62])
        warm=(r>228)&(g>202)&(r.astype(int)-b>21)
        glow=min(float(warm[:30].mean()),float(warm[33:].mean()))
        if glow>.32:lit.append((glow,OWNED,i))
    # Prefer the leftmost equivalent offer to avoid switching during sparkles.
    if named:return max(named,key=lambda m:m[0])
    if lit:return lit[0]
    return None

def bench_status(im,locked):
    seats=ranks(im)
    golden=idle_elites(im,set(PAIR_SPRITES),seats)
    labels=[]
    for i,x in enumerate(SLOTS):
        text='空 / 待认' if i not in seats else '已占用'
        if i in golden:text='金'+golden[i]
        elif i in seats:
            matches=[(locate(im,key,(x-31,394,62,100))[0],name)
                     for name,(key,tiers) in PAIR_SPRITES.items() if seats[i] in tiers]
            score,name=max(matches,default=(0,''))
            if score>=.72:text=name
        labels.append((i+1 in locked,text))
    return labels

def target_reward(im,targets,threshold,order=None):
    """Evaluate every enabled target before consulting any per-match caps."""
    slots=[gray(im[525:716,cx-76:cx+76]) for cx in REWARDS]
    best=(-1,None,None)
    order=order or {}
    for name,t in targets:
        if name.strip() in MUEL_NAMES:continue
        h,w=t.shape
        # Ignore prices and badges. On full cards the gold glow can wash
        # out the entire lower half, so also check the unobscured portrait.
        regions=[]
        if h>=50 and w>=28:
            regions.append((t[int(.182*h):int(.87*h),int(.08*w):int(.95*w)],min(.91,threshold)))
        if h>=80 and .60*h<w<.98*h:
            regions.append((t[int(.19*h):int(.48*h),int(.40*w):int(.94*w)],max(.90,min(.94,threshold))))
        elif h>=20 and w>=20:
            regions.append((t,max(.90,threshold)))
        for roi,minimum in regions:
            if roi.std()<7:continue
            for scale in (1.667,1.615,1.715):
                part=cv.resize(roi,None,fx=scale,fy=scale)
                for i,slot in enumerate(slots):
                    if part.shape[0]>slot.shape[0] or part.shape[1]>slot.shape[1]:continue
                    score=cv.minMaxLoc(cv.matchTemplate(slot,part,cv.TM_CCOEFF_NORMED))[1]
                    if score>=minimum and (order.get(name,50),-score)<(order.get(best[1],100),-best[0]):
                        best=(score,name,i)
    return best if best[1] is not None else None

def reward_choice(im,targets,threshold,*,priority=True,history=None,order=None):
    target=target_reward(im,targets,threshold,order)
    if target:return target
    excluded=set()
    if history:
        excluded={i for i in range(3) if history.get(reward_key(im,i,history),0)>=2}
    if priority:
        chosen=priority_reward(im,excluded)
        if chosen:return chosen
    return (-1,None,next((i for i in range(3) if i not in excluded),None))

def compare_slots(before,after,slot):
    cx=SLOTS[slot]
    def portrait(im):return gray(im[415:492,cx-21:cx+22])
    first,second=portrait(before),portrait(after)
    if min(first.std(),second.std())<3:return 0.0
    return float(cv.matchTemplate(first,second,cv.TM_CCOEFF_NORMED)[0,0])
