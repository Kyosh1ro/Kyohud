"""Remote native colour writers must not break held crew alpha leases."""
from pathlib import Path
import unittest

from test_hud_crew_online_native import online_runtime
from test_hud_local_maniac_dodge import NATIVE_CLASS_FIXTURE

ROOT = Path(__file__).resolve().parents[1]
SEAM = ROOT / "lua/hud/perk_native_writes.lua"
ACTORS = ROOT / "lua/hud/actors.lua"
SCHEDULER = NATIVE_CLASS_FIXTURE.split("HUDTeammate =", 1)[0]

NATIVE_WRITERS = r'''
HUDTeammate = {}
function HUDTeammate:set_health(data)
    local radial = self._radial_health_panel:child("radial_health")
    local previous = self._health_data
    self._health_data = data
    radial:stop()
    local ratio = data.current / data.total
    if data.current < previous.current then
        radial:set_color(Color(1, ratio, 1, 1))
    else
        radial:animate(function(o)
            local start = radial:color().r
            assert(o == _crew_health, "native callback receiver must stay real")
            over(.2, function(p)
                radial:set_color(Color(1, math.lerp(start, ratio, p), 1, 1))
            end)
        end)
    end
end
function HUDTeammate:set_armor(data)
    self._armor_data = data
    local radial = self._radial_health_panel:child("radial_shield")
    radial:set_color(Color(1, data.current / data.total, 1, 1))
end
function HUDTeammate:set_ammo_amount_by_type(kind, max_clip, current_clip, current_left, max, panel)
    panel = panel or self._player_panel:child("weapons_panel"):child(kind .. "_weapon_panel")
    panel:set_visible(true)
    local clip = panel:child("ammo_clip")
    local total = panel:child("ammo_total")
    clip:set_text(tostring(current_clip))
    total:set_text(tostring(current_left))
    local color = Color(1, .9, .3, .3)
    clip:set_color(color)
    clip:set_range_color(0, 1, color)
    total:set_color(color)
    total:set_range_color(0, 1, color)
end
function HUDManager:set_teammate_health(slot, data)
    self._teammate_panels[slot]:set_health(data)
end
function HUDManager:set_teammate_armor(slot, data)
    self._teammate_panels[slot]:set_armor(data)
end
function HUDManager:set_teammate_ammo_amount(slot, selection, ...)
    self._teammate_panels[slot]:set_ammo_amount_by_type(selection == 1 and "secondary" or "primary", ...)
end

_crew_entry = managers.hud._teammate_panels[2]
local p = _crew_entry._panel:child("player")
local radial = p:panel({name="radial_health_panel"})
radial:bitmap({name="radial_bg"}):set_alpha(.5)
_crew_health = radial:bitmap({name="radial_health"})
_crew_shield = radial:bitmap({name="radial_shield"})
_crew_entry._id, _crew_entry._player_panel, _crew_entry._radial_health_panel = 2, p, radial
_crew_entry._health_data, _crew_entry._armor_data = {current=1,total=1}, {current=1,total=1}
setmetatable(_crew_entry, {__index=HUDTeammate})
local weapons = p:child("weapons_panel")
_crew_wp = weapons:child("secondary_weapon_panel")
_crew_clip, _crew_total = _crew_wp:child("ammo_clip"), _crew_wp:child("ammo_total")
_crew_alpha_writes, _crew_native_colors, _crew_range_colors = 0, 0, 0
for _, leaf in ipairs({_crew_health, _crew_shield, _crew_clip, _crew_total}) do
    local raw_color, raw_alpha = leaf.set_color, leaf.set_alpha
    leaf.set_color = function(self, c)
        raw_color(self, c)
        self._alpha = c.a  -- Diesel's Color alpha also resets alpha().
        _crew_native_colors = _crew_native_colors + 1
    end
    leaf.set_alpha = function(self, a)
        _crew_alpha_writes = _crew_alpha_writes + 1
        return raw_alpha(self, a)
    end
    leaf.set_range_color = function(self, from, to, c)
        assert(from == 0 and to == 1 and c.a == 1, "native range colour must stay untouched")
        _crew_range_colors = _crew_range_colors + 1
    end
end
kyohud.hud._installed_hooks.KyohHUD_Actors_Health = nil
kyohud.hud._installed_hooks.KyohHUD_Actors_Armor = nil
'''


def crew_color_runtime():
    lua = online_runtime()
    lua.execute(SCHEDULER + NATIVE_WRITERS)
    lua.globals().RequiredScript = "lib/managers/hudmanagerpd2"
    lua.execute(ACTORS.read_text(encoding="utf-8-sig"))
    # Exercise both real RequiredScript load contexts (without double wrapping).
    seam = SEAM.read_text(encoding="utf-8-sig")
    for context in ("lib/managers/hud/hudteammate", "lib/managers/hudmanagerpd2"):
        lua.globals().RequiredScript = context
        lua.execute(seam)
    lua.execute(r'''
        local mgr = managers.hud
        mgr:set_teammate_health(2,{current=.7,total=1})
        mgr:set_teammate_armor(2,{current=.8,total=1})
        local actor = A:get_actor(2)
        assert(actor.health.provenance == "network_quantized" and actor.armor.provenance == "network_quantized")
        R:update(mgr,1.1,.1)
        assert(C:_verify_render() and C._cards[2].root:visible())
        assert(R._h5_groups.crew_2 and _crew_health:alpha()==0 and _crew_shield:alpha()==0
            and _crew_clip:alpha()==0 and _crew_total:alpha()==0, "genuine held crew lease")
        _crew_alpha_writes, _crew_native_colors, _crew_range_colors = 0, 0, 0
    ''')
    return lua


class CrewNativeColorTests(unittest.TestCase):
    def test_native_health_armor_and_ammo_writes_preserve_held_alpha(self):
        lua = crew_color_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local group = R._h5_groups.crew_2
            local old = C._cards[2]
            local sibling = _crew_wp:child("bg")
            assert(sibling:alpha() == 0)
            local nv = kyohud.hud.native_visibility
            local raw_release = nv.release
            local releases = 0
            nv.release = function(self, owner, gen)
                if owner == group.owner then releases = releases + 1 end
                return raw_release(self, owner, gen)
            end
            mgr:set_teammate_health(2,{current=.75,total=1})
            _KY_step_animations(.08)
            assert(_KY_ANIM_ERROR == nil and _crew_health:color().r > .7)
            assert(_crew_health:alpha()==0, "remote health tween exposed the native radial before update")
            mgr:set_teammate_health(2,{current=.6,total=1})
            assert(_crew_health:color().r==.6 and _crew_health:alpha()==0, "remote damage write")
            local set_shield_color = _crew_shield.set_color
            _crew_shield.set_color = function(self, c)
                return set_shield_color(self, Color(.63, c.r, c.g, c.b))
            end
            mgr:set_teammate_armor(2,{current=.9,total=1})
            assert(_crew_shield:color().r==.9 and _crew_shield:alpha()==0, "remote armor write")
            mgr:set_teammate_ammo_amount(2,1,30,6,66,120)
            assert(_crew_clip:text()=="6" and _crew_total:text()=="66" and _crew_range_colors==2)
            assert(_crew_clip:alpha()==0 and _crew_total:alpha()==0, "remote ammo write")
            _crew_entry:set_ammo_amount_by_type("secondary",30,5,65,120,_crew_wp)
            assert(_crew_clip:text()=="5" and _crew_clip:alpha()==0 and _crew_total:alpha()==0,
                "exact explicit native weapon panel")
            assert(_crew_native_colors==7 and _crew_alpha_writes==7)
            R:update(mgr,1.11,.01)
            assert(C._update_ran_now==false and R._h5_groups.crew_2==group)
            R:update(mgr,1.2,.09)
            assert(C._update_ran_now==true and C._cards[2]==old and C:_verify_render())
            assert(R._h5_groups.crew_2==group and releases==0 and _crew_alpha_writes==7)
            assert(sibling:alpha()==0 and unique:alpha()==.6 and _parent_writes==0)
            kyohud.settings.enable_crew=false
            R:update(mgr,1.3,.1)
            assert(_crew_health:alpha()==1 and _crew_shield:alpha()==.63)
            assert(_crew_clip:alpha()==1 and _crew_total:alpha()==1 and sibling:alpha()==.7)
        ''')

    def test_remote_deferred_write_does_not_remask_after_owner_loss(self):
        for loss in ("external_alpha", "peer_replaced", "disabled"):
            with self.subTest(loss=loss):
                lua = crew_color_runtime()
                lua.globals().loss = loss
                lua.execute(r'''
                    local mgr = managers.hud
                    mgr:set_teammate_health(2,{current=.75,total=1})
                    local session = managers.network:session()
                    if loss == "external_alpha" then
                        _crew_health:set_alpha(.00001)
                    elseif loss == "peer_replaced" then
                        local old = session:peer(2)
                        session:_register_peer(getmetatable(old):new(2,"other",1,0,nil))
                        assert(session:peer(2)~=old)
                    else
                        kyohud.settings.enable_crew = false
                    end
                    local before = _crew_alpha_writes
                    _KY_step_animations(.08)
                    assert(_KY_ANIM_ERROR==nil and _crew_health:color().r>.7)
                    assert(_crew_health:alpha()==1 and _crew_alpha_writes==before,
                        "a stale or externally changed lease cannot authorize a remask")
                    assert(_crew_entry._radial_health_panel == _crew_health:parent())
                ''')

    def test_refused_alpha_write_yields_the_owned_card_and_recovers(self):
        lua = crew_color_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local card = C._cards[2]
            local raw_alpha = _crew_shield.set_alpha
            _crew_shield.set_alpha = function(self, a)
                if a == 0 then return false end
                return raw_alpha(self, a)
            end
            mgr:set_teammate_armor(2,{current=.9,total=1})
            assert(_crew_shield:alpha()==1 and _crew_clip:alpha()==.7)
            assert(not R._h5_groups.crew_2 and not card.root:visible() and unique:alpha()==.6)
            _crew_shield.set_alpha = raw_alpha
            R:update(mgr,1.2,.1)
            assert(C._cards[2]==card and C:_verify_render() and R._h5_groups.crew_2)
            assert(_crew_shield:alpha()==0 and _crew_clip:alpha()==0)
        ''')

    def test_residual_probe_counts_deferred_and_synchronous_color_writes_once(self):
        lua = crew_color_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local raw_open = io.open
            io.open = function(path, mode)
                if path == ModPath .. "KYO_RESIDUAL_PERF" then return {close=function() end} end
                return raw_open(path, mode)
            end
            local clocks, reports = 0, {}
            os.clock = function() clocks = clocks + 1; return clocks / 1000 end
            local raw_log = log
            log = function(msg, ...)
                if msg:find("[KyoHUD][ResidualProbe]", 1, true) then reports[#reports+1] = msg end
                return raw_log(msg, ...)
            end
            R:_residual_load()
            io.open = raw_open
            local probe = R._residual_probe
            assert(probe and not probe.active)
            local before = clocks
            mgr:set_teammate_armor(2,{current=.85,total=1})
            assert(clocks==before and #reports==0)
            R:update(mgr,2,.1)
            R:update(mgr,7.1,.1)
            assert(probe.active)
            mgr:set_teammate_health(2,{current=.75,total=1})
            _KY_step_animations(.08)
            mgr:set_teammate_armor(2,{current=.9,total=1})
            mgr:set_teammate_ammo_amount(2,1,30,6,66,120)
            assert(probe.phases.crew_native_color.count==4 and #reports==0)
            R:update(mgr,27.2,.1)
            assert(probe.done and #reports==1 and reports[1]:find("crew_native_color 4 ",1,true))
            before = clocks
            mgr:set_teammate_armor(2,{current=.95,total=1})
            assert(probe.phases.crew_native_color.count==4 and clocks==before and #reports==1)
        ''')

    def test_native_slot_can_differ_from_the_stable_owned_card_position(self):
        lua = crew_color_runtime()
        lua.execute(r'''
            local mgr = managers.hud
            local panels = mgr._teammate_panels
            panels[2], panels[3] = panels[3], panels[2]
            _crew_entry._id = 3
            for _, actor in ipairs(managers.criminals:characters()) do
                if actor.data.panel_id == 2 then actor.data.panel_id = 3
                elseif actor.data.panel_id == 3 then actor.data.panel_id = 2 end
            end
            A:refresh_crew(mgr,2)
            mgr:set_teammate_health(3,{current=.7,total=1})
            mgr:set_teammate_armor(3,{current=.8,total=1})
            R:update(mgr,2,.1)
            local shown = C._native_coverage[2]
            assert(shown and shown.valid and shown.slot==3 and shown.peer_id==2)
            local group = R._h5_groups.crew_2
            assert(group and group.entry_panel==_crew_entry._panel and _crew_shield:alpha()==0)
            mgr:set_teammate_armor(3,{current=.9,total=1})
            assert(_crew_shield:color().r==.9 and _crew_shield:alpha()==0)
            assert(R._h5_groups.crew_2==group and C._cards[2].root:visible())
        ''')

    def test_native_ammo_on_a_foreign_panel_does_not_gain_ownership(self):
        lua = crew_color_runtime()
        lua.execute(r'''
            local foreign = _crew_wp:parent():panel({name="third_party"})
            local clip = foreign:text({name="ammo_clip"})
            local total = foreign:text({name="ammo_total"})
            for _, leaf in ipairs({clip,total}) do
                leaf.set_range_color = function() end
            end
            _crew_entry:set_ammo_amount_by_type("secondary",30,6,66,120,foreign)
            assert(clip:alpha()==1 and total:alpha()==1)
            assert(_crew_clip:alpha()==0 and _crew_total:alpha()==0 and _crew_alpha_writes==0)
        ''')
