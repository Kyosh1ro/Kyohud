"""F4: read the label and each coloured segment, not a joined Lua value."""
import unittest
from itertools import product

from test_classic_render import runtime
from test_hud_r12_regen import language


class Captions(unittest.TestCase):
    def test_returned_key_and_missing_translation_markers_never_reach_the_row(self):
        for prefix in ('', 'LOC:', 'ERROR: ', '   ', ' LOC:'):
            with self.subTest(prefix=prefix):
                vm = runtime()
                vm.execute('''
                    local prefix=...
                    init();managers.localization={text=function(_,k)
                        return prefix=='   ' and prefix or prefix..k
                    end}
                    kh:add_buff('total_dodge_chance',{texture='dodge'},nil,nil,true,false,'45%')
                    tick(clock+.06,.06)
                    assert(label('Dodge') and label('45%'),'raw or empty label')
                    for _,p in ipairs(leaves('text')) do
                        assert(not string.find(p.label,'ky_hud_',1,true))
                    end
                ''', prefix)

    def test_caption_and_neighbor_are_inside_the_owned_row(self):
        for (choice, name), style in product(((2, 'Dodge'), (3, 'Esquive')), (1, 2)):
            with self.subTest(lang=choice, style=style):
                vm = runtime()
                language(vm, choice)
                vm.execute('''
                    local caption,style=...
                    init();kh.settings.combat_style=style
                    local met=getmetatable(native);local probes=0
                    function met:text_rect()
                        assert(self.kind=='text' and alive(self));probes=probes+1
                        return 0,0,#self.label*self.font_size*.64+.3,15.9
                    end
                    kh:add_buff('total_dodge_chance',{texture='dodge'},nil,nil,true,false,'45%')
                    kh:add_buff('melee_damage_increase',{texture='melee'},nil,nil,true,false,'x3.5')
                    local other=caption=='Esquive' and 'M.Dgts+' or 'M.Dmg+'
                    local function present(size,x)
                        kh.settings.buff_position_x=x;kh.settings.icon_size=size;tick(clock+.06,.06)
                        local a,b=assert(label(caption)),assert(label(other))
                        assert(label('45%') and label('x3.5') and #leaves('bitmap')==2)
                        for _,leaf in ipairs({a,b}) do
                            local _,_,w,h=leaf:text_rect()
                            assert(w<=leaf.width and h<=leaf.height,'clipped '..leaf.label)
                            assert(leaf.x>=3.999 and leaf.x+leaf.width<=native.width-3.999)
                            local n=leaf
                            while n~=native do assert(alive(n) and n.alpha>0);n=n.parent end
                            local match=0
                            for _,icon in ipairs(leaves('bitmap')) do
                                if math.abs(icon.x+size/2-leaf.x-leaf.width/2)<.01 then match=match+1 end
                                assert(icon.width==size and icon.y<leaf.y)
                            end
                            assert(match==1)
                        end
                        assert(a.x+a.width<=b.x or b.x+b.width<=a.x)
                        local before=probes;reset_counts();tick(clock+.01,.01);tick(clock+.05,.05)
                        assert(draws==1 and probes==before and layouts==0 and builds==0 and violations==0)
                        return a.x
                    end
                    local x=present(32,0);present(40,100);assert(present(32,0)==x)
                ''', name, style)

    def test_long_percentage_and_single_coloured_segment_use_the_measured_slot(self):
        for size in (32, 40):
            with self.subTest(size=size):
                vm = runtime()
                vm.execute("""
                    init();kh.settings.icon_size=...;kh.settings.buff_position_x=0
                    local mt=getmetatable(native);local probes=0
                    function mt:text_rect()
                        if self.alpha==0 then probes=probes+1 end
                        local advance=self.label=='+15%' and .9 or .73
                        return 0,0,#self.label*self.font_size*advance+.3,self.font_size
                    end
                    kh:add_buff('underdog',{texture='a'},nil,nil,true,false,'+15%')
                    kh:add_buff('berserker',{texture='b'},nil,nil,true,false,'+250%')
                    local function present()
                        tick(clock+.06,.06)
                        local a,b=assert(label('+250%')),assert(label('+15%'))
                        for _,leaf in ipairs({a,b}) do
                            local _,_,width=leaf:text_rect()
                            assert(leaf.width>=width,'lost ink '..leaf.label)
                            assert(leaf.x>=3.999 and leaf.layer==102 and leaf.alpha>0)
                        end
                        assert(a.x+a.width<=b.x or b.x+b.width<=a.x)
                        local n=probes; reset_counts();tick(clock+.06,.06)
                        assert(n>0 and probes==n and builds==0 and layouts==0 and violations==0)
                        return a.x,b.x
                    end
                    local x,y=present()
                    kh._buffs.berserker.value_text='+25%';tick(clock+.06,.06)
                    assert(label('+25%') and not label('+250%'))
                    kh._buffs.berserker.value_text='+250%'
                    local u,v=present();assert(x==u and y==v)
                """, size)

    def test_underdog_segments_have_independent_space_and_one_centre(self):
        for style in (1, 2):
            with self.subTest(style=style):
                vm = runtime()
                vm.execute('''
                    init();kh.settings.combat_style=...;kh.settings.buff_position_x=0
                    tweak_data.skilltree={skills={underdog={icon_xy={2,1}}}}
                    local function post(action,id,amount)
                        kh.hudlist:event('buff',action,id,{t=clock,duration=8,clock='game',value=amount})
                    end
                    post('activate','underdog',1.15);tick(clock+.06,.06)
                    assert(label('+15%') and not label('|'))
                    local function both()
                        post('activate','underdog_aced',.9);tick(clock+.06,.06)
                        local a,b,c=assert(label('+15%')),assert(label('|')),assert(label('-10%'))
                        local icon=assert(leaves('bitmap')[1]);assert(#leaves('bitmap')==1)
                        for _,p in ipairs({a,b,c}) do
                            local _,_,w,h=p:text_rect()
                            assert(p.alpha>0 and p.width>=w and p.height>=h,'segment '..p.label)
                            assert(p.layer==102 and p.y<icon.y and p.x>=3.999)
                        end
                        assert(a.color~=c.color and b.color==Color.white)
                        assert(a.x+a.width<=b.x+.001 and b.x+b.width<=c.x+.001)
                        assert(math.abs(a.x+c.x+c.width-2*icon.x-icon.width)<.01)
                        local x=icon.x;reset_counts();tick(clock+.06,.06)
                        assert(a==label('+15%') and b==label('|') and c==label('-10%') and layouts==0)
                        return x
                    end
                    local x=both();post('deactivate','underdog_aced');tick(clock+.06,.06)
                    assert(not label('|') and not label('-10%') and label('+15%'))
                    assert(both()==x);post('deactivate','underdog');tick(clock+.06,.06)
                    assert(label('-10%') and not label('+15%') and not label('|'))
                    post('deactivate','underdog_aced');tick(clock+.06,.06)
                    assert(not label('-10%') and #leaves('bitmap')==0 and violations==0)
                ''', style)
