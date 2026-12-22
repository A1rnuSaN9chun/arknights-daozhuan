import unittest
from unittest.mock import patch,Mock
import cv2 as cv
import numpy as np

from app import ASSET,BASE
from engine import Engine,RoundActions,Stop,layout
from test_engine import Fake
import shop
import pacts

class Strategy(unittest.TestCase):
    def setup_shop(self,rules,**opts):
        p,area=layout(766,430)
        cfg=dict(BASE,point=p,area=area,size=(766,430),mode='auto',count=2,rules=rules)
        cfg.update(opts)
        self.e=Engine(cfg,[(ASSET,383)])
        self.t=self.e.targets[0][1]
        self.e.targets=[('逻各斯',self.t),('锏',255-self.t)]
        self.d=Fake(self.e,True)
        self.d.wait=lambda _:None
    def test_threshold_adds_to_low_gold(self):
        self.setup_shop({'锏':{'minimum':11}})
        for amount in [0,5,6,10,11,30]:
            names=[n for n,_ in self.e.candidates(amount)]
            self.assertEqual(names,['逻各斯','锏'] if amount>=11 else ['逻各斯'])
    def test_minimum_still_reads_balance_when_low_gold_off(self):
        self.setup_shop({'锏':{'minimum':4}},gold_rule=False)
        self.assertIsNotNone(self.e.wallet)
        self.assertEqual(len(self.e.candidates(3)),1)
        self.assertEqual(len(self.e.candidates(4)),2)
    def test_pact_missing_below_and_at_cap(self):
        self.setup_shop({'逻各斯':{'pact':'远见','cap':999}})
        for levels,expected in [({},False),({'远见':998},True),({'远见':999},False)]:
            self.e.levels=levels
            self.assertEqual('逻各斯' in [n for n,_ in self.e.candidates(12)],expected)
            self.assertEqual(len(self.e.reward_targets()),2)
    def test_threshold_fall_between_clicks(self):
        self.setup_shop({'逻各斯':{'minimum':9}},gold_rule=False)
        with patch('engine.read_gold',side_effect=[9,9,9,8]),self.assertRaisesRegex(Stop,'第二次'):
            self.e.run(self.d,lambda *args:None)
        self.assertEqual(len(self.d.points),1)
    def test_pause_before_any_action(self):
        for mode in ('item','pause'):
            self.setup_shop({'逻各斯':{'mode':mode}},refill=True,sell_elite=True,equip=True)
            with self.assertRaisesRegex(Stop,'追卡命中'),patch.object(RoundActions,'sale') as sale:
                self.e.run(self.d,lambda *args:None)
            self.assertFalse(self.d.points)
            sale.assert_not_called()
            self.assertEqual(len(self.e.reward_targets()),1 if mode=='item' else 2)
    def test_watch_only_refresh_and_stop(self):
        self.setup_shop({'逻各斯':{'mode':'item'}},gold_rule=False)
        self.e.targets=self.e.targets[:1]
        self.d.show=False
        with self.assertRaisesRegex(Stop,'追卡命中'):self.e.run(self.d,lambda *args:None)
        self.assertEqual(self.d.points,[self.e.point])
    def test_free_only_and_elite_off(self):
        self.setup_shop({'逻各斯':{'mode':'free','sell':False}},sell_elite=True)
        self.assertEqual([n for n,_ in self.e.candidates(11)],['锏'])
        self.assertNotIn('逻各斯',self.e.elite_names())
        self.assertEqual(len(self.e.reward_targets()),2)
        RoundActions(self.e,self.d,lambda s:None).sale(9,None,'逻各斯')
        self.assertFalse(self.d.points)
    def test_priority_beats_score_and_history(self):
        self.setup_shop({'逻各斯':{'pact':'远见','cap':999,'priority':1}})
        self.e.levels={'远见':999}
        panel=np.zeros((718,1277,3),np.uint8)
        for i,(_,tpl) in enumerate(self.e.targets):
            large=cv.resize(tpl,None,fx=1.667,fy=1.667)
            if not i:large[40:50,20:45]=100
            x=shop.REWARDS[i]-70
            panel[540:540+len(large),x:x+large.shape[1]]=large[:,:,None]
        self.assertEqual(shop.reward_choice(panel,self.e.targets,.9)[1],'锏')
        self.assertEqual(shop.reward_choice(panel,self.e.reward_targets(),.9,order={'逻各斯':1})[1:],
                         ('逻各斯',0))
    def test_adaptive_cooldown(self):
        self.setup_shop({},fast=True)
        original=np.full((127,585,3),210,np.uint8)
        self.d.wait=Mock()
        self.d.snap=lambda rect:np.zeros((rect[3],rect[2],3),np.uint8)
        self.e.settled(self.d,(235,361),original)
        self.assertEqual(self.d.wait.call_count,2)
        self.d.wait.reset_mock()
        self.e.settled(self.d,(235,361),original*0)
        self.assertAlmostEqual(sum(c.args[0] for c in self.d.wait.call_args_list),.301)
    def test_ten_slot_monitor(self):
        view=np.zeros((718,1277,3),np.uint8)
        board=shop.bench_status(view,[1,2,3])
        self.assertEqual(len(board),10)
        self.assertEqual([i+1 for i,(locked,_) in enumerate(board) if locked],[1,2,3])
    def test_999_in_multiple_columns_and_missing_label(self):
        data=pacts.templates()
        label=data['远见']
        for x in [607,823,1254]:
            image=np.zeros((55,1915,3),np.uint8)
            for cx in [x-12,x,x+12]:
                digit=cv.resize(data['9'][0],(10,14))
                image[11:25,cx-5:cx+5]=digit[:,:,None]
            self.assertNotIn('远见',pacts.read(image))
            image[30:49,x-18:x+18]=label[:,:,None]
            self.assertEqual(pacts.read(image).get('远见'),999)
    def test_dark_strip_is_unknown(self):
        self.assertEqual(pacts.read(np.zeros((55,1915,3),np.uint8)),{})
    def test_repeat_watch_prevents_refresh(self):
        self.setup_shop({'逻各斯':{'mode':'pause'}},gold_rule=False)
        self.d.show=False
        self.e.targets=self.e.targets[:1]
        with patch.object(self.e,'pause_match',side_effect=[None,None,('逻各斯',.95,(1,2,3,4)),None]),self.assertRaisesRegex(Stop,'疑似'):
            self.e.run(self.d,lambda *args:None)
        self.assertFalse(self.d.points)
