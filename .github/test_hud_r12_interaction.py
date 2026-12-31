"""A completed hold is not a successful repair or a successful pager."""
import unittest
from test_hud_exclusive_interaction_bar import MASK_READY, ROOT, boot, contents


def icon_scene():
    vm=boot()
    for path in ('lua/hud/equipment.lua','lua/hud/components/crew_card.lua'):
        vm.execute(contents(path),name='@'+path)
    vm.execute("""
        reads,queries=0,0
        function Idstring(s) return s end
        DB={has=function(_,kind,path) queries=queries+1;return kind=='texture' and path=='atlas' end}
        local icons={}
        for i,k in ipairs({'equipment_drill','pd2_generic_interact','pd2_mask_1','pd2_car','equipment_sentry'}) do
            icons[k]={texture='atlas',texture_rect={32*i,0,32,32}}
        end
        function icons:get_icon_data(id)
            reads=reads+1;return self[id].texture,self[id].texture_rect
        end
        tweak_data.hud_icons=icons
        tweak_data.interaction={drill_jammed={icon='equipment_drill'}}
        tweak_data.equipments={sentry_gun={icon='equipment_sentry'}}
        function symbol(id)
            local p=assert(bar():child('icon'),'missing '..id)
            assert(showing() and p:visible() and p:alpha()==1 and p:texture_name()=='atlas')
            assert(p._texture_rect[1]==icons[id].texture_rect[1],id..' wrong crop')
            return p
        end
    """)
    return vm


class HoldIcon(unittest.TestCase):
    def test_atlas_aspect_and_padding_survive_action_changes(self):
        icon_scene().execute("""
            tweak_data.hud_icons.equipment_drill.texture_rect={32,0,64,32}
            tweak_data.hud_icons.pd2_generic_interact.texture_rect={64,0,32,64}
            manager:show_interaction_bar(0,8)
            local p=symbol('equipment_drill')
            assert(p:x()==8 and p:w()==16 and p:h()==8 and p:center_y()==bar():h()/2)
            assert(bar():child('track'):x()-p:x()-p:w()==8)
            manager:hide_interaction_bar(false); params.tweak_data='unknown'; ext.tweak_data='unknown'
            manager:show_interaction_bar(0,8)
            assert(symbol('pd2_generic_interact')==p and p:w()==8 and p:h()==16)
            assert(p:x()+p:w()/2==16 and p:y()==3)
        """)

    def test_native_atlases_are_resolved_at_open_not_from_prompt_or_pager_reward(self):
        vm=icon_scene()
        vm.globals().ModPath=ROOT.as_posix()+'/'
        vm.execute(contents('lua/core.lua'),name='@lua/core.lua')
        vm.execute('''
            local i=tweak_data.interaction
            i.custom={action_text_id='hud_action_picking_lock',icon='equipment_drill'}
            tweak_data.skilltree={skills={second_chances={icon_xy={2,5}}}}
            tweak_data.preplanning={gui={type_icons_path='native-clock'},get_type_texture_rect=function(_,id)
                assert(id==15);return {11,12,48,48} end}
            local unavailable=true
            function DB:has(_,path)
                queries=queries+1
                return not (unavailable and path=='guis/textures/pd2/specialization/icons_atlas')
            end
            function kyohud:GetPagerIconDescriptor() error('reward is not action art') end
            local function change(id,x,y,side)
                manager:hide_interaction_bar(false);params.tweak_data=id;ext.tweak_data=id
                manager:show_interaction_bar(0,8)
                local p=assert(bar():child('icon'))
                local r=p._texture_rect
                assert(p:visible() and r[1]==x and r[2]==y and r[3]==side and r[4]==side,id)
                local q=queries
                for j=1,20 do manager:set_interaction_bar_width(j/4,8) end
                assert(queries==q and starts==0)
                return p
            end
            local icon=change('custom',160,400,80)
            assert(change('unknown',11,12,48)==icon and icon:texture_name()=='native-clock')
            assert(change('corpse_alarm_pager',11,12,48)==icon)
            unavailable=false
            assert(change('corpse_alarm_pager',64,256,64)==icon)
            local q=queries
            assert(change('custom',160,400,80)==icon and change('unknown',11,12,48)==icon and queries==q)
        ''')

    def test_hidden_icon_repairs_once_on_show_and_recovers_after_a_refused_resize(self):
        icon_scene().execute("""
            manager:show_interaction_bar(0,8)
            local b,p=bar(),symbol('equipment_drill')
            manager:hide_interaction_bar(false)
            local alloc,shape,writes,refuse=_alloc_count(),p.set_shape,0,false
            function p:set_shape(...)
                assert(not b:visible(),'icon repair during a live hold')
                writes=writes+1
                if not refuse then return shape(self,...) end
            end
            local function reopen()
                manager:show_interaction_bar(0,8)
                assert(showing() and bar()==b and b:child('icon')==p and starts==0)
                manager:set_interaction_bar_width(4,8)
                assert(b:child('fill'):w()==b:child('track'):w()/2)
            end
            shape(p,0,0,1,1);reopen()
            assert(p:visible() and p:x()==8 and p:y()==3 and p:w()==16 and p:h()==16,'lost icon after drift')
            assert(writes==1 and symbol('equipment_drill')==p)
            manager:hide_interaction_bar(false);reopen();assert(writes==1)
            manager:hide_interaction_bar(false);shape(p,7,2,32,32);refuse=true;reopen()
            assert(writes==2 and not p:visible(),'do not display an unrepaired icon')
            manager:hide_interaction_bar(false);refuse=false;reopen()
            assert(writes==3 and symbol('equipment_drill')==p and p:x()==8)
            assert(_alloc_count()==alloc and reads==1 and queries==1)
        """)

    def test_hidden_track_drift_is_repaired_on_reopen_or_yields_to_stock(self):
        icon_scene().execute("""
            manager:show_interaction_bar(0,8)
            local b,p=bar(),symbol('equipment_drill')
            local track=b:child('track');local w=track:w()
            manager:hide_interaction_bar(false);track:set_shape(0,0,1,1)
            manager:show_interaction_bar(0,8)
            assert(showing() and bar()==b and symbol('equipment_drill')==p and starts==0)
            assert(track:x()==32 and track:w()==w and track:h()==4)
            manager:hide_interaction_bar(false);track:set_shape(0,0,1,1)
            function track:set_shape() end
            manager:show_interaction_bar(0,8)
            assert(not showing() and starts==1 and native._interact_circle and prompt:visible())
        """)

    def test_idle_widths_and_identical_reopens_do_not_rebuild_or_refit(self):
        icon_scene().execute("""
            manager:show_interaction_bar(0,8)
            local b,p=bar(),symbol('equipment_drill')
            local allocations,images,layouts=_alloc_count(),0,0
            local image=p.set_image
            function p:set_image(...) images=images+1;return image(self,...) end
            for _,part in ipairs({b,b:child('bg'),b:child('track'),b:child('seconds')}) do
                local shape=part.set_shape
                function part:set_shape(...) layouts=layouts+1;return shape(self,...) end
            end
            for i=1,1000 do manager:set_interaction_bar_width(i*.004,8) end
            assert(b:child('fill'):w()==b:child('track'):w()/2 and b:child('seconds'):text()=='4,0 s')
            manager:hide_interaction_bar(false)
            for i=1,128 do
                manager:show_interaction_bar(0,8);assert(symbol('equipment_drill')==p)
                manager:hide_interaction_bar(false)
            end
            assert(reads==1 and queries==1 and images==0 and _alloc_count()==allocations)
            assert(layouts==0,layouts..' redundant static shape writes')
            params.timer=300;manager:show_interaction_bar(0,300)
            assert(symbol('equipment_drill')==p and b:child('seconds'):w()==76)
            params.timer=8;manager:set_interaction_bar_width(4,8)
            assert(showing() and b:child('seconds'):w()==64 and b:child('fill'):w()==b:child('track'):w()/2)
        """)

    def test_unknown_actions_and_unavailable_textures_never_replay_the_last_icon(self):
        icon_scene().execute("""
            local function change(id)
                manager:hide_interaction_bar(false);params.tweak_data=id;ext.tweak_data=id
                manager:show_interact({text='PAGER [G]'})
                manager:show_interaction_bar(0,8);manager:set_interaction_bar_width(2,8)
                assert(showing() and starts==0 and prompt:visible() and prompt:text()=='PAGER [G]')
                assert(bar():child('fill'):w()==bar():child('track'):w()/4)
            end
            manager:show_interaction_bar(0,8);local p=symbol('equipment_drill')
            for i=1,64 do change('mod_drill_'..i);assert(symbol('pd2_generic_interact')==p) end
            assert(reads==2 and queries==2)
            tweak_data.hud_icons.invalid={texture='unavailable',texture_rect={8,0,32,32}}
            tweak_data.interaction.invalid={icon='invalid'};change('invalid')
            assert(symbol('pd2_generic_interact')==p)
            local db=DB;DB=nil;change('drill_jammed');assert(not p:visible())
            DB=db;change('drill_jammed');assert(symbol('equipment_drill')==p)
            local image=p.set_image
            function p:texture_rect() return unpack(self._texture_rect) end
            function p:set_image() end
            change('unbound');assert(not p:visible())
            p.set_image=image;change('unbound');assert(symbol('pd2_generic_interact')==p)
            function p:set_image() error('bitmap refused') end
            change('drill_jammed');assert(not p:visible())
            p.set_image=image;change('drill_jammed');assert(symbol('equipment_drill')==p)
        """)

    def test_mask_exit_and_deployment_take_their_own_crop_before_the_prompt(self):
        icon_scene().execute(MASK_READY+"""
            local function timer(id)
                mask_prompt:set_visible(false);manager:show_progress_timer_bar(0,1.5)
                local p=symbol(id)
                mask_prompt:set_text('TIMER');mask_prompt:set_visible(true)
                manager:set_progress_timer_bar_width(.75,1.5)
                assert(symbol(id)==p and not progress._interact_circle and starts==0)
                manager:hide_progress_timer_bar(false);assert(not showing())
                return p
            end
            local p=timer('pd2_mask_1')
            state._start_standard_expire_t=nil;mode='driving';PlayerDriving={EXIT_VEHICLE_TIMER=1.5}
            state._exit_vehicle_expire_t=43;assert(timer('pd2_car')==p)
            state._exit_vehicle_expire_t=nil;mode='carry';state._use_item_expire_t=53
            function managers.player:selected_equipment_deploy_timer() return 1.5 end
            function managers.player:selected_equipment_id() return 'sentry_gun' end
            assert(timer('equipment_sentry')==p)
            function managers.player:selected_equipment_id() return 'unknown' end
            assert(timer('pd2_generic_interact')==p)
        """)


class EndOfHold(unittest.TestCase):
    def test_completion_has_no_success_claim_and_cancellation_has_no_trace(self):
        for complete in ('nil','false','true'):
            with self.subTest(complete=complete):
                lua=boot()
                lua.execute('done='+complete+"""
                    manager:show_interaction_bar(0,8); manager:set_interaction_bar_width(8,8)
                    assert(showing()); local track=bar():child('track')
                    local x,y=bar():x()+track:x(),bar():y()+track:y()
                    state._interact_expire_t=nil; state._interact_params=nil
                    manager:hide_interaction_bar(done)
                    assert(not showing() and starts==0 and flashes==0 and not native._interact_circle)
                    local line=foundation:child('kyohud_hold_end')
                    if done~=true then assert(not line or not line:visible()); return end
                    assert(line and line:visible() and line:alpha()==1,'no completion cue')
                    assert(line:parent()==foundation and foundation:visible() and foundation:alpha()>0)
                    assert(line:x()==x and line:y()==y and line:w()==track:w() and line:h()==track:h())
                    assert(line:color().b>line:color().g and line:color().g>line:color().r and not next(line:children()))
                    rt:update(manager,1,.01); rt:update(manager,1.29,.29)
                    assert(line:visible() and math.abs(line:alpha()-.5)<.001 and line:w()==track:w())
                    rt:update(manager,1.3,0); assert(math.abs(line:alpha()-.5)<.001)
                    rt:update(manager,1.6,.31); assert(not line:visible())
                    assert(flashes==0 and starts==0 and prompt:visible() and prompt:text()==utf8.to_upper(label))
                """)

    def test_successor_disable_and_native_handoff(self):
        boot().execute("""
            function finish()
                manager:show_interaction_bar(0,8); assert(showing()); manager:hide_interaction_bar(true)
                local f=assert(foundation:child('kyohud_hold_end')); assert(f:visible()); return f
            end
            local f=finish(); manager:show_interaction_bar(0,8); assert(showing() and not f:visible())
            manager:hide_interaction_bar(false); assert(not f:visible())
            assert(finish()==f); kyohud.settings.enable_interaction_bar=false; rt:refresh_settings(manager)
            assert(not f:visible()); manager:show_interaction_bar(0,8); manager:hide_interaction_bar(true)
            assert(not f:visible() and starts==1 and flashes==1)
            kyohud.settings.enable_interaction_bar=true
            foundation:remove(f); local other=foundation:rect({name='kyohud_hold_end',w=1,h=2}); other:set_alpha(.12)
            manager:show_interaction_bar(0,8); manager:hide_interaction_bar(true); rt:update(manager,1,.1)
            assert(other:alpha()==.12 and other:visible() and starts==1 and flashes==1)
        """)
