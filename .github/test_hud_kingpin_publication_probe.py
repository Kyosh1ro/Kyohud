"""Kingpin publication: native-shaped dispatch, real hook installation and
clean recovery around the radial publication action.

The reusable fixture below owns the real equipment/ability panels, the real
runtime and the registered dispatchers. It only redefines the native-shaped
``HUDManager:set_player_ability_radial`` in the test fixture so that the real
pre/native/post dispatch order is preserved and a failure in the native action
propagates unchanged to the caller.

The real Kingpin capture is a PostHook on ``set_teammate_ability_radial``; the
player-level timing hooks that used to measure the publication are gone from
production, so exactly one teammate radial PostHook must exist and no
``set_player_ability_radial`` timing hook may remain, even across a reload under
the same context or an unrelated context.
"""
import unittest

from test_hud_hacker_active import EQUIPMENT_PATH
from test_hud_kingpin_active import kingpin_lua


# Native-shaped publication dispatch only. The pre/native/post order is kept and
# the native action runs before the real teammate radial setter, but no clock or
# probe helper is installed here.
PUBLICATION_FIXTURE = r'''
local function dispatch_publication_hooks(kind, self, data)
    for _, record in ipairs(Hooks._all) do
        if record.class == HUDManager
            and record.method == "set_player_ability_radial"
            and record.kind == kind then
            record.fn(self, data)
        end
    end
end

function HUDManager:set_player_ability_radial(data)
    dispatch_publication_hooks("pre", self, data)
    if _pub_native_action then _pub_native_action(self, data) end
    local result = self:set_teammate_ability_radial(
        HUDManager.PLAYER_PANEL, data)
    dispatch_publication_hooks("post", self, data)
    return nil
end
'''


def publication_lua():
    """Reusable Kingpin publication fixture for the neighbouring suites.

    The real Kingpin runtime (equipment/runtime chunks, native panels, capture
    callbacks and registered dispatchers) is rebuilt from the shared fixture,
    then the native-shaped publication dispatcher is layered on and the real
    equipment chunk is reloaded under the HUD manager context so its
    ``set_teammate_ability_radial`` capture hook is present (idempotently).
    """
    lua = kingpin_lua()
    lua.execute(PUBLICATION_FIXTURE)
    lua.globals().RequiredScript = "lib/managers/hudmanagerpd2"
    lua.execute(EQUIPMENT_PATH.read_text(encoding="utf-8-sig"))
    return lua


class KingpinPublicationProbeTests(unittest.TestCase):
    def test_native_action_reentrancy_error_identity_and_recovery(self):
        lua = publication_lua()
        lua.execute(r'''
            local RT, mgr = _R, _m
            local E = _E

            RT:update(mgr, 100, .05)
            mgr:set_player_ability_radial({current = 6, total = 6})
            local first = RT._hacker_active_binding
            armed = type(first) == "table" and first.leased == true
                and first.release_pending ~= true
            first_event_id = first and first.source_event_id or nil
            first_kind = first and first.source_kind or nil
            meter_hidden = (_ability_meter:visible() == false)
            icon_hidden = (_ability_icon:visible() == false)
            equipment_verified = (E:verify() == true)

            local seen = 0
            _pub_native_action = function(self, data)
                if seen == 0 then
                    seen = 1
                    mgr:set_player_ability_radial({current = 5.9, total = 6})
                end
            end
            mgr:set_player_ability_radial({current = 5.9, total = 6})
            nested_calls = seen
            local second = RT._hacker_active_binding
            recursion_leased = type(second) == "table"
                and second.leased == true
                and second.release_pending ~= true
            recursion_same_event = first_event_id ~= nil
                and first_event_id == (second and second.source_event_id or nil)
            recursion_verified = (E:verify() == true)
            recursion_meter_hidden = (_ability_meter:visible() == false)
            recursion_icon_hidden = (_ability_icon:visible() == false)

            _pub_native_action = nil
            local sentinel = {}
            _pub_native_action = function(self, data)
                error(sentinel)
            end
            local ok, err = pcall(function()
                mgr:set_player_ability_radial({current = 5.9, total = 6})
            end)
            error_ok = ok
            error_same = (err == sentinel)

            _pub_native_action = nil
            recovery_ok, recovery_err = pcall(function()
                mgr:set_player_ability_radial({current = 5.9, total = 6})
            end)
            local recovered = RT._hacker_active_binding
            recovery_leased = type(recovered) == "table"
                and recovered.leased == true
                and recovered.release_pending ~= true
            recovery_same_event = first_event_id ~= nil
                and first_event_id == (recovered and recovered.source_event_id or nil)
            recovery_verified = (E:verify() == true)
            recovery_meter_hidden = (_ability_meter:visible() == false)
            recovery_icon_hidden = (_ability_icon:visible() == false)
        ''')
        g = lua.globals()

        self.assertIs(g.armed, True,
                      "the first publication must acquire the Kingpin lease")
        self.assertEqual(g.first_kind, "chico_injector_local")
        self.assertIs(g.meter_hidden, True)
        self.assertIs(g.icon_hidden, True)
        self.assertIs(g.equipment_verified, True)

        self.assertEqual(int(g.nested_calls), 1,
                         "the native action must recurse exactly once")
        self.assertIs(g.recursion_leased, True,
                      "the re-entrant publication must not drop the lease")
        self.assertIs(g.recursion_same_event, True,
                      "the re-entrant publication must keep the activation")
        self.assertIs(g.recursion_verified, True)
        self.assertIs(g.recursion_meter_hidden, True)
        self.assertIs(g.recursion_icon_hidden, True)

        self.assertIs(g.error_ok, False,
                      "a failing native action must propagate its error")
        self.assertIs(g.error_same, True,
                      "the original error object identity must be preserved")

        self.assertIs(g.recovery_ok, True, g.recovery_err)
        self.assertIs(g.recovery_leased, True,
                      "a clean publication after the reset must re-hold the lease")
        self.assertIs(g.recovery_same_event, True,
                      "a clean publication must keep the activation")
        self.assertIs(g.recovery_verified, True)
        self.assertIs(g.recovery_meter_hidden, True)
        self.assertIs(g.recovery_icon_hidden, True)

    def test_publication_hooks_install_once_per_context(self):
        lua = publication_lua()
        equipment = EQUIPMENT_PATH.read_text(encoding="utf-8-sig")

        def counts():
            lua.execute(r'''
                local teammate_post, player_pre, player_post = 0, 0, 0
                for _, record in ipairs(Hooks._all) do
                    if record.class == HUDManager
                        and record.method == "set_teammate_ability_radial"
                        and record.kind == "post" then
                        teammate_post = teammate_post + 1
                    end
                    if record.class == HUDManager
                        and record.method == "set_player_ability_radial" then
                        if record.kind == "pre" then player_pre = player_pre + 1 end
                        if record.kind == "post" then player_post = player_post + 1 end
                    end
                end
                _hook_teammate_post = teammate_post
                _hook_player_pre = player_pre
                _hook_player_post = player_post
            ''')
            g = lua.globals()
            return (int(g._hook_teammate_post), int(g._hook_player_pre),
                    int(g._hook_player_post))

        teammate, player_pre, player_post = counts()
        self.assertEqual(teammate, 1,
            "exactly one real set_teammate_ability_radial PostHook must exist")
        self.assertEqual(player_pre, 0,
            "the eliminated player timing PreHook must be absent")
        self.assertEqual(player_post, 0,
            "the eliminated player timing PostHook must be absent")

        lua.globals().RequiredScript = "lib/managers/hudmanagerpd2"
        lua.execute(equipment)
        teammate, player_pre, player_post = counts()
        self.assertEqual(teammate, 1,
            "reloading equipment under the same context must not double-wrap")
        self.assertEqual(player_pre, 0)
        self.assertEqual(player_post, 0)

        lua.globals().RequiredScript = "lib/managers/__kyohud_unrelated_context__"
        lua.execute(equipment)
        teammate, player_pre, player_post = counts()
        self.assertEqual(teammate, 1,
            "an unrelated RequiredScript context must not install hooks")
        self.assertEqual(player_pre, 0)
        self.assertEqual(player_post, 0)

        lua.execute(r'''
            local RT, mgr = _R, _m
            RT:update(mgr, 100, .05)
            mgr:set_player_ability_radial({current = 6, total = 6})
            local binding = RT._hacker_active_binding
            effect_leased = type(binding) == "table"
                and binding.leased == true
                and binding.release_pending ~= true
            effect_kind = binding and binding.source_kind or nil
            effect_meter_hidden = (_ability_meter:visible() == false)
            effect_icon_hidden = (_ability_icon:visible() == false)
            effect_verified = (_E:verify() == true)
        ''')
        g = lua.globals()
        self.assertIs(g.effect_leased, True,
            "the real teammate radial PostHook must acquire the Kingpin lease")
        self.assertEqual(g.effect_kind, "chico_injector_local")
        self.assertIs(g.effect_meter_hidden, True)
        self.assertIs(g.effect_icon_hidden, True)
        self.assertIs(g.effect_verified, True)


if __name__ == "__main__":
    unittest.main()
