"""TAB: sample published gear independently of combat activity."""
import unittest

import test_hud_team_tab_armor as armor
import test_hud_team_tab_weapons as weapons
from test_hud_team_tab import SIZES, edge, text


class StaticTabTests(unittest.TestCase):
    def setUp(self):
        fixture = armor.TeamTabArmorTests()
        fixture.setUp()
        self.vm = fixture.scene(SIZES[0])

    def test_spread_open_cost_and_cancel_on_release(self):
        vm = self.vm
        vm.execute("""
            pay,estimate=0,0
            local m,x=managers.money,managers.experience
            local p,e=m.get_potential_payout_from_current_stage,x.get_xp_dissected
            function m:get_potential_payout_from_current_stage(...) pay=pay+1;return p(self,...) end
            function x:get_xp_dissected(...) estimate=estimate+1;return e(self,...) end
        """)
        edge(vm, 'press')
        # Cold HUDStatsScreen:init itself reads payout once, before KyoHUD takes over.
        self.assertTrue(vm.eval('observe().visible and pay==1 and estimate==0'))
        vm.execute('pay=0')
        edge(vm, 'release')
        vm.execute('tab.frame(.3);assert(pay==0 and estimate==0)')
        edge(vm, 'press')
        vm.execute('tab.frame(.016);assert(pay==1 and estimate==0)')
        vm.execute('tab.frame(.016);assert(pay==1 and estimate==1 and observe().visible)')

    def test_bot_cache_across_presses_and_native_reassignment(self):
        from pathlib import Path
        vm = self.vm
        vm.execute("""
            reads=0;tab.recs[4].unit.base=function() reads=reads+1;return tab.bot end
            tab.bot={_loadout={}}
            RequiredScript='lib/managers/criminalsmanager'
            function Hooks:PostHook(c,key,id,fn)
                local original=c[key]
                c[key]=function(...) original(...);fn(...) end
            end
            CriminalsManager={set_unit=function(_,name,unit,loadout) tab.bot._loadout=loadout end}
        """)
        vm.execute((Path(__file__).parents[1]/'lua/hud/team_tab_kills.lua').read_text('utf-8-sig'))
        edge(vm, 'press')
        edge(vm, 'release')
        vm.execute('tab.frame(2)')
        edge(vm, 'press')
        vm.execute("""
            assert(reads==1)
            CriminalsManager.set_unit(managers.criminals,'bot',tab.recs[4].unit,{primary=wfact.akm..'_npc'})
            tab.frame(.26);tab.frame(2);assert(reads==2)
        """)
        self.assertEqual(weapons.ids(vm, 3), [('akm', 1)])

    def test_idle_sources_and_dynamic_stats(self):
        vm = self.vm
        vm.execute('''
            reads={}
            local view=kyohud.team_tab_view
            local render=view.render_weapons
            bot_renders=0
            function view:render_weapons(row,v,...)
                if v and v.ai then bot_renders=bot_renders+1 end
                return render(self,row,v,...)
            end
            local function count(o,k)
                local raw=assert(o[k]);reads[k]=0
                o[k]=function(...) reads[k]=reads[k]+1;return raw(...) end
            end
            count(NetworkPeer,'profile');count(NetworkPeer,'skills');count(NetworkPeer,'name')
            count(PlayerInventory,'equipped_selection');count(PlayerInventory,'equipped_unit')
            count(PlayerInventory,'unit_by_selection');count(managers.experience,'get_xp_dissected')
            count(Network,'qos');count(managers.blackmarket,'team_visibility_modifiers')
        ''')
        edge(vm, 'press')
        vm.execute('''
            assert(observe().visible and reads.equipped_unit==0 and reads.equipped_selection==0)
            for k in pairs(reads) do reads[k]=0 end
            tab.peer._rpc.latency=113
            for i=1,20 do s.time=s.time+.26;hud._hud_statsscreen:update(s.time,.26) end
            assert(observe().visible and reads.skills==0 and reads.qos==5)
            assert(reads.profile<=10 and reads.name<=10 and reads.team_visibility_modifiers<=5)
            assert(reads.equipped_selection==0 and reads.equipped_unit==0 and reads.unit_by_selection==0)
            assert(bot_renders==2,bot_renders)
            assert(reads.get_xp_dissected>0 and reads.get_xp_dissected<=2)
        ''')
        self.assertIn('113 ms', text(vm))
        edge(vm, 'release')

    def test_quick_reopen_reuses_confirmed_risk_until_change_or_expiry(self):
        vm = self.vm
        edge(vm, 'press')
        before = vm.eval('tab.risk_reads')
        self.assertGreater(before, 0)
        for change, expected in [('', 0), ("tab.protection(tab.peer,'level_3','new_m4','deagle')", 1), ('tab.frame(1.1)', 2), ('tab.frame(2)', 4)]:
            edge(vm, 'release')
            vm.execute(change + '\ntab.frame(.3)')
            edge(vm, 'press')
            self.assertTrue(vm.eval('observe().visible'))
            self.assertEqual(vm.eval('tab.risk_reads'), before + expected)
            if expected:
                self.assertEqual(vm.globals().tab.armor_ink(2)[:2], ('level_3', '75'))

    def test_missing_thumbnail_recovers_without_active_weapon(self):
        vm = self.vm
        vm.execute("tab.missing_texture=Idstring('guis/textures/pd2/blackmarket/icons/weapons/akm'):key()")
        edge(vm, 'press')
        self.assertEqual(weapons.ids(vm, 2), [('amcar', 1), ('deagle', 1)])
        vm.execute('tab.missing_texture=nil;tab.frame(1.02)')
        self.assertEqual(weapons.ids(vm, 2), [('akm', 1), ('deagle', 1)])
        vm.execute('tab.loadout(tab.peer,nil,nil);tab.frame(1.02)')
        self.assertEqual(weapons.ids(vm, 2), [('amcar', 1), ('glock_17', 1)])
        self.assertEqual(vm.globals().tab.armor_ink(2), 'level_1')

    def test_header_uses_native_colors_and_matching_icons(self):
        vm = self.vm
        vm.execute('''
            local P=getmetatable(panel_double).__index
            function P:set_range_color(a,b,color) self.range={a,b,color} end
            function managers.job:is_level_ghostable() return not tab.forced end
            local state=managers.groupai:state()
            function state:whisper_mode() return not tab.loud end
            tweak_data.screen_colors.risk=Color(255,255,204,0)/255
            tweak_data.screen_colors.important_1=Color(255,255,51,51)/255
            tab_strings.hud_days_title='Journée 1'
        ''')
        edge(vm, 'press')
        vm.execute('''
            local h=s.full.panel:child('kyohud_team_tab'):child('header')
            local ghost,title,meta=h:child('stealth'),h:child('heist'),h:child('day_risk')
            local _,_,width=title:text_rect()
            local gap=ghost:x()-title:x()-width
            assert(gap>=4 and gap<=8 and ghost:y()==title:y()+(title:h()-ghost:h())/2,'ghost position')
            assert(ghost:visible() and ghost:color()==tweak_data.screen_colors.ghost_color)
            assert(meta.range[1]==utf8.len('Journée 1   /   ') and meta.range[2]==utf8.len(meta:text()))
            assert(meta.range[3]==tweak_data.screen_colors.risk)
            local bag; c.walk(h,function(p) if p:name()=='symbol1' then bag=p end end)
            for _,name in ipairs({'joker_icon','pager_icon'}) do
                local p=h:child(name)
                assert(p:w()==bag:w() and p:h()==bag:h() and p:world_y()==bag:world_y())
            end
            tab.loud=true;tab.frame(.26)
            assert(ghost:color()==tweak_data.screen_colors.important_1)
            tab.forced=true;tab.frame(.26);assert(not ghost:visible())
        ''')

    def test_bot_primary_ability_and_boost_in_armor_column(self):
        vm = self.vm
        vm.execute('''
            tab.bot={_loadout={ability='crew_inspire',skill='crew_healthy'}}
            tab.bot_reads,tab.icon_reads=0,0
            tab.recs[4].unit.base=function() tab.bot_reads=tab.bot_reads+1;return tab.bot end
            tweak_data.upgrades.crew_ability_definitions={crew_inspire={icon='ability_1'},crew_scavenge={icon='ability_2'}}
            tweak_data.upgrades.crew_skill_definitions={crew_healthy={icon='skill_1'}}
            local icons=tweak_data.hud_icons
            local raw=icons.get_icon_data
            function icons:get_icon_data(id,...)
                if id=='ability_1' or id=='ability_2' or id=='skill_1' then
                    tab.icon_reads=tab.icon_reads+1
                    local atlas=id=='skill_1' and 'ai_skills' or 'ai_abilities'
                    return 'guis/dlcs/mom/textures/pd2/'..atlas,{id=='ability_2' and 128 or 0,0,128,128}
                end
                return raw(self,id,...)
            end
            local P=getmetatable(panel_double).__index
            local make=P.bitmap
            function P:bitmap(cfg) local b=make(self,cfg);b.bot_rect=cfg.texture_rect;return b end
        ''')
        edge(vm, 'press')
        self.assertEqual(weapons.ids(vm, 3), [('r870', 1)])
        vm.execute('''
            local team=s.full.panel:child('kyohud_team_tab'):child('team')
            local row=team:child('row_3')
            local armor=row:child('armor')
            local a,b=assert(row:child('bot_ability')),assert(armor:child('bot_boost'))
            assert(notice_gui.visible(a) and notice_gui.visible(b) and row:child('wpri'):right()<a:x())
            assert(a:right()<armor:x() and b:x()>=0 and b:right()<=armor:w())
            assert(not armor:child('risk_badge'):visible())
            assert(a.tab_path:match('/ai_abilities$') and b.tab_path:match('/ai_skills$'))
            assert(a:w()==a:h() and a.bot_rect[1]==0 and b.bot_rect[3]==128)
            assert(not team:child('row_1'):child('bot_ability'))
            for i=1,20 do tab.frame(.26) end
            assert(tab.bot_reads==1 and tab.icon_reads==2)
            tab.bot._loadout.primary=wfact.akm..'_npc'
            tab.bot._loadout.ability='crew_scavenge';tab.bot._loadout.skill=nil;hud:on_ext_inventory_changed();tab.frame(.26)
            assert(row:child('bot_ability').bot_rect[1]==128 and not armor:child('bot_boost'))
            assert(row:child('wpri').tab_path:match('/akm$'))
            tab.recs[4].unit={_alive=true};tab.frame(.26)
            assert(not row:child('bot_ability') and not row:child('wpri'):visible() and observe().visible)
            tab.recs[4].data.panel_id=2;tab.recs[2].data.panel_id=3;tab.frame(.26)
            assert(not team:child('row_2'):child('wpri'):visible())
        ''')
        self.assertEqual(weapons.ids(vm, 3), [('akm', 1), ('deagle', 1)])

    def test_context_switch_and_detection_without_joker(self):
        vm = self.vm
        vm.execute('''
            local state=managers.groupai:state()
            function state:whisper_mode() return not tab.loud end
            function state:get_nr_successful_alarm_pager_bluffs() return 2 end
            tweak_data.player.alarm_pager={bluff_success_chance={1,1,1,1,0}}
            function managers.player:has_category_upgrade() return false end
            function managers.player:num_local_minions() return 0 end
        ''')
        edge(vm, 'press')
        self.assertIn('BIPEURS', text(vm)); self.assertIn('2/4', text(vm))
        vm.execute('''
            header=s.full.panel:child('kyohud_team_tab'):child('header')
            assert(header:child('pager_icon'):visible())
            assert(header:child('context'):bottom()<=header:child('pager_icon'):y())
            local reads=tab.risk_reads;tab.loud=true;tab.frame(.26)
            assert(tab.risk_reads==reads and not header:child('pager_icon'):visible())
            assert(header:child('joker_icon'):visible() and header:child('context_count'):text()=='0')
        ''')
        self.assertIn('CONVERTIS', text(vm))
        for slot in (2, 4):
            _, _, r, g, b, _ = vm.globals().tab.armor_ink(slot)
            self.assertEqual(r, g); self.assertEqual(g, b)
        vm.execute('tab.loud=false;tab.frame(.26)')
        self.assertEqual(vm.globals().tab.armor_ink(4), ('level_7','75',255,42,0,255))
        self.assertEqual(vm.globals().tab.armor_ink(2), ('level_1','23',76,166,255,255))
