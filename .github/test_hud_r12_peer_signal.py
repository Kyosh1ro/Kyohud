"""F2.4: reproduce only the game's explicit signal on the current identity."""
import unittest
from unittest.mock import patch

import test_hud_crew_dropin_h5 as dropin
from hud_r27_fixture import tab_runtime


MARK = r'''
    tweak_data.screen_colors = {pro_color=Color(1,.89,.11,.29)}
    function host:is_cheater() return self._cheater end
    function a:peer_id() return self._peer_id end
    function HUDTeammate:set_cheater(state)
        self._panel:child('name'):set_color(state and tweak_data.screen_colors.pro_color or Color(1,1,1))
    end
    function HUDManager:mark_cheater(id)
        if a:peer_id() == id then a:set_cheater(true) end
    end
    function host:mark_cheater()
        self._cheater = true
        notices = (notices or 0) + 1
        mgr:mark_cheater(self:id())
    end
    name = a._panel:text({name='name',text='Existing host',w=180,h=24})
    function name:set_color(c) self._color = c; self:set_alpha(c.a) end
    name:set_color(Color(.76,.7,.5,.5))
    function marked(p)
        local c = p:color()
        return c.r == .89 and c.g == .11 and c.b == .29
    end
'''


def scene(early=False):
    setup = dropin.SETUP + MARK + ('host:mark_cheater()' if early else '')
    with patch.object(dropin, 'SETUP', setup):
        vm = dropin.dropin_runtime()
    vm.execute('assert(name:alpha()==0 and card._name_text:visible() and card._name_text:alpha()==1)')
    return vm


class PeerSignal(unittest.TestCase):
    def test_existing_signal_or_new_mark_without_world_label(self):
        for early in (False, True):
            with self.subTest(early=early):
                vm = scene(early)
                vm.globals().early = early
                vm.execute(r'''
                    if not early then
                        assert(not marked(card._name_text)); host:mark_cheater()
                    end
                    function checked()
                        assert(marked(name) and notices==1)
                        assert(marked(card._name_text), 'the player cannot see the native signal')
                        assert(name:alpha()==0 and card.root:visible() and C:_verify_render())
                        assert(not marked(card._health_fill) and not marked(card._peer_dot))
                    end
                    checked(); frame(1.52); checked(); frame(1.59); checked()
                    card._name_text:set_color(Color(1,1,1)); assert(not C:_verify_render())
                    frame(1.67); checked()
                    kyohud.settings.enable_crew=false; frame(1.73)
                    assert(name:alpha()==1 and marked(name) and notices==1)
                ''')

    def test_signal_is_not_deduced_from_colour_or_reused_numeric_id(self):
        vm = scene(True)
        vm.execute(r'''
            assert(marked(card._name_text))
            local session=managers.network:session()
            local next_peer=getmetatable(host):new(1,'Next',14,0,host_unit)
            function next_peer:is_cheater() return false end
            session:_register_peer(next_peer)
            frame(2.03)
            assert(marked(name) and card._name_text:text()=='Next')
            assert(not marked(card._name_text) and C:_verify_render() and notices==1)
        ''')

    def test_conflict_does_not_authorise_reacquiring_the_name(self):
        scene().execute(r'''
            name:set_alpha(.42); host:mark_cheater()
            assert(name:alpha()==1 and notices==1)
            frame(1.52); assert(name:alpha()==1)
        ''')

    def test_tab_uses_same_signal_on_open_and_refresh(self):
        tab_runtime().execute(r'''
            function peer:is_cheater() return self._cheater end
            tweak_data.screen_colors.pro_color=Color(1,.89,.11,.29)
            function shown(mark)
                local row=s.full.panel:child('kyohud_team_tab'):child('team'):child('row_2')
                local label=row:child('name')
                assert(observe().visible and row:visible() and label:visible() and label:alpha()==1)
                assert(label:text()==peer:name())
                local c=label:color()
                assert((c.r==.89 and c.g==.11 and c.b==.29)==mark, 'TAB identity colour')
            end
            tab_edge('press'); shown(false)
            peer._cheater=true; tab.frame(.26); shown(true)
            tab_edge('release'); tab_edge('press'); shown(true)
            peer._cheater=false; tab.frame(.26); shown(false)
        ''')
