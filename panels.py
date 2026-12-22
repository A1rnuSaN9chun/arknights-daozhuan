"""Strategy editor and compact, read-only round telemetry."""
import tkinter as tk
from tkinter import ttk,messagebox
import pacts

NAVY='#162c40'
INK='#17364b'
TEAL='#087b70'
DIM='#536c80'
ICE='#eef4f6'
WHITE='#ffffff'
MODES={'buy':'自动购买','pause':'遇到暂停','free':'只拿免费','item':'道具停刷'}

def text(parent,value,fg=INK,size=10,bold=False,**kwargs):
    return tk.Label(parent,text=value,bg=parent['bg'],fg=fg,
                    font=('Microsoft YaHei UI',size,'bold' if bold else 'normal'),**kwargs)

def action(parent,title,fn,primary=False):
    return tk.Button(parent,text=title,command=fn,bg=TEAL if primary else '#e5eff3',
                     fg=WHITE if primary else INK,activebackground='#bce7de',
                     relief='flat',padx=10,pady=4,cursor='hand2')

class Rules(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app)
        self.app=app
        self.title('策略设置  ·  卫戍倒转助手')
        self.configure(bg=WHITE)
        self.resizable(False,False)
        self.grab_set()
        head=tk.Frame(self,bg=NAVY,padx=16,pady=10)
        head.pack(fill='x')
        text(head,'卡片策略',WHITE,13,True).pack(side='left')
        text(head,'先选干员或道具，再调整右侧规则','#aae3db',9).pack(side='right')
        self.names=list(dict.fromkeys(n for n,*_ in app.entries()))
        self.rules={n:dict(r) for n,r in app.cfg.get('rules',{}).items()}
        self.current=None
        self.fast=tk.BooleanVar(value=app.cfg.get('fast',False))
        self.pause=tk.StringVar(value=app.cfg.get('pause_key','F9'))
        body=tk.Frame(self,bg=WHITE,padx=14,pady=10)
        body.pack(fill='x')
        left=tk.Frame(body,bg=WHITE)
        left.pack(side='left',fill='y',padx=(0,15))
        text(left,'卡库  ·  同名共用规则',TEAL,10,True).pack(anchor='w')
        self.tabs=ttk.Notebook(left)
        self.tabs.pack(fill='both',expand=True,pady=(6,0))
        self.lists=[]
        for title in ('干员','道具'):
            frame=tk.Frame(self.tabs,bg=ICE)
            self.tabs.add(frame,text='  '+title+'  ')
            box=tk.Listbox(frame,width=23,height=10,relief='flat',highlightthickness=0,bg=ICE,
                           selectbackground='#b9ebe2',selectforeground=INK,fg=INK,exportselection=False,activestyle='none')
            scroll=ttk.Scrollbar(frame,command=box.yview)
            box.config(yscrollcommand=scroll.set)
            scroll.pack(side='right',fill='y')
            box.pack(fill='both',expand=True)
            self.lists.append(box)
        edit=tk.Frame(body,bg=WHITE)
        edit.pack(side='left',fill='both',expand=True)
        self.heading=text(edit,'选择一张卡',TEAL,11,True,width=21,anchor='w')
        self.heading.grid(row=0,column=0,columnspan=2,sticky='w')
        self.fields={}
        options=[('mode','处理方式',list(MODES.values())),('minimum','最低余额',99),
                 ('priority','三连顺序',99),('pact','跟踪盟约',['不限制']+pacts.names()),('cap','停买层数',999)]
        for i,(key,title,choices) in enumerate(options,1):
            text(edit,title,DIM).grid(row=i,column=0,sticky='w',pady=4,padx=(0,10))
            var=tk.StringVar()
            if isinstance(choices,list):
                widget=ttk.Combobox(edit,textvariable=var,values=choices,width=12,state='readonly')
            else:
                widget=ttk.Spinbox(edit,textvariable=var,from_=0 if key=='minimum' else 1,to=choices,width=12)
            widget.grid(row=i,column=1,sticky='ew',pady=4)
            self.fields[key]=(var,widget)
        self.sell=tk.BooleanVar(value=True)
        self.sale=tk.Checkbutton(edit,text='允许按总开关卖精锐',variable=self.sell,bg=WHITE,fg=INK)
        self.sale.grid(row=6,column=0,columnspan=2,sticky='w',pady=5)
        self.fields['mode'][1].bind('<<ComboboxSelected>>',self.change_mode)
        footer=tk.Frame(self,bg=ICE,padx=14,pady=9)
        footer.pack(fill='x')
        text(footer,'0 金表示不限余额。三连顺序 1 最优先，同序按匹配分选。',DIM,9).pack(anchor='w')
        text(footer,'余额和层数只管普通商店。缪尔赛思仍只领免费奖励后卖出。',DIM,9).pack(anchor='w')
        opts=tk.Frame(footer,bg=ICE)
        opts.pack(fill='x',pady=(5,0))
        tk.Checkbutton(opts,text='画面稳定后提前结束买后等待',variable=self.fast,bg=ICE,fg=INK).pack(side='left')
        ttk.Combobox(opts,textvariable=self.pause,state='readonly',values=app.hotkeys,width=6).pack(side='right')
        text(opts,'暂停 / 继续  ',DIM,9).pack(side='right')
        buttons=tk.Frame(self,bg=WHITE,padx=12,pady=10)
        buttons.pack(fill='x')
        action(buttons,'套用视频条件',self.preset).pack(side='left')
        action(buttons,'截取道具',self.capture).pack(side='left',padx=5)
        action(buttons,'保存',self.save,True).pack(side='right')
        action(buttons,'取消',self.destroy).pack(side='right',padx=5)
        index=(app.cards.curselection() or [0])[0]
        rows=list(app.entries())
        self.refresh(rows[index][0] if rows else None)
        for box in self.lists:box.bind('<<ListboxSelect>>',self.select)
        self.tabs.bind('<<NotebookTabChanged>>',self.select)

    def refresh(self,name):
        self.groups=[[],[]]
        off=set(self.app.cfg['disabled'])
        active={n for n,k,_,_ in self.app.entries() if k not in off}
        for box in self.lists:box.delete(0,'end')
        for n in self.names:
            mode=self.rules.get(n,{}).get('mode','buy')
            i=int(mode=='item')
            self.groups[i].append(n)
            self.lists[i].insert('end',f' {n}  ·  '+(MODES[mode] if n in active else '禁用'))
        tab=int(name in self.groups[1])
        self.tabs.select(tab)
        for i,group in enumerate(self.groups):
            if not group:continue
            idx=group.index(name) if name in group else 0
            self.lists[i].selection_set(idx)
            self.lists[i].see(idx)
        self.load(name)

    def load(self,name):
        self.current=name
        r=self.rules.get(name,{})
        self.heading.config(text=name or '用「截取道具」添加')
        default=dict(mode=MODES[r.get('mode','buy')],minimum=r.get('minimum',0),
                     priority=r.get('priority',50),pact=r.get('pact') or '不限制',cap=r.get('cap',999))
        for k,(v,w) in self.fields.items():v.set(default[k])
        self.sell.set(r.get('sell',True))
        self.change_mode()

    def change_mode(self,event=None):
        mode=self.fields['mode'][0].get()
        for k,(v,w) in self.fields.items():
            allowed=self.current and (k=='mode' or mode=='自动购买' or (mode!='道具停刷' and k=='priority'))
            w.config(state=('readonly' if k in ('mode','pact') else 'normal') if allowed else 'disabled')
        self.sale.config(state='normal' if self.current and mode!='道具停刷' else 'disabled')

    def commit(self):
        if not self.current:return True
        r={k:v.get() for k,(v,w) in self.fields.items()}
        r['mode']=next(k for k,v in MODES.items() if v==r['mode'])
        if r['pact']=='不限制':r['pact']=''
        r['sell']=self.sell.get()
        try:
            for k,lo,hi in [('minimum',0,99),('priority',1,99),('cap',1,999)]:
                r[k]=int(r[k])
                if not lo<=r[k]<=hi:raise ValueError()
        except ValueError:
            messagebox.showerror('检查数值','最低余额 0–99，三连顺序 1–99，层数 1–999。',parent=self)
            return False
        self.rules[self.current]=r
        return True

    def select(self,event):
        i=self.tabs.index('current')
        sel=self.lists[i].curselection()
        name=self.groups[i][sel[0]] if sel else None
        if name!=self.current:
            if self.commit():self.load(name)
            else:
                for j,group in enumerate(self.groups):
                    if self.current in group:
                        self.tabs.select(j)
                        self.lists[j].selection_clear(0,'end')
                        self.lists[j].selection_set(group.index(self.current))

    def preset(self):
        if not self.commit():return
        if not messagebox.askyesno('套用视频条件','锏满 11 金再买，远见达到 999 层停买逻各斯。其他规则保持原样，点击保存后生效。',parent=self):return
        self.rules.setdefault('锏',{})['minimum']=11
        self.rules.setdefault('逻各斯',{}).update(pact='远见',cap=999)
        self.load(self.current)

    def save(self):
        if not self.commit():return False
        if self.pause.get() in [v.get() for v in self.app.keyvars.values()]:
            messagebox.showerror('快捷键冲突','暂停键不能与启动、停止键相同。',parent=self)
            return False
        self.app.cfg.update(rules=self.rules,fast=self.fast.get(),pause_key=self.pause.get())
        self.app.sync()
        self.app.say('策略已保存 · 道具只停刷，不会自动购买')
        self.destroy()
        return True

    def capture(self):
        if self.save():self.app.snap('item')

class Dashboard(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app)
        self.app=app
        self.title('倒转实况  ·  3.0')
        self.configure(bg=NAVY,padx=10,pady=8)
        self.attributes('-topmost',True)
        self.resizable(False,False)
        self.protocol('WM_DELETE_WINDOW',self.restore)
        self.titlebar=text(self,'本局实况','#96f4e2',10,True,anchor='w')
        self.titlebar.pack(fill='x')
        self.metrics=text(self,'',WHITE,9,anchor='w')
        self.metrics.pack(fill='x')
        self.pacts=text(self,'','#b8d7eb',9,anchor='w',justify='left')
        self.pacts.pack(fill='x',pady=(0,5))
        self.slots=slots=tk.Frame(self,bg=NAVY)
        slots.pack()
        self.seats=[]
        for i in range(10):
            seat=text(slots,'',WHITE,9,width=8,pady=3)
            seat.grid(row=i//5,column=i%5,padx=1,pady=1)
            self.seats.append(seat)
        self.line=text(self,'',WHITE,9,anchor='w',justify='left')
        self.line.pack(fill='x',pady=5)
        self.log=tk.Listbox(self,height=5,width=42,bg='#102338',fg='#d7eaf0',font=('Microsoft YaHei UI',9),
                            highlightthickness=0,relief='flat',exportselection=False)
        self.log.pack(fill='both',expand=True)
        for entry in app.logs:self.append(entry)
        self.bar=bar=tk.Frame(self,bg=NAVY)
        bar.pack(fill='x',pady=(8,0))
        self.toggle=action(bar,'启动',app.pause_resume,True)
        self.toggle.pack(side='left',fill='x',expand=True)
        action(bar,'停止',app.stop).pack(side='left',padx=5)
        self.fold_button=action(bar,'精简',self.fold)
        self.fold_button.pack(side='left')
        action(bar,'返回主窗',self.restore).pack(side='right')
        self.update_idletasks()
        width=slots.winfo_reqwidth()
        for w in (self.pacts,self.line,self.metrics):w.config(wraplength=width)
        self.geometry('+8+45')
        self.render()

    def fold(self):
        if self.slots.winfo_manager():
            self.slots.pack_forget()
            self.log.pack_forget()
            self.pacts.pack_forget()
            self.fold_button.config(text='展开')
        else:
            self.pacts.pack(before=self.line,fill='x',pady=(0,5))
            self.slots.pack(before=self.line)
            self.log.pack(before=self.bar,fill='both',expand=True)
            self.fold_button.config(text='精简')

    def append(self,entry):
        self.log.insert('end',entry)
        if self.log.size()>200:self.log.delete(0)
        self.log.see('end')

    def render(self):
        a=self.app
        d=a.live
        self.toggle.config(text='暂停' if a.job else '继续' if a.paused else '启动')
        self.line.config(text=a.status.cget('text'))
        gold=d.get('gold')
        self.titlebar.config(text=('自动' if a.auto.get() else '只识别')+'  ·  '+('余额待认' if gold is None else f'{gold} 金')+
                             f"   ·   {d.get('rpm',0)} 次/分   ·   {a.cfg['pause_key']} 暂停/继续")
        self.metrics.config(text='   '.join(f'{key} {d.get(key,0)}' for key in ('刷新','购买','出售','用币')))
        self.pacts.config(text='  '.join(f'{n} {v}' for n,v in d.get('levels',{}).items()) or '盟约层数待识别')
        for i,seat in enumerate(self.seats):
            locked,name=d.get('board',[(False,'待认')]*10)[i]
            seat.config(text=f'{i+1}'+(' 锁' if locked else '')+'\n'+name,
                        bg=TEAL if locked else '#344f65',fg='#ffda7a' if name.startswith('金') else WHITE)

    def restore(self):
        self.app.dashboard=None
        self.app.deiconify()
        self.destroy()
