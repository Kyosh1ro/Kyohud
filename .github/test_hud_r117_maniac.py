"""R11.7: live local absorption and distinct remote channels."""
import unittest
from test_hud_perk_native_writes import fixture
from test_hud_crew_deck_collection import SETUP
from test_hud_crew_perkdeck import _runtime


class ManiacSync(unittest.TestCase):
    def test_native_amount_repeat_and_change(self):
        fixture(native_info_source=True).execute(r'''
        local actors=kyohud.hud.actors
        -- The fixture exposes native methods without chaining the PostHook.
        local function publish(amount)
            _mgr:set_absorb_active(_PP,amount)
            actors._on_absorb(_mgr,_PP,amount)
        end
        publish(5)
        local effects=actors._store[_PP].health_effects
        local old=effects.absorption
        assert(old.known and old.amount==5)
        publish(5)
        assert(effects.absorption==old,'identical relay allocated')
        publish(0)
        assert(old.amount==5 and effects.absorption.amount==0 and effects.absorption.known)
        actors._on_absorb(_mgr,_PP,0/0)
        assert(not effects.absorption.known)
        ''')

    def test_sync_must_recheck_binding_and_release_on_drift(self):
        fixture().execute(r'''
        managers.player.damage_absorption=function() return 5 end
        _mgr:set_absorb_active(_PP,5);_RT:update(_mgr,1.1,.1)
        local previous=assert(_RT._absorption_binding)
        local sync, checks = _RT._sync_local_absorption, 0
        _RT._sync_local_absorption=function(...) checks=checks+1; return sync(...) end
        _RT:_sync_local_maniac()
        assert(_RT._absorption_binding==previous,'replaced stable binding')
        assert(checks==1 and _chain.absorb_health:alpha()==0)
        _chain.absorb_health:set_alpha(.37);_RT:_sync_local_absorption()
        assert(not _RT._absorption_binding and math.abs(_chain.absorb_health:alpha()-.37)<.001)
        ''')

    def test_remote_channels_are_not_deck_inference(self):
        _runtime().execute(SETUP + r'''
        local function check(t,maniac,absorb)
            R:_sync_crew_perkdeck(managers.hud,t)
            local data=assert(R._crew_perkdeck[2]).data
            assert((data.maniac~=nil)==maniac and card._deck_maniac:visible()==maniac)
            assert((data.absorption~=nil)==absorb and card._deck_absorb_top:visible()==absorb)
            assert(data.hacker and card._deck_hacker_text:text()=='60%' and card:verify_deck())
        end
        check(nil,true,true)
        info:set_visible(false);info_bg:set_visible(false)
        check(1.51,false,true)
        assert(info:alpha()==.8 and info_bg:alpha()==.8)
        published[1]:set_visible(false);published[2]:set_visible(false)
        check(1.52,false,false)
        assert(published[1]:alpha()==.8 and published[2]:alpha()==.6)
        check(nil,false,false)
        ''')
