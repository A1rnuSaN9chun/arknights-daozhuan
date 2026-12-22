import json,queue,threading,sys,uuid
from engine import *
import tkinter as tk
from tkinter import ttk,messagebox,filedialog,simpledialog
from PIL import Image,ImageTk
from contextlib import suppress
from panels import Rules,Dashboard,MODES

ROOT=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
PACK=Path(__file__).with_name('personal')
PROFILE=PACK/'profile.json'
OFFLINE=PROFILE.is_file()
PERSONAL=json.loads(PROFILE.read_text(encoding='utf8')) if OFFLINE else {}
EMBEDDED={f for _,f,_ in PERSONAL.get('items',[])}
DATA=(Path(os.environ.get('LOCALAPPDATA') or Path.home()/'AppData'/'Local')/'卫戍倒转助手'/'离线版3.0') if OFFLINE else ROOT/'设置'
TRACE=DATA/'最近运行.txt'
HISTORY=DATA/'本局六星.json'
CONF=DATA/'配置.json'
ASSET=Path(__file__).with_name('logos.png')
NAVY='#162c40'
BG='#eff3f6'
TEAL='#087b70'
MUTED='#586f80'
WHITE='#ffffff'
HOT={**{chr(k):k for k in range(65,91)},**{'F'+str(n):111+n for n in range(1,13)},'Space':32}
BASE=dict(title='明日方舟',point=None,area=None,size=None,items=[],builtin=True,start='E',stop='Space',
          disabled=[],rules={},fast=False,pause_key='F9',gold_rule=True,refill=False,make_room=False,protected_slots=[1,2,3],
          interval=150,scan=80,double=65,cool=301,threshold=85,dx=0,dy=0,count=100,seconds=60)

def label(p,s,sz=10,color=NAVY,bold=False,**opts):
    return tk.Label(p,text=s,bg=p['bg'],fg=color,font=('Microsoft YaHei UI',sz,'bold' if bold else 'normal'),**opts)

def button(p,s,fn,primary=False,**opts):
    return tk.Button(p,text=s,command=fn,bg=TEAL if primary else '#e6f0f3',fg=WHITE if primary else NAVY,
        activebackground='#15665f' if primary else '#d6e5ec',activeforeground=WHITE if primary else NAVY,
        relief='flat',bd=0,padx=10,pady=5,cursor='hand2',font=('Microsoft YaHei UI',10,'bold'),**opts)

def row(p,space=3):
    f=tk.Frame(p,bg=p['bg'])
    f.pack(fill='x',pady=space)
    return f

class Viewer(tk.Toplevel):
    def __init__(self,app,shot,kind):
        super().__init__(app)
        self.app,self.shot,self.kind=app,shot,kind
        self.title('卫戍倒转  /  窗口快照')
        self.configure(bg=NAVY)
        self.resizable(False,False)
        self.bind('<Escape>',lambda e:self.destroy())
        w,h=shot.shape[1],shot.shape[0]
        self.r=min(1, self.winfo_screenwidth()*.88/w,(self.winfo_screenheight()*.83-80)/h,1450/w)
        W,H=round(w*self.r),round(h*self.r)
        notes={'item':'框选商店道具的独特图案，避开价格和边框。命中后暂停等待手买。','point':'单击黄色「刷新」按钮中间','area':'拖框选中底部一整排可购买的卡片，不含刷新按钮',
               'card':'拖框截一张卡的头像和特征，避开价格、边框和鼠标高亮','preview':'预览图仅用于核对，不会点击'}
        self.tip=label(self,notes[kind]+'    ·    Esc 取消',11,WHITE,True)
        self.tip.pack(pady=10)
        self.cv=tk.Canvas(self,width=W,height=H,highlightthickness=0,cursor='crosshair')
        self.cv.pack()
        self.image=ImageTk.PhotoImage(Image.fromarray(cv.cvtColor(shot,cv.COLOR_BGR2RGB)).resize((W,H)))
        self.cv.create_image(0,0,anchor='nw',image=self.image)
        if kind=='preview':
            e=app.engine()
            e.read_levels(None,shot)
            ok=yellow(cut(shot,e.button))
            self.box(e.area,'#00e4ff')
            self.box(e.button,'#ffdb49' if ok else '#ff6437')
            gold=read_gold(cut(shot,e.wallet)) if e.wallet else None
            if e.wallet:self.box(e.wallet,'#fdabff')
            normalized=cv.resize(shot,(shop.W,shop.H),interpolation=cv.INTER_AREA)
            app.live.update(levels=e.levels,board=shop.bench_status(normalized,e.cfg['protected_slots']),gold=gold)
            try:
                watch=e.pause_match(cut(shot,e.area))
                if watch:
                    name,score,local=watch
                    x,y,w0,h0=[round(v/e.scale) for v in local]
                    rect=(x+e.area[0],y+e.area[1],w0,h0)
                    pt=(rect[0]+w0//2,rect[1]+h0//2)
                    e.scores={name:score}
                else:score,name,rect,pt=e.find(cut(shot,e.area),gold)
                app.display_scores(e.scores)
                def mark(cx,cy,w,h,color):
                    self.box(centered((round(cx*shot.shape[1]/shop.W),round(cy*shot.shape[0]/shop.H)),
                        round(w*shot.shape[1]/shop.W),round(h*shot.shape[0]/shop.H)),color)
                for cx,cy in shop.coins(normalized):
                    mark(cx,cy,35,30,'#ffd341')
                    self.cv.create_text(cx*W/shop.W,(cy-27)*H/shop.H,text='盟约之币',fill='#ffd341',font=('Microsoft YaHei UI',10,'bold'))
                for pos in e.cfg['protected_slots']:
                    x=shop.SLOTS[pos-1]
                    mark(x,453,72,92,'#53f1ff')
                    self.cv.create_text(x*W/shop.W,395*H/shop.H,text=f'{pos} 格保护',fill='#53f1ff',font=('Microsoft YaHei UI',10,'bold'))
                for index,hero in shop.idle_elites(normalized,e.elite_names(),shop.ranks(normalized)).items():
                    if index+1 in e.cfg['protected_slots'] or not e.cfg.get('sell_elite'):continue
                    mark(shop.SLOTS[index],458,63,82,'#ffa86e')
                    self.cv.create_text(shop.SLOTS[index]*W/shop.W,405*H/shop.H,
                        text=f'{index+1} 格 · 查{hero}',fill='#ffcb69',font=('Microsoft YaHei UI',11,'bold'))
                if 5 not in e.cfg['protected_slots'] and e.cfg.get('reward') and e.cfg.get('recover_red') and shop.red_reward(normalized,shop.SLOTS[4]):
                    mark(shop.SLOTS[4],458,61,76,'#fa5d7d')
                hit=score>=e.limit
                if rect:
                    self.box(rect,'#4aff91' if hit else '#ff955c')
                    self.box(centered(pt,10,10),'white')
                prefix='余额限制关闭' if not e.wallet else f'{gold} 金 · '+('仅限三人' if gold is not None and gold<=5 and e.cfg['gold_rule'] else '按策略筛选')
                if watch:prefix='遇到暂停'
                if not rect:name='未命中追卡';score=0
                self.tip.config(text=f'{prefix}   /   刷新{"正常" if ok else "未确认"}   /   {name}  {score:.3f}   /   {"命中" if hit else "未命中"}')
            except Stop as err:self.tip.config(text=str(err))
            button(self,'关闭预览',self.destroy).pack(pady=8)
        else:
            self.cv.bind('<ButtonPress-1>',self.press)
            self.cv.bind('<B1-Motion>',self.drag)
            self.cv.bind('<ButtonRelease-1>',self.release)
        self.attributes('-topmost',True)
        self.grab_set()
        self.focus_force()

    def box(self,rect,color):
        x,y,w,h=rect
        self.cv.create_rectangle(*[v*self.r for v in (x,y,x+w,y+h)],outline=color,width=3)
    def press(self,event):
        self.begin=event.x,event.y
    def drag(self,event):
        if self.kind=='point':return
        self.cv.delete('select')
        self.cv.create_rectangle(*self.begin,event.x,event.y,outline='#29ffd4',width=3,tags='select')
    def release(self,event):
        w,h=self.shot.shape[1],self.shot.shape[0]
        x1,y1,x2,y2=[max(0,min(m,round(n/self.r))) for n,m in zip((*self.begin,event.x,event.y),(w,h,w,h))]
        rect=[min(x1,x2),min(y1,y2),abs(x2-x1),abs(y2-y1)]
        if self.kind!='point' and min(rect[2:])<16:
            self.tip.config(text='框选太小，请重新拖动')
            return
        if self.kind in ('card','item'):
            name=simpledialog.askstring('模板名称','给这张卡起个名字',initialvalue=('道具' if self.kind=='item' else '干员')+str(len(self.app.cfg['items'])+1),parent=self)
            if not name:return
            try:self.app.add(cut(self.shot,rect),name,w,item=self.kind=='item')
            except ValueError as exc:self.tip.config(text=str(exc));return
        else:
            self.app.cfg[self.kind]=[x1,y1] if self.kind=='point' else rect
        self.app.sync()
        self.destroy()

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('卫戍倒转助手 3.0 · 个人离线版' if OFFLINE else '卫戍倒转助手 3.0')
        dpi=self.winfo_fpixels('1i')
        if self.winfo_screenheight()<925:
            self.tk.call('tk','scaling',min(dpi/72,1.30))
        self.configure(bg=BG)
        self.resizable(False,False)
        self.cfg=dict(BASE,items=[],rules={})
        if OFFLINE:self.cfg.update(json.loads(PROFILE.read_text(encoding='utf8')))
        if CONF.exists():
            with suppress(Exception):
                self.cfg.update(json.loads(CONF.read_text(encoding='utf8')))
        self.hotkeys=list(HOT)
        if self.cfg['pause_key'] in (self.cfg['start'],self.cfg['stop']):
            self.cfg['pause_key']=next(k for k in ('F9','F10','F11') if k not in (self.cfg['start'],self.cfg['stop']))
        self.dashboard=None
        self.paused=False
        self.logs=[]
        self.live={}
        self.after_start=None
        self.job=None
        self.bus=queue.Queue()
        self.keys=set()
        self.pending=False
        self.stopper=threading.Event()
        self.controls=[]
        self.options={}
        self.option_add('*Font',('Microsoft YaHei UI',10))
        self.option_add('*TCombobox*Listbox.font',('Microsoft YaHei UI',10))
        head=tk.Frame(self,bg=NAVY,padx=19,pady=14)
        head.pack(fill='x')
        label(head,'卫戍倒转助手 · 离线版' if OFFLINE else '卫戍倒转助手',16,WHITE,True).pack(side='left')
        if elevated(os.getpid()):
            label(head,'管理员模式',10,'#9ce2d5').pack(side='right')
        elif getattr(sys,'frozen',False):
            self.btn(head,'管理员重启',self.restart_admin,side='right')
        body=tk.Frame(self,bg=BG,padx=14,pady=6)
        body.pack(fill='both')
        f=self.card(body,'01    游戏窗口')
        r=row(f)
        self.win=ttk.Combobox(r,width=38,state='readonly')
        self.win.pack(side='left',fill='x',expand=True,padx=(0,8))
        self.win.bind('<<ComboboxSelected>>',self.selected)
        self.btn(r,'更新列表',self.reload)
        r=row(f)
        for t,k in [('16:9 快捷标定','preset'),('拾取刷新点','point'),('框选商店','area')]:
            self.btn(r,t,lambda k=k:self.snap(k))
        self.btn(r,'测试移动',self.test_move)
        self.coords=label(f,'',9,MUTED)
        self.coords.pack(anchor='w')
        f=self.card(body,'02    目标卡片    ·    双击切换购买状态')
        r=row(f)
        self.cards=tk.Listbox(r,height=5,width=28,selectbackground='#c3eee6',selectforeground=NAVY,
                    bg='#f4f7fa',fg=NAVY,relief='flat',highlightthickness=0,exportselection=False,activestyle='none')
        self.cards.pack(side='left',fill='both',expand=True,padx=(0,6))
        scroll=ttk.Scrollbar(r,command=self.cards.yview)
        scroll.pack(side='left',fill='y')
        self.cards.config(yscrollcommand=scroll.set)
        self.cards.bind('<Double-Button-1>',lambda event:self.toggle_card())
        self.cards.bind('<Return>',lambda event:self.toggle_card())
        self.cards.bind('<<ListboxSelect>>',lambda event:self.toggle_label())
        s=tk.Frame(r,bg=WHITE)
        s.pack(side='right')
        self.btn(row(s,1),'截取卡片',lambda:self.snap('card'))
        self.btn(row(s,1),'导入图片',self.load_files)
        self.btn(row(s,1),'恢复内置' if OFFLINE else '还原预设',self.restore)
        z=tk.Frame(r,bg=WHITE)
        z.pack(side='right')
        self.toggle_btn=button(row(z,1),'禁用选中',self.toggle_card,True)
        self.toggle_btn.pack(padx=5)
        self.controls.append(self.toggle_btn)
        self.btn(row(z,1),'全部启用',self.enable_all)
        self.btn(row(z,1),'移除选中',self.remove)
        self.gold_rule=tk.BooleanVar(value=self.cfg['gold_rule'])
        rule=tk.Checkbutton(f,text='金币 ≤ 5 时，仅买已启用的诗怀雅、逻各斯、黍',
              variable=self.gold_rule,bg=WHITE,activebackground=WHITE,fg=NAVY,command=self.save)
        rule.pack(anchor='w')
        self.controls.append(rule)
        r=row(f)
        self.special={}
        for k,title in [('reward','三联选牌卖杂牌'),('sell_elite','卖精锐目标'),('equip','用盟约之币'),('refill','断电补至 2 金')]:
            flag=tk.BooleanVar(value=self.cfg.get(k,True))
            self.special[k]=flag
            opt=tk.Checkbutton(r,text=title,variable=flag,bg=WHITE,activebackground=WHITE,fg=NAVY,command=self.save)
            opt.pack(side='left',padx=(0,6))
            self.controls.append(opt)
        f=self.card(body,'03    识别与点击')
        r=row(f)
        for k,s in [('threshold','匹配 %'),('interval','刷新 ms'),('scan','识别 ms')]:
            self.field(r,s,k)
        r=row(f)
        for k,s in [('double','双击 ms'),('cool','买后 ms'),('count','最多刷新')]:
            self.field(r,s,k)
        r=row(f)
        self.keyvars={}
        for k,title in [('start','启动'),('stop','停止')]:
            label(r,title,10,MUTED).pack(side='left')
            cb=ttk.Combobox(r,width=6,state='readonly',values=list(HOT))
            cb.set(self.cfg[k])
            cb.pack(side='left',padx=(6,12))
            self.keyvars[k]=cb
            self.controls.append(cb)
        self.btn(r,'更多设置',self.advanced)
        self.btn(r,'新局清零',self.reset_rewards)
        r=row(body)
        self.auto=tk.BooleanVar(value=False)
        cb=tk.Checkbutton(r,text='允许自动刷新和双击购买',variable=self.auto,bg=BG,fg=NAVY,activebackground=BG,command=self.mode)
        cb.pack(side='left')
        self.controls.append(cb)
        self.btn(r,'策略设置',self.strategy)
        button(r,'悬浮窗',self.compact).pack(side='left',padx=3)
        self.btn(r,'识别预览',lambda:self.snap('preview'),side='right')
        r=row(body)
        self.launch=button(r,'启动只识别',self.start,True)
        self.launch.pack(side='left',fill='x',expand=True,padx=(0,6))
        self.abort=button(r,'停止  /  Esc',self.stop)
        self.abort.pack(side='right',fill='x',expand=True)
        self.status=label(body,'',10,TEAL,True,anchor='w',width=48)
        self.status.pack(fill='x',pady=(5,1))
        self.stats=label(body,'切回游戏后按启动键，移到主屏左上角可急停。',9,MUTED)
        self.stats.pack(anchor='w',pady=(0,5))
        self.reload()
        self.sync()
        self.say(f'内置 {len(EMBEDDED)} 张个人截图，首次使用请核对识别预览' if OFFLINE else '请先选择明日方舟窗口，标定后点「识别预览」')
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.after(25,self.tick)

    def say(self,s):
        self.status.config(text=str(s)[:46])
        if self.dashboard:self.dashboard.render()
    def strategy(self):
        if not self.job and not self.pending:Rules(self)
    def compact(self):
        if self.dashboard:return
        self.dashboard=Dashboard(self)
        self.withdraw()
    def append_log(self,s):
        entry=time.strftime('%H:%M:%S  ')+str(s)
        self.logs=(self.logs+[entry])[-200:]
        if self.dashboard:self.dashboard.append(entry)
    def pause_resume(self):
        if self.job:
            self.paused=True
            self.stopper.set()
            self.say('正在暂停，等待鼠标释放')
        elif not self.pending:self.start()
    def restart_admin(self):
        if self.job or self.pending:return
        if not messagebox.askyesno('管理员重启','仅当普通权限无法移动鼠标时使用。将保存设置，申请 Windows 管理员权限并重新打开助手。重启后仍为只识别模式。',parent=self):return
        self.save()
        launch=c.WinDLL('shell32',use_last_error=True).ShellExecuteW
        launch.argtypes=(wt.HWND,wt.LPCWSTR,wt.LPCWSTR,wt.LPCWSTR,wt.LPCWSTR,c.c_int)
        launch.restype=c.c_ssize_t
        os.environ['PYINSTALLER_RESET_ENVIRONMENT']='1'
        try:
            result=launch(self.winfo_id(),'runas',sys.executable,None,str(ROOT),1)
        finally:
            os.environ.pop('PYINSTALLER_RESET_ENVIRONMENT',None)
        if result>32:self.destroy()
        else:self.say('未取得管理员权限，保留当前窗口')

    def test_move(self):
        if self.job or self.pending:return
        try:
            h=self.handle()
            self.check_size(h)
            if not self.cfg['point']:raise ValueError('请先标定刷新点')
            self.stopper.clear()
            self.pending=True
            self.lock(True)
            self.say('测试中，仅移到刷新点，不点击')
            u.SetForegroundWindow(h)
            self.after(400,lambda:self.finish_move(h))
        except Exception as err:
            self.pending=False
            self.lock(False)
            self.say(err)

    def finish_move(self,h):
        try:
            Desktop(h,self.cfg['size'],self.stopper,None).move(self.cfg['point'])
            self.say('鼠标已移到刷新点，测试未点击')
        except Exception as err:self.say(err)
        finally:
            self.pending=False
            self.lock(False)
            self.lift()
            u.SetForegroundWindow(u.GetAncestor(self.winfo_id(),2))
    def card(self,parent,title):
        f=tk.Frame(parent,bg=WHITE,padx=14,pady=8)
        f.pack(fill='x',pady=5)
        label(f,title,11,TEAL,True).pack(anchor='w',pady=(0,3))
        return f
    def btn(self,parent,title,fn,side='left'):
        b=button(parent,title,fn)
        b.pack(side=side,padx=(0,5))
        self.controls.append(b)
    def field(self,r,title,k):
        label(r,title,10,MUTED,width=8,anchor='w').pack(side='left')
        v=tk.StringVar(value=str(self.cfg[k]))
        self.options[k]=v
        inp=ttk.Entry(r,textvariable=v,width=6,justify='center')
        inp.pack(side='left',padx=(1,12))
        self.controls.append(inp)
    def reload(self):
        before=self.win.get()
        self.handles=windows()
        names=list(self.handles)
        self.win['values']=names
        self.win.set(before if before in names else next((key for key in names if self.handles[key][1]==self.cfg['title']), ''))
    def handle(self):
        h,title=self.handles.get(self.win.get(),(0,''))
        if not h or not u.IsWindow(h) or windows().get(self.win.get())!=(h,title):raise ValueError('请选择游戏窗口，找不到时点更新列表')
        return h
    def selected(self,event):
        title=self.handles[self.win.get()][1]
        if title!=self.cfg['title']:
            self.cfg.update(title=title,point=None,area=None,size=None)
        self.sync()
    def entries(self):
        if self.cfg['builtin']:yield '逻各斯','@logos',ASSET,383
        for name,f,w in self.cfg['items']:yield name,f,(PACK if f in EMBEDDED else DATA)/f,w
    def display_scores(self,scores):
        previous=self.cards.curselection()
        top=self.cards.yview()[0]
        for i,(name,key,_,_) in enumerate(self.entries()):
            if key in self.cfg['disabled']:continue
            status=f"{scores[name]*100:.1f}%" if name in scores else "按策略跳过"
            line='  启用    '+name+'    '+status
            if self.cards.get(i)!=line:
                self.cards.delete(i)
                self.cards.insert(i,line)
                self.cards.itemconfig(i,fg=TEAL if name in scores else MUTED)
        if previous:self.cards.selection_set(previous[0])
        self.cards.yview_moveto(top)

    def toggle_label(self):
        sel=self.cards.curselection()
        off=sel and list(self.entries())[sel[0]][1] in self.cfg['disabled']
        self.toggle_btn.config(text='启用选中' if off else '禁用选中')
    def toggle_card(self):
        if self.job or self.pending:return
        sel=self.cards.curselection()
        if not sel:return
        name,key,_,_=list(self.entries())[sel[0]]
        off=set(self.cfg['disabled'])
        off.symmetric_difference_update({key})
        self.cfg['disabled']=sorted(off)
        self.sync()
        self.say(f'{name} 已禁用，模板保留' if key in off else f'{name} 已启用')
    def enable_all(self):
        self.cfg['disabled']=[]
        self.sync()
        self.say('已启用全部卡片')
    def sync(self):
        a,p=self.cfg['area'],self.cfg['point']
        self.coords.config(text='刷新点  '+(' , '.join(map(str,p)) if p else '未标定')+'      商店  '+(' , '.join(map(str,a)) if a else '未标定'))
        old=self.cards.curselection() or (0,)
        self.cards.delete(0,'end')
        for name,key,_,_ in self.entries():
            off=key in self.cfg['disabled']
            tag='  ·  内置' if key in EMBEDDED else '  ·  预设' if key=='@logos' else ''
            rule=self.cfg['rules'].get(name,{})
            mode=MODES[rule.get('mode','buy')]
            self.cards.insert('end',('  禁用    ' if off else '  '+mode+'    ')+name+tag)
            self.cards.itemconfig('end',fg='#84909b' if off else TEAL)
        if self.cards.size():
            idx=min(old[0],self.cards.size()-1)
            self.cards.selection_set(idx)
            self.cards.activate(idx)
            self.cards.see(idx)
        self.toggle_label()
        self.save()
    def params(self):
        d=self.cfg.copy()
        d.update({k:v.get() for k,v in self.special.items()})
        d['gold_rule']=self.gold_rule.get()
        for k,lo,hi in [('threshold',60,99),('interval',80,5000),('scan',30,2000),('double',25,400),('cool',120,5000),('count',1,999)]:
            try: val=int(self.options[k].get())
            except ValueError: raise ValueError('参数需填整数')
            if not lo<=val<=hi:raise ValueError(dict(threshold='匹配',interval='刷新',scan='识别',double='双击',cool='买后',count='最多刷新')[k]+f' 范围为 {lo} 到 {hi}')
            d[k]=val
        for k,cb in self.keyvars.items():d[k]=cb.get()
        if len({d['start'],d['stop'],d['pause_key']})!=3:raise ValueError('启动、停止和暂停键不能相同')
        self.cfg.update(d)
        d['mode']='auto' if self.auto.get() else 'watch'
        return d
    def save(self):
        self.cfg['gold_rule']=self.gold_rule.get()
        with suppress(ValueError):self.params()
        DATA.mkdir(parents=True,exist_ok=True)
        tmp=CONF.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.cfg,ensure_ascii=False,indent=2),encoding='utf8')
        tmp.replace(CONF)
    def reset_rewards(self):
        if self.job or self.pending:return
        if not messagebox.askyesno('新局清零','开始新对局，清除本局统计和六星选取次数？卡片和保护格保持不变。',parent=self):return
        HISTORY.unlink(missing_ok=True)
        self.live.clear()
        self.logs.clear()
        if self.dashboard:self.dashboard.log.delete(0,'end')
        self.say('已清零，只有非目标发光六星每名限选两次')

    def advanced(self):
        win=tk.Toplevel(self)
        win.title('更多设置')
        win.configure(bg=WHITE,padx=18,pady=18)
        win.grab_set()
        label(win,'保护格不出售 · 从左往右数，空位也算',10,NAVY,True).pack(anchor='w')
        locks={}
        for first in (1,6):
            r=row(win)
            for pos in range(first,first+5):
                locks[pos]=tk.BooleanVar(value=pos in self.cfg['protected_slots'])
                tk.Checkbutton(r,text=str(pos),width=4,variable=locks[pos],bg=WHITE).pack(side='left')
        label(win,'断电补金保留普通六星和黍，精锐按开关处理',9,MUTED).pack(anchor='w')
        label(win,'三连优先选已启用目标，次数不限',9,MUTED).pack(anchor='w')
        label(win,'没目标再拿缪尔赛思出售，其他发光六星每名限两次',9,MUTED).pack(anchor='w')
        room=tk.BooleanVar(value=self.cfg.get('make_room',False))
        tk.Checkbutton(win,text='满员时仅为商店第三张腾一格，卖后再买',variable=room,bg=WHITE).pack(anchor='w')
        recover=tk.BooleanVar(value=self.cfg.get('recover_red',False))
        tk.Checkbutton(win,text='仅本次补卖第 5 格红发奖励',variable=recover,bg=WHITE).pack(anchor='w')
        vs={}
        for k,title in [('dx','横向偏移（像素）'),('dy','纵向偏移（像素）'),('seconds','每次最多运行（秒）')]:
            r=row(win)
            label(r,title).pack(side='left')
            vs[k]=ttk.Entry(r,width=8)
            vs[k].insert(0,str(self.cfg[k]))
            vs[k].pack(side='right')
        def apply():
            try:
                d={k:int(v.get()) for k,v in vs.items()}
                if max(abs(d['dx']),abs(d['dy']))>300 or not 1<=d['seconds']<=600:raise ValueError()
            except ValueError:
                messagebox.showerror('检查参数','偏移 ±300，时限 1 到 600 秒',parent=win)
                return
            self.cfg.update(d,make_room=room.get(),recover_red=recover.get(),protected_slots=[i for i,v in locks.items() if v.get()])
            self.save()
            win.destroy()
        def show_trace():
            if TRACE.is_file():os.startfile(str(TRACE))
            else:messagebox.showinfo('最近三连','还没有三连或补卖记录',parent=win)
        button(win,'查看三连、用币和出售记录',show_trace).pack(pady=4)
        button(win,'保存',apply,True).pack(pady=8)
    def mode(self):
        self.launch.config(text='启动自动倒转' if self.auto.get() else '启动只识别')
        self.say(('会核对并补卖第 5 格红发奖励，可在更多设置关闭' if self.special['reward'].get() and self.cfg.get('recover_red') else ('低于 2 金会卖未锁定干员，保留普通六星和黍' if self.special['refill'].get() else '自动模式将按勾选项执行，请核对开关')) if self.auto.get() else '只识别模式，不会移动鼠标')
    def add(self,img,name,w,*,item=False):
        name=name.strip()[:32]
        if not name:raise ValueError('请输入有效名称')
        if item and any(n==name for n,*_ in self.entries()):raise ValueError('请给道具一个独立名称')
        if min(img.shape[:2])<12 or gray(img).std()<7:
            raise ValueError('截图太小或没有明显特征，请重新截取')
        path=uuid.uuid4().hex+'.png'
        (DATA/path).write_bytes(cv.imencode('.png',gray(img))[1].tobytes())
        if item:self.cfg['rules'][name]={'mode':'item'}
        self.cfg['items'].append([name,path,w])
        self.sync()
    def load_files(self):
        for f in filedialog.askopenfilenames(filetypes=[('卡片截图','*.png *.jpg *.jpeg *.bmp *.webp')]):
            try:self.add(decode(Path(f).read_bytes()),Path(f).stem,0)
            except Exception as err:self.say(err)
    def remove(self):
        sel=self.cards.curselection()
        if not sel:return
        name,key,_,_=list(self.entries())[sel[0]]
        if not messagebox.askyesno('移除模板',f'确定移除「{name}」？暂时不买可点“禁用选中”，保留模板。',parent=self):return
        self.cfg['disabled']=[v for v in self.cfg['disabled'] if v!=key]
        idx=sel[0]-int(self.cfg['builtin'])
        if idx<0:self.cfg['builtin']=False
        else:
            _,f,_=self.cfg['items'].pop(idx)
            if f not in EMBEDDED and Path(f).name==f and f.endswith('.png'):
                (DATA/f).unlink(missing_ok=True)
        self.sync()
    def restore(self):
        if OFFLINE:
            present={f for _,f,_ in self.cfg['items']}
            missing=[entry for entry in PERSONAL['items'] if entry[1] not in present]
            self.cfg['items'].extend(missing)
            self.cfg['disabled']=sorted(set(self.cfg['disabled']) |
                {key for _,key,_ in missing if key in PERSONAL['disabled']})
            self.sync()
            self.say(f'已恢复 {len(missing)} 张内置卡片' if missing else '全部内置卡片都在列表里')
            return
        self.cfg['builtin']=True
        self.cfg['disabled']=[v for v in self.cfg['disabled'] if v!='@logos']
        self.sync()
    def engine(self):
        d=self.params()
        if not d['size']:raise ValueError('请先标定窗口')
        rows=[row for row in self.entries() if row[1] not in d['disabled']]
        if not rows:raise ValueError('没有启用的卡片，请先启用至少一张')
        e=Engine(d,[(path,w) for _,_,path,w in rows])
        e.targets=[(entry[0],img) for entry,(_,img) in zip(rows,e.targets)]
        if HISTORY.is_file():
            saved=json.loads(HISTORY.read_text(encoding='utf8'))
            if not isinstance(saved,dict) or not all(len(k)==3200 and len(bytes.fromhex(k))==1600 and v in (1,2) for k,v in saved.items()):
                raise ValueError('六星选取记录异常，请检查或点新局清零')
            e.reward_history=saved
        def save_history(records):
            temp=HISTORY.with_suffix('.tmp')
            temp.write_text(json.dumps(records),encoding='utf8')
            temp.replace(HISTORY)
        e.save_history=save_history
        return e
    def check_size(self,h):
        x,y,w,height=geometry(h)
        if list((w,height))!=self.cfg['size']: raise ValueError('请按当前窗口大小重新标定')
        return x,y,w,height
    def snap(self,kind):
        try:
            h=self.handle()
            x,y,w,height=geometry(h)
            if kind=='preview':
                self.check_size(h)
                self.engine()
            if kind=='preset':
                p,a=layout(w,height)
                self.cfg.update(point=p,area=a,size=[w,height])
                self.sync()
                self.say('已套用 16:9 坐标，请核对蓝框与黄色刷新点')
                kind='preview'
            self.pending=True
            self.withdraw()
            u.SetForegroundWindow(h)
            self.after(400,lambda:self.grab_game(h,kind))
        except Exception as err:self.say(err)
    def grab_game(self,h,kind):
        try:
            if not foreground(h):raise ValueError('无法激活游戏，请先还原并保持游戏窗口可见')
            x,y,w,height=geometry(h)
            if kind=='preview':self.check_size(h)
            if [w,height]!=self.cfg['size']:
                self.cfg.update(point=None,area=None,size=[w,height])
                self.sync()
            with mss.MSS() as s:shot=capture(s,(x,y,w,height))
            self.deiconify()
            Viewer(self,shot,kind)
        except Exception as err:
            self.deiconify()
            self.say(err)
        finally:self.pending=False
    def start(self):
        if self.job or self.pending or self.grab_current():return
        try:
            h=self.handle()
            self.check_size(h)
            e=self.engine()
            self.save()
            if not foreground(h):
                u.SetForegroundWindow(h)
                self.pending=True
                self.after_start=self.after(350,lambda:self.begin(h,e))
            else:self.begin(h,e)
        except Exception as err:self.say(err)
    def begin(self,h,e):
        self.after_start=None
        self.pending=False
        if not foreground(h):
            self.say('请切到游戏后按启动键')
            return
        self.stopper.clear()
        self.paused=False
        self.lock(True)
        self.say('正在自动倒转' if self.auto.get() else '只识别中，命中后停止')
        self.job=threading.Thread(target=self.worker,args=(h,e),daemon=True)
        self.job.start()
        if self.dashboard:self.dashboard.render()
    def lock(self,busy):
        for w in [*self.controls,self.win,self.launch]:
            w.config(state='disabled' if busy else ('readonly' if isinstance(w,ttk.Combobox) else 'normal'))
    def worker(self,h,e):
        started=time.monotonic()
        totals=self.live.copy()
        def event(message):
            self.bus.put(('log',message))
            with suppress(OSError):
                with TRACE.open('a',encoding='utf8') as f:
                    f.write(time.strftime('%H:%M:%S ')+message+'\n')
        def trace(message,reset=False):
            event(message)
        def publish():
            actions=e.actions
            elapsed=time.monotonic()-started+totals.get('elapsed',0)
            sold=(actions.elite_sold+actions.refill_sold+actions.reward_sold+actions.room_sold) if actions else 0
            counts={'刷新':e.rolls,'购买':e.confirmed,'出售':sold,'用币':actions.used if actions else 0}
            data={k:totals.get(k,0)+v for k,v in counts.items()}
            data.update(board=e.board or totals.get('board',[(False,'待认')]*10),levels=e.levels.copy(),
                        gold=e.live_gold if e.live_gold is not None else e.gold,elapsed=elapsed,
                        rpm=round(60*data['刷新']/max(1,elapsed)))
            self.bus.put(('live',data))
        e.observe=publish
        e.trace=trace
        e.events=event
        def show(rolls,hits,score,name):
            if score==0 and name:
                self.bus.put(('action',name))
                if not (e.actions and e.actions.tracing):event(name)
            elif e.scores:self.bus.put(('scores',e.scores.copy()))
            money='' if e.gold is None else f'{e.gold} 金  ·  '
            self.bus.put(('stats',f'{money}刷新 {rolls}   购买尝试 {hits}   匹配 {score:.2f}   {name[:10]}'))
        with suppress(OSError):
            if TRACE.exists() and TRACE.stat().st_size>512000:TRACE.write_text('',encoding='utf8')
        event('开始自动倒转' if e.cfg['mode']=='auto' else '开始只识别')
        try:
            with mss.MSS() as s:
                e.run(Desktop(h,self.cfg['size'],self.stopper,s),show)
        except Exception as err:
            publish()
            event(str(err))
            self.bus.put(('end',str(err)))
    def stop(self):
        self.paused=False
        self.stopper.set()
        if self.after_start is not None:
            self.after_cancel(self.after_start)
            self.after_start=None
            self.pending=False
            self.say('已取消启动')
    def tick(self):
        try:
            while not self.bus.empty():
                k,msg=self.bus.get_nowait()
                if k=='stats':self.stats.config(text=msg)
                elif k=='log':self.append_log(msg)
                elif k=='live':
                    self.live=msg
                    if self.dashboard:self.dashboard.render()
                elif k=='scores':self.display_scores(msg)
                elif k=='action':
                    if msg in ('已补卖红发奖励','本轮未见原位红发奖励，取消补卖'):
                        self.cfg['recover_red']=False
                        self.save()
                    self.say(msg)
                else:
                    self.lock(False)
                    self.job=None
                    if msg.startswith(('追卡命中','疑似「')):self.paused=True
                    if self.paused and msg in ('已停止','已紧急停止','游戏失去焦点，已停止'):
                        msg=f"已暂停 · 按 {self.cfg['pause_key']} 继续"
                    self.say(msg)
            start,stop=[HOT[v.get()] for v in self.keyvars.values()]
            pause=HOT[self.cfg['pause_key']]
            pressed={k for k in (start,stop,pause,27) if down(k)}
            if stop in pressed or 27 in pressed:self.stop()
            elif pause not in (start,stop) and pause in pressed-self.keys and not self.grab_current():
                if self.job or (self.paused and foreground(self.handles.get(self.win.get(),(0,''))[0])):self.pause_resume()
            elif start in pressed-self.keys and not self.job and not self.pending and not self.grab_current():
                if foreground(self.handles.get(self.win.get(),(0,''))[0]) and not any(down(k) for k in (16,17,18,91,92)):self.start()
            self.keys=pressed
        finally:self.after(22,self.tick)
    def close(self):
        self.stopper.set()
        if self.job and self.job.is_alive():
            self.after(30,self.close)
            return
        self.save()
        self.destroy()

if __name__=='__main__':
    App().mainloop()
