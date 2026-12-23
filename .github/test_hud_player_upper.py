"""Local player upper band, through the actual HUD runtime."""
import unittest

from test_hud_revised_e_composition import mounted


class PlayerUpperTests(unittest.TestCase):
    def test_joined_gear_uses_one_muted_tint_for_atlas_and_wide_cells(self):
        from test_hud_player_join_dds import mounted_join
        lua = mounted_join('idstring', '')
        lua.execute(r'''
            local tile,wide=E._rows[1],E._rows[2]
            local bg=tile._cell_bg
            assert(bg._kind=='bitmap' and wide._cell_left_cut:visible())
            local function check(joined)
                assert(E:verify())
                for _,p in ipairs({bg,wide._cell_bg,wide._cell_cut,wide._cell_left_cut}) do
                    local c=p:color()
                    if joined then
                        assert(c.r<c.g and c.g<c.b and c.b<.5,'muted gear tint')
                    else
                        assert(math.abs(c.r-18/255)<.001 and math.abs(c.g-26/255)<.001
                            and math.abs(c.b-34/255)<.001 and math.abs(p:alpha()-.91)<.001,'standalone contrast')
                    end
                end
                assert(tile._value:color().r==1 and tile._value:color().b==1)
            end
            check(true)
            bg:set_color(Color(1,1,1))
            assert(not E:verify())
            RT:update(managers.hud,2,.1)
            check(true)
            for i=1,2 do
                kyohud.settings.enable_weapons=i==2
                RT:refresh_settings(managers.hud)
                RT:update(managers.hud,2+i,.1)
                assert(tile._cell_bg==bg)
                check(i==2)
            end
        ''')

    def test_long_clip_and_reserve_keep_the_join_and_all_digits(self):
        for scale in (.95, 1, 1.05):
            with self.subTest(scale=scale):
                lua = mounted()
                lua.globals().scale = scale
                lua.execute(r'''
                    kyohud.settings.hud_scale=scale
                    RT:refresh_settings(managers.hud)
                    RT:update(managers.hud,2,.1)
                    local x=E._root:x()
                    local card=W._cards[2]
                    local clip,res=card._ammo_text,card._reserve_text
                    local regular=clip:font_size()
                    local function check(t,capacity,current,total,maximum)
                        b2:_native_set_ammo(capacity,current,total,maximum)
                        RT:update(managers.hud,t,.1)
                        assert(W._root:visible() and W:verify() and RT:_verify_local_backdrop(),'lost long counters')
                        assert(clip:visible() and res:visible() and card._mode_bg:visible())
                        assert(clip:text()==string.format('%03d',current) and res:text()==string.format('%03d',total-current))
                        assert(clip:x()+clip:w()<res:x() and res:x()+res:w()<=card._root:w()+.05)
                        assert(clip:font_size()>res:font_size() and E._root:x()==x)
                        assert(E._rows[2]._value:text()=='3|2' and P:verify())
                    end
                    check(3,300,300,1500,2000)
                    local fitted=clip:font_size()
                    check(4,300,99,1299,2000)
                    assert(math.abs(clip:font_size()-fitted)<.05,'size changed while firing')
                    check(5,1000,1000,2000,2000)
                    inventory:_native_set_equipped(1)
                    RT:update(managers.hud,6,.1)
                    assert(W:verify() and RT:_verify_local_backdrop() and clip:text()=='1000')
                    inventory:_native_set_equipped(2)
                    check(7,30,25,120,150)
                    assert(math.abs(clip:font_size()-regular)<.05)
                ''')

    def test_idle_and_throttled_ticks_do_not_repaint_selection(self):
        mounted().execute(r'''
            tweak_data.equipments={doctor_bag={icon='doc'},trip_mine={icon='mine'}}
            tweak_data.hud_icons={get_icon_data=function() return 'atlas',{0,0,32,32} end}
            RT:update(managers.hud,2,.1)
            local writes=0
            for _,p in ipairs({E._rows[1]._icon,E._rows[2]._icon,P._downs_icon,P._downs_text}) do
                assert(p:visible())
                for _,key in ipairs({'set_color','set_shape','set_visible'}) do
                    local setter=p[key]
                    p[key]=function(...) writes=writes+1;return setter(...) end
                end
            end
            for i=1,10 do
                RT:update(managers.hud,2+i*.1,.09)
                RT:update(managers.hud,2+i*.1+.01,.01)
                assert(RT:_verify_local_backdrop())
            end
            assert(writes==0,'idle writes: '..writes)
            managers.player._equipment.selected_index=2
            RT:update(managers.hud,4,.1)
            assert(writes>0 and E._rows[2]._icon:color().g==.8)
        ''')

    def test_ammo_alignment_and_common_equipment_baseline(self):
        mounted().execute(r'''
            tweak_data.equipments={doctor_bag={icon='doc'},trip_mine={icon='mine'}}
            tweak_data.hud_icons={get_icon_data=function(_,id)
                return 'atlas',{0,0,32,id=='doc' and 16 or 32}
            end}
            for i=1,2 do
                inventory:_native_set_equipped(i)
                RT:update(managers.hud,i+2,.1)
                assert(RT:_verify_local_backdrop() and W:verify() and E:verify())
                local c=W._cards[i]
                local a,r,b=c._ammo_text,c._reserve_text,c._mode_bg
                assert(b:visible() and a:x()+a:w()<r:x())
                if b:y()+b:h()<=a:y() then
                    assert(math.abs(2*b:x()+b:w()-c._root:w())<.05,'centered selector')
                else
                    assert(math.abs(r:x()+r:w()-b:x()-b:w())<.05,'right rail')
                end
                assert(b:y()+b:h()<r:y() and a:font_size()>r:font_size())
                for j=1,2 do
                    local row=E._rows[j]
                    local y=E._root:y()+row._root:y()-P._root:y()
                    assert(math.abs(y+row._value:y()+row._value:h()/2-P._downs_text:y()-P._downs_text:h()/2)<.05,'values')
                    assert(math.abs(y+row._icon:y()+row._icon:h()/2-P._downs_icon:y()-P._downs_icon:h()/2)<.05,'icons')
                end
            end
        ''')

    def test_downs_follow_gear_without_a_duplicate_or_a_late_resize(self):
        mounted().execute(r'''
            local heart, count=P._downs_icon,P._downs_text
            local function check(t)
                RT:update(managers.hud,t,.1)
                assert(P:verify() and E:verify() and W:verify() and RT:_verify_local_backdrop())
                assert(P._downs_icon==heart and P._downs_text==count and count:visible() and heart:visible())
                local right=E._root:x()+E._root:w()
                assert(P._root:x()+count:x()>right and P._root:x()+heart:x()>right,'last column')
                assert(heart:y()+heart:h()<count:y() and count:y()+count:h()<P._gauge.root:y())
                assert(math.abs(heart:x()+heart:w()/2-count:x()-count:w()/2)<.05)
                assert(not P._downs_label:visible() and P._downs_bg:visible())
            end
            check(2)
            local left=E._root:x()
            managers.player:_native_set_equipment('doctor_bag',{100})
            check(3)
            assert(E._root:x()<left and E._rows[1]._value:text()=='100')
            managers.player:_native_remove_equipment('trip_mine')
            check(4)
            assert(E._root:x()>left)
            for i,key in ipairs({'enable_weapons','enable_equipment'}) do
                kyohud.settings[key]=false
                RT:refresh_settings(managers.hud)
                assert(P:verify() and count:x()<P._gauge.root:x())
                kyohud.settings[key]=true
                RT:refresh_settings(managers.hud)
                check(4+i)
            end
        ''')

    def test_only_highlight_a_real_deployable_choice(self):
        mounted().execute(r'''
            tweak_data.equipments={doctor_bag={icon='doc'},trip_mine={icon='mine'}}
            tweak_data.hud_icons={get_icon_data=function() return 'atlas',{0,0,32,32} end}
            local pm=managers.player
            local function check(t, selected, yellow, count)
                pm._equipment.selected_index=selected
                RT:update(managers.hud,t,.1)
                assert(RT:_verify_local_backdrop())
                for i=1,count do
                    local row=E._rows[i]
                    assert(row._root:visible() and row._icon:visible())
                    local c=row._icon:color()
                    assert(c.r==1 and c.g==(i==yellow and .8 or 1)
                        and c.b==(i==yellow and .3 or 1), 'tint at '..t..' slot '..i)
                    assert(row._value:color().b==1)
                end
            end
            check(2,1,1,2)
            check(3,2,2,2)
            pm:_native_set_equipment('trip_mine',{0,0})
            check(4,1,nil,2)
            pm:_native_set_equipment('trip_mine',{0,1})
            check(5,1,1,2)
            pm:_native_remove_equipment('trip_mine')
            check(6,1,nil,1)
            assert(E:get_snapshot().selected_effective=='doctor_bag')
        ''')
