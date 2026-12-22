import ctypes as c
from ctypes import wintypes as wt
import os, time
import shop
import pacts
from vision import *
from privilege import elevated
from wallet import wallet_rect,read_gold,shop_price
from typing import NamedTuple

LOW_GOLD={'诗怀雅','逻各斯','黍'}
REFILL_GOAL=2

class TripleOffer(NamedTuple):
    name:str
    point:tuple
    pair:tuple
    price:int
u=c.windll.user32
mouse=c.WinDLL('user32',use_last_error=True)
mouse.SetCursorPos.argtypes=(c.c_int,c.c_int)
mouse.SetCursorPos.restype=wt.BOOL
class MouseInfo(c.Structure):
    _fields_=[('dx',wt.LONG),('dy',wt.LONG),('data',wt.DWORD),
              ('flags',wt.DWORD),('time',wt.DWORD),('extra',c.c_size_t)]

class Input(c.Structure):
    _fields_=[('type',wt.DWORD),('mi',MouseInfo)]

mouse.SendInput.argtypes=(wt.UINT,c.POINTER(Input),c.c_int)
mouse.SendInput.restype=wt.UINT

def send_button(flags):
    packet=Input(0,MouseInfo(flags=flags))
    c.set_last_error(0)
    if mouse.SendInput(1,c.byref(packet),c.sizeof(packet))!=1:
        raise input_failure('鼠标按下' if flags==2 else '鼠标释放',c.get_last_error())

def input_failure(action,code):
    info=f'（错误 {code}）' if code else ''
    suggestion='检查窗口或游戏输入限制' if elevated(os.getpid()) else '可用右上角管理员重启后测试'
    return Stop(f'{action}失败{info}，{suggestion}')
try: u.SetProcessDpiAwarenessContext(c.c_void_p(-4))
except AttributeError: u.SetProcessDPIAware()
for api in ('GetForegroundWindow','GetAncestor','WindowFromPoint'):
    getattr(u,api).restype=wt.HWND
u.WindowFromPoint.argtypes=[wt.POINT]
u.GetAncestor.argtypes=[wt.HWND,wt.UINT]
import mss

def windows():
    result={}
    @c.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    def enum(h,_):
        buf=c.create_unicode_buffer(512)
        pid=wt.DWORD()
        u.GetWindowThreadProcessId(h,c.byref(pid))
        if pid.value!=os.getpid() and u.IsWindowVisible(h) and u.GetWindowTextW(h,buf,512):
            result[f'{buf.value}  ·  {h}']=(h,buf.value)
        return True
    u.EnumWindows(enum,0)
    return result

def geometry(h):
    r,p=wt.RECT(),wt.POINT()
    if not h or u.IsIconic(h) or not u.GetClientRect(h,c.byref(r)) or not u.ClientToScreen(h,c.byref(p)):
        raise ValueError('请先还原窗口并重新选择')
    return p.x,p.y,r.right,r.bottom

def capture(screen,rect):
    x,y,w,h=rect
    return np.array(screen.grab((x,y,x+w,y+h)))[:,:,:3]

def foreground(h):
    return h and u.GetForegroundWindow()==h

def visible(h,x,y):
    return u.GetAncestor(u.WindowFromPoint(wt.POINT(x,y)),2)==h

def down(k):
    return bool(u.GetAsyncKeyState(k)&0x8000)

class Stop(Exception): pass

class Desktop:
    def __init__(self,h,size,event,screen):
        self.h,self.size,self.event,self.screen=h,tuple(size),event,screen

    def guard(self):
        p=wt.POINT()
        if not u.GetCursorPos(c.byref(p)): raise Stop('无法读取鼠标位置，请检查当前桌面')
        if self.event.is_set() or down(27) or (0<=p.x<=3 and 0<=p.y<=3):
            raise Stop('已紧急停止')
        if not foreground(self.h):
            raise Stop('游戏失去焦点，已停止')
        x,y,w,h=geometry(self.h)
        if (w,h)!=self.size:
            raise Stop('窗口尺寸变了，请重新标定')
        return x,y

    def snap(self,rect):
        x,y=self.guard()
        a,b,w,h=rect
        return capture(self.screen,(a+x,b+y,w,h))

    def move(self,pt,dragging=False):
        x,y=self.guard()
        if not inside((*pt,1,1),*self.size):raise Stop('鼠标目标超出游戏窗口')
        a,b=x+pt[0],y+pt[1]
        if not visible(self.h,a,b) or (down(1) and not dragging):
            raise Stop('点击位置被遮挡或鼠标被按住')
        c.set_last_error(0)
        if not mouse.SetCursorPos(a,b):
            raise input_failure('移动鼠标',c.get_last_error())
        self.wait(.009)
        p=wt.POINT()
        if not u.GetCursorPos(c.byref(p)) or self.guard()!=(x,y) or max(abs(p.x-a),abs(p.y-b))>4 or not visible(self.h,p.x,p.y):
            raise Stop('位置发生变化，已停止')

    def click(self,pt):
        self.move(pt)
        send_button(2)
        try: time.sleep(.013)
        finally: send_button(4)

    def wait(self,seconds):
        if self.event.wait(max(0,seconds)): raise Stop('已停止')

    def drag_coin(self,source,probe,confirm):
        self.move(source)
        send_button(2)
        ok=False
        try:
            self.wait(.06)
            self.move((source[0],source[1]+round(self.size[1]*.045)),True)
            self.wait(.19)
            for _ in range(6):
                if probe():break
                self.wait(.055)
            else:raise Stop('未确认盟约之币，取消拖放')
            ok=confirm(lambda p:self.move(p,True))
            if not ok:raise Stop('未找到有空装备格的整备干员')
            self.guard()
        finally:
            try:
                if not ok and foreground(self.h) and not self.event.is_set():
                    self.move((round(self.size[0]*.48),round(self.size[1]*.15)),True)
            finally:send_button(4)

def layout(w,h):
    if abs(w/h-16/9)>.03:
        raise ValueError('快捷标定仅支持 16:9，其他比例请手动标定')
    return [round(w*725/766),round(h*276/430)], [round(w*72/766),round(h*302/430),round(w*585/766),round(h*127/430)]

def load_targets(files,w,scale):
    result=[]
    for path,base in files:
        a=decode(Path(path).read_bytes())
        factor=(w/base if base else 1)*scale
        if min(a.shape)*factor<10 or max(a.shape)*factor>2000:
            raise ValueError('模板尺寸不适合当前窗口，请重新截取')
        result.append((Path(path).stem,resize(a,factor)))
    return result

def yellow(img):
    b,g,r=cv.split(img)
    return np.mean((r>170)&(g>110)&(b<115)&(r>g*.92))>.20

class RoundActions:
    def __init__(self,e,d,show):
        self.e,self.d,self.show=e,d,show
        self.w,self.h=e.cfg['size']
        self.pending_red=bool(e.cfg.get('recover_red') and e.cfg.get('reward'))
        self.failed_coins={}
        self.last_coin_slot=None
        self.recent=None
        self.reward_sold=0
        self.elite_sold=0
        self.used=0
        self.refill_sold=0
        self.room_sold=0
        self.tracing=False
        self.locked={i-1 for i in e.cfg.get('protected_slots',[1,2,3]) if i in range(1,11)}
        self.trace=getattr(e,'trace',lambda *args:None)
        self.initial_scan=True
        self.history=getattr(e,'reward_history',{})
        self.dismissed=set()
        self.rechecked=set()
    def point(self,x,y):
        return round(x*self.w/shop.W),round(y*self.h/shop.H)
    def screen(self):
        return cv.resize(self.d.snap((0,0,self.w,self.h)),(shop.W,shop.H),interpolation=cv.INTER_AREA)
    def note(self,s):
        self.e.action=s
        if self.tracing:self.trace(s)
        self.show(s)
    def cash(self):
        return read_gold(self.d.snap(wallet_rect(self.w,self.h)))

    def close_refill_detail(self,slot,reference):
        self.d.click(self.point(473,184))
        for _ in range(20):
            self.d.wait(.09)
            view=self.screen()
            if (not shop.sell_button(view,slot) and slot in shop.ranks(view)
                    and shop.compare_slots(reference,view,slot)>.52
                    and self.cash() is not None and shop.refresh_visible(view)):
                return
        raise Stop('补金时未确认详情已关闭，保留干员并暂停')

    def close_wrong_detail(self):
        # Click empty space, never the sell button. Wait for the shop to return.
        self.d.click(self.point(473,184))
        for _ in range(24):
            self.d.wait(.085)
            view=self.screen()
            if shop.refresh_visible(view) and not shop.sell_button(view,0):
                return
        raise Stop('未确认详情关闭，已暂停')

    def sale(self,slot,reference,name=None,*,red=False,refill=False,room=None):
        if name and name in self.e.protected_elites():
            self.note(f'{name} 未启用精锐出售，已保留')
            return False
        ordinary=refill or (room is not None and not name)
        if room is not None and slot in room.pair:raise Stop('禁止卖出三连所需的对子')
        if slot in self.locked:
            self.note(f'第 {slot+1} 格受保护，已保留')
            return
        gold_check={'锏':shop.gold_jian,'逻各斯':shop.gold_logos,
                    '黍':shop.gold_shu,'诗怀雅':shop.gold_swire}.get(name)
        if gold_check and (reference is None or not self.e.cfg.get('sell_elite')
                           or not gold_check(reference,shop.SLOTS[slot])):
            self.note(f'未确认金{name}，保留普通干员')
            return
        d=self.d
        before=shop.ranks(reference)
        if slot not in before:raise Stop('未确认整备位，未出售')
        if room is not None:
            a=self.verify_offer(room,full=True)
            if shop.ranks(a)!=before:raise Stop('腾位前整备区变化，未出售')
        else:a=self.screen()
        if refill and self.e.cfg.get('equip') and shop.coins(a):
            self.note('检测到新币，取消普通出售')
            return False
        if gold_check and not gold_check(a,shop.SLOTS[slot]):
            self.note(f'金{name}还未稳定，重新扫描')
            return
        if slot not in shop.ranks(a) or shop.compare_slots(reference,a,slot)<.56:
            raise Stop('整备位发生变化，未出售')
        if ordinary and (shop.ranks(a)[slot]!=before[slot] or slot not in shop.refill_slots(a,self.locked)):
            raise Stop('补金候选发生变化，未出售')
        if red and not shop.red_reward(a,shop.SLOTS[slot]):raise Stop('未确认红发奖励，已保留')
        def select(y):
            self.note(f'点开整备区第 {slot+1} 格，核对出售按钮')
            d.click(self.point(shop.SLOTS[slot],y))
            d.wait(.09)
            if hasattr(d,'move'):d.move(self.point(477,139))
            d.wait(.085)
        select(459)
        reason='未找到黄色出售按钮'
        seen=False
        for t in range(30):
            detail=self.screen()
            point=shop.sell_button(detail,slot)
            if point:
                seen=True
                if name and not shop.panel_matches(detail,name):
                    reason='已找到出售按钮，详情名字未匹配 '+name
                    if (t>=5 and name!=shop.MUEL and (slot,name) not in self.dismissed
                            and detail is not None and any(shop.panel_matches(detail,n)
                                for n in ('黍','诗怀雅','锏','逻各斯','雪猎') if n!=name)):
                        self.dismissed.add((slot,name))
                        self.note(f'第 {slot+1} 格不是{name}，关闭详情重扫')
                        self.close_wrong_detail()
                        return
                elif gold_check and not gold_check(detail,point[0]):
                    reason=f'已点开{name}，未确认出售按钮下方的金光'
                elif name==shop.MUEL and not shop.same_selected_unit(reference,detail,slot,point):
                    reason='缪尔赛思与新增奖励不符'
                elif not name and not shop.same_selected_unit(reference,detail,slot,point):
                    reason='出售按钮下方的干员与新增奖励不符'
                else:
                    reason='出售按钮或选中干员未稳定'
                    d.wait(.085)
                    check=self.screen()
                    second=shop.sell_button(check,slot)
                    if second and max(abs(a-b) for a,b in zip(point,second))<=5:
                        if name and not shop.panel_matches(check,name):continue
                        if gold_check and not gold_check(check,second[0]):continue
                        if name==shop.MUEL and not shop.same_selected_unit(reference,check,slot,second):continue
                        if not name and not shop.same_selected_unit(reference,check,slot,second):continue
                        if red and not shop.red_reward(check,second[0]):
                            raise Stop('选中干员与红发奖励不符，未卖出')
                        if ordinary:
                            if any(shop.panel_matches(check,n) for n in self.e.protected_elites()):
                                self.note(f'第 {slot+1} 格设置了保留，跳过')
                                self.close_refill_detail(slot,reference)
                                return False
                            if not all(shop.refill_allowed(v,before[slot]) for v in (detail,check)):
                                self.note(f'第 {slot+1} 格疑似黍、逻各斯或名字不清，跳过')
                                self.close_refill_detail(slot,reference)
                                return False
                            if room is not None and any(shop.panel_matches(v,room.name) for v in (detail,check)):
                                raise Stop('选中的是三连所需干员，已取消出售')
                        elif not name and any(shop.panel_matches(check,n) for n,_ in self.e.reward_targets()):
                            raise Stop('奖励详情疑似目标干员，保留并暂停')
                        if slot in self.locked:raise Stop('保护格禁止出售')
                        if room is not None and (shop.free_cards(check) or not shop.same_selected_unit(reference,check,slot,second)):
                            raise Stop('腾位时画面变化，未出售')
                        self.note(f'已核对第 {slot+1} 格，点击出售')
                        d.click(self.point(*second))
                        d.wait(.26)
                        clear=0
                        for _ in range(24):
                            out=self.screen()
                            remaining=shop.ranks(out)
                            if (slot not in remaining and len(before.keys()-remaining.keys()-{slot})<=1
                                    and not shop.sell_button(out,slot)
                                    and (yellow(d.snap(self.e.button)) or ((refill or gold_check) and shop.refresh_visible(out)))
                                    and shop.compare_slots(reference,out,slot)<.48):
                                clear+=1
                            else:clear=0
                            if clear>=2:
                                if room is not None:
                                    if name:self.elite_sold+=1
                                    else:self.room_sold+=1
                                    self.e.monitor(d,out,force=True)
                                    self.note(f'已腾出第 {slot+1} 格，复核 {room.name} 第三张')
                                    return True
                                if refill:
                                    self.refill_sold+=1
                                    self.e.monitor(d,out,force=True)
                                    self.note(f'补金已售第 {slot+1} 格，核对到账')
                                    return True
                                if name and name!=shop.MUEL:self.elite_sold+=1
                                else:self.reward_sold+=1
                                self.e.monitor(d,out,force=True)
                                self.note('已出售'+(name or '非目标奖励'))
                                return
                            d.wait(.075)
                        raise Stop('未确认出售结果，已暂停')
            elif (t==12 and not seen and yellow(d.snap(self.e.button))
                  and not shop.free_cards(detail) and shop.ranks(detail).get(slot)==before[slot]
                  and shop.same_selected_unit(reference,detail,slot,(shop.SLOTS[slot],341))):
                reference=detail
                select(445)
            d.wait(.06)
        # No sell click has been sent here. Recover once from a detail
        # panel that never stabilized. Never repeat a submitted sale.
        if (seen and detail is not None and (slot,name) not in self.rechecked
                and shop.sell_button(detail,slot) and not shop.free_cards(detail)):
            self.rechecked.add((slot,name))
            self.note(f'第 {slot+1} 格详情未稳定，关闭后再核对一次')
            self.close_wrong_detail()
            restored=self.screen()
            if (not shop.free_cards(restored) and shop.ranks(restored)==before
                    and shop.compare_slots(reference,restored,slot)>.70):
                return self.sale(slot,restored,name,red=red,refill=refill,room=room)
        raise Stop(reason+'，未卖出')

    def offer_frame(self):
        raw=self.d.snap((0,0,self.w,self.h))
        view=cv.resize(raw,(shop.W,shop.H),interpolation=cv.INTER_AREA)
        if shop.free_cards(view) or not shop.refresh_visible(view) or not yellow(cut(raw,self.e.button)):
            raise Stop('三连腾位时商店已变化，暂停')
        cash=read_gold(cut(raw,wallet_rect(self.w,self.h)))
        if cash is None:raise Stop('未读清三连预算，暂停')
        row=cut(raw,self.e.area)
        self.e.check_watch(self.d,row)
        self.e.read_levels(self.d,raw)
        return view,row,cash

    def matching_offer(self,view,row,cash,name,pair,skip=()):
        score,_,_,point=self.e.find(row,cash,skip,only=name)
        if score<max(.90,self.e.limit):return None
        price=shop_price(view,round(point[0]*shop.W/self.w))
        if price is None:return None
        return TripleOffer(name,point,pair,price)

    def verify_offer(self,offer,*,full):
        view,row,cash=self.offer_frame()
        seats=shop.ranks(view)
        pair=shop.ordinary_pair(view,offer.name,seats)
        if len(seats)!=len(shop.SLOTS)-int(not full) or pair!=offer.pair:
            raise Stop('整备区或对子已变化，停止三连腾位')
        match=self.matching_offer(view,row,cash,offer.name,pair)
        if (not match or match.price!=offer.price or cash+int(full)<offer.price or
                max(abs(a-b) for a,b in zip(match.point,offer.point))>5):
            raise Stop('第三张位置、价格或余额变化，停止三连腾位')
        return view

    def make_room(self,skip):
        """A paid third copy is the only reason to free one extra slot."""
        view,row,cash=self.offer_frame()
        seats=shop.ranks(view)
        if len(seats)!=len(shop.SLOTS):return None
        # Search all enabled offers, even when a different target scores higher.
        for name,_ in self.e.candidates(cash):
            pair=shop.ordinary_pair(view,name,seats)
            if not pair:continue
            offer=self.matching_offer(view,row,cash,name,pair,skip)
            if offer and cash+1>=offer.price:break
        else:
            self.note('满员，未确认可买的第三张，不腾位')
            return None
        self.d.wait(.085)
        check=self.verify_offer(offer,full=True)
        if shop.ranks(check)!=seats:raise Stop('整备区未稳定，未腾位')
        locked=self.locked|set(pair)
        enabled=self.e.elite_names()
        candidates=[]
        first=shop.idle_elites(view,set(shop.PAIR_SPRITES),seats)
        second=shop.idle_elites(check,set(shop.PAIR_SPRITES),seats)
        if self.e.cfg.get('sell_elite'):
            for hero in ('逻各斯','黍','诗怀雅','锏','雪猎'):
                if hero not in enabled:continue
                candidates.extend((i,hero) for i in first if i not in locked and first[i]==second.get(i)==hero)
        locked.update(first)
        locked.update(second)
        stable=shop.refill_slots(view,locked)
        candidates.extend((i,None) for i in shop.refill_slots(check,locked) if i in stable)
        self.note(f'满员，确认 {name} 第三张，售价 {offer.price} 金，只腾一格')
        for i,hero in candidates:
            if self.sale(i,check,hero,room=offer):
                for _ in range(16):
                    self.d.wait(.08)
                    amount=self.cash()
                    if amount is not None and amount>cash:break
                else:raise Stop('腾位后未确认到账，暂停，不再卖人')
                after=self.verify_offer(offer,full=False)
                if i in shop.ranks(after):raise Stop('未确认原位已空，暂停')
                self.recent=(name,after)
                return offer
        raise Stop('可三连，但没有能安全出售的干员，未继续刷新')

    def refill(self,current,amount):
        """Only proceed to a second sale after the first one has paid out."""
        self.tracing=True
        try:
            skipped=set()
            while amount<REFILL_GOAL:
                self.d.wait(.12)
                view=self.screen()
                if (shop.free_cards(view) or not shop.refresh_visible(view)
                        or self.cash()!=amount):return
                # A coin can be hidden for a few frames by Swire's hat.
                # Never fund the roll by selling her while the coin is visible.
                if self.e.cfg.get('equip'):
                    if shop.coins(view):
                        self.spend_coins(view)
                        return
                    if shop.coins(current):return
                    if ((self.recent and self.recent[0]=='诗怀雅') or
                            any(shop.locate(view,'swire',(x-31,405,62,87))[0]>.70 for x in shop.SLOTS)):
                        for _ in range(5):
                            self.d.wait(.09)
                            view=self.screen()
                            if shop.free_cards(view) or not shop.refresh_visible(view) or self.cash()!=amount:return
                            if shop.coins(view):
                                self.spend_coins(view)
                                return
                if self.e.cfg.get('sell_elite'):
                    enabled=self.e.elite_names()
                    for hero,detect in [('逻各斯',shop.gold_logos),('黍',shop.gold_shu),('诗怀雅',shop.gold_swire),('锏',shop.gold_jian)]:
                        if hero not in enabled:continue
                        for idx,x in enumerate(shop.SLOTS):
                            if idx in self.locked:continue
                            if detect(view,x):
                                if not detect(current,x):return
                                self.note(f'先卖第 {idx+1} 格金{hero}，保留普通六星')
                                sold_before=self.elite_sold
                                self.sale(idx,view,hero)
                                if self.elite_sold>sold_before:
                                    for _ in range(18):
                                        self.d.wait(.09)
                                        value=self.cash()
                                        if value is not None and value>amount:break
                                    else:raise Stop(f'金{hero}出售后未确认到账，停止普通补卖')
                                return
                            if detect(current,x):return
                choices=shop.refill_slots(view,self.locked|skipped)
                stable=shop.refill_slots(current,self.locked|skipped)
                i=next((s for s in choices if s in stable),None)
                if i is None:raise Stop('不足 2 金，未找到可安全出售的非锁定干员')
                if self.cash()!=amount:return
                self.note(f'断电补金  {amount} 金，检查第 {i+1} 格')
                skipped.add(i)
                if not self.sale(i,view,refill=True):
                    current=self.screen()
                    continue
                previous=None
                for _ in range(24):
                    self.d.wait(.10)
                    value=self.cash()
                    if value is not None and value>amount and value==previous:break
                    previous=value
                else:raise Stop('未确认补金到账，暂停继续出售')
                self.e.gold=amount=value
                self.note(f'补金到账 {amount} 金'+('，恢复倒转' if amount>=REFILL_GOAL else '，继续补金'))
                current=self.screen()
        except Stop as err:
            self.trace('补金停止  '+str(err))
            raise
        finally:self.tracing=False

    def reserve_cleanup(self,current,*,inspect_only=False):
        if self.initial_scan and self.e.cfg.get('sell_elite'):
            self.note('开局检查整备区 1–10 格')
            views=[current]
            for _ in range(2):
                self.d.wait(.095)
                views.append(self.screen())
            if shop.free_cards(views[-1]) or not (yellow(self.d.snap(self.e.button)) or
                    (inspect_only and shop.refresh_visible(views[-1]))):return True
            enabled=self.e.elite_names()
            seats=[shop.ranks(v) for v in views]
            options=[shop.idle_elites(v,enabled,s) for v,s in zip(views,seats)]
            report=[]
            for i in range(len(shop.SLOTS)):
                if i in self.locked:status='保护'
                elif sum(i in s for s in seats)<2:status='空或未确认'
                elif i in options[-1] and any(o.get(i)==options[-1][i] for o in options[:-1]):
                    status='待核对'+options[-1][i]
                else:status='保留'
                report.append(f'{i+1}格{status}')
            self.trace('开局整备区  '+'  '.join(report),True)
            self.note('已检查 10 格，保护格 '+('、'.join(str(i+1) for i in sorted(self.locked)) or '无'))
            self.initial_scan=False
            current=views[-1]
        if inspect_only:return False
        occupied=shop.ranks(current)
        if not occupied:return False
        if self.e.cfg.get('make_room') and len(occupied)==len(shop.SLOTS):
            # Let the paid-shop check decide which pair must be preserved.
            return False
        if self.pending_red:
            # One-time recovery is tied to the confirmed portrait AND fifth bench slot.
            if 4 not in self.locked and 4 in occupied and shop.red_reward(current,shop.SLOTS[4]):
                self.sale(4,current,red=True)
                self.pending_red=False
                self.note('已补卖红发奖励')
                return True
            self.pending_red=False
            self.note('本轮未见原位红发奖励，取消补卖')
        if self.e.cfg.get('sell_elite'):
            enabled=self.e.elite_names()
            options=shop.idle_elites(current,enabled,occupied)
            for idx in self.locked:options.pop(idx,None)
            if options:
                self.d.wait(.085)
                check=self.screen()
                stable=shop.idle_elites(check,enabled,shop.ranks(check))
                for idx,name in options.items():
                    if stable.get(idx)==name:
                        self.tracing=True
                        try:
                            self.note(f'补查第 {idx+1} 格精锐 {name}')
                            self.sale(idx,check,name)
                        except Exception as exc:
                            self.trace('停止原因  '+str(exc))
                            raise
                        finally:
                            self.tracing=False
                        return True
        return False
    def reward(self,view):
        self.trace('三连开始',self.initial_scan)
        self.tracing=True
        try:
            self._reward(view)
            if self.e.observe:self.e.monitor(self.d,self.screen(),force=True)
            self.trace('三连处理结束')
        except Exception as exc:
            self.trace('停止原因  '+str(exc))
            raise
        finally:
            self.tracing=False

    def _reward(self,view):
        d=self.d
        self.note('检测到三联，正在核对奖励')
        elite=shop.elites(view)
        observed=shop.ranks(view)
        # The merge animation and the infinity badge appear at different times.
        for _ in range(4):
            d.wait(.065)
            a=self.screen()
            if not shop.free_cards(a):raise Stop('奖励界面变化，未选牌')
            elite.update(shop.elites(a))
            observed.update(shop.ranks(a))

        def choose(view):
            return shop.reward_choice(view,self.e.reward_targets(),self.e.limit,history=self.history,
                                      order={n:r.get('priority',50) for n,r in self.e.rules.items()})
        score,name,i=choose(a)
        if i is None:raise Stop('三张奖励均已拿满，暂停等待手选')
        before=shop.ranks(a)
        for _ in range(8):
            d.wait(.055)
            check=self.screen()
            if not shop.free_cards(check) or choose(check)[1:]!=(name,i):
                raise Stop('奖励变化，已暂停')
            slots=shop.ranks(check)
            observed.update(slots)
            if slots.keys()==before.keys():break
            before=slots
        else:raise Stop('整备区未稳定，未选奖励')
        self.trace('选牌前占用格  '+str(sorted(j+1 for j in observed)))
        key=shop.reward_key(check,i,self.history) if name==shop.OWNED else None
        if name==shop.OWNED and key is None:raise Stop('未核对奖励卡，暂停选牌')
        self.note(f'三连第 {i+1} 张 '+(name or '非目标，核对后卖出'))
        p=self.point(shop.REWARDS[i],614)
        d.click(p)
        d.wait(self.e.cfg['double']/1000)
        second=self.screen()
        if shop.free_cards(second) and not shop.new_reward_row(check,second) and choose(second)[1:]==(name,i):d.click(p)
        d.wait(.18)
        consecutive=0
        original_elite=elite.copy()
        for _ in range(36):
            after=self.screen()
            elite.update(shop.elites(after))
            if name and name!=shop.MUEL and shop.free_cards(after) and shop.new_reward_row(check,after):
                consecutive+=1
                if consecutive>=2:
                    if name==shop.OWNED:
                        self.history[key]=2
                        if hasattr(self.e,'save_history'):self.e.save_history(self.history)
                        self.note('触发下一轮三连，该非目标六星后续跳过')
                    else:self.note(f'已领目标 {name}，继续下一轮三连')
                    self.recent=None
                    return
            else:consecutive=0
            if not shop.free_cards(after) and yellow(d.snap(self.e.button)):break
            d.wait(.065)
        else:raise Stop('三联未结束，请确认奖励')
        if not name or name==shop.MUEL:
            self.note('已领取'+(name or '杂牌')+'，等待新干员落稳')
            last_slot=last_view=None
            streak=0
            for _ in range(34):
                elite.update(shop.elites(after))
                new=shop.arrival(check,observed,after)
                if new is not None and new==last_slot:
                    streak+=1
                    if streak>=4 and shop.compare_slots(last_view,after,new)>.69:
                        # The rank badge appears before the summoned sprite. Use the
                        # most recent settled pose for the detail-panel comparison.
                        break
                else:streak=0
                last_slot,last_view=new,after
                d.wait(.08)
                after=self.screen()
            else:
                self.trace('选牌后占用格  '+str(sorted(j+1 for j in shop.ranks(after))))
                raise Stop('未确认唯一新增奖励或干员仍在进场，未出售')
            self.sale(new,after,name)
        elif name==shop.OWNED:
            merged=bool(elite-original_elite)
            for _ in range(9):
                seats=shop.ranks(after)
                if seats.keys()-observed.keys():break
                if shop.elites(after)-original_elite or (seats and len(seats)<len(before)):
                    d.wait(.10)
                    later=self.screen()
                    if (shop.elites(later)-original_elite or shop.ranks(later).keys()==seats.keys()):
                        merged=True
                        break
                d.wait(.075)
                after=self.screen()
            self.history[key]=2 if merged else min(2,self.history.get(key,0)+1)
            if hasattr(self.e,'save_history'):self.e.save_history(self.history)
            self.note('已有六星碰金，后续跳过' if merged else f'保留已有六星，已拿 {self.history[key]}/2')
        else:self.note('已领取目标奖励 '+name)
        # A badge can flash over a different seat during the camera pan.
        # Use fresh sprite, tier and glow checks, not the last purchase name.
        if self.e.cfg.get('sell_elite') and self.recent:
            d.wait(.095)
            current=self.screen()
            if not shop.free_cards(current) and yellow(d.snap(self.e.button)):
                self.note('三连结束，重新核对整排精锐')
                self.reserve_cleanup(current)
        self.recent=None
    def equip(self,a,source):
        d=self.d
        old=read_gold(cut(a,wallet_rect(shop.W,shop.H)))
        occupants=shop.ranks(a)
        if not occupants:return False
        # The reserve camera pans down as soon as a coin is picked up.
        # The active equipment slot must light up, not just the operator.
        source_slot=min(range(len(shop.SLOTS)),key=lambda i:abs(shop.SLOTS[i]-source[0]))
        self.note(f'发现第 {source_slot+1} 格盟约之币，检查装备位')
        def slots(move):
            order=sorted(occupants,key=lambda i:(i!=self.last_coin_slot,abs(shop.SLOTS[i]-source[0])))
            for i in order:
                cx=round(637+(shop.SLOTS[i]-637)*1.18)
                if not 380<cx<1160:continue
                move(self.point(cx,592))
                d.wait(.145)
                panel=self.screen()
                if not shop.holding_coin(panel):return False
                if shop.empty_popup(panel,cx):
                    d.wait(.06)
                    if shop.empty_popup(self.screen(),cx):
                        self.last_coin_slot=i
                        return True
            return False
        try:
            d.drag_coin(self.point(*source),lambda:shop.holding_coin(self.screen()),slots)
        except Stop as exc:
            self.trace('用币停止  '+str(exc))
            raise
        d.wait(.36)
        for _ in range(12):
            after=self.screen()
            if not shop.holding_coin(after) and (yellow(d.snap(self.e.button)) or shop.refresh_visible(after)):
                new=read_gold(cut(after,wallet_rect(shop.W,shop.H)))
                if not any(abs(x-source[0])<24 for x,y in shop.coins(after)) or (
                        old is not None and new is not None and new>old):
                    self.used+=1
                    self.e.monitor(d,after,force=True)
                    self.note(f'已用盟约之币 {self.used} 枚，放入第 {self.last_coin_slot+1} 格')
                    return True
            d.wait(.065)
        return False

    def spend_coins(self,current):
        tracing=self.tracing
        self.tracing=True
        try:
            return self._spend_coins(current)
        finally:self.tracing=tracing

    def _spend_coins(self,current):
        # Rescan after every release: stacks shift, new coins can occupy the same cell.
        did_work=False
        for _ in range(24):
            if shop.free_cards(current):break
            sources=shop.coins(current)
            if did_work and not sources:
                # A replacement coin can appear several frames after the old one vanishes.
                for _ in range(3):
                    self.d.wait(.09)
                    current=self.screen()
                    if shop.free_cards(current) or not yellow(self.d.snap(self.e.button)):return True
                    sources=shop.coins(current)
                    if sources:break
            if not sources:break
            available=[p for p in sources if self.failed_coins.get(round(p[0]/40),0)<2]
            if not available:
                raise Stop('未看到余额增加或金币消失，已暂停核对')
            source=min(available,key=lambda p:self.failed_coins.get(round(p[0]/40),0))
            key=round(source[0]/40)
            if self.equip(current,source):
                self.failed_coins.clear()
                did_work=True
            else:
                self.failed_coins[key]=self.failed_coins.get(key,0)+1
            self.d.wait(.08)
            current=self.screen()
            if not yellow(self.d.snap(self.e.button)):break
        return did_work

class Engine:
    def __init__(self,cfg,files):
        self.cfg=cfg
        self.point,self.area=cfg['point'],cfg['area']
        w,h=cfg['size']
        if not self.point or not self.area: raise ValueError('请先标定刷新点与商店范围')
        self.button=centered(self.point,round(w*.054),round(h*.042))
        if not inside(self.button,w,h) or not inside(self.area,w,h) or inside((self.point[0]-self.area[0],self.point[1]-self.area[1],1,1),*self.area[2:]):
            raise ValueError('检查标定，刷新点应在商店范围外且远离窗口边缘')
        self.scale=min(1,766/w)
        self.reward_history={}
        self.targets=load_targets(files,w,self.scale)
        if not self.targets: raise ValueError('请至少添加一张模板')
        if any(t.shape[1]>round(self.area[2]*self.scale) or t.shape[0]>round(self.area[3]*self.scale) for _,t in self.targets):
            raise ValueError('模板大于商店范围，请只截一张卡的局部')
        self.limit=cfg['threshold']/100
        self.rules=cfg.get('rules',{})
        self.wallet=wallet_rect(w,h) if (cfg.get('gold_rule') or any(
            r.get('minimum') for r in self.rules.values())) else None
        self.gold=None
        self.action=""
        self.scores={}
        self.levels={}
        self.reasons={}
        self.observe=None
        self.actions=None
        self.confirmed=0
        self.rolls=0
        self.events=lambda msg:None
        self.next_monitor=0
        self.next_levels=0
        self.board=[]
        self.live_gold=None

    def read_levels(self,device,raw=None):
        region=pacts.strip_rect(*self.cfg['size'])
        self.levels=pacts.read(cut(raw,region) if raw is not None else device.snap(region))
        self.next_levels=time.monotonic()+.45

    def monitor(self,device,view=None,force=False):
        if not self.observe:return
        now=time.monotonic()
        if not force and now<self.next_monitor:return
        if view is None:
            raw=device.snap((0,0,*self.cfg['size']))
            view=cv.resize(raw,(shop.W,shop.H),interpolation=cv.INTER_AREA)
            if now>=self.next_levels:self.read_levels(device,raw)
        self.live_gold=read_gold(cut(view,wallet_rect(shop.W,shop.H)))
        self.board=shop.bench_status(view,self.cfg.get('protected_slots',[]))
        self.next_monitor=now+.45
        self.observe()

    def settled(self,device,point,original):
        """Shorten the cooldown only after two stable, changed slot images."""
        delay=self.cfg['cool']/1000
        if not self.cfg.get('fast'):
            device.wait(delay)
            return
        side=max(12,round(self.cfg['size'][0]*.043))
        rect=centered(point,side,side)
        rel=(rect[0]-self.area[0],rect[1]-self.area[1],side,side)
        if not inside(rel,*self.area[2:]):
            device.wait(delay)
            return
        before=gray(cut(original,rel))
        last=None
        while delay>0:
            step=min(delay,.06)
            device.wait(step)
            delay-=step
            current=gray(device.snap(rect))
            if (last is not None and cv.absdiff(current,before).mean()>25
                    and cv.absdiff(current,last).mean()<4):break
            last=current

    def record_purchase(self,device,name,point,original,*,merged=False):
        if not self.observe:return
        if not merged:
            side=max(12,round(self.cfg['size'][0]*.044))
            local=centered((point[0]-self.area[0],point[1]-self.area[1]),side,side)
            if not inside(local,*self.area[2:]):return
            before=gray(cut(original,local))
            after=gray(device.snap(centered(point,side,side)))
            if cv.absdiff(before,after).mean()<22 or similar(before,after)>.68:
                self.events(f'{name} 购买未确认，等待卡位变化')
                return
        self.confirmed+=1
        self.events(f'已买 {name} · '+('触发三连' if merged else '卡位已变化'))
        self.monitor(device,force=True)

    def reward_targets(self):
        # Watching a consumable must never turn it into a free operator pick.
        return [(n,t) for n,t in self.targets if self.rules.get(n,{}).get('mode')!='item']

    def elite_names(self):
        return {n.strip() for n,_ in self.reward_targets() if self.rules.get(n,{}).get('sell',True)}

    def protected_elites(self):
        return {n for n,r in self.rules.items() if n not in shop.MUEL_NAMES and not r.get('sell',True) and r.get('mode')!='item'}

    def watchers(self):
        return [(n,t) for n,t in self.targets if self.rules.get(n,{}).get('mode') in ('pause','item')]

    @staticmethod
    def template_hit(crop,n,t):
        raw=match(crop,[(n,t)])
        h,w=t.shape
        if h>=50 and .6*h<w<.98*h:
            # Ignore the cost, lower border and animated badges when the
            # configured shop ends a few pixels before the bottom of the card.
            top,left=round(.18*h),round(.06*w)
            part=t[top:round(.90*h),left:round(.96*w)]
            score,_,(x,y,_,_)=match(crop,[(n,part)])
            if score>raw[0]:
                raw=(score,n,(x-left,y-top,w,h))
        return raw

    def pause_match(self,row):
        watch=self.watchers()
        if not watch:return None
        crop=resize(gray(row),self.scale)
        score,name,rect=max((self.template_hit(crop,n,t) for n,t in watch),key=lambda hit:hit[0])
        if score>=self.limit:return name,score,rect

    def check_watch(self,device,row=None):
        if not self.watchers():return
        first=self.pause_match(device.snap(self.area) if row is None else row)
        if not first:return
        device.wait(.035)
        second=self.pause_match(device.snap(self.area))
        if second and first[0]==second[0] and max(abs(u-v) for u,v in zip(first[2],second[2]))<=5:
            raise Stop(f'追卡命中「{first[0]}」，已暂停，请手动购买后继续')
        raise Stop(f'疑似「{first[0]}」，画面变化，已停刷核对')

    def restriction(self,n,gold):
        rule=self.rules.get(n,{})
        if n.strip() in shop.MUEL_NAMES:return '仅免费三连'
        if rule.get('mode') in ('pause','item'):return '遇到暂停'
        if rule.get('mode')=='free':return '仅免费三连'
        if self.cfg.get('gold_rule') and gold is not None and gold<=5 and n.strip() not in LOW_GOLD:
            return '低余额保护'
        minimum=rule.get('minimum',0)
        if minimum and (gold is None or gold<minimum):return f'未满 {minimum} 金'
        pact=rule.get('pact')
        if pact:
            if pact not in self.levels:return pact+'未读清'
            if self.levels[pact]>=rule.get('cap',999):return f'{pact}已达 {self.levels[pact]} 层'
        return ''

    def candidates(self,gold):
        if self.wallet and gold is None:raise Stop('未读清金币，已停止。请检查右下角余额区域')
        reasons={n:self.restriction(n,gold) for n,_ in self.targets}
        for n,why in reasons.items():
            if why and why!=self.reasons.get(n):self.events(f'跳过购买 {n} · {why}')
        self.reasons=reasons
        allowed=[t for t in self.targets if not reasons[t[0]]]
        if not allowed and not self.watchers():
            if all(n.strip() in shop.MUEL_NAMES for n,_ in self.targets):
                raise Stop('缪尔赛思仅用于免费三连，请启用其他目标')
            if self.cfg.get('gold_rule') and gold<=5 and not any(n.strip() in LOW_GOLD for n,_ in self.targets):
                raise Stop('余额 ≤ 5，没有启用的低余额干员，已停止')
            raise Stop('无符合条件的目标，暂停 · '+next(iter(reasons.values())))
        return allowed

    def balance(self,device):
        if self.wallet:
            # Reward animations sometimes cover the number. Never reuse stale gold.
            self.gold=None
            for attempt in range(12):
                self.gold=read_gold(device.snap(self.wallet))
                if self.gold is not None:break
                device.wait(.05)
            if self.gold is None:raise Stop('金币识别失败，已停。请用识别预览核对右下角余额')
        return self.gold

    def find(self,bgr,gold=None,skip=(),*,only=None):
        crop=resize(gray(bgr),self.scale)
        for px,py in skip:
            x=round((px-self.area[0]-self.cfg['dx'])*self.scale)
            half=round(self.cfg['size'][0]*self.scale*.041)
            crop[:,max(0,x-half):x+half]=0
        results=[]
        self.scores={}
        for n,t in self.candidates(gold):
            if only is not None and n!=only:continue
            raw=self.template_hit(crop,n,t)
            self.scores[n]=round(raw[0],3)
            results.append(raw)
        if not results:return -1,None,None,None
        score,name,rect=max(results,key=lambda result:result[0])
        x,y,w,h=[round(i/self.scale) for i in rect]
        x+=self.area[0]
        y+=self.area[1]
        p=(x+w//2+self.cfg['dx'],y+h//2+self.cfg['dy'])
        if not inside((p[0]-self.area[0],p[1]-self.area[1],1,1),*self.area[2:]):
            if score>=self.limit: raise Stop('点击偏移超出商店区域')
        return score,name,(x,y,w,h),p

    def run(self,device,show):
        c=self.cfg
        hits=rolls=0
        last_refresh=blocked=0
        skip=[]
        def progress(msg):
            show(rolls,hits,0,msg)
        only_watch=bool(self.watchers()) and len(self.watchers())==len(self.targets)
        refill=c['mode']=='auto' and not only_watch and c.get('refill',False)
        actions=RoundActions(self,device,progress) if c['mode']=='auto' and not only_watch and any(c.get(k) for k in ('reward','equip','sell_elite','refill','make_room')) else None
        self.actions=actions
        has_caps=any(self.rules.get(n,{}).get('pact') for n,_ in self.targets)
        next_view=0
        start=time.monotonic()
        while True:
            now=time.monotonic()
            if now-start>=c['seconds']: raise Stop('到达单次时限')
            ready=yellow(device.snap(self.button))
            if has_caps and now>=self.next_levels:self.read_levels(device)
            self.monitor(device)
            if ready and self.watchers():self.check_watch(device)
            cash=actions.cash() if refill else None
            short=cash is not None and cash<REFILL_GOAL
            if actions and (not ready or now>=next_view or short):
                current=actions.screen()
                next_view=now+.28
                if shop.free_cards(current):
                    if not c.get('reward'):raise Stop('三联选牌未开启，请手动选牌')
                    actions.reward(current)
                    skip.clear()
                    blocked=next_view=0
                    continue
                if (not ready and actions.initial_scan and c.get('sell_elite') and
                        shop.sell_button(current,0) and shop.panel_matches(current,'黍')):
                    actions.note('关闭上次停留的黍详情，重新核对整备区')
                    actions.close_wrong_detail()
                    next_view=blocked=0
                    continue
                if refill and ready and cash is None:
                    if self.wallet:self.balance(device)
                    else:device.wait(.10)
                    next_view=0
                    continue
                if short and shop.refresh_visible(current):
                    if actions.reserve_cleanup(current,inspect_only=True):
                        next_view=0
                        continue
                    actions.refill(current,cash)
                    next_view=blocked=0
                    continue
                if short and ready:raise Stop('不足 2 金，未核对刷新标志，暂停补金')
                if ready:
                    if actions.reserve_cleanup(current):
                        next_view=0
                        continue
                    if c.get('equip') and actions.spend_coins(current):
                        next_view=0
                        continue
            if not ready:
                if not blocked: blocked=now
                if now-blocked>2: raise Stop('刷新按钮持续不可用，请检查商店或奖励')
                device.wait(.06)
                continue
            blocked=0
            balance=self.balance(device)
            if refill and self.wallet and balance<REFILL_GOAL:
                next_view=0
                continue
            row=device.snap(self.area)
            self.check_watch(device,row)
            score,name,box,p=self.find(row,balance,skip)
            show(rolls,hits,score,name if score>=self.limit else '')
            offer=None
            if score>=self.limit and actions and c.get('make_room'):
                view=actions.screen()
                if shop.free_cards(view):next_view=0;continue
                if len(shop.ranks(view))==len(shop.SLOTS):
                    actions.tracing=True
                    try:offer=actions.make_room(skip)
                    finally:actions.tracing=False
                    if offer:
                        name,p=offer.name,offer.point
                        balance=self.balance(device)
                    else:
                        score=-1
                        skip.clear()
            if score>=self.limit:
                device.wait(.018)
                if self.balance(device)!=balance:
                    if offer:raise Stop('腾位后余额变化，暂停购买')
                    continue
                if self.rules.get(name,{}).get('pact'):self.read_levels(device)
                original=device.snap(self.area)
                self.check_watch(device,original)
                s2,n2,_,p2=self.find(original,balance,skip,only=offer.name if offer else None)
                if offer and (s2<max(.90,self.limit) or n2!=name or max(abs(a-b) for a,b in zip(p,p2))>5):
                    raise Stop('腾位后未确认第三张，已暂停')
                if s2<self.limit or name!=n2 or max(abs(a-b) for a,b in zip(p,p2))>max(5,box[2]*.08):
                    continue
                if c['mode']=='watch': raise Stop(f'识别到 {name}  {s2:.2f}，未点击')
                if not yellow(device.snap(self.button)):
                    if offer:raise Stop('腾位后商店不可用，已暂停')
                    continue
                if actions:
                    previous=actions.verify_offer(offer,full=False) if offer else actions.screen()
                    if shop.free_cards(previous):next_view=0;continue
                    actions.recent=(name,previous)
                if self.wallet and read_gold(device.snap(self.wallet))!=balance:
                    if offer:raise Stop('腾位后余额未稳定，暂停购买')
                    continue
                device.click(p2)
                device.wait(c['double']/1000)
                if offer and shop.free_cards(actions.screen()):
                    hits+=1
                    self.record_purchase(device,name,p2,original,merged=True)
                    skip.clear()
                    next_view=0
                    continue
                if self.wallet and ((c.get('gold_rule') and name.strip() not in LOW_GOLD)
                                    or self.rules.get(name,{}).get('minimum')):
                    current=read_gold(device.snap(self.wallet))
                    if current is None or self.restriction(name,current):
                        raise Stop('金币变化或读数不清，未发送第二次点击')
                device.click(p2)
                skip.append(p2)
                next_view=0
                hits+=1
                show(rolls,hits,s2,name)
                self.settled(device,p2,original)
                self.next_monitor=self.next_levels=0
                self.events(f'购买尝试 {name} · 匹配 {s2:.0%}')
                if offer:
                    for _ in range(30):
                        if shop.free_cards(actions.screen()):break
                        device.wait(.075)
                    else:raise Stop('腾位购买后未确认三连，暂停，不再卖人')
                    self.record_purchase(device,name,p2,original,merged=True)
                    skip.clear()
                    continue
                self.record_purchase(device,name,p2,original)
                if actions:
                    # Move the cursor off the purchased card to remove its hover highlight.
                    device.move(self.point)
            elif c['mode']=='watch':
                device.wait(c['scan']/1000)
            elif now-last_refresh>=c['interval']/1000:
                if rolls>=c['count']: raise Stop('已到刷新次数上限')
                if not yellow(device.snap(self.button)): continue
                if skip:
                    # Give delayed animations a chance to finish before spending a refresh.
                    device.wait(.095)
                    if actions and shop.free_cards(actions.screen()):
                        next_view=0
                        continue
                    amount=self.balance(device)
                    row=device.snap(self.area)
                    score2,_,_,_=self.find(row,amount,skip)
                    if score2>=self.limit:continue
                    if not yellow(device.snap(self.button)):continue
                    if self.find(row,amount)[0]>=self.limit:
                        for _ in range(8):
                            device.wait(.075)
                            if not yellow(device.snap(self.button)):break
                            if self.find(device.snap(self.area),amount)[0]<self.limit:break
                        else:raise Stop('已扫描其余卡位，原位目标仍未消失，请核对金币')
                        next_view=0
                        continue
                self.check_watch(device)
                device.click(self.point)
                rolls+=1
                self.rolls=rolls
                self.events(f'刷新第 {rolls} 次')
                skip.clear()
                if actions:actions.recent=None
                last_refresh=time.monotonic()
                device.wait(c['scan']/1000)
            else:
                device.wait(min(c['scan']/1000,max(0,c['interval']/1000-(time.monotonic()-last_refresh))))
