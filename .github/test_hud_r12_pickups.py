"""Mission objects: first publication, ownership boundaries and effective ink."""
import unittest

from test_hud_pickup_row import REMOTE, STOCK, runtime


EARLY = r'''
local settings=kyohud.settings
settings.enable_hud_foundation,settings.enable_crew,settings.enable_player=true,true,true
pm._equipment={specials={}}
function give(who,key,n)
    if who=='peer' then pm:set_synced_equipment_possession(1,key,n)
    else
        -- PM writes the local specials record *after* the HUD relay.
        add_item(key,n); pm._equipment.specials[key]={}
    end
end
function ink(p)
    while p and p~=panel_double do
        assert(alive(p) and p:visible() and p:alpha()>0,'invisible item/ancestor')
        p=p:parent()
    end
    assert(p==panel_double)
end
function displayed(who,id,n)
    local s=who=='peer' and host_slot or slot
    local r=who=='peer' and peer_row() or row()
    assert(#s._special_equipment==0 and not s._panel:child(id),who..' still stock: '..id)
    local b=assert(r and r:child(id),'no retained '..id)
    local icon,label,bg=b:child('bitmap'),b:child('amount'),b:child('amount_bg')
    assert(b:parent()==r and b:w()==32 and b:h()==32 and icon:parent()==b)
    ink(icon)
    assert(label:text()==tostring(n) and label:visible()==(n>1) and bg:visible()==(n>1))
    if n>1 then ink(label); ink(bg) end
    return b
end
'''


def boot(before='', extra=''):
    return runtime(before_hooks=STOCK + REMOTE + extra, before_mount=EARLY + before)


class FirstPossession(unittest.TestCase):
    def test_before_and_after_mount_converge_without_ever_drawing_stock(self):
        for who in ('peer', 'self'):
            samples = []
            for early in (False, True):
                with self.subTest(who=who, early=early):
                    add = f"give('{who}','key',1);"
                    vm = boot(add if early else '')
                    vm.globals().owner = who
                    if not early:
                        vm.execute(add+'frame(1.06)')
                    samples.append(vm.execute(r'''
                        local k=displayed(owner,'key',1)
                        local x=xpos(k); give(owner,'saw',2)
                        if owner=='peer' then pm:set_synced_carry(remote,'gold',2) end
                        frame(1.12)
                        local saw=displayed(owner,'saw',2)
                        assert(k==displayed(owner,'key',1) and xpos(k)==x)
                        if owner=='peer' then
                            assert(me:id()==3 and remote:id()==1 and host_slot._id==3)
                            local card=C._cards[2]
                            assert(card._name_text:text()=='Host' and x==xpos(card._tile))
                            assert(xpos(card._carry_badge.root)==x and xpos(saw)==x+32)
                            assert(ypos(k)+32<ypos(card._carry_badge.root))
                        else
                            assert(x+32==P._layout_cache.x+P._layout_cache.w and xpos(saw)==x-32)
                        end
                        return x,ypos(k),xpos(saw),ypos(saw)
                    '''))
            with self.subTest(who=who, stage="position"):
                self.assertEqual(len(samples), 2)
                self.assertEqual(samples[0], samples[1])

    def test_updates_deduplicate_and_cancel_before_any_owned_canvas(self):
        vm = boot(r'''
            give('peer','key',1); give('peer','saw',2); give('peer','tool',1)
            pm:remove_equipment_possession(1,'saw'); give('peer','key',2)
            give('self','key',1); give('self','key',nil); give('self','key',3)
            give('self','axe',1); slot:remove_special_equipment('axe')
        ''')
        vm.execute(r'''
            local p=displayed('peer','key',2); local tool=displayed('peer','tool',1)
            assert(not peer_row():child('saw') and xpos(tool)==xpos(p)+32)
            give('peer','key',1); assert(p==displayed('peer','key',1))
            local k=displayed('self','key',3); assert(not row():child('axe'))
            slot:set_special_equipment_amount('key',1); assert(displayed('self','key',1)==k)
            mgr:clear_player_special_equipments(); frame(1.1); assert(not row())
            session._peers[1]=nil; host_slot:remove_panel(); assert(not peer_row())
            assert(not host_slot._panel:child('tool'))
        ''')

    def test_early_rows_cannot_cross_inventory_or_peer_replacement(self):
        vm = boot(r'''
            give('peer','key',1); give('self','saw',3)
            assert(#slot._special_equipment==0 and #host_slot._special_equipment==0,'published too soon')
            session:_register_peer(getmetatable(me):new(1,'Another',10,0,nil))
            pm._equipment={specials={}}
        ''')
        vm.execute(r'''
            assert(not row() and not peer_row())
            assert(not slot._panel:child('saw') and not host_slot._panel:child('key'))
            give('self','fresh',1); frame(1.06); displayed('self','fresh',1)
            assert(not row():child('saw'))
        ''')

    def test_before_hooks_or_while_disabled_is_not_evidence_of_ownership(self):
        for extra, before in (("add_item('key',1)", ''), ('', "kyohud.settings.enable_player=false;give('self','key',1)"),
                              ('', "slot._custom_player_panel=slot._panel;give('self','key',1)")):
            with self.subTest(extra=extra, before=before):
                vm = boot(before, extra)
                vm.execute(r'''
                    local k=assert(slot._panel:child('key')); give('self','saw',2); frame(1.11)
                    assert(not row() and slot._panel:child('key')==k and slot._panel:child('saw'))
                    assert(k:visible() and k:alpha()==1 and #slot._special_equipment==2)
                ''')

    def test_unqualified_identical_child_is_not_taken_over(self):
        vm = boot("""
            foreign=slot._panel:rect({name='key',w=7,h=9}); foreign:set_alpha(.6)
            assert(slot._panel:child('key')==foreign); give('self','key',1)
        """)
        vm.execute("""
            assert(not row() and #slot._special_equipment==1,'unknown native child')
            assert(alive(foreign) and foreign:w()==7 and foreign:h()==9 and foreign:alpha()==.6)
        """)

    def test_pending_release_on_opt_out_does_not_require_a_first_render(self):
        vm = boot(r'''
            give('self','key',2); give('peer','key',1)
            assert(#slot._special_equipment==0 and #host_slot._special_equipment==0)
            settings.enable_crew,settings.enable_player=false,false
            kyohud.hud.runtime:refresh_settings(mgr)
            assert(#slot._special_equipment==1 and #host_slot._special_equipment==1)
        ''')
        vm.execute('assert(not row() and not peer_row())')


class PickupLayout(unittest.TestCase):
    def test_count_position_and_solid_icon_repair_on_the_same_widgets(self):
        vm = boot()
        vm.execute("""
            give('peer','k',3); give('self','k',3); frame(1.06)
            local a,b=displayed('peer','k',3),displayed('self','k',3)
            local x,z=xpos(a),xpos(b)
            for _,box in ipairs({a,b}) do
                box:child('bitmap'):set_alpha(0); box:child('amount'):set_text('999')
                box:set_position(100,999)
            end
            frame(1.62)
            assert(xpos(a)==x and xpos(b)==z,'unrepaired same row')
            assert(a==displayed('peer','k',3) and b==displayed('self','k',3))
            for _,box in ipairs({a,b}) do
                local label=box:child('amount')
                local _,_,w,h=label:text_rect()
                assert(w<=label:w() and h<=label:h() and label:x()>=0 and label:y()>=0)
                assert(label:x()+label:w()<=32 and label:y()+label:h()<=32)
            end
        """)

    def test_last_column_middle_removal_and_immediate_redock_during_flight(self):
        vm = boot()
        vm.execute("""
            take('gold',2); frame(1.06); frame(2.31)
            local b=P._carry_badge.root; local center=b:x(); local y=b:y()
            local cols=math.floor(P._layout_cache.w/32)
            for i=1,cols do give('self','k'..i,1) end
            assert(row():w()==32*cols and row():h()==32,'columns follow painted width')
            assert(b:x()==center and b:y()<y,'retarget without restarting slide')
            local by=b:y(); give('self','last',2)
            local last=displayed('self','last',2)
            assert(b:x()==center and b:y()<by and row():h()==64,'second row')
            frame(2.32); assert(b:x()>center); frame(2.61)
            assert(P._carry_badge.hint:visible() and b:y()+b:h()<ypos(last))
            local dock=b:y(); slot:remove_special_equipment('k3')
            assert(last==displayed('self','last',2) and row():h()==32)
            assert(math.abs(b:y()-dock-32)<.01,'dock follows row immediately')
            assert(math.abs(ypos(last)-ypos(item('k1')))<.01)
            mgr:clear_player_special_equipments(); assert(not row() and b:y()>dock+32)
        """)

    def test_limit_has_one_owner_and_overflow_is_never_silently_truncated(self):
        vm = boot()
        vm.execute("""
            for i=1,64 do give('self','k'..i,2); give('peer','k'..i,2) end
            frame(1.06); displayed('peer','k64',2); displayed('self','k64',2)
            give('self','k65',2); give('peer','k65',2); frame(1.12)
            assert(not row() and not peer_row())
            for _,s in ipairs({slot,host_slot}) do
                assert(#s._special_equipment==65)
                for i=1,65 do ink(s._panel:child('k'..i):child('bitmap')) end
            end
        """)

    def test_permanent_icon_not_confused_with_stock_flash_of_same_name(self):
        vm = boot(extra="""
            local cls=getmetatable(panel_double); local make=cls.bitmap
            flashes=0; solids={}
            function cls:bitmap(d)
                local solid=make(self,d)
                if d.name=='bitmap' then
                    flashes=flashes+1; solids[self]=solid
                    local flash=make(self,{name='bitmap',layer=1,w=34,h=34})
                    self._children.solid=solid; flash:set_visible(false)
                end
                return solid
            end
        """)
        vm.execute("""
            give('self','k',2); give('self','k',nil); give('peer','k',1); frame(1.06)
            assert(row() and peer_row(),'a spent flash is not the permanent icon')
            for _,r in ipairs({row(),peer_row()}) do ink(solids[r:child('k')]) end
            assert(flashes==2 and #slot._special_equipment==0 and #host_slot._special_equipment==0)
        """)

    def test_early_and_live_associated_stack_matrix(self):
        for w,h in ((1280,720),(1920,1080),(2560,1080),(1280.5,720.25)):
            for scale in (.95,1,1.05):
                for n in (1,8,16):
                    for bag_first in (True,False):
                        with self.subTest(w=w,h=h,scale=scale,n=n,bag_first=bag_first):
                            resize=f'panel_double:set_shape(0,0,{w},{h}); settings.hud_scale={scale};'
                            add=f"for i=1,{n} do give('peer','k'..i,2); give('self','k'..i,2) end;"
                            bag="pm:set_synced_carry(remote,'gold',2);"
                            vm=boot(resize+(bag if bag_first else add))
                            vm.globals().qty=n
                            vm.execute((add if bag_first else bag)+"""
                                take('gold',2); mgr:set_teammate_condition(3,'mugshot_downed','DOWN')
                                frame(1.06)
                                function check_stack(dock)
                                    local c=C._cards[2]; local e=C._layout_cache.card_h/120
                                    local b=c._carry_badge.root; ink(b); ink(c._status_text)
                                    local top=peer_row(); local x=xpos(c._tile)
                                    assert(math.abs(xpos(top)-x)<.51 and math.abs(xpos(b)-x)<.51)
                                    assert(ypos(b)-ypos(top)-top:h()>=4*e-.01 and ypos(top)>=0)
                                    local endx=P._layout_cache.x+P._layout_cache.w
                                    assert(math.abs(xpos(row())+row():w()-endx)<.51)
                                    for i=1,qty do
                                        for _,who in ipairs({'peer','self'}) do
                                            local box=displayed(who,'k'..i,2); local r=box:parent()
                                            local cols=math.floor(r:w()/32); local dx=32*((i-1)%cols)
                                            local left=who=='peer' and dx or r:w()-dx-32
                                            assert(math.abs(box:x()-left)<.51)
                                            assert(math.abs(box:y()+32*(math.floor((i-1)/cols)+1)-r:h())<.51)
                                            assert(box:y()>=0 and box:x()>=0 and box:x()+32<=r:w()+.51)
                                        end
                                    end
                                    local localbag=P._carry_badge; ink(localbag.root)
                                    if dock then
                                        ink(localbag.hint)
                                        assert(ypos(localbag.root)+localbag.root:h()+4*e<=ypos(row())+.01)
                                    end
                                end
                                check_stack(false); R:update(mgr,1.065,.005); check_stack(false)
                                frame(2.31); check_stack(false); frame(2.65); check_stack(true)
                                mgr:resolution_changed(); frame(2.72); check_stack(true)
                            """)
