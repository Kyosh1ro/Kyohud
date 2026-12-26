"""R12: keep the current card action across independent peer publications."""
import unittest

from test_hud_crew_progress import progress_runtime
from test_hud_r12_bots import scene


# The progress harness replaces the manager class after constructing the roster.
# Reinstall the real vital relays on the same class that now carries progress.
VITAL_HOOKS = '''
local hooks = kyohud.hud._installed_hooks
hooks.KyohHUD_Actors_Health, hooks.KyohHUD_Actors_Armor = nil, nil
'''

ACTION = '''
local entry = A._crew_entries[2]
local peer = entry._identity_key
function peer:unit() return entry._unit end
mgr:set_teammate_health(2, {current=8, total=10})
frame(1.11)
local hp, rail = card._health_fill, card._hp_bg
assert(card.root:visible() and hp:visible() and R._h5_groups.crew_2)
assert(math.abs(hp:w()/rail:w()-.8)<.001)
progress(true, false, 2)
frame(1.31)
local bar = card._interaction_fill
assert(card:verify() and bar:visible() and not hp:visible() and not native:visible())
assert(math.abs(bar:w()/rail:w()-.1)<.001)
'''


class CrewActionTests(unittest.TestCase):
    def test_hp_updates_keep_the_action_and_restore_the_latest_health(self):
        for success in (True, False):
            with self.subTest(success=success):
                vm = progress_runtime(VITAL_HOOKS)
                vm.globals().completed = success
                vm.execute(ACTION + '''
                    local function acting(fraction)
                        assert(card.root:visible() and R._h5_groups.crew_2, 'health update dropped the card')
                        assert(card:verify() and card._interaction_text:text()=='lockpick')
                        assert(card._interaction_text:visible() and not card._name_text:visible())
                        assert(bar:visible() and not hp:visible() and bar==card._interaction_fill)
                        assert(math.abs(bar:w()/rail:w()-fraction)<.001)
                        assert(starts==0 and not native:visible() and world.calls==1 and world.interact.shown)
                    end
                    mgr:set_teammate_armor(2, {current=2,total=10})
                    acting(.1)
                    mgr:set_teammate_health(2, {current=5,total=10})
                    acting(.1)
                    frame(1.32); acting(.1)
                    frame(2.11); acting(.5)
                    mgr:set_teammate_health(2, {current=7,total=10})
                    acting(.5)
                    progress(false,completed); frame(2.12)
                    assert(hp==card._health_fill and hp:visible() and math.abs(hp:w()/rail:w()-.7)<.001)
                    assert(card:verify() and card._name_text:visible() and not bar:visible())
                    assert(not world.interact.shown and world.calls==1 and starts==0 and flashes==0)
                ''')

    def test_damaged_action_does_not_authorize_an_invisible_health_update(self):
        progress_runtime(VITAL_HOOKS).execute(ACTION + '''
            bar:set_visible(false)
            mgr:set_teammate_health(2, {current=5,total=10})
            assert(not card.root:visible() and not R._h5_groups.crew_2)
            frame(1.32); frame(1.4)
            assert(starts==1 and native:visible() and math.abs(last_duration-1.79)<.001)
            assert(world.calls==1 and world.interact.shown and not bar:visible())
        ''')


class CrewOrderTests(unittest.TestCase):
    def test_third_order_uses_its_own_name_ink_and_leaves_world_marker_alone(self):
        for host in (True, False):
            for scale in (.95, 1, 1.05):
                with self.subTest(host=host, scale=scale):
                    vm = scene('french', f'server={str(host).lower()};kyohud.settings.hud_scale={scale}')
                    vm.execute('''
                        local slot=stock2._id
                        local three=C._cards[3]
                        assert(slot==3 and three._presented_actor.slot==slot)
                        local name,hand=three._name_text,three._stop_icon
                        local function check()
                            local dot=three._peer_dot
                            assert(three:verify() and C:_verify_render() and hand:visible() and world[slot])
                            assert(not C._cards[1]._stop_icon:visible() and not C._cards[2]._stop_icon:visible())
                            local _,y,_,h=name:text_rect()
                            assert(math.abs(hand:y()+hand:h()/2-name:y()-y-h/2)<.01,'detached from actual glyphs')
                            assert(dot:x()+dot:w()<hand:x() and hand:x()+hand:w()<name:x())
                            assert(hand:y()>=three._backdrop:y() and hand:y()+hand:h()<three._hp_bg:y())
                            assert(hand:parent()==three.root and hand==three._stop_icon)
                        end
                        local rect=name.text_rect
                        function name:text_rect() local x,y,w,h=rect(self);return x,y+2.75,w,h end
                        mgr:set_ai_stopped(slot,true);mv2._should_stay=true;check()
                        step(.006);check();publish('mugshot_cuffed',slot);check()
                        hand:set_shape(hand:x(),hand:y()+4,hand:w(),hand:h())
                        assert(not three:verify());step(.6);check()
                        mgr:set_ai_stopped(slot,false);mv2._should_stay=false
                        assert(not hand:visible() and world[slot]==false and orders==2)
                    ''')

    def test_orders_on_replacement_units_refresh_once_without_poll_drift(self):
        for host in (True, False):
            with self.subTest(host=host):
                scene(before='server='+str(host).lower()).execute('''
                    local last, deadline = C._last_poll_time, A._crew_poll_deadline
                    local scans, refresh = 0, A.refresh_crew
                    function A:refresh_crew(...)
                        scans = scans+1
                        return refresh(self,...)
                    end
                    local hand, other_hand = card._stop_icon, C._cards[3]._stop_icon
                    order(true); assert(hand:visible() and world[1])
                    order(false); assert(not hand:visible() and not world[1])
                    step(.005); assert(scans==0, 'a matched order only updates its own card')
                    local old = A._crew_entries[1].unit_id
                    bot,cd,mv,stock=unit_for(3)
                    other,cd2,mv2,stock2=unit_for(4)
                    order(true)
                    mgr:set_ai_stopped(stock2._id,true); mv2._should_stay=true
                    assert(world[1] and world[stock2._id] and not hand:visible() and not other_hand:visible())
                    step(.008)
                    assert(hand:visible() and other_hand:visible(), 'new orders delayed until periodic poll')
                    assert(card._presented_actor.unit_id~=old and card._stop_icon==hand)
                    assert(C:_verify_render() and C._last_poll_time==last and A._crew_poll_deadline==deadline)
                    assert(scans==1 and orders==4 and sends==3)
                    order(false); assert(not hand:visible() and other_hand:visible())
                    step(.06); step(.08); assert(scans==1)
                    step(.36); assert(scans==2 and other_hand:visible() and not hand:visible())
                ''')

    def test_pending_order_never_moves_to_the_next_unit_in_the_same_slot(self):
        scene().execute('''
            bot,cd,mv,stock=unit_for(3); order(true)
            bot,cd,mv,stock=unit_for(3); step(.008)
            assert(A._crew_entries[1]._unit==bot, 'pending roster not reconciled')
            assert(not card._stop_icon:visible() and card:verify() and orders==1)
            order(true); assert(card._stop_icon:visible())
        ''')
