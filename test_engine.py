import unittest
from unittest.mock import patch
from app import BASE,ASSET
from engine import *
import threading

class Fake:
    def __init__(self,e,shown=False):
        self.e=e
        self.points=[]
        self.card=np.zeros((127,585,3),np.uint8)
        self.show=shown
        self.valid=True
        self.cancel=False
    def wait(self,t):
        if self.cancel: raise Stop('cancelled')
        time.sleep(t)
    def snap(self,r):
        if r==self.e.button:
            return np.full((20,30,3),(0,187,240) if self.valid else (0,0,0),np.uint8)
        shop=self.card.copy()
        if self.show:
            im=self.e.targets[0][1]
            shop[23:23+im.shape[0],124:124+im.shape[1]]=im[:,:,None]
        return shop
    def click(self,p):
        self.points.append(p)
        if p==self.e.point:self.show=True

class Safety(unittest.TestCase):
    def setUp(self):
        p,a=layout(766,430)
        self.e=Engine(dict(BASE,gold_rule=False,point=p,area=a,size=(766,430),mode='auto'),[(ASSET,383)])
        self.d=Fake(self.e)
    def run_case(self,msg):
        with self.assertRaisesRegex(Stop,msg):
            self.e.run(self.d,lambda *args:None)
    def test_watch(self):
        self.e.cfg['mode']='watch'
        self.d.show=True
        self.run_case('未点击')
        self.assertFalse(self.d.points)
    def test_stuck(self):
        self.run_case('原位')
        self.assertEqual(self.d.points,[self.e.point,(238,361),(238,361)])
    def test_grey(self):
        self.d.valid=False
        self.run_case('不可用')
        self.assertFalse(self.d.points)
    def test_cancel(self):
        self.d.show=True
        self.d.cancel=True
        self.run_case('cancelled')
        self.assertFalse(self.d.points)
    def test_focus(self):
        d=Desktop(1,(766,430),threading.Event(),None)
        with patch('engine.foreground',return_value=False):
            with self.assertRaisesRegex(Stop,'焦点'):d.guard()
    def test_resize(self):
        d=Desktop(1,(766,430),threading.Event(),None)
        with patch('engine.foreground',return_value=True),patch('engine.geometry',return_value=(0,0,1920,1080)):
            with self.assertRaisesRegex(Stop,'尺寸'):d.guard()
    def test_limit(self):
        self.e.cfg['count']=1
        self.d.click=self.d.points.append
        self.run_case('次数')
        self.assertEqual(self.d.points,[self.e.point])
    def test_offset(self):
        self.d.show=True
        self.e.cfg['dx']=-300
        self.run_case('偏移')
        self.assertFalse(self.d.points)
    def test_missing(self):
        with self.assertRaises(ValueError):Engine(self.e.cfg,[])


class MouseChecks(unittest.TestCase):
    def setUp(self):
        self.d=Desktop(123,(1915,1077),threading.Event(),None)
        self.d.guard=lambda:(349,157)
        self.d.wait=lambda _:None
        for func,val in [('visible',True),('down',False)]:
            p=patch('engine.'+func,return_value=val)
            p.start()
            self.addCleanup(p.stop)
    def test_move_denied_never_clicks(self):
        with patch.object(mouse,'SetCursorPos',return_value=0), patch.object(mouse,'SendInput') as send:
            with self.assertRaisesRegex(Stop,'移动鼠标失败'): self.d.click([1812,691])
            send.assert_not_called()
    def test_probe_no_click_then_click(self):
        def here(ptr):
            ptr._obj.x,ptr._obj.y=2161,848
            return True
        with patch.object(mouse,'SetCursorPos',return_value=1) as pos, patch.object(u,'GetCursorPos',side_effect=here),patch.object(mouse,'SendInput',return_value=1) as send:
            self.d.move([1812,691])
            pos.assert_called_once_with(2161,848)
            send.assert_not_called()
            self.d.click([1812,691])
            self.assertEqual([x.args[1]._obj.mi.flags for x in send.call_args_list],[2,4])
    def test_bad_click(self):
        with patch.object(mouse,'SendInput',return_value=0):
            with self.assertRaisesRegex(Stop,'按下失败'):send_button(2)
    def test_mouse_input_size(self):
        self.assertEqual(c.sizeof(Input),40 if c.sizeof(c.c_void_p)==8 else 28)


class LowGold(unittest.TestCase):
    def setUp(self):
        point,area=layout(766,430)
        self.e=Engine(dict(BASE,point=point,area=area,size=(766,430),mode='auto'),[(ASSET,383)])
        self.d=Fake(self.e,True)
        t=self.e.targets[0][1]
        self.e.targets=[('锏',t),('雪猎',t),('诗怀雅',255-t),('逻各斯',255-t),('黍',255-t)]
        self.d.wait=lambda t:None
    def test_threshold(self):
        for gold in range(6):
            self.assertEqual([name for name,_ in self.e.candidates(gold)],['诗怀雅','逻各斯','黍'])
        for gold in [6,8,12]:
            self.assertEqual(len(self.e.candidates(gold)),5)
    def test_low_none_left(self):
        self.e.targets=self.e.targets[:2]
        with self.assertRaisesRegex(Stop,'没有启用'):self.e.candidates(5)
    def test_fall_before_first_click(self):
        self.e.targets=self.e.targets[:1]
        with patch('engine.read_gold',side_effect=[6,6,5,5]):
            with self.assertRaisesRegex(Stop,'没有启用'):self.e.run(self.d,lambda *args:None)
        self.assertEqual(self.d.points,[])
    def test_fall_before_confirmation(self):
        with patch('engine.read_gold',side_effect=[6,6,6,5]):
            with self.assertRaisesRegex(Stop,'第二次'):self.e.run(self.d,lambda *args:None)
        self.assertEqual(len(self.d.points),1)
    def test_wallet_missing(self):
        with self.assertRaisesRegex(Stop,'金币识别失败'):self.e.run(self.d,lambda *args:None)
        self.assertFalse(self.d.points)
    def test_low_match_on_screen(self):
        shot=self.d.snap(self.e.area)
        self.assertLess(self.e.find(shot,5)[0],self.e.limit)
        self.assertEqual(self.e.find(shot,6)[1],'锏')
        self.assertEqual(self.e.find(255-shot,5)[1],'诗怀雅')
    def test_can_buy_each_at_five(self):
        for name in LOW_GOLD:
            self.d.points.clear()
            self.e.targets=[(name,self.e.targets[0][1])]
            with patch('engine.read_gold',return_value=5):
                with self.assertRaisesRegex(Stop,'原位'):self.e.run(self.d,lambda *args:None)
            self.assertEqual(self.d.points,[(238,361)]*2)

if __name__=='__main__': unittest.main()
