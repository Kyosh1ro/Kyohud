"""Local phase sources, the status tile and existing native handoff."""
import json
from pathlib import Path
import unittest

from test_hud_revised_e_composition import mounted


SETUP = """
k=kyohud; A=k.hud.actors; m=managers.hud; i=HUDManager.PLAYER_PANEL
p=managers.player; unit=p:player_unit(); damage=unit:character_damage()
function p:current_state() return self.state or 'standard' end
entry=m._teammate_panels[i]; entry._main_player=true; entry._id=i
entry._panel=panel_double:panel({name='stock_local'})
function damage:get_revives() return 4 end
crops={mugshot_downed=32,mugshot_cuffed=64,mugshot_electrified=96,mugshot_swansong=128,mugshot_in_custody=160}
tweak_data.hud_icons={get_icon_data=function(_,k) return 'status',{crops[k] or 0,4,32,32} end}
DB={has=function() return true end}; Idstring=function(x) return x end
native=entry._panel:bitmap({name='condition_icon',texture='status'}); native:set_visible(false); native:set_alpha(.72)
entry._condition_icon=native
function managers.localization:text(k) return words[k] or k end
function publish(kind,caption)
    native:set_visible(kind~='normal')
    if kind~='normal' then native:set_image('status',crops['mugshot_'..kind] or 0,4,32,32) end
    local count=0
    for _,hook in ipairs(Hooks._all) do
        if hook.method=='set_teammate_condition' then
            hook.fn(m,i,'mugshot_'..kind,caption);count=count+1
        end
    end
    assert(count>0)
end
now=1
function tick() now=now+.06;RT:update(m,now,.06) end
function ink(item)
    local o=item
    while o~=panel_double do
        assert(o and alive(o) and o:visible() and o:alpha()>0 and o:w()>0 and o:h()>0,'not visible')
        o=o:parent()
    end
end
function tile(kind,value)
    assert(P:verify(),'certification');local t,c,b=P._condition_text,P._downs_icon,P._downs_bg
    assert(t:text()=='' and not P._root:child('kyohud_down_plate'),'no duplicate caption')
    ink(c);ink(b);ink(P._downs_text)
    local n=P._downs_text;local _,_,width,height=n:text_rect()
    assert(n:text()==value,n:text()..' expected '..value)
    assert(width<=n:w()+.5 and height<=n:h()+.5 and b:h()>b:w() and c:y()+c:h()<n:y())
    assert(c:parent()==P._root and b:parent()==P._root)
    assert(c:layer()>b:layer() and P._downs_text:layer()>b:layer())
    for _,o in ipairs({c,P._downs_text}) do
        assert(o:x()>=b:x()-.01 and o:y()>=b:y()-.01 and o:x()+o:w()<=b:x()+b:w()+.01 and o:y()+o:h()<=b:y()+b:h()+.01)
    end
    if kind=='normal' then
        assert(c:texture_name()=='guis/dlcs/chico/textures/pd2/specialization/icons_atlas' and c._texture_rect[1]==64)
    else
        local ink=c:color();assert(ink.r==b:color().r and ink.g==b:color().g and ink.b==b:color().b)
        assert(c:texture_name()=='status' and c._texture_rect[1]==crops['mugshot_'..kind],kind)
        assert(b:color().r~=b:color().b,'state tint')
    end
end
publish('normal','');tick()
"""


def boot(lang='english'):
    vm=mounted()
    words=json.loads((Path(__file__).resolve().parents[1]/'loc'/(lang+'.json')).read_text(encoding='utf-8-sig'))
    vm.globals().words=vm.table_from(words)
    vm.execute(SETUP)
    return vm


class LocalStatus(unittest.TestCase):
    def test_tile_replaces_the_count_with_the_local_clock_then_restores_risk(self):
        boot().execute('''
            local n,b,c=P._downs_text,P._downs_bg,P._downs_icon
            local function check(expected, r,g,blue)
                assert(P:verify());ink(n);ink(c);ink(b)
                assert(n:text()==expected,n:text()..' expected '..expected)
                local v=n:color()
                assert(math.abs(v.r-r)<.01 and math.abs(v.g-g)<.01 and math.abs(v.b-blue)<.01,'risk tint')
                assert(P._condition_text:text()=='' and not P._root:child('kyohud_down_plate'))
                assert(c:y()+c:h()<n:y() and n:y()+n:h()<=b:y()+b:h()+.01 and n==P._downs_text)
            end
            function damage:get_revives() return self.remaining end
            damage.remaining=2;tick();check('1',1,.65,.25)
            damage.remaining=1;tick();check('0',1,.32,.25)
            damage.remaining=4;tick();check('3',1,1,1)
            p.state='bleed_out';damage._downed_timer=24.2;tick();check('25s',1,.32,.25)
            damage._downed_timer=0;tick();check('0s',1,.32,.25)
            damage._downed_timer=-1;tick();check('--',1,.32,.25)
            p.state='arrested';damage._arrested_timer=8;tick();check('8s',1,.65,.25)
            p.state='standard';damage.remaining=2;tick();check('1',1,.65,.25)
            n:set_color(Color(1,1,1));assert(not P:verify());tick();check('1',1,.65,.25)
        ''')

    def test_custody_after_unit_loss_is_not_a_stale_previous_life(self):
        boot('french').execute('''
            p.state='bleed_out';damage._downed_timer=9;tick()
            local get=p.player_unit;function p:player_unit() return nil end
            game_state_machine={current_state_name=function() return 'ingame_waiting_for_respawn' end}
            publish('in_custody','Custody');tick();assert(P:verify());ink(P._downs_icon)
            assert(P._downs_icon._texture_rect[1]==crops.mugshot_in_custody and P._downs_text:text()=='--','jail')
            publish('normal','');game_state_machine=nil;tick();assert(P:verify() and P._downs_text:text()=='--')
            p.player_unit=get;p.state='standard';tick();tile('normal','3')
        ''')

    def test_wide_timer_is_measured_then_the_count_recovers_its_size(self):
        boot().execute('''
            local n=P._downs_text;local fs=n:font_size();local c=P._downs_icon
            local reads=0;local bind=c.set_image
            function c:set_image(...) reads=reads+1;return bind(self,...) end
            local rect=n.text_rect
            function n:text_rect()
                if self:text():sub(-1)=='s' then return 0,0,2*self:font_size(),self:font_size() end
                return rect(self)
            end
            p.state='bleed_out';damage._downed_timer=100;tick();tile('downed','100s')
            assert(n:font_size()<fs and reads>0)
            reads=0;damage._downed_timer=99;tick();tile('downed','99s');assert(reads==0)
            p.state='standard';tick();tile('normal','3');assert(n:font_size()==fs)
        ''')

    def test_no_emergency_symbol_keeps_localized_ink_and_the_native_leaf(self):
        boot('french').execute('''
            function tweak_data.hud_icons:get_icon_data() return nil end
            publish('cuffed','Down');tick()
            local t=P._condition_text
            assert(P:verify() and t:text()=='MENOTTÉ' and not P._downs_icon:visible())
            ink(t);assert(native:alpha()==.72 and P._downs_text:text()=='--')
            t:set_alpha(0);assert(not P:verify());tick();ink(t)
            t:set_color(Color(0,0,0));assert(not P:verify());tick();assert(P:verify())
            publish('normal','');tick();tile('normal','3')
        ''')

    def test_published_icon_identifies_swan_despite_the_shared_caption(self):
        for lang in ('french','english'):
            with self.subTest(lang=lang):
                boot(lang).execute("""
                    local c=P._downs_icon;local b=P._downs_bg;local n=P._downs_text;local g=P._gauge.root
                    local x,y=g:x(),g:y()
                    for _,a in ipairs({{'electrified','shock'},{'downed','down'},{'normal'},
                        {'cuffed','cuff'},{'normal'},{'swansong','swan'},{'downed','down'},{'normal'}}) do
                        publish(a[1],a[1]=='normal' and '' or 'Down');tick()
                        tile(a[1],(a[2]=='down' or a[2]=='cuff') and '--' or '3')
                        assert(P._downs_icon==c and P._downs_bg==b and P._downs_text==n and g:x()==x and g:y()==y)
                    end
                    publish('novel','LOC:missing');tick()
                    assert(P._condition_text:text()==words.ky_hud_player_unknown_condition and native:alpha()==.72)
                    publish('novel',nil);tick();assert(P._condition_text:text()==words.ky_hud_player_unknown_condition)
                """)

    def test_live_local_state_has_its_own_clock_and_no_synthetic_tase_timer(self):
        boot('french').execute("""
            damage._downed_timer=27; damage._arrested_timer=8
            p.state='tased';tick();tile('electrified','3')
            p.state='bleed_out';tick();tile('downed','27s')
            damage._downed_paused_counter=1
            now=now+5;tick();tile('downed','27s')
            damage._downed_timer=25.2;damage._downed_paused_counter=0;tick();tile('downed','26s')
            damage._downed_timer=0/0;tick();tile('downed','--')
            p.state='arrested';tick();tile('cuffed','8s')
            damage._arrested_timer=nil;tick();tile('cuffed','--')
            p.state='standard';tick();tile('normal','3')
        """)

    def test_whole_publication_between_presentations_and_failed_symbol(self):
        boot().execute("""
            local c=P._downs_icon
            publish('electrified','Tased');tile('electrified','3');assert(native:alpha()==0)
            RT:update(m,now+.004,.004);tile('electrified','3')
            publish('normal','');tile('normal','3');assert(not native:visible() and native:alpha()==.72)
            local orig=c.set_image;c.set_image=function() end
            publish('downed','Down');assert(native:alpha()==.72 and not P._root:visible())
            c.set_image=orig;tick();tile('downed','--');assert(native:alpha()==0)
        """)

    def test_tall_real_ink_is_not_an_excuse_to_lose_the_status(self):
        boot('french').execute("""
            local t=P._downs_text; local measure=t.text_rect
            t.text_rect=function(self) local x,y,w,h=measure(self);return x,y,w,h*1.05 end
            publish('cuffed','Menotté');tick();tile('cuffed','--')
            t:set_alpha(0);assert(not P:verify());tick();tile('cuffed','--')
            t:set_color(Color(0,0,0));assert(not P:verify());tick();tile('cuffed','--')
        """)

    def test_retained_capsule_modes_damage_and_recovery(self):
        boot().execute("""
            local c,b=P._downs_icon,P._downs_bg
            for _,mode in ipairs({{true,true},{true,false},{false,true},{false,false},{true,true}}) do
                k.settings.enable_weapons=mode[1];k.settings.enable_equipment=mode[2]; RT:refresh_settings(m)
                publish('normal','');tick();tile('normal','3')
                if mode[1] and mode[2] then
                    assert(b:h()>b:w() and c:y()+c:h()<P._downs_text:y())
                    assert(b:y()+b:h()<P._gauge.root:y() and b:x()+P._root:x()>E._root:x()+E._root:w())
                else assert(b:x()+b:w()<P._gauge.root:x() and c:y()+c:h()<P._downs_text:y()) end
                publish('electrified','TASED');tick();tile('electrified','3')
                assert(native:alpha()==0)
                c:set_image('wrong',0,0,1,1);assert(not P:verify())
                local set=c.set_image;c.set_image=function() end;tick()
                assert(not P._root:visible() and native:alpha()==.72)
                c.set_image=set;tick();tile('electrified','3')
                b:set_alpha(0);assert(not P:verify());tick();tile('electrified','3')
                assert(c==P._downs_icon and b==P._downs_bg)
            end
        """)
