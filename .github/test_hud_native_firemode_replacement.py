"""H5 native firemode replacement for every known local weapon slot.

Only the two stock bitmaps of each known local slot may be culled. Check
visibility ownership separately from the alphas, which belong to the game.
"""
import unittest

from test_hud_firemode_handoff import mounted

FIREMODE_SETUP = r'''
_LOCAL_PRIMARY = tabs[2]:parent():parent()
_LOCAL_SECONDARY = tabs[1]:parent():parent()
_PSEL = _LOCAL_PRIMARY:child("weapon_selection")
_SSEL = _LOCAL_SECONDARY:child("weapon_selection")
local function mode(parent, name, alpha, visible)
    local leaf = parent:bitmap({name = name})
    leaf:set_shape(0, 0, 12, 32); leaf:set_alpha(alpha); leaf:set_visible(visible)
    return leaf
end
_P_SINGLE, _P_AUTO = unpack(icons[2])
_P_EXTRA = mode(_PSEL, "firemode_burst", .42, true)
_S_SINGLE, _S_AUTO = unpack(icons[1])
_parent_writes = 0
local function spy(parent)
    for _, name in ipairs({"set_alpha", "set_visible", "set_shape",
        "set_color", "clear", "remove", "set_parent"}) do
        local original = parent[name]
        if type(original) == "function" then
            parent[name] = function(self, ...)
                _parent_writes = _parent_writes + 1; return original(self, ...)
            end
        end
    end
end
spy(_PSEL); spy(_SSEL)
'''


class NativeFiremodeReplacementTests(unittest.TestCase):
    def test_firemode_visibility_switch_restore_and_requalify(self):
        """Lease both fixed leaves on every known slot, then switch and restore.

        Native mode choices are restored, an unknown mode releases only
        that slot's two leaves, a fresh same-name leaf is requalified, a
        foreign-name and a wrong-parent leaf stay native, switching slots keeps
        every known slot masked, and disabling weapons or the foundation
        restores exact visibility without touching alpha.
        """
        lua = mounted()
        lua.execute(FIREMODE_SETUP + r'''
            local W, R = kyohud.hud.weapons, kyohud.hud.runtime
            local nv = kyohud.hud.native_visibility
            local writes = 0
            local function step(t)
                _parent_writes = 0; R:update(mgr, t, .1)
                writes = writes + _parent_writes
            end
            local function refresh()
                _parent_writes = 0; R:refresh_settings(mgr)
                writes = writes + _parent_writes
            end
            local function member(leaf)
                local state = R._h5_groups and R._h5_groups["local_p_w_selector"]
                for _, target in ipairs(state and state.targets or {}) do
                    if target == leaf then return true end
                end
                return false
            end
            local function lease(leaf)
                return nv._whitelist[leaf] ~= nil and nv._whitelist[leaf].visible == true
            end
            local function masked(a, b)
                return not a:visible() and not b:visible() and a:alpha() == .63 and b:alpha() == .81
            end
            local function native(a, b, single)
                return a:visible() == single and b:visible() ~= single and a:alpha() == .63 and b:alpha() == .81
            end

            step(1.2); step(1.3)
            _selected = W._current_snapshot and W._current_snapshot.selected
            _verified = W:verify()
            _positive = masked(_P_SINGLE, _P_AUTO) and masked(_S_SINGLE, _S_AUTO)
                and lease(_P_SINGLE) and lease(_P_AUTO)
                and lease(_S_SINGLE) and lease(_S_AUTO)
                and member(_P_SINGLE) and member(_P_AUTO)
                and member(_S_SINGLE) and member(_S_AUTO)
                and _P_EXTRA:alpha() == .42
                and nv._whitelist[_P_EXTRA] == nil

            _P_SINGLE:set_alpha(.37); step(1.4)
            _visibility = not _P_SINGLE:visible() and _P_SINGLE:alpha() == .37 and lease(_P_SINGLE)
            _P_SINGLE:set_alpha(.63); step(1.5)

            local base2 = inventory:available_selections()[2].unit:base()
            base2:_native_set_fire_mode("mystery"); step(2.1)
            _unknown = native(_P_SINGLE, _P_AUTO, true)
                and nv._whitelist[_P_SINGLE] == nil
                and nv._whitelist[_P_AUTO] == nil
                and not member(_P_SINGLE) and not member(_P_AUTO)
                and masked(_S_SINGLE, _S_AUTO) and lease(_S_SINGLE) and lease(_S_AUTO)
                and _P_EXTRA:alpha() == .42
            base2:_native_set_fire_mode(""); step(2.4)
            _empty = native(_P_SINGLE, _P_AUTO, true) and masked(_S_SINGLE, _S_AUTO)
                and _P_EXTRA:alpha() == .42
            base2:_native_set_fire_mode("single"); step(2.7)
            _restored = masked(_P_SINGLE, _P_AUTO)
                and lease(_P_SINGLE) and lease(_P_AUTO)

            _PSEL:remove(_P_SINGLE)
            _P_SINGLE = _PSEL:bitmap({name = "firemode_single", texture = _P_AUTO:texture_name()})
            _P_SINGLE:set_shape(0, 0, 12, 32); _P_SINGLE:set_alpha(.63)
            _P_SINGLE:set_visible(true)
            local decoy = _LOCAL_PRIMARY:bitmap({name = "firemode_single"})
            decoy:set_shape(0, 0, 12, 32); decoy:set_alpha(.63)
            decoy:set_visible(true)
            step(2.8)
            _replacement = masked(_P_SINGLE, _P_AUTO)
                and lease(_P_SINGLE) and lease(_P_AUTO)
                and masked(_S_SINGLE, _S_AUTO)
                and decoy:visible() and decoy:alpha() == .63 and nv._whitelist[decoy] == nil
                and _P_EXTRA:alpha() == .42

            inventory:_native_set_equipped(1); step(3.5)
            _selected_after = W._current_snapshot and W._current_snapshot.selected
            _switch = masked(_S_SINGLE, _S_AUTO) and masked(_P_SINGLE, _P_AUTO)
                and lease(_S_AUTO) and lease(_S_SINGLE)
                and lease(_P_SINGLE) and lease(_P_AUTO)
                and member(_S_AUTO) and member(_S_SINGLE)
                and member(_P_SINGLE) and member(_P_AUTO)
                and _P_EXTRA:alpha() == .42

            kyohud.settings.enable_weapons = false; refresh(); step(4.1)
            _w_restored = native(_S_SINGLE, _S_AUTO, false) and native(_P_SINGLE, _P_AUTO, true)
                and decoy:alpha() == .63 and _P_EXTRA:alpha() == .42
            kyohud.settings.enable_weapons = true; refresh(); step(4.7)
            _reacquired = masked(_S_SINGLE, _S_AUTO) and masked(_P_SINGLE, _P_AUTO)
                and lease(_S_AUTO) and lease(_S_SINGLE)
                and lease(_P_SINGLE) and lease(_P_AUTO)
            kyohud.settings.enable_hud_foundation = false; step(5.3)
            _foundation_restored = native(_S_SINGLE, _S_AUTO, false)
                and native(_P_SINGLE, _P_AUTO, true) and decoy:visible() and decoy:alpha() == .63
                and _P_EXTRA:alpha() == .42
            _writes = writes
        ''')
        g = lua.globals()
        self.assertEqual(int(g._selected), 2, "slot 2 must be selected initially")
        self.assertTrue(bool(g._verified), "the weapons render must be certified")
        self.assertTrue(bool(g._positive),
                        "both fixed leaves must be leased on every known coherent slot")
        self.assertTrue(bool(g._visibility), "native alpha must stay independent")
        self.assertTrue(bool(g._unknown),
                        "unknown mode must restore only that slot's exact leaves")
        self.assertTrue(bool(g._empty),
                        "empty mode must restore only that slot's exact leaves")
        self.assertTrue(bool(g._restored),
                        "known mode must mask both fixed leaves again")
        self.assertTrue(bool(g._replacement),
                        "fresh same-name leaf must be requalified with its fixed sibling")
        self.assertEqual(int(g._selected_after), 1, "slot 1 must be selected after the switch")
        self.assertTrue(bool(g._switch),
                        "switch must keep both fixed leaves masked on every known slot")
        self.assertTrue(bool(g._w_restored), "disabling weapons must restore both native selector states")
        self.assertTrue(bool(g._reacquired),
                        "re-enabling weapons must mask both fixed leaves on every slot")
        self.assertTrue(bool(g._foundation_restored), "disabling the foundation must restore both states")
        self.assertEqual(float(g._writes), 0.0, "selection parents must never be mutated")
