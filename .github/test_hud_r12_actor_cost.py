"""Reread actor data without cloning the actor or making a reader per field."""
import unittest

from test_hud_crew_transient import mounted
from test_hud_local_stoic import combat
from test_hud_perk_native_writes import fixture


class ActorReaderCost(unittest.TestCase):
    def test_crew_coverage_ammo_and_local_color_keep_readers_but_not_answers(self):
        vm = mounted()
        counts = vm.execute(r'''
            local a=kyohud.hud.actors
            local m,pm,net=managers.hud,managers.player,managers.network
            local session=net:session()
            local slot,id=2,2
            local pos,token=a:crew_native_occupant(slot,id)
            assert(pos==2 and token and card._name_text:text()=='AlPhA' and R._h5_groups.crew_2)
            local reads,base=0,net.session
            net.session=function(s) reads=reads+1;return base(s) end
            -- Count distinct protected readers created *after* initial dispatch.
            local function track(run)
                local raw,seen,first,count=pcall,{},0,0
                pcall=function(f,...)
                    if not seen[f] then seen[f]=true;count=count+1 end
                    return raw(f,...)
                end
                for i=1,10 do run(i); if i==1 then first=count end end
                pcall=raw
                assert(first>0)
                return count-first
            end
            local out={}
            local targets=track(function()
                a:write_crew_native_coverage(out)
                local row=out[pos]
                assert(row.valid and row.occupant_token==token and row.ammo1 and row.ammo2)
                assert(row.cables and row.deployable and row.projectile)
            end)
            -- Three occupants plus two ammo and three equipment channels per call.
            assert(reads==80,reads)
            local who=session:local_peer():id()
            local palette={[who]=Color(.2,.3,.4)}
            tweak_data.chat_colors=palette
            local owner=track(function(i)
                palette[who]=Color(i/10,.3,.4)
                assert(a:get_local_peer_color().r==i/10 and a._is_active_manager(m))
            end)
            local ammo=track(function(i) pm:set_synced_ammo_info(id,1,30,i,90+i,150) end)
            local reg=pm._global.synced_ammo_info
            local peer=reg[id]
            reg[id]={[1]={30,18,40,67},[2]=peer[2]}
            a:write_crew_native_coverage(out);assert(out[pos].valid and not out[pos].ammo1 and out[pos].ammo2)
            reg[id]=peer
            net.session=function() error('session unavailable') end
            assert(not a:crew_native_occupant(slot,id));a:write_crew_native_coverage(out);assert(not out[pos].valid)
            net.session=base
            local realpeer=session._peers[id];session._peers[id]={}
            assert(not a:crew_native_occupant(slot,id));session._peers[id]=realpeer
            local criminals=managers.criminals;managers.criminals={}
            assert(not a:crew_native_occupant(slot,id));managers.criminals=criminals
            managers.hud={};assert(not a:crew_native_occupant(slot,id) and not a._is_active_manager(m));managers.hud=m
            a:write_crew_native_coverage(out);assert(out[pos].valid and out[pos].ammo1)
            update(2.07);assert(C._cards[pos]==card and card.root:visible() and C:_verify_render() and R._h5_groups.crew_2)
            assert(card._weapon_text:text()=='010' and card._reserve_text:text()=='/090')
            return targets,owner,ammo
        ''')
        self.assertEqual(counts, (0, 0, 0))


WATCH = '''
local actors = kyohud.hud.actors
local original = actors.get_actor
local function tables(row)
    if type(row) ~= 'table' then return 0 end
    local n = 1
    for _, v in pairs(row) do n = n + tables(v) end
    return n
end
reads, copies = 0, 0
function actors:get_actor(slot, ...)
    local row = original(self, slot, ...)
    reads, copies = reads + 1, copies + tables(row)
    return row
end
'''


class PerkReadCost(unittest.TestCase):
    def test_absent_effect_still_checked_on_each_short_frame_without_copying(self):
        vm = combat()
        vm.execute('''
            debt(0); RT:update(mgr, 1.1, .1); check_block('100%')
            local full = kyohud.hud.actors:get_actor(slot)
            assert(full.health and full.armor and not full.health_effects.custom_radial)
        ''')
        reads, copies = vm.execute(WATCH + '''
            for i = 1, 10 do
                RT:update(mgr, 1.1 + i * .002, .002)
                assert(not P._update_ran_now); check_block('100%')
            end
            return reads, copies
        ''')
        self.assertEqual(reads, 10)
        self.assertEqual(copies, 0)

    def test_changed_and_zero_dodge_use_only_fresh_detached_radials(self):
        vm = fixture(native_custom_source=True)
        reads, copies = vm.execute(WATCH + '''
            local g, native = _P._gauge, _chain.custom
            local bar = g._dodge_indicator
            assert(bar:visible() and g._rendered_dodge_ratio == .7 and native:alpha() == 0)
            _RT:update(_mgr, 1.001, .001); assert(not _P._update_ran_now)
            _mgr:set_teammate_custom_radial(_PP, {current=.4, total=1})
            assert(g._dodge_indicator == bar and bar:visible() and g._rendered_dodge_ratio == .4)
            assert(_P:verify() and native:alpha() == 0 and _RT._h5_groups.local_p_dodge)
            local before = original(actors, _PP, 'custom_radial').health_effects.custom_radial
            before.ratio = .9
            assert(original(actors, _PP).health_effects.custom_radial.ratio == .4)
            _mgr:set_teammate_custom_radial(_PP, {current=0, total=1})
            assert(not native:visible() and not bar:visible() and not _RT._h5_groups.local_p_dodge)
            assert(original(actors, _PP, 'custom_radial').health_effects.custom_radial.ratio == 0)
            assert(before.ratio == .9 and _P:verify())
            return reads, copies
        ''')
        self.assertEqual(reads, 3)
        self.assertLessEqual(copies, 3 * reads)

    def test_maniac_relay_keeps_one_full_refresh_and_one_meter_only_read(self):
        vm = fixture(native_info_source=True)
        reads, copies, full = vm.execute(WATCH + '''
            local g = _P._gauge
            local bar = g._info_meter_fill
            assert(not bar:visible() and not _RT._h5_groups.local_p_maniac)
            _KY_INFO_CURRENT, _KY_INFO_TOTAL = .4, .7
            _mgr:set_info_meter(_PP, {current=.4, total=.7, max=1})
            assert(_RT._h5_groups.local_p_maniac and _chain.rim:alpha() == 0 and _chain.rimbg:alpha() == 0)
            assert(g._info_meter_fill == bar and bar:visible() and bar:w() > 0 and _P:verify())
            local source = original(actors, _PP, 'info_meter').health_effects.info_meter
            assert(source.current == .4 and source.total == .7 and source.max == 1)
            source.total = 0
            local row = original(actors, _PP)
            assert(row.health.current == 60 and row.armor.current == 25 and row.health_effects.info_meter.total == .7)
            return reads, copies, tables(row)
        ''')
        self.assertEqual(reads, 2)
        self.assertLessEqual(copies, full + 3)
