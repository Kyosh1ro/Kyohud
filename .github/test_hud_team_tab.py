"""Opt-in desktop heist Tab, observed via actual input edges and painted leaves."""
import json
import re
import unittest
from pathlib import Path

import hud_notice_fixture as fixture
from test_hud_tab_native import CARDS, HUD, PD2, SIZES, STANDARD, boot, game as stock_game

# SuperBLT can execute a nested file without returning its chunk results.
SIDE_EFFECT_DOFILE = 'local run = dofile; function dofile(path) run(path) end'


def game():
    extra = {PD2: 'HUDManager:on_ext_inventory_changed HUDManager:update_stat_screen',
             'core/lib/utils/corestring': 'string.split',
             'lib/network/base/networkpeer': 'NetworkPeer:profile NetworkPeer:skills NetworkPeer:qos',
             'lib/managers/skilltreemanager': 'SkillTreeManager:unpack_from_string',
             'lib/managers/experiencemanager': ' '.join('ExperienceManager:' + s for s in (
                 'current_level', 'current_rank', 'level_cap', 'next_level_data_points', 'next_level_data_current_points',
                 'get_current_prestige_xp', 'get_max_prestige_xp', 'mission_xp', 'mission_xp_award', 'level_to_stars',
                 'get_stage_xp_by_stars', 'get_contract_difficulty_multiplier', 'get_xp_by_params',
                 'get_xp_dissected', 'experience_string'))}
    classes = 'NetworkPeer=getmetatable(s.session:local_peer()); SkillTreeManager={}'
    return stock_game() + [('tab/test_classes', classes), ('tab/superblt_dofile', SIDE_EFFECT_DOFILE)] + fixture.game_chunks(extra, ())


MASK = 'lib/units/beings/player/states/playermaskoff'


def mask_game():
    methods = {STANDARD: 'PlayerStandard:_chk_tap_to_interact_enable PlayerStandard:_check_tap_to_interact_inputs '
                         'PlayerStandard:_clear_tap_to_interact PlayerStandard:_changing_weapon PlayerStandard:_interacting',
               HUD: 'HUDManager:hide', PD2: 'HUDManager:show_progress_timer HUDManager:remove_progress_timer '
                                            'HUDManager:show_progress_timer_bar HUDManager:hide_progress_timer_bar '
                                            'HUDManager:set_progress_timer_bar_width'}
    return game() + fixture.game_chunks(methods, (MASK,))


def scene(size):
    vm = boot(size, mask_game(), True, None, True)
    prepare(vm)
    vm.execute((fixture.HERE / 'tab_maskoff_host.lua').read_text('utf-8'), name='@tab_maskoff_host.lua')
    return vm

# Generic owned-root oracle. Finds a panel literally named ``kyohud_team_tab``
# anywhere in the live workspace trees, then reports the visible text (with its
# world y) and the count of painted leaves. No knowledge of the feature's
# internal field names, so the spec cannot accidentally pass on a dead mock.
OBSERVER = r'''
local g = notice_gui
local function find_root()
    local found, count = nil, 0
    local function scan(p)
        if not p or not alive(p) then return end
        if p:name() == "kyohud_team_tab" then found = p; count = count + 1 end
        for _, q in pairs(p:children()) do scan(q) end
    end
    for _, ws in ipairs(c.workspaces or {}) do if ws.panel then scan(ws:panel()) end end
    assert(count <= 1, 'duplicate crew table roots across workspaces')
    return found
end

function observe()
    local root = find_root()
    if not root or not alive(root) then return {found = false, visible = false, painted = 0, texts = {}, ys = {}} end
    local texts, ys, painted = {}, {}, 0
    local function walk(p)
        if p._kind == "text" and g.visible(p) then
            local t = p:text() or ""
            if t:match("%S") then texts[#texts + 1] = t; ys[#ys + 1] = p:world_y() end
        end
        if p._kind ~= "panel" and c.ink(p) then painted = painted + 1 end
        for _, q in pairs(p:children()) do walk(q) end
    end
    walk(root)
    return {found = true, visible = g.visible(root), painted = painted, texts = texts, ys = ys}
end

local function pixels(ws, p)
    local b=c.ink(p)
    if b then return {ws.x+ws.scale*b[1],ws.y+ws.scale*b[2],ws.x+ws.scale*b[3],ws.y+ws.scale*b[4]} end
end
function check_board(...)
    local root=assert(find_root()); assert(g.visible(root) and tab.base:stats_screen_visible() and hud:showing_stats_screen())
    assert(type(hud._updators._hud_statsscreen)=='function')
    local screen={0,0,tab.width,tab.height}
    local labels,global={},{}
    for _,ws in ipairs(c.workspaces) do c.walk(ws:panel(),function(p)
        local b=pixels(ws,p); if not c.intersects(b,screen) then return end
        local txt = p._kind=='text' and p:text()
        if txt then global[txt]=(global[txt] or 0)+1 end
        if tab.under(p,root) then
            assert(b[1]>=0 and b[2]>=0 and b[3]<=tab.width+.5 and b[4]<=tab.height+.5,'clipped board: '..p:name())
            if txt then
                assert(txt~='Open the vault' and txt~='12:34','objective or timer painted by the custom Tab')
                local _,_,w,h=p:text_rect(); assert(w<=p:w()+.5 and h<=p:h()+.5,'clipped text: '..txt)
                for _,prev in ipairs(labels) do assert(not c.intersects(b,prev[1]),txt..' over '..prev[2]) end
                labels[#labels+1]={b,txt}
            end
        elseif tab.under(p,tab.full) then error('stock Tab and team table both painted: '..p:name()) end
    end) end
    for i=1,select('#',...) do
        local title=select(i,...); assert(not global[title], 'killfeed painted during custom Tab: '..title)
    end
    for _,id in ipairs({'Branch Bank','Inside job'}) do assert(global[id]==1,'missing or duplicate '..id) end

end
'''

# Owned-structure oracle for the tight board: header line, crew row bands,
# narrow skills column and the shared perk cells. No internal view fields.
TIGHT_PROBE = r'''
tab._wanted = {ai = tab_strings.ky_hud_crew_ai,
    team = string.upper(tab_strings.ky_tab_team) .. ' / ' .. string.upper(tab_strings.ky_tab_skills),
    kills = string.upper(tab_strings.ky_tab_kills), specials = string.upper(tab_strings.ky_tab_specials),
    weapons = string.upper(tab_strings.ky_tab_weapons), armor = string.upper(tab_strings.ky_hud_player_armor),
    ping = string.upper(tab_strings.ky_tab_ping)}
function tab.layout_probe(wanted)
    local root = assert(s.full.panel:child('kyohud_team_tab'))
    local team = root:child('team')
    local caps = {}
    c.walk(team, function(p)
        if p._kind == 'text' and notice_gui.visible(p) and p:text():match('%S') then
            caps[#caps + 1] = {text = p:text(), x = p:world_x(), y = p:world_y()}
        end
    end)
    local x, line = {}, {}
    for _, key in ipairs({'team', 'kills', 'specials', 'weapons', 'armor', 'ping'}) do
        local hits = {}
        for _, cap in ipairs(caps) do if cap.text == wanted[key] then hits[#hits + 1] = cap end end
        assert(#hits == 1, key .. ' header painted ' .. #hits .. ' times')
        x[key], line[key] = hits[1].x, hits[1].y
    end
    local low, high = math.huge, -math.huge
    for _, y in pairs(line) do low, high = math.min(low, y), math.max(high, y) end
    assert(high - low <= 1, 'header captions must share one line')
    assert(x.team < x.kills and x.kills < x.specials and x.specials < x.weapons and x.weapons < x.armor and x.armor < x.ping,
        'expected team, kills, specials, weapons, armor, ping')
    local rows = {}
    for i = 1, 4 do
        local row = team:child('row_' .. i)
        local r = {top = row:world_y(), h = row:h(), cells = {}}
        c.walk(row, function(p)
            if p == row then return end
            local box = c.ink(p)
            if box then assert(box[2] >= r.top - .5 and box[4] <= r.top + r.h + .5,
                p:name() .. ' paints outside its crew row') end
            if p._kind == 'text' and p:text():match('%S') then
                r.cells[p:name()] = p:world_x()
                if p:name() == 'skills' then
                    local _, _, tw = p:text_rect()
                    r.skills = {cell = p:w(), tw = tw, text = p:text()}
                elseif p:name() == 'perk' then
                    local _, _, tw, th = p:text_rect()
                    r.perk_w, r.perk_h = p:w(), p:h()
                    r.perk = {tw = tw, th = th, text = p:text()}
                end
            end
        end)
        local armor = assert(row:child('armor')); assert(notice_gui.visible(armor) and not row:child('revives'))
        r.cells.armor = armor:world_x()
        rows[#rows + 1] = r
    end
    for i = 2, 4 do
        assert(rows[i].top >= rows[i - 1].top + rows[i - 1].h - .5, 'crew rows overlap')
    end
    return {root_w = root:w(), header_w = root:child('header'):w(), ai = wanted.ai, rows = rows, x = x, line = line}
end
'''


def prepare(vm, language='english'):
    strings = json.loads((Path(__file__).resolve().parents[1] / 'loc' / (language + '.json')).read_text('utf-8-sig'))
    vm.globals().tab_strings = vm.table_from(strings)
    vm.execute('''local session=managers.network:session()
        local me,peer=session:local_peer(),session:peer(2)
        managers.blackmarket=managers.blackmarket or {}
        function managers.blackmarket:outfit_string_index(key) assert(key=='skills'); return 18 end
        function tab.outfit(token) return string.rep('x ',17)..token..' none none' end
        me._profile={outfit_string=tab.outfit('00_12_03_00_00_18_06_00_00_23_06_00_00_16_00-2_9')}
        peer._profile={outfit_string=tab.outfit('21_13_06_00_08_00_12_00_00_00_22_01_09_23_00-21_5')}
        peer._rpc={latency=74.9}; function Network:qos(rpc) return {ping=rpc.latency} end
        managers.skilltree=setmetatable({}, {__index=SkillTreeManager})
        tweak_data.skilltree={specializations={[2]={name_id='menu_st_spec_2'},[21]={name_id='menu_st_spec_21'}}}
        tab_strings.menu_st_spec_2,tab_strings.menu_st_spec_21='Muscle','Hacker'
        ExperienceManager.LEVEL_CAP=100; managers.experience._global={level=42,rank=0,mission_xp_current=1200,
            next_level_data={points=10000,current_points=2400}}
        tweak_data.experience_manager={prestige_xp_max=30000000}
        local one=function() return 1 end; local zero=function() return 0 end
        local original=tweak_data.get_value
        function tweak_data:get_value(scope,key,...)
            if scope=='experience_manager' then
                if key=='stage_completion' then return 600 end
                if key=='difficulty_multiplier' then return 0 end
                if key=='day_multiplier' or key=='alive_humans_multiplier' then return 1 end
            end
            return original(self,scope,key,...)
        end
        tweak_data.narrative.job_data=function() return {} end
        managers.job.current_job_and_difficulty_stars=function() return 2 end
        managers.job.is_current_job_professional=function() return false end
        managers.job.on_last_stage=function() return false end; managers.job.get_ghost_bonus=zero
        managers.job.get_job_heat_multipliers=one; managers.mutators.get_experience_reduction=zero
        managers.player.get_skill_exp_multiplier=one; managers.player.get_infamy_exp_multiplier=one
        managers.player.get_limited_exp_multiplier=one; managers.gage_assignment={get_current_experience_multiplier=one}
        Application.production_build=function() return false end''')
    vm.execute('''local native = managers.localization.text
        function managers.localization:text(k, ...) return tab_strings[k] or native(self,k,...) end
        managers.statistics.session_total_kills=function() return 37 end
        managers.statistics.session_total_specials_kills=function() return 5 end
        managers.statistics._global={session={revives={player_count=2,npc_count=1}}}
        tweak_data.chat_colors={Color(194/255,252/255,151/255),Color(120/255,183/255,204/255),
            Color(178/255,104/255,89/255),Color(204/255,161/255,102/255),Color(.2,.8,1)}
        hud._hud_heist_timer={_enabled=true,_timer_text={text=function() return '12:34' end}}
        kyohud.settings.enable_team_tab=true''')
    # The generic text double only wraps chat. Model the owned deck label's requested
    # word wrapping as well: report natural ink, including an overflowing unbroken word.
    vm.execute('''local P=getmetatable(panel_double).__index; local make=P.text
        function P:text(cfg,...)
            local p=make(self,cfg,...)
            if type(cfg)=='table' and cfg.name=='perk' and self:name():match('^row_%d+$') and cfg.word_wrap and cfg.wrap then
                function p:text_rect()
                    local advance=self:font_size()*.45; local w,maxw,n=0,0,1
                    for word in self:text():gmatch('%S+') do
                        local ink=utf8.len(word)*advance
                        if w>0 and w+advance+ink>self:w() then maxw,w,n=math.max(w,maxw),0,n+1 end
                        w=w+(w>0 and advance or 0)+ink
                    end
                    return 0,0,math.max(w,maxw),self:font_size()+(n-1)*self:line_height()
                end
            end
            return p
        end''', name='@team_tab/deck_metrics')
    vm.execute(OBSERVER, name='@team_tab/oracle')


def edge(vm, name):
    vm.globals().tab.edge = name
    vm.execute('PlayerStandard._update_check_actions(tab.standard,s.time,.016,false)')


def text(vm):
    return list(vm.eval('observe().texts').values())


def marker_meter():
    # Installed as a chunk before the mod loads: count every ModPath "KYO_"
    # marker attempt and forward it, so no legitimate read is ever blocked.
    return '''kyo_marker_opens, kyo_marker_paths = 0, {}
        local open = io.open
        function io.open(path, mode)
            if type(path) == 'string' and type(ModPath) == 'string'
                and path:sub(1, #ModPath) == ModPath
                and path:sub(#ModPath + 1, #ModPath + 4) == 'KYO_' then
                kyo_marker_opens = kyo_marker_opens + 1
                kyo_marker_paths[#kyo_marker_paths + 1] = path
            end
            return open(path, mode)
        end'''


# Replay only the failing Diesel measurement. The log does not contain the
# localized text. Other prefixes use independent, deterministic wrapped advances.
def description_fixture(vm, source):
    calls = []

    def rect(value, size, width):
        calls.append((value, size))  # Crossing the Lua/Python boundary also checks UTF-8.
        if value == source:
            return 0, 0, min(288.70834350586, width - .25), 54.166656494141 * size / 13
        lines, used = [0], 0
        for word in value.split():
            advance = len(word) * size * .55
            if used and used + size * .55 + advance > width:
                lines.append(0); used = 0
            used += (size * .55 if used else 0) + advance
            lines[-1] = used
        return 0, 0, max(lines), len(lines) * size * 1.04

    vm.globals().tab_desc_rect = rect
    vm.execute('''local P=getmetatable(panel_double).__index; local make=P.text
        function P:text(cfg,...)
            local p=make(self,cfg,...)
            if type(cfg)=='table' and cfg.name=='description' and self:name()=='track_1' then
                tab.first_desc=p
                function p:text_rect() return tab_desc_rect(self:text(),self:font_size(),self:w()) end
            end
            return p
        end''')
    return calls


class TeamTabTests(unittest.TestCase):
    def test_description_height_overflow_keeps_the_custom_tab_and_live_progress(self):
        chunks = game()
        source = 'Équipez le masque et réunissez les équipiers près de la sortie sécurisée.'
        for size in SIZES:
            with self.subTest(size=size):
                vm = boot(size, chunks, True, None, True); prepare(vm, 'french')
                vm.execute("tab.fill_tracker(); managers.achievment:get_tracked_fill()[4]=nil; "
                           "tweak_data.achievement.visual.entry.desc_id='long_desc'")
                vm.globals().tab_strings.long_desc = source
                calls = description_fixture(vm, source)
                edge(vm, 'press')
                self.assertIn((source, 13), calls, 'must actually reach the recorded minimum-font failure')
                board_w = vm.eval("s.full.panel:child('kyohud_team_tab'):child('header'):w()")
                self.assertEqual(vm.eval('tab.first_desc:w(), tab.first_desc:h()'), ((board_w-24-12)//3-58, 34))
                self.assertLess(vm.eval('tab.first_desc:w()'), 271, 'the excerpt must fit the narrower card')
                self.assertTrue(vm.eval('observe().visible'))
                shown = vm.eval('tab.first_desc:text()')
                self.assertTrue(shown.endswith('...') and source.startswith(shown[:-3]) and len(shown) > 3, shown)
                self.assertNotEqual(shown, source + '...')
                self.assertEqual(text(vm).count('Visit the vault.'), 2, 'short descriptions remain unchanged')
                count = len(calls)
                vm.execute("tab.bank('gold'); tab.progress=7; tab.frame(.02); tab.frame(1.02)")
                self.assertEqual(len(calls), count, 'a hold or a loot event must not re-fit the description')
                vm.globals().check_board(*CARDS)
                self.assertEqual(text(vm).count('7 / 10'), 3); self.assertIn('2/2', text(vm))
                self.assertEqual(vm.globals().notice_gui.count('OPEN THE VAULT'), 0)
                edge(vm, 'release'); self.assertFalse(vm.eval('observe().found'))
                self.assertEqual(vm.globals().notice_gui.count(CARDS[0]), 1)

    def test_unbroken_utf8_description_requires_a_measurable_excerpt(self):
        # Portable: use the real tracker and its owned text cell, not a native input double.
        source = 'é界🎭' * 500
        for can_fit in (True, False):
            with self.subTest(can_fit=can_fit):
                vm = boot(SIZES[1], None, True, None, True, ())
                vm.globals().long_description = source
                vm.execute('''dofile(ModPath .. 'lua/hud/team_tab_view.lua')
                    local loc = managers.localization.text
                    function managers.localization:text(k, ...)
                        if k == 'track_desc' then return long_description end
                        return loc(self, k, ...)
                    end
                    tweak_data.achievement.visual.entry.progress = nil
                    tracker = s.full.panel:panel({name='track_1', w=348, h=75})
                    view = setmetatable({fits=true, ink=Color.white, soft=Color.white}, kyohud.team_tab_view)''')
                calls = description_fixture(vm, source)
                if not can_fit:
                    vm.execute('''local rect = tab_desc_rect
                        function tab_desc_rect(...) local _, _, w = rect(...); return 0, 0, w, 80 end''')
                self.assertEqual(vm.eval("view:add_track(tracker, 'entry')"), can_fit)
                self.assertTrue(any(v.endswith('...') for v, _ in calls))
                self.assertLess(len(calls), 20, 'bounded even for a long localized token')
                if can_fit:
                    shown = vm.eval('tab.first_desc:text()')
                    self.assertTrue(shown.endswith('...') and shown[:-3] and source.startswith(shown[:-3]))
                    self.assertTrue(vm.eval('function() local p=tab.first_desc; local _,_,w,h=p:text_rect(); '
                                            'return w<=p:w()+.5 and h<=p:h()+.5 end')())

    def test_missing_module_keeps_native_tab_without_replacement_hooks(self):
        def setup(vm):
            vm.execute("tab={}; function HUDManager:_setup_stats_screen() error('unexpected stats factory call') end")
            vm.execute("kyo_logs = {}; local previous = log; "
                       "function log(...) kyo_logs[#kyo_logs + 1] = tostring((select(1, ...))); "
                       "return previous(...) end")
            vm.execute(marker_meter())
            vm.execute("local run=dofile; function dofile(p) if p~=ModPath..'lua/hud/team_tab_view.lua' then run(p) end end")

        vm = fixture.scene((), None, mod=True, contexts=(PD2,), before_mod=setup)
        self.assertIsNone(vm.eval('kyohud.team_tab_hides_cards'))
        vm.execute('''
            kyo_kept, kyo_kept_line = 0, nil
            for _, line in ipairs(kyo_logs) do
                if line:find('[KyoHUD] Keeping native Tab', 1, true) == 1 then
                    kyo_kept = kyo_kept + 1; kyo_kept_line = line
                end
            end
            local tab_ids = {'KyoHUD_ArmTeamTab', 'KyoHUD_BindTeamTab', 'KyoHUD_DisarmTeamTab',
                'KyoHUD_CloseTeamTab', 'KyoHUD_RetireTeamTab', 'KyoHUD_TabReward_loot_value_updated',
                'KyoHUD_TabReward_on_ext_inventory_changed'}
            kyo_tab_hooks = 0
            for _, id in ipairs(tab_ids) do
                for _, entry in ipairs(Hooks._all) do
                    if entry.id == id then kyo_tab_hooks = kyo_tab_hooks + 1 end
                end
            end
        ''')
        self.assertEqual(int(vm.eval('kyo_kept')), 1,
                         'the incomplete module must log exactly one legitimate '
                         '"[KyoHUD] Keeping native Tab" line')
        self.assertIn('team_tab_view.lua: missing create', vm.eval('kyo_kept_line'))
        self.assertEqual(int(vm.eval('kyo_tab_hooks')), 0,
                         'an incomplete module must install zero replacement hooks')
        self.assertEqual(int(vm.eval('kyo_marker_opens')), 0,
                         'RED: the module load must attempt zero ModPath KYO_ marker '
                         'file opens: ' + str(list(vm.globals().kyo_marker_paths.values())))
        vm.execute('hud:destroy()')

    def test_module_load_opens_no_kyo_marker_file(self):
        vm = boot(SIZES[0], game() + [('tab/kyo_marker_meter', marker_meter())], True, None, True)
        prepare(vm)
        edge(vm, 'press')
        self.assertTrue(vm.eval('observe().visible'),
                        'non-vacuous positive setup: the custom Tab must actually open')
        self.assertGreater(vm.eval('observe().painted'), 0,
                           'non-vacuous positive setup: the custom Tab must paint')
        edge(vm, 'release')
        self.assertIsNotNone(vm.eval('kyo_marker_opens'),
                             'the forwarding meter must be installed before the mod loads')
        self.assertEqual(int(vm.eval('kyo_marker_opens')), 0,
                         'RED: the module load must attempt zero ModPath KYO_ marker '
                         'file opens: ' + str(list(vm.globals().kyo_marker_paths.values())))

    def test_rejected_writer_is_not_replaced_and_stock_publishes_once(self):
        vm = boot(SIZES[0], game(), True, None, True); prepare(vm)
        vm.execute('local previous=HUDStatsScreen.show; function HUDStatsScreen:show(...) '
                   'tab.foreign_shows=(tab.foreign_shows or 0)+1; return previous(self,...) end',
                   name='@mods/tab-test/foreign.lua')
        for _ in range(3):
            edge(vm, 'press'); vm.execute('tab.frame(.4)')
            self.assertFalse(vm.eval('observe().found'))
            self.assertEqual(vm.globals().notice_gui.count('OPEN THE VAULT'), 1)
            edge(vm, 'release'); vm.execute('tab.frame(.4)')
        self.assertEqual(vm.eval('tab.foreign_shows'), 3)

    def test_first_open_guard_falls_back_before_native_cleanup(self):
        chunks = game()
        cases = (
            ('managers.job.has_active_job=function() return false end; s.full.panel:set_alpha(0)', 'job.inactive'),
            ('s.full.panel:set_alpha(0)', 'parent.visibility state=alpha'),
            ('s.full.panel:set_h(620)', 'layout.height size=620'),
            ('s.full.panel:set_w(900)', 'layout.width size=828'),
            ('managers.criminals.characters=function() return {} end', 'roster.empty'),
            ('managers.criminals.characters=function() return nil end', 'roster.characters'),
            ("kyohud.team_tab_data.open=function() error('mount fault\\n'..string.rep('x',500),0) end", 'build.error'),
        )
        for fault, reason in cases:
            with self.subTest(reason=reason):
                vm = boot(SIZES[0], chunks, True, None, True); prepare(vm)
                vm.execute(fault); edge(vm, 'press'); vm.execute('tab.frame(.4)')
                self.assertFalse(vm.eval('observe().found'))
                self.assertEqual(vm.globals().notice_gui.count('OPEN THE VAULT'), 1)
                edge(vm, 'release'); vm.execute('tab.frame(.4)')
                self.assertFalse(vm.eval('observe().found'))

    def test_first_held_cell_fallback_reopens_and_keeps_single_publication(self):
        vm = boot(SIZES[0], game(), True, None, True); prepare(vm)
        vm.execute('kyohud.settings.enable_team_tab=false')
        edge(vm, 'press'); edge(vm, 'release'); vm.execute('tab.frame(.4); kyohud.settings.enable_team_tab=true')
        edge(vm, 'press'); self.assertIn('KILLS', text(vm))
        vm.execute('for i=1,40 do tab.frame(.016) end')
        vm.execute("local track=managers.music.current_track_string; "
                   "managers.music.current_track_string=function() return string.rep('PrivateTrack',200) end; "
                   "tab.frame(.3); managers.music.current_track_string=track; tab.frame(.4)")
        self.assertFalse(vm.eval('observe().found'))
        self.assertEqual(vm.globals().notice_gui.count('OPEN THE VAULT'), 1)
        edge(vm, 'release'); vm.execute('tab.frame(.4)'); edge(vm, 'press'); self.assertIn('KILLS', text(vm))
        vm.execute('s.full.panel:hide(); tab.frame(.3); tab.frame(.4)')
        self.assertFalse(vm.eval('observe().found'))

    def test_held_loot_error_preserves_the_single_native_publication(self):
        vm = boot(SIZES[0], game(), True, None, True); prepare(vm); edge(vm, 'press'); self.assertIn('1/2', text(vm))
        vm.execute("kyohud.team_tab_view.refresh_loot=function() error('loot fault',0) end; tab.bank('gold'); tab.frame(.4)")
        self.assertFalse(vm.eval('observe().found')); self.assertEqual(vm.globals().notice_gui.count('2/2'), 1)
        self.assertEqual(vm.eval('#managers.loot._global.secured'), 3)
        edge(vm, 'release'); self.assertFalse(vm.eval('hud:showing_stats_screen()'))

    def test_teardown_before_first_press_with_no_chunk_returns(self):
        def setup(vm):
            vm.execute(SIDE_EFFECT_DOFILE)
            # Qualify the desktop factory at load time; this test never opens it.
            vm.execute("function HUDManager:_setup_stats_screen() error('unexpected stats factory call') end")

        vm = fixture.scene((), None, mod=True, contexts=(PD2,), before_mod=setup)
        self.assertIsNone(vm.eval('s.calls.KyoHUD_RetireTeamTab'))
        vm.execute('hud:destroy()')
        self.assertEqual(vm.eval('s.calls.KyoHUD_RetireTeamTab'), 1)

    def test_board_centers_between_opposite_screen_edges(self):
        for size in SIZES:
            with self.subTest(size=size):
                vm = boot(size, None, True, None, True, ())
                vm.execute(SIDE_EFFECT_DOFILE)
                vm.execute('''dofile(ModPath .. "lua/hud/team_tab_layout.lua")
                    local build = kyohud.team_tab_layout
                    local full = s.full.panel
                    local heights = {}
                    for _, tracked in ipairs({0, 4}) do
                        local root = full:panel({w = full:w(), h = full:h()})
                        local board = assert(build(root, tracked))
                        assert(board.header:w() <= 960, 'oversized board: ' .. board.header:w())
                        heights[tracked] = board.footer:bottom() - board.header:y()
                        local left, right = board.header:x(), root:w() - board.header:right()
                        local top, bottom = board.header:y(), root:h() - board.footer:bottom()
                        assert(math.abs(left - right) <= 1, 'horizontal margins: '..left..' / '..right)
                        assert(math.abs(top - bottom) <= 1, 'vertical margins: '..top..' / '..bottom)
                        full:remove(root)
                    end
                    assert(heights[4] <= 365 and heights[0] <= heights[4]-45, 'empty tracker kept its unused card band')''', name='@team_tab/margins')

    def test_loot_shares_the_heist_band_and_xp_shares_the_music_strip(self):
        chunks = game()
        for size in SIZES:
            widths = {}
            for language in ('english', 'french'):
                with self.subTest(size=size, language=language):
                    vm = boot(size, chunks, True, None, True); prepare(vm, language)
                    vm.execute('''tab.fill_tracker(); managers.achievment:get_tracked_fill()[4]=nil
                        local ai=managers.groupai:state(); function ai:whisper_mode() return not tab.loud end
                        function ai:get_nr_successful_alarm_pager_bluffs() return 2 end
                        tweak_data.player=tweak_data.player or {}; tweak_data.player.alarm_pager={bluff_success_chance={1,1,1,1,0}}
                        tweak_data.screen_colors.important_1=Color(255,255,51,51)/255
                        function managers.job:is_level_ghostable() return true end
                        function managers.player:has_category_upgrade(_,key) return key=='convert_enemies' end
                        function managers.player:num_local_minions() return 1 end
                        tab_strings.hud_stats_pagers_used='Bipeurs utilisés'; tab_strings.hud_stats_enemies_converted='Ennemis convertis'
                        function managers.music:current_track_string() return 'Black Yellow Moebius' end
                        local P=getmetatable(panel_double).__index; local rect=P.text_rect; tab.measures=0
                        function P:text_rect(...) if self:name()=='measure' then tab.measures=tab.measures+1 end; return rect(self,...) end''')
                    edge(vm, 'press')
                    self.assertIn('BIPEURS' if language=='french' else 'PAGERS', text(vm))
                    self.assertIn('2/4', text(vm))
                    vm.execute('''local root=assert(s.full.panel:child('kyohud_team_tab')); local header=root:child('header'); local team=root:child('team')
                        local function item(name)
                            local obj; c.walk(root,function(p) if p:name()==name then assert(not obj,name); obj=p end end)
                            return assert(obj,name)
                        end
                        function tab.check_bands()
                            local function right(p) return p:world_x()+p:w() end
                            local function bottom(p) return p:world_y()+p:h() end
                            local function left_of(a,b) assert(right(a)<=b:world_x()+.5,a:name()..' overlaps '..b:name()) end
                            assert(team:world_y()>=bottom(header) and team:world_y()-bottom(header)<=6, 'extra band before crew')
                            for _,key in ipairs({'heist','day_risk','context','stealth','payout','instant_cash','label1','label2','symbol1','symbol2','value1','value2'}) do
                                local p=item(key); assert(p:world_y()>=header:world_y() and bottom(p)<=bottom(header),key..' outside heist band')
                            end
                            left_of(item('heist'),item('stealth')); left_of(item('stealth'),item('context')); left_of(item('context'),item('label1'))
                            left_of(item('label1'),item('label2')); left_of(item('symbol1'),item('value1')); left_of(item('value1'),item('symbol2'))
                            left_of(item('symbol2'),item('value2')); left_of(item('label2'),item('payout')); left_of(item('value2'),item('instant_cash'))
                            local music=item('track'); local xpbar=item('xp_track'); local last=item('track_3')
                            assert(music:world_y()>=bottom(last) and music:world_y()-bottom(last)<=6,'gap after achievements')
                            for _,key in ipairs({'points','estimate','estimate_label'}) do
                                local p=item(key); left_of(music,p)
                                assert(math.abs((p:world_y()+p:h()/2)-(music:world_y()+music:h()/2))<=.5,key..' not on music line')
                            end
                            left_of(music,xpbar); left_of(music,item('xp_fill'))
                            assert(bottom(xpbar)<=bottom(root:child('footer')) and bottom(xpbar)-music:world_y()<=23,'oversized music/XP strip')
                            assert(item('xp_fill'):w()>0 and item('xp_fill'):w()<=xpbar:w() and bottom(item('points'))<=xpbar:world_y())
                            local r=team:child('row_4'); local armor=r:child('armor'); assert(notice_gui.visible(armor))
                            local k,p=r:child('kills'),r:child('perk'); local gap=r:child('ping'):x()-armor:right()
                            assert(gap>=0 and math.abs(gap-(k:x()-p:right()))<=2,'empty gutter before ping: '..gap)
                            return header:w()
                        end''')
                    widths[language] = vm.eval("s.full.panel:child('kyohud_team_tab'):child('header'):w()")
                    self.assertEqual(vm.eval('tab.check_bands()'), widths[language])
                    self.assertLessEqual(widths[language], 960)
                    vm.globals().check_board(*CARDS)
                    opened = vm.eval('tab.measures'); self.assertGreater(opened, 0)
                    vm.execute("tab.loud=true; tab.bank('gold'); managers.experience:mission_xp_award(1800); tab.frame(.016); tab.frame(1.02)")
                    self.assertIn('CONVERTIS' if language=='french' else 'CONVERTS', text(vm))
                    self.assertNotIn('2/4', text(vm))
                    self.assertEqual(vm.eval("s.full.panel:child('kyohud_team_tab'):child('header'):child('context_count'):text()"), '1')
                    for value in ('2/2', '+3,600 XP'):
                        self.assertIn(value, text(vm))
                    self.assertEqual(vm.eval('tab.check_bands()'), widths[language]); vm.globals().check_board(*CARDS)
                    self.assertEqual(vm.eval('tab.measures'), opened, 'static bands must not remeasure on a frame or loot event')
                    edge(vm, 'release'); self.assertFalse(vm.eval('observe().found'))
            with self.subTest(size=size, check='localized width'):
                self.assertCountEqual(widths, ('english', 'french'))
                self.assertLess(widths['english'], widths['french'], 'size to the measured column headers, not to the full workspace')

    def test_footer_keeps_music_infamy_points_and_estimated_gain_on_one_line(self):
        chunks = game()
        for size in SIZES:
            for language in ('english', 'french'):
                with self.subTest(size=size, language=language):
                    vm = boot(size, chunks, True, None, True); prepare(vm, language)
                    vm.globals().footer_music_label = 'Musique :' if language == 'french' else 'Playing:'
                    vm.execute('''tab_strings.menu_es_playing_track=footer_music_label
                        xp=managers.experience; xp._global.level=100; xp._global.rank=1
                        xp._global.prestige_xp_gained=10590400; xp._global.next_level_data=nil
                        tab.gain=0; function xp:get_xp_dissected() return tab.gain end
                        tab.song='Black Yellow Moebius'; function managers.music:current_track_string() return tab.song end
                        local P=getmetatable(panel_double).__index; local rect=P.text_rect; tab.footer_reads=0
                        function P:text_rect(...)
                            local p=self; while p do
                                if p:name()=='footer' then tab.footer_reads=tab.footer_reads+1; break end
                                p=p:parent()
                            end
                            return rect(self,...)
                        end''')
                    edge(vm, 'press')
                    vm.execute('''local root=assert(s.full.panel:child('kyohud_team_tab')); local f=root:child('footer')
                        function tab.line(gain)
                            local labels={managers.localization:to_upper_text('ky_tab_pool')..' · '..tab_strings.ky_tab_level..' 100',
                                '10,590,400 / 30,000,000 XP',managers.localization:to_upper_text('ky_tab_estimate'),gain}
                            if tab.song then table.insert(labels,1,managers.localization:to_upper_text('menu_es_playing_track')..'  '..tab.song) end
                            local last=f:world_x(); local mid; local ref
                            for _,label in ipairs(labels) do
                                local p=tab.label(f,label); local b=assert(c.ink(p),'not painted: '..label)
                                local _,_,width,height=p:text_rect(); assert(p:font_size()>=13 and width<=p:w()+.5 and height<=p:h()+.5,label)
                                local center=(b[2]+b[4])/2
                                assert(not mid or math.abs(mid-center)<=.5,'second text line: '..label)
                                assert(b[1]>=last+2 and b[3]<=f:world_x()+f:w(), 'overlap or cropped: '..label)
                                last,mid,ref=b[3],center,p
                            end
                            local t=f:child('track_1'); local bottom=f:world_y()+f:h()
                            assert(bottom-(t:world_y()+t:h())<=30, 'old two-row footprint retained')
                            local bar,fill; c.walk(f,function(p) if p:name()=='xp_track' then bar=p elseif p:name()=='xp_fill' then fill=p end end)
                            assert(bar and fill and bar:w()>0 and fill:w()==math.floor(bar:w()*10590400/30000000),'XP ratio lost')
                            assert(bar:world_y()>=ref:world_y()+ref:h() and bar:world_y()+bar:h()<=bottom,'bar overwrites text')
                        end''')
                    vm.execute('tab.frame(.016);tab.frame(.016)')
                    vm.globals().tab.line('+0 XP')
                    reads = vm.eval('tab.footer_reads')
                    vm.execute('for i=1,20 do tab.frame(.016) end; tab.frame(1.02)')
                    self.assertEqual(vm.eval('tab.footer_reads'), reads, 'unchanged held text is not measured again')
                    vm.execute("tab.song='The Gauntlet (PAYDAY 2 Version)'; tab.gain=1234567; tab.frame(5.02)")
                    vm.globals().tab.line('+1,234,567 XP')
                    vm.execute('tab.song=nil; tab.gain=nil; tab.frame(5.02)')
                    self.assertFalse(any('GAUNTLET' in v.upper() for v in text(vm)))
                    vm.globals().tab.line('—'); vm.globals().check_board(*CARDS)
                    edge(vm, 'release'); self.assertFalse(vm.eval('observe().found'))

    def test_xp_and_cash_replace_the_objective_and_clock(self):
        chunks = game()
        for size in SIZES:
            with self.subTest(size=size):
                vm = boot(size,chunks,True,None,True); prepare(vm)
                vm.execute('hud._hud_heist_timer=nil'); edge(vm,'press')
                vm.execute('tab.frame(.016);tab.frame(.016)')
                shown = text(vm)
                self.assertIn('2,400 / 10,000 XP', shown, 'show native level progress without requiring a heist clock')
                self.assertTrue(any('1,800' in v and 'XP' in v for v in shown))
                for v in ('Open the vault','Find the keycard.','BAG VALUE','$1,250','12:34'):
                    self.assertNotIn(v,shown)
                rows = dict(zip(shown,vm.eval('observe().ys').values()))
                payout = next(v for v in shown if '7,500' in v)
                instant = next(v for v in shown if '175' in v)
                self.assertLess(rows[payout],rows[instant]); self.assertLessEqual(abs(rows[instant]-rows['1/2']),10)
                music = next(v for v in shown if 'The Mark' in v)
                self.assertGreater(rows[music],rows['2 / 10'])
                vm.execute("managers.player.upgrade_value_by_level=function(_,category,key,level,default) "
                           "assert(category=='player' and key=='small_loot_multiplier' and level==1); return default end; tab.bank('cash')")
                self.assertEqual(text(vm).count('Instant cash  $350'),1); self.assertNotIn(instant,text(vm))
                self.assertIn('1/2',text(vm))
                vm.execute("managers.experience:mission_xp_award(1800); managers.music.current_track_string=function() return 'Razormind' end; tab.frame(1.02)")
                self.assertTrue(any('3,600' in v and 'XP' in v for v in text(vm)))
                self.assertTrue(any('Razormind' in v for v in text(vm))); self.assertNotIn(music,text(vm))

    def test_team_tab_columns_occupants_loot_and_release(self):
        chunks = game()
        for size in SIZES:
            with self.subTest(size=size):
                self._check(size, chunks)

    def _check(self, size, chunks):
        vm = boot(size, chunks, True, None, True)
        prepare(vm)
        # Real PlayerStandard input edge; tab.input asserts the stock view identity.
        vm.execute("tab.edge='press'; PlayerStandard._update_check_actions(tab.standard, s.time, .016, false); tab.frame(.165)",
                   name='@team_tab/press')
        vm.execute('tab._open = observe()')
        vm.execute('tab._secured_before = #managers.loot._global.secured')
        vm.execute("tab.bank('gold'); tab.frame(.125)", name='@team_tab/bank')
        vm.execute('tab._banked = observe(); tab._secured_after = #managers.loot._global.secured')
        vm.execute("tab.edge='release'; PlayerStandard._update_check_actions(tab.standard, s.time, .016, false); "
                   "tab.frame(.165); tab.frame(.21)", name='@team_tab/release')
        vm.execute('tab._closed = observe()')

        tab = vm.globals()['tab']
        opened = tab['_open']
        self.assertTrue(opened['found'], 'RED: kyohud_team_tab root must exist while Tab is pressed')
        self.assertTrue(opened['visible'], 'RED: kyohud_team_tab root must be visible while Tab is held')
        self.assertGreater(opened['painted'], 0, 'RED: team tab must paint observable output')

        texts = [str(t) for t in opened['texts'].values()]
        ys = [float(y) for y in opened['ys'].values()]
        lower = [t.lower() for t in texts]
        self.assertNotIn('revives', lower)
        for word in ('kills', 'specials', 'weapons', 'armor', 'ping'):
            self.assertEqual(lower.count(word), 1,
                             f'RED: exactly one live team table with a single "{word}" column')
        self.assertTrue(any(t.lower() == 'alpha' for t in texts), 'RED: occupied human peer must be listed')
        self.assertTrue(any(t.lower() in ('dallas', 'hoxton') for t in texts), 'RED: occupied bots must be listed')
        self.assertTrue(any(re.fullmatch(r'[-–—]+', t) for t in texts),
                        'RED: unknown peer/bot stats must show a dash, not invented numbers')
        self.assertFalse(any('score' in t or 'streak' in t for t in lower),
                         'RED: team tab must not show the combat score')

        header_ys = {ys[lower.index(w)] for w in ('kills', 'specials', 'weapons', 'armor', 'ping')}
        self.assertEqual(len(header_ys), 1, 'the columns must form a single header row')
        header_y = next(iter(header_ys))
        for caption in ('branch bank', '1/2'):
            self.assertLess(ys[lower.index(caption)], header_y, caption)
        crew_y = {name: ys[lower.index(name)] for name in ('dallas', 'alpha', 'hoxton', 'localhost')}
        self.assertEqual(list(crew_y.values()), sorted(crew_y.values()), 'native crew order, not a ranking')
        local_values = [txt for txt, y in zip(texts, ys) if crew_y['localhost']-4 <= y < crew_y['localhost']+18]
        self.assertNotIn('3', local_values, 'the old revive count must not paint as detection')
        for expected in ('37', '5', '0 ms'):
            self.assertIn(expected, local_values)
        for caption in ('inside job', 'the mark', '2,400 / 10,000 xp'):
            self.assertTrue(any(caption in txt and y > max(crew_y.values()) for txt, y in zip(lower, ys)), caption)

        banked = tab['_banked']
        self.assertTrue(banked['found'] and banked['visible'],
                        'RED: team tab must stay open while loot is banked')
        self.assertEqual(int(tab['_secured_after']) - int(tab['_secured_before']), 1,
                         'RED: banking while open must publish exactly one secured loot')
        captions = list(banked['texts'].values())
        self.assertEqual(captions.count('2/2'), 1)
        self.assertNotIn('1/2', captions)  # Day 1/2 is a separate, unchanged caption.

        closed = tab['_closed']
        self.assertEqual(closed['painted'], 0, 'RED: no painted owned root may remain after release')

    def test_painted_geometry_four_trackers_five_cards_and_next_kill(self):
        cards = (*CARDS, 'Agent', 'Sniper')
        chunks = game()
        for size in SIZES:
            with self.subTest(size=size):
                vm = boot(size,chunks,True,None,True,cards)
                prepare(vm,'french'); vm.execute('tab.fill_tracker()')
                count = vm.globals().notice_gui.count
                for title in cards:
                    self.assertEqual(count(title),1,title)
                edge(vm,'press')
                vm.globals().check_board(*cards)
                for label in ('Inside job','Last one out','The extra mile','Spotter'):
                    self.assertEqual(text(vm).count(label),1)
                self.assertIn('armure',[v.lower() for v in text(vm)])
                self.assertNotIn('réanimations',[v.lower() for v in text(vm)])
                vm.execute("tab.bank('gold'); tab.bank('painting'); tab.progress=8; tab.frame(1.02)")
                vm.globals().check_board(*cards)
                self.assertEqual(text(vm).count('8 / 10'),4)
                self.assertIn('2/2+1',text(vm)); self.assertNotIn('$3,300',text(vm))
                vm.execute("kyohud:add_kill('Relève',5,false); tab.frame(.12)")
                vm.globals().check_board(*cards,'Relève')
                edge(vm,'release'); self.assertFalse(vm.eval('observe().found'))
                for caption in (*cards[1:],'Relève'):
                    self.assertEqual(count(caption),1,caption)
                self.assertEqual(count(cards[0]),0)
                self.assertFalse(vm.eval('hud:showing_stats_screen() or hud._updators._hud_statsscreen ~= nil'))

    def test_held_roster_reuses_rows_on_refresh_and_inventory_not_on_throttle(self):
        vm = boot(SIZES[0], game(), True, None, True)
        prepare(vm)
        vm.execute('''
            local data, first = kyohud.team_tab_data
            local rows = data.rows
            roster_calls = 0
            function data:rows(...)
                local result = assert(rows(self, ...))
                roster_calls = roster_calls + 1
                first = first or result
                assert(result == first and next(result))
                return result
            end
        ''')
        edge(vm, 'press')
        vm.execute('''
            assert(observe().visible and roster_calls == 1)
            hud._hud_statsscreen:update(s.time, .01)
            assert(roster_calls == 1)
            hud._hud_statsscreen:update(s.time, .25)
            assert(observe().visible and roster_calls == 2)
            hud:on_ext_inventory_changed()
            assert(observe().visible and roster_calls == 3)
        ''')
        edge(vm, 'release')
        vm.execute('tab.frame(.5); assert(not observe().visible and roster_calls == 3)')

    def test_held_loot_events_read_both_amounts_but_only_format_changes(self):
        vm = boot(SIZES[0], game(), True, None, False)
        prepare(vm)
        edge(vm, 'press')
        vm.execute('tab.frame(.016)')
        self.assertIn('Payout $7,500', text(vm))
        vm.execute('''
            local xp = managers.experience
            local cash = xp.cash_string
            tab.cash_reads, tab.payout_reads, tab.small_reads = 0, 0, 0
            tab.payout, tab.small = 7500, managers.loot:get_real_total_small_loot_value()
            function xp:cash_string(...)
                tab.cash_reads=tab.cash_reads+1
                return cash(self,...)
            end
            function managers.money:get_potential_payout_from_current_stage()
                tab.payout_reads=tab.payout_reads+1; return tab.payout
            end
            function managers.loot:get_real_total_small_loot_value()
                tab.small_reads=tab.small_reads+1; return tab.small
            end
            for i=1,20 do hud:on_ext_inventory_changed() end
            assert(observe().visible and tab.small_reads==20 and tab.payout_reads==20)
        ''')
        self.assertEqual(vm.eval('tab.cash_reads'), 0)
        vm.execute('tab.payout=0; hud:on_ext_inventory_changed()')
        self.assertIn('Payout $0', text(vm))
        vm.execute('tab.small=997; hud:on_ext_inventory_changed()')
        self.assertIn('Instant cash  $997', text(vm))
        self.assertEqual(vm.eval('tab.cash_reads'), 2)

    def test_inventory_and_no_time_refresh_keep_painted_values_current(self):
        vm = boot(SIZES[0],game(),True,None,False); prepare(vm); edge(vm,'press')
        self.assertIn('1/2',text(vm)); self.assertNotIn('$1,250',text(vm))
        vm.execute("managers.player.get_body_bags_amount=function() return 7 end; "
                   "hud._hud_heist_timer._timer_text.text=function() return '12:35' end; hud:on_ext_inventory_changed()")
        self.assertIn('7',text(vm)); self.assertNotIn('12:35',text(vm))
        vm.execute('tab.progress=6; hud:update_stat_screen()')
        self.assertIn('6 / 10',text(vm))

    def test_objectives_stay_out_of_custom_tab_even_when_native_list_grows(self):
        vm=boot(SIZES[1],game(),True,None,True); prepare(vm); edge(vm,'press')
        vm.execute("goals=managers.objectives:get_active_objectives(); goals.power={text='Cut the power',description='Flip the breaker.'}; tab.frame(.3)")
        for caption in ('Open the vault','Find the keycard.','Cut the power','Flip the breaker.'):
            self.assertNotIn(caption,text(vm))
        vm.globals().check_board(*CARDS)
        vm.execute('goals.power=nil; tab.frame(.3)')
        self.assertIn('KILLS',text(vm)); self.assertNotIn('Cut the power',text(vm))
        vm.execute("goals.first={text='First',description='One'}; goals.second={text='Second',description='Two'}; tab.frame(.3); tab.frame(.4)")
        self.assertIn('KILLS',text(vm)); self.assertNotIn('First',text(vm)); self.assertNotIn('Second',text(vm))
        vm.execute('kyohud.settings.enable_team_tab=false; tab.frame(.3); tab.frame(.4)')
        self.assertFalse(vm.eval('observe().found'))
        for title in ('OPEN THE VAULT','FIRST','SECOND'):
            self.assertEqual(vm.globals().notice_gui.count(title),1,title)

    def test_custom_tab_hides_cards_at_both_feed_offsets(self):
        cards = (*CARDS, 'Agent', 'Sniper')
        chunks = game()
        for size in SIZES:
            for radius in (128,291):
                with self.subTest(size=size,radius=radius):
                    vm=boot(size,chunks,True,None,True,cards); prepare(vm)
                    vm.globals().kyohud.settings.circle_radius=radius
                    vm.execute('tab.frame(.1)'); edge(vm,'press'); vm.globals().check_board(*cards)

    def test_build_and_ping_share_the_correct_player_row(self):
        chunks = game()
        for size in SIZES:
            with self.subTest(size=size):
                vm=boot(size,chunks,True,None,True); prepare(vm); edge(vm,'press')
                shown=text(vm); self.assertIn('Hacker',shown); self.assertIn('Muscle',shown)
                self.assertIn('74 ms',shown); self.assertIn('0 ms',shown)
                vm.execute('''local root=s.full.panel:child('kyohud_team_tab')
                    local team=root:child('team')
                    for i,expected in pairs({[2]={'AlPhA','M:21 13 06  E:00 08 00  T:12 00 00  G:00 22 01  F:09 23 00','Hacker','74 ms'},
                        [4]={'LocalHost','M:00 12 03  E:00 00 18  T:06 00 00  G:23 06 00  F:00 16 00','Muscle','0 ms'}}) do
                        local row=team:child('row_'..i)
                        for _,caption in ipairs(expected) do assert(notice_gui.visible(assert(tab.label(row,caption))),caption) end
                        assert(tab.label(row,expected[1]):bottom()<=tab.label(row,expected[2]):top())
                        local perk=row:child('perk')
                        c.walk(row,function(p) if p._kind=='bitmap' then
                            assert(not tab.under(p,perk),'the named perk cell must stay text, not an icon') end end)
                    end''')

    def test_tight_layout_lines_up_rows_and_widens_a_relocalized_deck_label(self):
        long_deck = 'Maître de l’équipage'
        for size in SIZES:
            with self.subTest(size=size):
                vm = boot(size, game(), True, None, True)
                prepare(vm, 'french')
                vm.execute(TIGHT_PROBE, name='@team_tab/tight_probe')
                edge(vm, 'press')
                vm.execute('tab.frame(.26)')
                vm.globals().check_board(*CARDS)
                vm.execute('tab._tight = tab.layout_probe(tab._wanted)')
                tight = vm.globals().tab['_tight']
                ys = [float(y) for y in tight['line'].values()]
                self.assertLessEqual(max(ys) - min(ys), 1, 'the header captions must share one line')
                x = tight['x']
                self.assertLess(float(x['specials']), float(x['weapons']), 'Armes must follow Spéciaux')
                self.assertLess(float(x['weapons']), float(x['armor']))
                self.assertLess(float(x['armor']), float(x['ping']))
                self.assertLess(float(x['team']), float(x['specials']))
                self._assert_tight_columns(tight)
                self.assertLess(float(tight['rows'][1]['perk_w']), 130,
                                'short deck labels must stay compact')
                initial = float(tight['rows'][4]['perk_w'])
                vm.execute("tweak_data.skilltree.specializations[18]={name_id='ky_tab_deck_long'}; "
                           "tab_strings.ky_tab_deck_long='" + long_deck + "'; "
                           "s.session:local_peer()._profile.outfit_string="
                           "tab.outfit('00_12_03_00_00_18_06_00_00_23_06_00_00_16_00-18_9')")
                vm.execute('tab.frame(1.1); tab._tight = tab.layout_probe(tab._wanted)')
                held = vm.globals().tab['_tight']
                self.assertEqual(held['rows'][4]['perk']['text'], long_deck,
                                 'the re-localized deck label must be visible')
                self.assertLessEqual(float(held['rows'][4]['perk']['th']), float(held['rows'][4]['perk_h']) + .5)
                self.assertGreater(float(held['rows'][4]['perk_w']), initial,
                                   'the deck cell must widen for the long label')
                self.assertEqual(float(held['header_w']), float(tight['header_w']))
                self.assertEqual(float(held['root_w']), float(tight['root_w']))
                self.assertEqual(held['rows'][2]['perk']['text'], 'Hacker', 'only the changed deck re-localizes')
                self._assert_tight_columns(held)
                vm.globals().check_board(*CARDS)
                edge(vm, 'release')
                self.assertFalse(vm.eval('observe().found'))

    def _assert_tight_columns(self, tight):
        rows = [tight['rows'][i] for i in range(1, 5)]
        for i, row in enumerate(rows):
            if i:
                self.assertGreaterEqual(float(row['top']), float(rows[i - 1]['top']) + float(rows[i - 1]['h']) - .5,
                                        'painted crew rows must not overlap')
            skills = row['skills']
            self.assertLess(float(skills['cell']), 400, 'the skills column must stay narrow')
            self.assertLessEqual(float(skills['tw']), float(skills['cell']) + .5, 'the skills text must fit')
            if i in (0, 2):
                self.assertEqual(skills['text'], tight['ai'], 'bots must show the AI badge, not a build')
            else:
                self.assertRegex(skills['text'], r'^M:\d\d \d\d \d\d  E:\d\d \d\d \d\d  T:\d\d \d\d \d\d  '
                                                 r'G:\d\d \d\d \d\d  F:\d\d \d\d \d\d$',
                                 'the build must still show all five tree groups')
        self.assertEqual(len({round(float(row['perk_w']), 3) for row in rows}), 1,
                         'the four perk cells must share one width')
        for row in rows:
            self.assertLessEqual(float(row['perk']['tw']), float(row['perk_w']) + .5,
                                 'the deck label must fit its widened cell')
        for cell in ('name', 'skills', 'perk', 'kills', 'specials', 'armor', 'ping'):
            xs = [float(row['cells'][cell]) for row in rows]
            self.assertLessEqual(max(xs) - min(xs), .5, cell + ' columns must line up')

    def test_level_cap_infamy_pool_and_unavailable_estimate_are_distinct(self):
        vm=boot(SIZES[1],game(),True,None,True); prepare(vm)
        vm.execute('xp=managers.experience; xp._global.level=100; xp._global.next_level_data=nil'); edge(vm,'press')
        vm.execute('tab.frame(.016);tab.frame(.016)')
        self.assertIn('Maximum level',text(vm)); self.assertIn('+1,800 XP',text(vm))
        vm.execute('xp._global.rank=1; xp._global.prestige_xp_gained=12000000; tab.frame(1.1)')
        self.assertIn('INFAMY POOL · Level 100',text(vm)); self.assertIn('12,000,000 / 30,000,000 XP',text(vm))
        self.assertNotIn('Maximum level',text(vm))
        vm.execute("xp.get_xp_dissected=function() error('mid-load') end; tab.frame(1.1)")
        self.assertNotIn('+1,800 XP',text(vm)); self.assertIn('12,000,000 / 30,000,000 XP',text(vm))
        vm.execute('xp.get_xp_dissected=function() return 0 end; tab.frame(1.1)')
        self.assertIn('+0 XP',text(vm)); self.assertFalse(any('101' in v for v in text(vm)))

    def test_native_build_revision_qos_and_slot_reuse_while_held(self):
        vm=boot(SIZES[1],game(),True,None,True); prepare(vm)
        vm.execute('''peer=s.session:peer(2); decodes=0; samples=0; projections=0
            local decode, qos, estimate=SkillTreeManager.unpack_from_string,Network.qos,ExperienceManager.get_xp_dissected
            function managers.skilltree:unpack_from_string(raw) decodes=decodes+1;return decode(self,raw) end
            function Network:qos(rpc) samples=samples+1; return qos(self,rpc) end
            function managers.experience:get_xp_dissected(...) projections=projections+1;return estimate(self,...) end''')
        edge(vm,'press'); self.assertIn('Hacker',text(vm)); self.assertIn('74 ms',text(vm))
        vm.execute('peer._rpc.latency=101.2; for i=1,3 do tab.frame(.26); hud:update_stat_screen() end')
        self.assertEqual(vm.execute('return decodes,samples,projections'),(2,1,1))
        vm.execute('tab.frame(.27)'); self.assertIn('101 ms',text(vm)); self.assertNotIn('74 ms',text(vm))
        self.assertEqual(vm.execute('return decodes,samples,projections'),(2,2,1))
        vm.execute("peer._profile.outfit_string=tab.outfit(string.rep('0_',14)..'0-2_9'); tab.frame(.26)")
        zero='M:00 00 00  E:00 00 00  T:00 00 00  G:00 00 00  F:00 00 00'
        self.assertIn(zero,text(vm)); self.assertEqual(text(vm).count('Muscle'),2)
        vm.execute("peer._profile.outfit_string=tab.outfit('0__'..string.rep('0_',13)..'0-21_5'); tab.frame(.26)")
        self.assertNotIn(zero,text(vm)); self.assertIn('Hacker',text(vm))
        vm.execute("peer._profile.outfit_string=tab.outfit(string.rep('0_',14)..'0-999_9'); tab.frame(.26)")
        self.assertIn(zero,text(vm)); self.assertNotIn('Hacker',text(vm))
        vm.execute("new_peer=NetworkPeer:new(2,'New Arrival',0,0,nil);s.session:_register_peer(new_peer);tab.frame(.26)")
        self.assertIn('New Arrival',text(vm)); self.assertNotIn(zero,text(vm)); self.assertNotIn('101 ms',text(vm))
        vm.execute("new_peer._profile={outfit_string=tab.outfit(string.rep('0_',14)..'0-21_1')};new_peer._rpc={latency=30};tab.frame(1.1)")
        self.assertIn('Hacker',text(vm)); self.assertIn('30 ms',text(vm))
        edge(vm,'release'); vm.execute('prior=samples; tab.frame(2); assert(prior==samples); new_peer._rpc.latency=55'); edge(vm,'press')
        self.assertIn('55 ms',text(vm))

    def test_unchanged_outfit_recovers_when_native_build_data_returns(self):
        vm=boot(SIZES[1],game(),True,None,True); prepare(vm)
        vm.execute('''market=managers.blackmarket; managers.blackmarket=nil; tab.deck_text_ready=false
            local native=managers.localization.text
            function managers.localization:text(k,...)
                if k=='menu_st_spec_21' and not tab.deck_text_ready then return 'ERROR: '..k end
                return native(self,k,...)
            end''')
        edge(vm,'press'); self.assertIn('74 ms',text(vm)); self.assertNotIn('Muscle',text(vm))
        vm.execute('managers.blackmarket=market; tab.frame(1.1)')
        self.assertIn('Muscle',text(vm)); self.assertNotIn('Hacker',text(vm))
        self.assertIn('M:21 13 06  E:00 08 00  T:12 00 00  G:00 22 01  F:09 23 00',text(vm))
        vm.execute('tab.deck_text_ready=true; tab.frame(1.1)')
        self.assertIn('Hacker',text(vm)); self.assertIn('74 ms',text(vm))

    def test_later_stock_writer_is_not_shadowed_by_an_old_press(self):
        vm=boot(SIZES[0],game(),True,None,True); prepare(vm)
        edge(vm,'press'); self.assertIn('KILLS',text(vm)); edge(vm,'release')
        vm.execute("local prev=HUDStatsScreen.show; function HUDStatsScreen:show(...) called=(called or 0)+1; return prev(self,...) end")
        edge(vm,'press'); vm.execute('tab.frame(.4)')
        self.assertEqual(vm.eval('called'),1)
        self.assertFalse(vm.eval('observe().found'))

    def test_factory_rebuild_while_held_returns_to_live_stock_instance(self):
        vm=boot(SIZES[0],game(),True,None,True); prepare(vm); edge(vm,'press')
        self.assertIn('KILLS',text(vm))
        vm.execute('prior=hud._hud_statsscreen; hud:_setup_stats_screen(); tab.frame(.4)')
        self.assertFalse(vm.eval('observe().found'))
        vm.execute("local screen=hud._hud_statsscreen; assert(screen~=prior and hud:showing_stats_screen()); "
                   "assert(notice_gui.visible(tab.label(screen._left._panel,'OPEN THE VAULT'))); "
                   "tab.progress=9; tab.frame(.3); assert(notice_gui.visible(tab.label(screen._right._panel,' 9 / 10 ')))")
        edge(vm,'release'); vm.execute('tab.frame(.4)'); edge(vm,'press'); self.assertIn('KILLS',text(vm))

    def test_incomplete_tab_module_keeps_native_input_loot_and_teardown(self):
        chunks = game()
        cases = [('layout', 'return'), ('view', 'return'), ('data', 'return'),
                 ('view', "error('test: view file could not be loaded')"),
                 ('data', 'kyohud.team_tab_data = {}; return')]
        for module, fault in cases:
            with self.subTest(module=module, fault=fault):
                loader = f'''local run = dofile
                    function dofile(path)
                        if path == ModPath .. 'lua/hud/team_tab_{module}.lua' then
                            tab.failed_loads = (tab.failed_loads or 0) + 1; {fault}
                        end
                        run(path)
                    end'''
                vm = boot(SIZES[1], chunks + [('tab/incomplete_module', loader)], True, None, True)
                prepare(vm); edge(vm, 'press'); vm.execute('tab.frame(.4)')
                self.assertFalse(vm.eval('observe().found'))
                count = vm.globals().notice_gui.count
                self.assertEqual(count('OPEN THE VAULT'), 1)
                for card in CARDS:
                    self.assertEqual(count(card), 1)
                vm.execute("tab.bank('gold')")
                self.assertEqual(count('2/2'), 1)
                edge(vm, 'release'); vm.execute('tab.frame(.4)')
                self.assertFalse(vm.eval('hud:showing_stats_screen() or hud._updators._hud_statsscreen ~= nil'))
                vm.execute('hud:destroy()')
                self.assertEqual(vm.eval('tab.failed_loads'), 1)

    def test_stock_fallback_before_and_during_hold_then_reopen(self):
        chunks = game()
        for failure in ('initial fit','during hold','setting disabled','foreign root','foreign Tab writer'):
            with self.subTest(failure=failure):
                vm = boot(SIZES[1],chunks,True,None,True); prepare(vm)
                if failure=='initial fit':
                    vm.execute("managers.music.current_track_string=function() return string.rep('W',2000) end")
                if failure=='foreign root':
                    vm.execute("intruder=s.full.panel:panel({name='kyohud_team_tab'}); intruder:hide()")
                if failure=='foreign Tab writer':
                    vm.execute("local prev=HUDStatsScreen.show; function HUDStatsScreen:show(...) foreign=(foreign or 0)+1; return prev(self,...) end")
                edge(vm,'press')
                if failure in ('during hold','setting disabled'):
                    self.assertIn('KILLS',text(vm))
                    if failure=='during hold':
                        vm.execute("managers.music.current_track_string=function() return string.rep('W',2000) end")
                    else:
                        vm.execute('kyohud.settings.enable_team_tab=false')
                    vm.execute('tab.frame(.3)')
                vm.execute('tab.frame(.4)')
                self.assertEqual(vm.eval('observe().painted'),0)
                self.assertTrue(vm.eval("notice_gui.visible(tab.label(hud._hud_statsscreen._left._panel,'OPEN THE VAULT'))"))
                for card in CARDS:
                    self.assertEqual(vm.globals().notice_gui.count(card),1,card)
                if failure=='foreign Tab writer': self.assertEqual(vm.eval('foreign'),1)
                if failure=='foreign root': self.assertTrue(vm.eval("s.full.panel:child('kyohud_team_tab')==intruder and alive(intruder)"))
                vm.execute("tab.bank('gold'); assert(notice_gui.visible(tab.label(hud._hud_statsscreen._left._panel,'2/2')))")
                edge(vm,'release'); vm.execute('tab.frame(.4)')
                if failure in ('initial fit','during hold','setting disabled'):
                    vm.execute("managers.music.current_track_string=function() return 'The Mark' end; kyohud.settings.enable_team_tab=true")
                    edge(vm,'press'); self.assertIn('2/2',text(vm)); self.assertIn('KILLS',text(vm))

    def test_invisible_board_releases_the_feed_to_the_native_tab(self):
        chunks = game()
        for case in ('transparent parent before press', 'hidden parent during hold', 'transparent board during hold'):
            with self.subTest(case=case):
                vm = boot(SIZES[1],chunks,True,None,True); prepare(vm)
                count = vm.globals().notice_gui.count
                if case == 'transparent parent before press':
                    vm.execute('s.full.panel:set_alpha(0)')
                edge(vm,'press')
                if case != 'transparent parent before press':
                    self.assertTrue(vm.eval('observe().visible')); self.assertEqual(count(CARDS[0]),0)
                    if case == 'hidden parent during hold':
                        vm.execute('s.full.panel:hide()')
                    else:
                        vm.execute("s.full.panel:child('kyohud_team_tab'):set_alpha(0)")
                vm.execute('tab.frame(.016); tab.frame(.4)')
                self.assertFalse(vm.eval('observe().found'))
                self.assertEqual(count('OPEN THE VAULT'),1)
                for card in CARDS:
                    self.assertEqual(count(card),1,card)

    def test_mask(self):
        for size in SIZES:
            for first in ('TAB', 'mask'):
                with self.subTest(size=size, first=first):
                    vm = scene(size); g = vm.globals().tab; buttons = g.mask_buttons
                    buttons(first == 'TAB', first == 'mask', .04)
                    vm.execute('hud:hide(PlayerBase.PLAYER_INFO_HUD_FULLSCREEN)')
                    buttons(True, True, .25); buttons(True, True, .12)
                    self.assertTrue(vm.eval('#tab.mask_sync==1 and tab.mask_sync[1].active and tab.mask_progress>0'))
                    self.assertTrue(vm.eval('observe().visible'), 'missing custom Tab while both keys stay held')
                    self.assertFalse(vm.eval('s.full.panel:visible()')); vm.globals().check_board(*CARDS)
                    g.bank('gold'); buttons(True, False, .14)
                    self.assertTrue(vm.eval('#tab.mask_sync==2 and tab.mask_sync[2].complete==false and #tab.tab_edges==1'))
                    self.assertIn('2/2', text(vm)); vm.globals().check_board(*CARDS)
                    buttons(True, True, .65); buttons(True, True, .45); buttons(True, True, .04)
                    self.assertTrue(vm.eval('tab.mask_awards==1 and #tab.mask_sync==4 and tab.mask_sync[4].complete and managers.player:current_state()=="standard"'))
                    vm.globals().check_board(*CARDS); self.assertFalse(vm.eval('s.full.panel:visible()'))
                    edge(vm, 'release'); self.assertFalse(vm.eval('observe().found or hud:showing_stats_screen() or hud._updators._hud_statsscreen'))
                    self.assertEqual(list(g.tab_edges.values()), [True, False])
                    self.assertEqual(vm.globals().notice_gui.count(CARDS[0]), 1)
                    self.assertEqual(list(g.foreign.values()) + list(vm.globals().s.mod_writes.values()), [])

    def test_workspace_lost(self):
        for failure in ('hud disabled', 'workspace hidden', 'workspace replaced'):
            for point in ('open', 'hold'):
                with self.subTest(failure=failure, point=point):
                    vm = scene(SIZES[0]); press = vm.globals().tab.mask_buttons
                    if point == 'hold':
                        press(True, False, .05); self.assertTrue(vm.eval('observe().visible'))
                    vm.execute({'hud disabled': 'Global.hud_disabled=true; hud._disabled=true',
                                'workspace hidden': 'tab.workspace_visible=false',
                                'workspace replaced': "tab.original_workspace=hud._workspace; hud._workspace={visible=function() return true end,panel=function() return {} end}"}[failure])
                    press(True, False, .4); vm.execute('tab.frame(.4)')
                    self.assertFalse(vm.eval('observe().found'))
                    self.assertEqual(vm.globals().notice_gui.count('OPEN THE VAULT'), 1)
                    press(False, False, .4); self.assertFalse(vm.eval('hud:showing_stats_screen()'))


if __name__ == '__main__':
    unittest.main()
