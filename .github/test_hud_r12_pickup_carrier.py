"""Remote mission equipment through the stock writer and actual crew loop."""
import unittest

from test_hud_r12_pickups import boot


# The stock writer creates two art objects with the same name. An index can
# still identify the first object if the name view returns only the flash.
PAIRED = r'''
local cls=getmetatable(panel_double)
local bitmap,child=cls.bitmap,cls.child
local old_children=cls.children
local indexed={}
flashes=0
function cls:bitmap(d)
    local art=bitmap(self,d)
    if d.name=='bitmap' then
        local flash=bitmap(self,{name='bitmap',layer=1,w=34,h=34})
        flashes=flashes+1
        indexed[self]={art,flash}
        flash:set_visible(false)
    end
    return art
end
function cls:num_children() return indexed[self] and 4 or 0 end
function cls:child(key)
    local pair=indexed[self]
    if type(key)=='number' and pair then
        if key==0 and rejected then return pair[2] end
        if key<2 then return pair[key+1] end
        return child(self,key==2 and 'amount_bg' or 'amount')
    end
    return child(self,key)
end
function cls:children()
    if not indexed[self] then return old_children(self) end
    return {bitmap=self:child('bitmap'),amount=self:child('amount'),amount_bg=self:child('amount_bg')}
end
function art_of(box) return indexed[box][1] end
'''


class PickupCarrierTests(unittest.TestCase):
    def test_third_card_waits_for_first_confirmed_snapshot(self):
        for arrives in (True, False):
            with self.subTest(arrives=arrives):
                vm=boot()
                vm.globals().arrives=arrives
                vm.execute("""
                    local guest=getmetatable(me):new(4,'Guest',9,0,nil)
                    session:_register_peer(guest)
                    local ch=managers.criminals:characters()[4]
                    local id=mgr:add_teammate_panel(ch.name,guest:name(),false,4)
                    local native=mgr._teammate_panels[id]
                    pm:set_synced_equipment_possession(4,'glass_cutter',1)
                    add_item('glass_cutter',1,id)
                    frame(1.06)
                    assert(#native._special_equipment==0,'premature stock replay')
                    if arrives then ch.taken,ch.peer_id,ch.data.ai,ch.data.panel_id=true,4,false,id end
                    frame(1.62);frame(2.23)
                    if not arrives then
                        assert(not peer_row(id) and #native._special_equipment==1)
                        return
                    end
                    local card=C._cards[3]
                    assert(card._name_text:text()=='Guest')
                    local box=assert(peer_row(id)):child('glass_cutter');ink(box)
                    assert(xpos(box)==xpos(card._tile) and #native._special_equipment==0)
                    pm:set_synced_equipment_possession(4,'key',1);frame(2.3)
                    assert(xpos(peer_row(id):child('key'))==xpos(box)+32)
                """)

    def test_exact_owned_art_keeps_flash_and_amount_on_the_carrier(self):
        for scale in (.95, 1, 1.05):
            with self.subTest(scale=scale):
                vm = boot(f'panel_double:set_shape(0,0,1198,673.875);settings.hud_scale={scale}', PAIRED)
                vm.execute('''
                    local c=C._cards[2];local bottom=ypos(c._backdrop)
                    give('peer','key',1);frame(1.06)
                    local r=assert(peer_row(),'slot 3 fell back to the native placement')
                    local box=assert(r:child('key'));local art=art_of(box)
                    assert(flashes==1 and #host_slot._special_equipment==0)
                    assert(art:layer()==0 and art:parent()==box and not box:child('bitmap'):visible())
                    ink(art);assert(math.abs(xpos(art)-xpos(c._tile))<.01 and ypos(art)+32<bottom)
                    give('peer','key',3);pm:set_synced_carry(remote,'gold',2);frame(1.12)
                    assert(art==art_of(peer_row():child('key')) and box:child('amount'):text()=='3')
                    ink(box:child('amount'));ink(art);assert(flashes==1 and math.abs(ypos(c._backdrop)-bottom)<1e-8)
                    assert(C:get_buff_exclusions(panel_double).band.y<=ypos(art)+1e-8)
                    pm:remove_equipment_possession(1,'key');frame(1.18)
                    assert(not peer_row() and not host_slot._panel:child('key'))
                ''')

    def test_flash_alone_does_not_authorize_an_owned_replacement(self):
        boot(extra=PAIRED+'rejected=true').execute('''
            give('peer','key',2);frame(1.06);frame(1.67)
            assert(not peer_row() and #host_slot._special_equipment==1)
            assert(host_slot._panel:child('key'):child('amount'):text()=='2')
        ''')

    def test_pickup_while_slot_is_waiting_does_not_get_stranded_on_reveal(self):
        vm = boot()
        vm.execute('''
            local p=host_slot._panel
            host_slot._wait_panel=panel_double:panel({name='wait',visible=true})
            p:set_visible(false);give('peer','key',1);frame(1.06)
            assert(not peer_row() and #host_slot._special_equipment==0, 'permanent handoff during waiting')
            give('peer','key',3);frame(1.12)
            host_slot._wait_panel:set_visible(false);p:set_visible(true);frame(1.18)
            local key=displayed('peer','key',3)
            assert(xpos(key)==xpos(C._cards[2]._tile))
            assert(ypos(key)+32<ypos(C._cards[2]._backdrop))
        ''')

    def test_pending_item_releases_on_disable_and_does_not_move_to_a_new_peer(self):
        for replacing in (False, True):
            with self.subTest(replacing=replacing):
                vm = boot()
                vm.globals().replacing = replacing
                vm.execute('''
                    host_slot._wait_panel=panel_double:panel({name='wait',visible=true})
                    host_slot._panel:set_visible(false);give('peer','key',1);frame(1.06)
                    if replacing then
                        session:_register_peer(getmetatable(me):new(1,'Replacement',9,0,nil))
                        host_slot._panel:set_visible(true);host_slot._wait_panel:set_visible(false)
                    else
                        kyohud.settings.enable_crew=false;R:refresh_settings(mgr)
                    end
                    frame(1.13);frame(1.75)
                    assert(not C._pickup_rows and (not C._root or not peer_row()))
                    assert(#host_slot._special_equipment==(replacing and 0 or 1))
                ''')
