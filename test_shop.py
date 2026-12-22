import unittest,threading
from unittest.mock import patch
from engine import *
from test_engine import Fake
from app import BASE,ASSET

class Multiple(unittest.TestCase):
    def setUp(self):
        point,area=layout(766,430)
        self.e=Engine(dict(BASE,point=point,area=area,mode='auto',size=(766,430),count=1),[(ASSET,383)])
        self.d=Fake(self.e)
        self.d.wait=lambda t:None
        self.t=self.e.targets[0][1]
    def test_four_targets_for_six(self):
        self.e.targets=[('诗怀雅',self.t),('逻各斯',self.t),('黍',self.t),('锏',self.t)]
        self.assertEqual(len(self.e.candidates(6)),4)
        self.assertEqual(len(self.e.candidates(5)),3)
    def test_same_shop_two_purchases(self):
        self.d.card[20:92,40:124]=self.t[:,:,None]
        self.d.card[20:92,230:314]=self.t[:,:,None]
        def record(pt):
            self.d.points.append(pt)
            if len(self.d.points)==4:self.d.card.fill(0)
        self.d.click=record
        with patch('engine.read_gold',return_value=8),self.assertRaisesRegex(Stop,'次数'):
            self.e.run(self.d,lambda *a:None)
        self.assertEqual(len(self.d.points),5)
        self.assertEqual(self.d.points[0],self.d.points[1])
        self.assertNotEqual(self.d.points[0],self.d.points[2])
        self.assertEqual(self.d.points[2],self.d.points[3])
        self.assertEqual(self.d.points[-1],self.e.point)
    def test_cleared_card_then_new_shop(self):
        self.d.show=True
        def record(pt):
            self.d.points.append(pt)
            self.d.show=pt==self.e.point
        self.d.click=record
        with patch('engine.read_gold',return_value=6),self.assertRaisesRegex(Stop,'次数'):
            self.e.run(self.d,lambda *a:None)
        self.assertEqual(self.d.points,[(238,361)]*2+[self.e.point]+[(238,361)]*2)
    def test_new_slot_guard(self):
        self.assertEqual(shop.new_reserve({1:2,2:4},{1:2,2:4,3:3}),3)
        self.assertIsNone(shop.new_reserve({1:2},{1:2,2:3,3:3}))
        self.assertIsNone(shop.new_reserve({1:2},{1:4,2:3}))
    def test_arrival_requires_a_new_body_not_only_a_badge(self):
        view=np.zeros((718,1277,3),np.uint8)
        after=view.copy()
        with patch('shop.ranks',return_value={4:3,5:3}):
            self.assertIsNone(shop.arrival(view,{5:3},after))
            after[417:489,535:579]=np.random.default_rng(5).integers(0,255,(72,44,3),np.uint8)
            self.assertEqual(shop.arrival(view,{5:3,7:2},after),4)
            self.assertIsNone(shop.arrival(view,{7:2},after))
    def test_wrong_reward_never_sold(self):
        actions=RoundActions(self.e,self.d,lambda s:None)
        actions.screen=lambda:None
        with patch('shop.ranks',return_value={4:3}),patch('shop.compare_slots',return_value=1),patch('shop.sell_button',return_value=(600,341)),patch('shop.same_selected_unit',return_value=False):
            with self.assertRaisesRegex(Stop,'不符'):actions.sale(4,None)
        self.assertEqual(len(self.d.points),1)
    def test_retry_only_when_detail_never_appears(self):
        actions=RoundActions(self.e,self.d,lambda s:None)
        actions.screen=lambda:None
        with patch('shop.ranks',return_value={4:3}),patch('shop.compare_slots',return_value=1),patch('shop.sell_button',return_value=None),patch('shop.free_cards',return_value=False),patch('shop.same_selected_unit',return_value=True):
            with self.assertRaisesRegex(Stop,'未找到'):actions.sale(4,None)
        self.assertEqual(len(self.d.points),2)
        self.assertEqual(self.d.points[0][0],self.d.points[1][0])
    def test_card_with_bottom_border_cut_off(self):
        t=np.random.default_rng(0).integers(0,256,(105,79),dtype=np.uint8)
        self.e.targets=[('黍',t)]
        self.d.card[30:,100:179]=t[:97,:,None]
        score,name,rect,p=self.e.find(self.d.card,6)
        self.assertGreater(score,.99)
        self.assertEqual(name,'黍')
        self.assertLess(self.e.find(self.d.card,6,[p])[0],.9)
    def test_reward_disabled_also_disables_recovery(self):
        self.e.cfg.update(recover_red=True,reward=False)
        a=RoundActions(self.e,self.d,lambda s:None)
        with patch('shop.ranks',return_value={4:1}),patch('shop.red_reward',return_value=True):
            self.assertFalse(a.reserve_cleanup(None))
        self.assertFalse(self.d.points)
    def test_first_three_slots_protected_for_every_sale_path(self):
        a=RoundActions(self.e,self.d,lambda s:None)
        self.assertEqual(a.locked,{0,1,2})
        for slot in range(3):
            a.sale(slot,None)
            a.sale(slot,None,'锏')
            a.sale(slot,None,red=True)
            a.sale(slot,None,refill=True)
        self.assertFalse(self.d.points)
    def test_full_without_third_never_sells(self):
        self.e.cfg.update(make_room=True,sell_elite=True)
        a=RoundActions(self.e,self.d,lambda s:None)
        a.initial_scan=False
        seats=dict.fromkeys(range(10),3)
        with patch('shop.ranks',return_value=seats),patch('shop.ordinary_pair',return_value=None), \
             patch.object(a,'offer_frame',return_value=(None,None,8)),patch.object(a,'sale') as sale:
            self.assertFalse(a.reserve_cleanup(None))
            self.assertIsNone(a.make_room([]))
            sale.assert_not_called()
    def test_only_two_normal_copies_count(self):
        view=np.zeros((718,1277,3),np.uint8)
        sprite=shop.atlas()['logos_unit']
        for i in (3,9):
            x=shop.SLOTS[i]
            view[406:474,x-19:x+19]=sprite[:,:,None]
        self.assertEqual(shop.ordinary_pair(view,'逻各斯',{3:3,9:3}),(3,9))
        self.assertIsNone(shop.ordinary_pair(view,'逻各斯',{3:3,9:2}))
        with patch('shop.idle_elites',return_value={9:'逻各斯'}):
            self.assertIsNone(shop.ordinary_pair(view,'逻各斯',{3:3,9:3}))
    def test_full_room_excludes_pair_locks_and_ordinary_sixes(self):
        self.e.targets=[('黍',self.t),('诗怀雅',self.t)]
        a=RoundActions(self.e,self.d,lambda s:None)
        a.cash=lambda:4
        full=dict.fromkeys(range(10),3)
        full.update({0:2,3:2,6:2,8:0})
        offer=TripleOffer('诗怀雅',(200,400),(3,6),3)
        def sale(slot,view,name,room):
            self.assertEqual(slot,8)
            self.assertEqual(room,offer)
            return True
        def pair(view,name,seats):
            return (3,6) if name=='诗怀雅' else None
        def choices(view,locked):
            self.assertTrue({0,1,2,3,6}<=locked)
            return [8]
        with patch.object(a,'offer_frame',return_value=(None,None,3)), \
             patch('shop.ranks',side_effect=[full,full,{i:r for i,r in full.items() if i!=8}]), \
             patch('shop.ordinary_pair',side_effect=pair),patch('shop.idle_elites',return_value={}), \
             patch('shop.refill_slots',side_effect=choices),patch.object(a,'matching_offer',return_value=offer), \
             patch.object(a,'verify_offer',return_value=None),patch.object(a,'sale',side_effect=sale) as sold:
            self.assertEqual(a.make_room([]),offer)
            self.assertEqual(sold.call_count,1)
        with self.assertRaisesRegex(Stop,'对子'):a.sale(3,None,room=offer)
    def test_room_requires_full_bench_and_enough_cash(self):
        self.e.targets=[('逻各斯',self.t)]
        a=RoundActions(self.e,self.d,lambda s:None)
        offer=TripleOffer('逻各斯',(200,400),(3,6),4)
        for count,cash in ((9,7),(10,2)):
            with patch.object(a,'offer_frame',return_value=(None,None,cash)), \
                 patch('shop.ranks',return_value=dict.fromkeys(range(count),3)), \
                 patch('shop.ordinary_pair',return_value=(3,6)), \
                 patch.object(a,'matching_offer',return_value=offer),patch.object(a,'sale') as sale:
                self.assertIsNone(a.make_room([]))
                sale.assert_not_called()
    def test_room_rechecks_pair_and_card_position(self):
        a=RoundActions(self.e,self.d,lambda s:None)
        offer=TripleOffer('逻各斯',(200,400),(3,6),4)
        with patch.object(a,'offer_frame',return_value=(None,None,4)), \
             patch('shop.ranks',return_value=dict.fromkeys(range(10),3)), \
             patch('shop.ordinary_pair',side_effect=[None,(3,6)]), \
             patch.object(a,'matching_offer',return_value=offer._replace(point=(310,400))):
            with self.assertRaisesRegex(Stop,'对子'):a.verify_offer(offer,full=True)
            with self.assertRaisesRegex(Stop,'第三张位置'):a.verify_offer(offer,full=True)
        self.assertFalse(self.d.points)
    def test_refill_breakpoint(self):
        self.assertEqual(REFILL_GOAL,2)
        for start,income,want in [(0,1,2),(1,1,1),(2,1,0),(0,3,1)]:
            self.e.cfg.update(refill=True,equip=False)
            a=RoundActions(self.e,self.d,lambda s:None)
            a.screen=lambda:None
            paid=[]
            a.cash=lambda:start+len(paid)*income
            def sale(slot,view,*,refill):
                self.assertTrue(refill)
                paid.append(slot)
                return True
            a.sale=sale
            with patch('shop.free_cards',return_value=False),patch('shop.refresh_visible',return_value=True),patch('shop.refill_slots',side_effect=lambda view,locks:[i for i in range(10) if i not in locks]):
                a.refill(None,start)
            self.assertEqual(paid,[3,4][:want])
    def test_unpaid_sale_never_triggers_a_second_one(self):
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        a.cash=lambda:0
        with patch('shop.free_cards',return_value=False),patch('shop.refresh_visible',return_value=True),patch('shop.refill_slots',return_value=[4,5]),patch.object(a,'sale',return_value=True) as sale:
            with self.assertRaisesRegex(Stop,'未确认补金到账'):a.refill(None,0)
            self.assertEqual(sale.call_count,1)
    def test_refill_protects_names_even_if_disabled(self):
        self.e.cfg.update(refill=True)
        a=RoundActions(self.e,self.d,lambda s:None)
        a.cash=lambda:1
        for name,rank,key in [('黍',4,'shu_name'),('逻各斯',3,'logos_name')]:
            view=np.zeros((718,1277,3),np.uint8)
            glyph=shop.atlas()[key]
            view[201:201+glyph.shape[0],16:16+glyph.shape[1]]=glyph[:,:,None]
            self.assertFalse(shop.refill_allowed(view,rank))
            a.sale(6,view,name)
        self.assertFalse(self.d.points)
    def test_coins_before_refill_sale(self):
        self.e.cfg.update(refill=True,equip=True)
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        a.cash=lambda:1
        with patch('shop.free_cards',return_value=False),patch('shop.refresh_visible',return_value=True),patch('shop.coins',return_value=[(638,400)]),patch.object(a,'spend_coins',return_value=True) as spend,patch.object(a,'sale') as sale:
            a.refill(None,1)
            spend.assert_called_once()
            sale.assert_not_called()
    def test_gold_logos_before_ordinary_refill(self):
        self.e.cfg.update(refill=True,sell_elite=True,equip=False)
        self.e.targets=[('逻各斯',self.t)]
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        a.cash=lambda:1
        with patch('shop.free_cards',return_value=False),patch('shop.refresh_visible',return_value=True),patch('shop.gold_logos',side_effect=lambda _,x:x==shop.SLOTS[9]),patch.object(a,'sale') as sale:
            a.refill(None,1)
            sale.assert_called_once_with(9,None,'逻各斯')
    def test_low_cash_does_not_unlock_or_enable_gold_logos(self):
        self.e.targets=[('逻各斯',self.t)]
        for enabled,locks in [(False,[]),(True,[10])]:
            self.e.cfg.update(refill=True,equip=False,sell_elite=enabled,protected_slots=locks)
            a=RoundActions(self.e,self.d,lambda s:None)
            a.screen=lambda:None
            a.cash=lambda:1
            with patch('shop.free_cards',return_value=False),patch('shop.refresh_visible',return_value=True),patch('shop.gold_logos',side_effect=lambda _,x:x==shop.SLOTS[9]),patch('shop.refill_slots',return_value=[]),patch.object(a,'sale') as sale:
                with self.assertRaisesRegex(Stop,'未找到可安全出售'):a.refill(None,1)
                sale.assert_not_called()
    def test_delayed_swire_coin_before_any_sale(self):
        self.e.cfg.update(refill=True,sell_elite=True,equip=True)
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        a.cash=lambda:1
        a.recent=('诗怀雅',None)
        with patch('shop.free_cards',return_value=False),patch('shop.refresh_visible',return_value=True),patch('shop.coins',side_effect=[[],[],[],[],[(795,401)]]),patch.object(a,'spend_coins') as spend,patch.object(a,'sale') as sale:
            a.refill(None,1)
            spend.assert_called_once()
            sale.assert_not_called()
    def test_opening_scan_skips_protected_and_checks_last_slot(self):
        self.e.cfg.update(sell_elite=True)
        report=[]
        self.e.trace=lambda s,*args:report.append(s)
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        with patch('shop.free_cards',return_value=False),patch('shop.ranks',return_value={2:3,9:3}),patch('shop.idle_elites',side_effect=lambda *args:{2:'锏',9:'锏'}),patch.object(a,'sale') as sale:
            self.assertTrue(a.reserve_cleanup(None))
            sale.assert_called_once_with(9,None,'锏')
        self.assertIn('3格保护',report[0])
        self.assertIn('10格待核对锏',report[0])
    def test_custom_locks_apply_to_recovery_and_existing_elites(self):
        self.e.cfg.update(sell_elite=True,recover_red=True,reward=True,protected_slots=[5,10])
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        with patch('shop.free_cards',return_value=False),patch('shop.ranks',return_value={4:3,9:3}),patch('shop.red_reward',return_value=True),patch('shop.idle_elites',return_value={9:'锏'}),patch.object(a,'sale') as sale:
            self.assertFalse(a.reserve_cleanup(None))
            sale.assert_not_called()
    def test_queued_and_delayed_coins(self):
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        one,two=(557,400),(639,400)
        frames=[[one,two],[two],[],[two],[two],[],[],[],[]]
        used=[]
        def equip(view,point):
            used.append(point)
            return True
        a.equip=equip
        with patch('shop.free_cards',return_value=False),patch('shop.coins',side_effect=frames):
            self.assertTrue(a.spend_coins(None))
        self.assertEqual(used,[one,two,two,two])
    def test_reward_interrupts_coin_loop(self):
        a=RoundActions(self.e,self.d,lambda s:None)
        a.screen=lambda:None
        with patch('shop.free_cards',side_effect=[False,True]),patch('shop.coins',return_value=[(557,400)]),patch.object(a,'equip',return_value=True) as equip:
            self.assertTrue(a.spend_coins(None))
            self.assertEqual(equip.call_count,1)
    def test_reward_before_coins_and_refresh(self):
        self.e.cfg.update(reward=True,equip=True)
        with patch('shop.free_cards',return_value=True),patch.object(RoundActions,'reward',side_effect=Stop('选奖励')),patch.object(RoundActions,'spend_coins') as spend:
            with self.assertRaisesRegex(Stop,'选奖励'):
                self.e.run(self.d,lambda *a:None)
            spend.assert_not_called()
        self.assertFalse(self.d.points)
    def test_reward_priority(self):
        panel=np.zeros((718,1277,3),np.uint8)
        t=cv.resize(self.t,None,fx=1.667,fy=1.667)
        panel[540:540+t.shape[0],822:822+t.shape[1]]=t[:,:,None]
        self.assertEqual(shop.reward_choice(panel,[('黍',self.t)],.9)[1:],('黍',1))
        self.assertEqual(shop.reward_choice(panel,[('锏',255-self.t)],.9)[1:],(None,0))
    def test_muel_never_bought_in_paid_shop(self):
        self.e.targets=[(shop.MUEL,self.t),('缪尔塞斯',self.t),('黍',self.t)]
        self.assertEqual([n for n,_ in self.e.candidates(12)],['黍'])
    def test_enabled_target_beats_muel_even_after_two_glowing_picks(self):
        panel=np.zeros((718,1277,3),np.uint8)
        card=np.random.default_rng(12).integers(0,255,(106,84),np.uint8)
        enlarged=cv.resize(card,None,fx=1.667,fy=1.667)
        panel[534:534+len(enlarged),968:1108]=enlarged[:,:,None]
        panel[623:687,976:1100]=(180,241,255)
        def paste(key,x,y):
            t=shop.atlas()[key]
            panel[y:y+t.shape[0],x:x+t.shape[1]]=t[:,:,None]
        for x in shop.REWARDS:
            paste('zero',x+24,534)
            paste('six_badge',x-60,545)
        paste('muelsyse_face',889,562)
        key=shop.reward_key(panel,2,{})
        self.assertIsNotNone(key)
        history={key:2}
        self.assertEqual(shop.reward_choice(panel,[],.9,history=history)[1:],(shop.MUEL,1))
        for name in ('逻各斯','黍','锏'):
            targets=[('雪猎',255-card),(name,card)]
            self.assertEqual(shop.reward_choice(panel,targets,.9,history=history)[1:],(name,2))
        self.assertEqual(history,{key:2})
    def test_target_starts_next_reward_without_counting_or_selling(self):
        first=np.zeros((718,1277,3),np.uint8)
        second=first.copy()
        self.e.targets=[('逻各斯',self.t)]
        self.e.save_history=unittest.mock.Mock()
        action=RoundActions(self.e,self.d,lambda s:None)
        action.screen=lambda:second if self.d.points else first
        with patch('shop.free_cards',return_value=True), \
             patch('shop.reward_choice',return_value=(.99,'逻各斯',1)), \
             patch('shop.new_reward_row',side_effect=lambda before,after:after is second), \
             patch.object(action,'sale') as sale:
            action.reward(first)
        self.assertEqual(self.d.points,[action.point(shop.REWARDS[1],614)])
        self.assertFalse(self.e.reward_history)
        self.e.save_history.assert_not_called()
        sale.assert_not_called()
    def test_glowing_six_and_muel_priority(self):
        panel=np.zeros((718,1277,3),np.uint8)
        def paste(key,x,y):
            t=shop.atlas()[key]
            panel[y:y+t.shape[0],x:x+t.shape[1]]=t[:,:,None]
        for x in shop.REWARDS:
            paste('zero',x+24,534)
            paste('six_badge',x-60,545)
        panel[634:687,976:1100]=(181,241,255)
        panel[561:619,998:1068]=np.random.default_rng(4).integers(0,255,(58,70,3),np.uint8)
        self.assertEqual(shop.reward_choice(panel,[],.9)[1:],(shop.OWNED,2))
        key=shop.reward_key(panel,2,{})
        self.assertIsNotNone(key)
        self.assertEqual(shop.reward_choice(panel,[],.9,history={key:1})[2],2)
        self.assertNotEqual(shop.reward_choice(panel,[],.9,history={key:2})[2],2)
        paste('muelsyse_face',889,562)
        self.assertEqual(shop.reward_choice(panel,[],.9)[1:],(shop.MUEL,1))
    def test_no_regular_six_in_refill_pool(self):
        blank=np.zeros((718,1277,3),np.uint8)
        with patch('shop.ranks',return_value={3:3,4:2,9:3}):
            self.assertEqual(shop.refill_slots(blank,set()),[4])
        self.assertFalse(shop.refill_allowed(blank,3))
    def test_no_swire_sale_over_shu(self):
        self.e.cfg['sell_elite']=True
        actions=RoundActions(self.e,self.d,lambda s:None)
        with patch('shop.gold_swire',return_value=False):
            actions.sale(5,np.zeros((718,1277,3),np.uint8),'诗怀雅')
        self.assertFalse(self.d.points)
    def test_reject_blank_screen(self):
        a=np.zeros((718,1277,3),np.uint8)
        self.assertFalse(any([shop.free_cards(a),shop.coin(a),shop.elites(a),shop.empty_popup(a,637),shop.holding_coin(a),shop.sell_button(a,4),shop.ranks(a)]))
    def test_wrong_name_never_sell(self):
        actions=RoundActions(self.e,self.d,lambda s:None)
        actions.screen=lambda:None
        with patch('shop.ranks',return_value={3:1}),patch('shop.compare_slots',return_value=1),patch('shop.sell_button',return_value=(499,337)),patch('shop.panel_matches',return_value=False):
            with self.assertRaisesRegex(Stop,'未卖出'):actions.sale(3,None,'雪猎')
        self.assertEqual(len(self.d.points),1)
    def test_drag_release_on_failure(self):
        d=Desktop(0,(1915,1077),threading.Event(),None)
        d.wait=lambda n:None
        d.move=lambda *a:None
        with patch('engine.send_button') as mock, self.assertRaisesRegex(Stop,'盟约之币'):
            d.drag_coin((930,605),lambda:False,None)
        self.assertEqual([c.args[0] for c in mock.call_args_list],[2,4])
