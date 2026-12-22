"""Kingpin activity: the real native positive radial publication must render the
ACTIVE row and lease the two native ability leaves, the throttled update must
hold that lease, and the native terminal zero publication must release the
leaves and hide the ACTIVE row while the Kingpin source identity (the temporary
upgrade and its expiry) stays untouched.
"""
import unittest

from test_hud_kingpin_active import kingpin_lua


class KingpinActivityTests(unittest.TestCase):
    def test_positive_event_after_time_or_eligibility_change(self):
        scenarios = {
            'invalid_update': '_R:update(_m,0/0,.05)',
            'backward_update': '_R:update(_m,120,.05);_R:update(_m,90,.05)',
            'expired_upgrade': '_app_now=1007;_R:update(_m,100,.05)',
            'disabled_equipment': '''
                _R:update(_m,10,.05);_R:update(_m,100,.05)
                _m:set_player_ability_radial({current=0,total=1})
                assert(_ability_meter:visible() and _ability_icon:visible())
                kyohud.settings.enable_equipment=false
            ''',
        }
        for case, setup in scenarios.items():
            with self.subTest(case=case):
                lua = kingpin_lua()
                lua.execute(setup)
                lua.execute('''
                    local function publish()
                        _m:set_player_ability_radial({current=6,total=6})
                    end
                    local function check(held)
                        local b=_R._hacker_active_binding
                        assert((b~=nil and b.leased==true)==held)
                        assert(_ability_meter:visible()==not held and _ability_icon:visible()==not held)
                        assert((_E._visible_rows[6]==true)==held)
                        if held then assert(_E:verify()) end
                    end
                    publish();check(...)
                    _app_now=1000;kyohud.settings.enable_equipment=true
                    _R:update(_m,101,.05)
                    publish();check(true)
                ''', case in ('invalid_update', 'backward_update'))

    def test_stable_event_keeps_both_lease_records_without_clock_or_heap_reads(self):
        kingpin_lua().execute('''
            local reads=0
            local function unavailable() reads=reads+1;error('unexpected sample') end
            os.clock=unavailable;collectgarbage=unavailable
            _R:update(_m,100,.05)
            _m:set_player_ability_radial({current=6,total=6})
            _R:update(_m,100.01,.05)
            assert(_E._last_ui == 100 and not _E._update_ran_now)
            local nv=kyohud.hud.native_visibility
            local function records()
                local count=0
                for _,entry in ipairs(nv._entries) do
                    if entry.object==_ability_meter or entry.object==_ability_icon then count=count+1 end
                end
                assert(count==2 and _E:verify())
                assert(not _ability_meter:visible() and not _ability_icon:visible())
                local _,meter=nv:_find_entry(_ability_meter,'visible')
                local _,icon=nv:_find_entry(_ability_icon,'visible')
                return assert(meter),assert(icon)
            end
            local m,i=records()
            _m:set_player_ability_radial({current=5.9,total=6})
            _R:update(_m,100.05,.05)
            local m2,i2=records()
            assert(m==m2 and i==i2 and reads==0)
        ''')

    def test_kingpin_active_ordinary_terminal_and_throttle(self):
        lua = kingpin_lua()
        lua.execute(r'''
            local RT, E, mgr = _R, _E, _m

            warm_ok, warm_err = pcall(function()
                RT:update(mgr, 10, .05)
                RT:update(mgr, 15, .05) end)

            positive_ok, positive_err = pcall(function()
                mgr:set_player_ability_radial({current = 6, total = 6}) end)
            local binding = RT._hacker_active_binding
            positive_leased = type(binding) == "table"
                and binding.leased == true
                and binding.release_pending ~= true
            positive_kind = binding and binding.source_kind or nil
            positive_verified = (E:verify() == true)
            positive_row = (E._visible_rows and E._visible_rows[6] == true)
                or false
            positive_meter_hidden = (_ability_meter:visible() == false)
            positive_icon_hidden = (_ability_icon:visible() == false)

            throttled_ok, throttled_err = pcall(function()
                RT:update(mgr, 15.01, .01) end)
            throttle_meter_hidden = (_ability_meter:visible() == false)
            throttle_icon_hidden = (_ability_icon:visible() == false)
            throttle_verified = (E:verify() == true)

            terminal_ok, terminal_err = pcall(function()
                mgr:set_player_ability_radial({current = 0, total = 6}) end)
            terminal_verified = (E:verify() == true)
            terminal_released = (_ability_meter:visible() == true)
                and (_ability_icon:visible() == true)
            terminal_row_hidden = not ((E._visible_rows
                and E._visible_rows[6] == true) or false)
            terminal_binding = RT._hacker_active_binding
            terminal_not_leased = (terminal_binding == nil
                or terminal_binding.leased ~= true)

            source_app = Application:time()
            source_active = managers.player:has_activate_temporary_upgrade(
                "temporary", "chico_injector") == true
            source_expire = managers.player:get_activate_temporary_expire_time(
                "temporary", "chico_injector")
        ''')
        g = lua.globals()

        self.assertIs(g.warm_ok, True, g.warm_err)
        self.assertIs(g.positive_ok, True, g.positive_err)
        self.assertIs(g.positive_leased, True,
                      "positive native publication must acquire the Kingpin lease")
        self.assertEqual(g.positive_kind, "chico_injector_local")
        self.assertIs(g.positive_verified, True,
                      "positive native publication must certify the render")
        self.assertIs(g.positive_row, True,
                      "positive native publication must show the ACTIVE row")
        self.assertIs(g.positive_meter_hidden, True,
                      "positive native publication must hide the meter leaf")
        self.assertIs(g.positive_icon_hidden, True,
                      "positive native publication must hide the icon leaf")

        self.assertIs(g.throttled_ok, True, g.throttled_err)
        self.assertIs(g.throttle_meter_hidden, True,
                      "throttled work must hold the meter lease")
        self.assertIs(g.throttle_icon_hidden, True,
                      "throttled work must hold the icon lease")
        self.assertIs(g.throttle_verified, True,
                      "throttled work must keep the render certified")

        self.assertIs(g.terminal_ok, True, g.terminal_err)
        self.assertIs(g.terminal_verified, True,
                      "terminal zero publication must keep the render certified")
        self.assertIs(g.terminal_released, True,
                      "terminal zero publication must release the leased leaves")
        self.assertIs(g.terminal_row_hidden, True,
                      "terminal zero publication must hide the ACTIVE row")
        self.assertIs(g.terminal_not_leased, True,
                      "terminal zero publication must drop the active lease")

        self.assertEqual(int(g.source_app), 1000, "app clock must stay at 1000")
        self.assertIs(g.source_active, True,
                      "Kingpin source must stay active without expiry")
        self.assertEqual(float(g.source_expire), 1006.0,
                         "Kingpin source expiry must stay unchanged")


if __name__ == "__main__":
    unittest.main()
