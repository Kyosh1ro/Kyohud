"""Local player rendering costs and recovery through the runtime update."""
import unittest

from test_hud_revised_e_composition import mounted


WATCH = r'''
    G=P._gauge
    damage=managers.player:player_unit():character_damage()
    assert(P:verify() and RT:_verify_local_backdrop() and G.root:visible())
    assert(G.health_text:text()=='75%' and G.armor_text:text()=='40%')
    local seen={}
    writes, touched, live_checks=0, {}, 0
    for _,d in ipairs(G._expected) do
        local p=d.p
        assert(alive(p) and not seen[p]);seen[p]=true
        for _,k in ipairs({'set_shape','set_visible','set_layer','set_alpha','set_color','set_font_size','set_text'}) do
            local original=p[k]
            if original then
                p[k]=function(self,...)
                    writes=writes+1
                    touched[self]=touched[self] or {}
                    touched[self][k]=(touched[self][k] or 0)+1
                    return original(self,...)
                end
            end
        end
    end
    local live=G.armor_fill.w
    G.armor_fill.w=function(self) live_checks=live_checks+1;return live(self) end
'''


class CounterUpdates(unittest.TestCase):
    def test_blocked_separator_repair_does_not_certify_the_wrong_tint(self):
        lua = mounted()
        lua.execute(r'''
            local p=W._separator
            assert(W:verify() and p:visible())
            local setter=p.set_color
            p:set_color(Color(0,0,0));p:set_alpha(.12)
            p.set_color=function() end
            RT:update(managers.hud,2,.1)
            assert(not W:verify() and not W._root:visible() and not RT._local_backdrop_verified)
            p.set_color=setter
            RT:update(managers.hud,3,.1)
            assert(W:verify() and W._separator==p and p:color().r==1 and p:alpha()==.12)
            assert(RT:_verify_local_backdrop())
        ''')

    def test_one_digit_change_leaves_other_values_and_badge_untouched(self):
        lua = mounted()
        lua.execute(r'''
            local c=W._cards[2]
            assert(W:verify() and c._ammo_text:text()=='025' and c._reserve_text:text()=='095')
            local writes,unrelated=0,0
            for _,p in ipairs({c._ammo_text,c._reserve_text,c._mode_text}) do
                for _,k in ipairs({'set_text','set_font_size'}) do
                    local setter=p[k]
                    p[k]=function(obj,...)
                        if obj~=c._ammo_text or k~='set_text' then unrelated=unrelated+1 end
                        writes=writes+1;return setter(obj,...)
                    end
                end
            end
            b2:_native_set_ammo(30,24,119,150)
            RT:update(managers.hud,2,.1)
            assert(W:verify() and c._ammo_text:text()=='024' and c._reserve_text:text()=='095')
            assert(unrelated==0 and writes==1,'unrelated writes: '..unrelated..', total: '..writes)
            local x,reads=c._ammo_text.x,0
            c._ammo_text.x=function(p) reads=reads+1;return x(p) end
            assert(W:verify() and reads==1,'duplicate geometry reads: '..reads)
            c._ammo_text.x=function() return 0/0 end
            assert(not W:verify());c._ammo_text.x=x
            assert(W:verify())
        ''')

    def test_idle_counters_keep_live_readback_without_repainting_or_measuring_twice(self):
        lua = mounted()
        lua.execute(r'''
            local small,large=W._cards[1],W._cards[2]
            assert(W:verify() and large._ammo_text:text()=='025' and small._reserve_text:text()=='026')
            local writes,checks,budgets=0,0,0
            local function observe(p)
                for _,k in ipairs({'set_visible','set_shape','set_color','set_alpha','set_font_size','set_text'}) do
                    local setter=p[k]
                    p[k]=function(...) writes=writes+1;return setter(...) end
                end
            end
            observe(W._separator);observe(W._root)
            for _,card in ipairs(W._cards) do
                local width=card.preferred_width
                card.preferred_width=function(...) budgets=budgets+1;return width(...) end
                observe(card._root)
                for _,p in pairs(card._root:children()) do observe(p) end
                local measure=card._ammo_text.text_rect
                card._ammo_text.text_rect=function(...) checks=checks+1;return measure(...) end
            end
            local layout=large:_compact_shapes()
            for i=1,10 do
                RT:update(managers.hud,1+i*.06,.06)
                assert(W._update_ran_now and W._verify_ok_now and RT._local_backdrop_verified)
                RT:update(managers.hud,1+i*.06+.01,.01)
                assert(not W._update_ran_now)
            end
            assert(checks>=20, 'lost counter readback')
            assert(writes==0 and budgets<=20,'idle writes: '..writes..', width requests: '..budgets)
            assert(layout==large:_compact_shapes())
            large._mode_bg:set_color(Color(1,0,0));small._ammo_text:set_alpha(0)
            W._separator:set_color(Color(0,0,0));small._name_text:set_visible(true)
            assert(not W:verify())
            RT:update(managers.hud,2,.1)
            assert(W:verify() and not small._name_text:visible() and small._ammo_text:alpha()==.7)
            assert(W._separator:alpha()==.12 and W._separator:color().r==1)
            inventory:_native_set_equipped(1);b1:_native_set_ammo(8,3,29,40)
            RT:update(managers.hud,3,.1)
            assert(W:verify() and W._cards[1]==small and small._ammo_text:text()=='003')
            assert(small._ammo_text:font_size()==42 and small._mode_text:visible())
            assert(large._ammo_text:alpha()==.7 and not large._mode_bg:visible())
            assert(layout~=large:_compact_shapes())
            writes=0
            RT:update(managers.hud,4,.1)
            assert(writes==0 and W:verify())
        ''')


class EquipmentUpdates(unittest.TestCase):
    def test_active_recharge_only_moves_the_overlay_and_repairs_drift(self):
        from test_hud_equipment_recharge_vertical import _presentation_with_vertical_fixture, RUNTIME_SETUP
        lua = _presentation_with_vertical_fixture()
        lua.execute(RUNTIME_SETUP + r'''
            _game_clock:set_time(1000)
            RT:update(managers.hud,2,.06)
            assert(E:verify() and row._progress>0 and row._icon:visible())
            local before,writes=row._progress,0
            local shapes=row:_cell_shapes(row._icon_descriptor)
            for _,p in ipairs({row._cell_bg,row._icon,row._reveal_bg,row._reveal_cut,row._label,row._value}) do
                for _,k in ipairs({'set_visible','set_layer','set_color','set_alpha','set_image','set_align'}) do
                    local setter=p[k]
                    p[k]=function(...) writes=writes+1;return setter(...) end
                end
            end
            _game_clock:set_time(1001)
            RT:update(managers.hud,2.1,.1)
            assert(E._update_ran_now and E:verify() and row._progress>before and row._recharge_reveal==reveal)
            assert(writes==0,'static writes during recharge: '..writes)
            assert(row:_cell_shapes(row._icon_descriptor)==shapes,'progress rebuilt static layout')
            row._reveal_bg:set_alpha(0)
            assert(not E:verify())
            RT:update(managers.hud,2.2,.1)
            assert(E:verify() and row._reveal_bg:alpha()==.4 and row._recharge_reveal==reveal)
        ''')

    def test_idle_equipment_keeps_live_checks_but_no_writes(self):
        from test_hud_player_join_dds import mounted_join
        for fault in ('missing', ''):
            with self.subTest(cell_fault=fault):
                lua = mounted_join('idstring', fault)
                lua.execute(r'''
                    tweak_data.equipments={doctor_bag={icon='bag'}}
                    tweak_data.hud_icons={get_icon_data=function(_,id) return id,{0,0,48,48} end}
                    E._icon_cache=nil
                    RT:update(managers.hud,2,.1)
                    local row=E._rows[1]
                    local bg,icon=row._cell_bg,row._icon
                    assert(E:verify() and icon:visible() and icon._texture=='bag')
                    local changes,checks=0,0
                    local function observe(p)
                        for _,k in ipairs({'set_visible','set_layer','set_shape','set_color','set_alpha',
                                           'set_text','set_font_size','set_align','set_image'}) do
                            local f=p[k]
                            p[k]=function(...) changes=changes+1;return f(...) end
                        end
                    end
                    observe(E._root)
                    for _,r in ipairs(E._rows) do
                        observe(r._root)
                        for _,p in pairs(r._root:children()) do observe(p) end
                    end
                    local old=bg.alpha
                    bg.alpha=function(...) checks=checks+1;return old(...) end
                    for i=1,10 do
                        RT:update(managers.hud,2+i*.06,.06)
                        assert(E._update_ran_now and E._verify_ok_now and RT._local_backdrop_verified)
                    end
                    assert(changes==0,'idle equipment writes: '..changes)
                    assert(checks>=20)
                    icon:set_image('replaced');bg:set_alpha(0);row._value:set_text('wrong')
                    assert(not E:verify())
                    RT:update(managers.hud,3,.1)
                    assert(E:verify() and row._cell_bg==bg and row._icon==icon and bg:alpha()==.72)
                    assert(icon._texture=='bag' and row._value:text()=='2')
                    managers.player:_native_set_equipment('doctor_bag',{1})
                    RT:update(managers.hud,4,.1)
                    assert(E:verify() and row._value:text()=='1' and row._cell_bg==bg)
                ''')


class GaugeUpdates(unittest.TestCase):
    def test_idle_player_text_is_not_refitted_and_drift_still_repairs(self):
        lua = mounted()
        lua.execute(r'''
            local downs, label, condition = P._downs_text,P._downs_label,P._condition_text
            local count, state = downs:text(),condition:text()
            local changes=0
            for _,p in ipairs({downs,label,condition}) do
                for _,k in ipairs({'set_shape','set_text','set_font_size'}) do
                    local setter=p[k]
                    p[k]=function(...) changes=changes+1;return setter(...) end
                end
            end
            RT:update(managers.hud,2,.1)
            assert(P._update_ran_now and P:verify())
            assert(changes==0,'unchanged player text writes: '..changes)
            downs:set_text('broken');condition:set_text('bad')
            assert(not P:verify())
            RT:update(managers.hud,3,.1)
            assert(P:verify() and downs:text()==count and condition:text()==state)
            local actor=kyohud.hud.actors
            local get=actor.get_actor
            actor.get_actor=function(...)
                local s=get(...);s.downs=5;s.condition_text='NEW';s.condition_icon='changed';return s
            end
            RT:update(managers.hud,4,.1)
            assert(P:verify() and downs:text()=='5' and condition:text()=='NEW')
            changes=0
            RT:update(managers.hud,5,.1)
            assert(P:verify() and changes==0)
        ''')

    def test_fault_during_delta_never_certifies_the_failed_frame(self):
        lua = mounted()
        lua.execute(WATCH)
        lua.execute(r'''
            local set=G.armor_fill.set_shape
            G.armor_fill.set_shape=function() end
            damage._armor=15
            RT:update(managers.hud,2,.1)
            assert(not P._verify_ok_now and not P:verify() and not P._root:visible())
            assert(not RT._local_backdrop_verified)
            G.armor_fill.set_shape=set
            RT:update(managers.hud,3,.1)
            assert(P._gauge==G and P:verify() and G.armor_text:text()=='30%')
            assert(math.abs(G.armor_fill:w()-.3*G._armor_bg:w())<.01)
            local old=G.armor_text.text_rect
            G.armor_text.text_rect=function() error('font not available') end
            RT:update(managers.hud,4,.1)
            assert(not P:verify() and not P._root:visible())
            G.armor_text.text_rect=old
            RT:update(managers.hud,5,.1)
            assert(P:verify() and G==P._gauge and RT:_verify_local_backdrop())
            writes=0
            RT:update(managers.hud,6,.1)
            assert(writes==0 and P:verify())
        ''')

    def test_idle_updates_keep_live_checks_without_rewriting_the_gauge(self):
        lua = mounted()
        lua.execute(WATCH)
        lua.execute(r'''
            for i=1,12 do
                RT:update(managers.hud,1+i*.06,.06)
                assert(P._update_ran_now and P._verify_ok_now and RT._local_backdrop_verified)
                RT:update(managers.hud,1+i*.06+.01,.01)
                assert(not P._update_ran_now)
            end
            assert(live_checks>=24, 'missing full pre/post checks')
            assert(writes==0, 'idle gauge writes: '..writes)
            assert(G==P._gauge and P:verify())
        ''')

    def test_armor_only_changes_its_fill_and_text_then_settles(self):
        lua = mounted()
        lua.execute(WATCH)
        lua.execute(r'''
            damage._armor=15
            RT:update(managers.hud,2,.1)
            assert(G.armor_text:text()=='30%' and P:verify())
            assert(math.abs(G.armor_fill:w()-.30*G._armor_bg:w())<.01)
            for p in pairs(touched) do
                assert(p==G.armor_fill or p==G._armor_fill_poly or p==G.armor_text,'unrelated write: '..p:name())
            end
            assert(touched[G.armor_fill].set_shape==1 and not touched[G.armor_fill].set_color)
            assert(touched[G.armor_text].set_text and not touched[G.armor_text].set_shape)
            writes=0
            RT:update(managers.hud,3,.1)
            assert(writes==0 and P:verify())
        ''')
