"""Exercise the optional R1 join through real player/equipment/runtime updates."""
import struct
import unittest
from pathlib import Path

from test_hud_revised_e_composition import _crew_lua, SETUP

ROOT = Path(__file__).resolve().parents[1]
TEXTURE = 'guis/textures/kyohud/player_join'
DDS = ROOT / 'assets' / (TEXTURE + '.dds')
CELL = 'guis/textures/kyohud/player_cells'
CELL_DDS = ROOT / 'assets' / (CELL + '.dds')


def mounted_join(fault='', cell_fault=''):
    lua, *present = _crew_lua()
    assert all(present)
    lua.globals().fault = fault
    lua.globals().expected_texture = TEXTURE
    lua.globals().expected_file = DDS.as_posix()
    lua.globals().cell_path = CELL
    lua.globals().cell_file = CELL_DDS.as_posix()
    lua.globals().cell_fault = cell_fault
    setup, mount = SETUP.split('RT:refresh_settings(managers.hud)')
    lua.execute(setup)
    lua.execute(r'''
        registrations, creations, queries, resolutions = 0, 0, 0, 0
        cell_creations,cell_registrations,cell_queries,tiles=0,0,0,0
        local cell_ready=false
        local function texture_id()
            return {key=function() return 457 end}
        end
        if fault=='idstring' then
            local id = Idstring
            Idstring = function(s)
                if s==cell_path then return {key=function() return 458 end} end
                if s~=expected_texture then return id(s) end
                resolutions=resolutions+1
                return texture_id()
            end
        end
        local function is_cell(path)
            return path==cell_path or (type(path)=='table' and path:key()==458)
        end
        local ready = false
        local original = DB.has
        DB.has = function(self, kind, path)
            if is_cell(path) then cell_queries=cell_queries+1;return cell_ready end
            if fault=='idstring' and type(path)=='table' and path:key()==457 then path=expected_texture end
            if path ~= expected_texture then return original(self,kind,path) end
            queries = queries+1
            return ready
        end
        blt = {ignoretweak=function(path,kind) if not is_cell(path) then ignored={path,kind} end end}
        BLT = {AssetManager={CreateEntry=function(self,path,kind,file)
            if is_cell(path) then
                cell_registrations=cell_registrations+1
                cell_ready=kind=='texture' and file==cell_file and cell_fault~='register'
                return
            end
            registrations = registrations+1
            registered={path,kind,file}
            if fault=='register' then error('unavailable') end
            ready=fault~='db'
        end}}
        local original_open = io.open
        io.open = function(path,mode)
            if path==cell_file and cell_fault=='missing' then return nil end
            if path==expected_file and fault=='missing' then return nil end
            if path==expected_file and (fault=='truncated' or fault=='format' or fault=='cube' or fault=='io') then
                local f=assert(original_open(path,mode))
                return {
                    read=function(_,n)
                        if fault=='io' then error('read failed') end
                        local header=f:read(n)
                        if fault=='format' then return header:sub(1,84)..'DXT1'..header:sub(89) end
                        if fault=='cube' then return header:sub(1,113)..string.char(2)..header:sub(115) end
                        return header
                    end,
                    seek=function(_,where) return f:seek(where)-(fault=='truncated' and 1 or 0) end,
                    close=function() f:close(); closed=true end,
                }
            end
            return original_open(path,mode)
        end
        slice_writes=0
        local mt = getmetatable(panel_double).__index
        local bitmap = mt.bitmap
        mt.bitmap = function(self,cfg)
            if cfg.texture==cell_path then
                if cfg.name=='cell_background' then
                    tiles=tiles+1
                    if cell_fault=='tile' then error('missing tile') end
                elseif cfg.name:find('cut') or cfg.name=='reveal_left' then
                    if cell_fault=='cap' then error('no edge bitmap') end
                else
                    cell_creations=cell_creations+1
                    if cell_fault=='second' and cell_creations==2 then error('no second cell') end
                end
                local b=bitmap(self,cfg)
                function b:set_texture_rect(x,y,w,h)
                    assert(x>=0 and y>=0 and x+w<=64 and y+h<=128 and w>0 and h>0)
                    if cell_fault=='crop' then error('crop rejected') end
                    slice_writes=slice_writes+1
                    self._texture_rect={x,y,w,h}
                end
                b.texture_width=function() return 64 end
                b.texture_height=function() return cell_fault=='size' and 32 or 128 end
                if fault=='idstring' then b.texture_name=function() return {key=function() return 458 end} end end
                return b
            end
            if cfg.texture~=expected_texture then return bitmap(self,cfg) end
            creations=creations+1
            if fault=='factory' then error('no bitmap') end
            local b=bitmap(self,cfg)
            b.texture_width=function() return fault=='dimensions' and 1 or 64 end
            b.texture_height=function() return 128 end
            if fault=='idstring' then b.texture_name=texture_id end
            if fault=='texture' then b.texture_name=function() return 'wrong' end end
            return b
        end
    ''')
    lua.execute('RT:refresh_settings(managers.hud)' + mount)
    return lua


class ValueTextureTests(unittest.TestCase):
    def test_failed_value_surface_does_not_affect_the_join_or_retry(self):
        for fault in ('missing', 'register', 'second', 'size'):
            with self.subTest(fault=fault):
                lua = mounted_join('idstring', fault)
                lua.execute(r'''
                    local g=P._gauge
                    local queries_before, attempts=cell_queries,cell_creations
                    assert(cell_registrations==(cell_fault=='missing' and 0 or 1))
                    assert(attempts==((cell_fault=='second' or cell_fault=='size') and 2 or 0))
                    for i=1,5 do
                        RT:update(managers.hud,1+i*.1,.1)
                        assert(P:verify() and P._gauge==g and RT:_verify_local_backdrop())
                        assert(RT._local_bg_rim._kind=='bitmap')
                        assert(g._health_value_bg._kind=='rect' and g._armor_value_bg._kind=='rect')
                        assert(#g._health_value_frame==4 and #g._armor_value_frame==4)
                        assert(cell_queries==queries_before and cell_creations==attempts)
                    end
                ''')

    def test_live_bitmap_failure_and_blocked_retirement_recover_in_place(self):
        lua = mounted_join('idstring')
        lua.execute(r'''
            local g=P._gauge
            local hp,ar=g._health_value_bg,g._armor_value_bg
            assert(hp._kind=='bitmap' and P:verify())
            local count=#g._expected
            local remove=g.root.remove
            g.root.remove=function(self,p) if p~=ar then return remove(self,p) end end
            ar.texture_name=function() return 'wrong' end
            assert(not P:verify())
            RT:update(managers.hud,2,.1)
            assert(not P:verify() and not P._root:visible() and alive(ar))
            assert(not alive(hp) and not g.root:child(hp:name()) and g.root:child(ar:name())==ar)
            g.root.remove=remove
            RT:update(managers.hud,3,.1)
            assert(P:verify() and P._gauge==g and not alive(ar) and #g._expected==count+8)
            assert(g._health_value_bg._kind=='rect' and g._armor_value_bg._kind=='rect')
            assert(not g._perk_expected_index[ar] and not g._perk_expected_index[hp])
            assert(g:verify_perk('maniac') and g:verify_perk('dodge') and g:verify_perk('absorption'))
            assert(cell_creations==2 and RT:_verify_local_backdrop())
        ''')

    def test_atlas_keeps_numeric_frame_and_equipment_slope_separate(self):
        data = CELL_DDS.read_bytes()
        from generate_player_join import make_cells_dds
        self.assertEqual(data, make_cells_dds())
        self.assertEqual(len(data), 128 + 64 * 128 * 4)
        self.assertEqual(struct.unpack_from('<II', data, 12), (128, 64))
        for y in range(32):
            for x in range(64):
                i = 128 + 4 * (y * 64 + x)
                if y in (0, 31) or x in (0, 63):
                    self.assertEqual(data[i:i+4], bytes((107, 97, 89, 255)))
                elif 2 <= x <= 61:
                    self.assertEqual(data[i:i+4], bytes((34, 26, 18, 232)))
        self.assertEqual(data[128+32*256:128+33*256], data[128:128+256])
        for y in range(80):
            start = 128 + ((40 + y) * 64 + 11) * 4
            alphas = data[start+3:start+42*4:4]
            self.assertAlmostEqual(sum(alphas) / 255, 34, delta=.01)
            edge = 8 * (1 - (y + .5) / 80)
            self.assertAlmostEqual(sum(alphas[:8]) / 255, 8 - edge, delta=.01)
            self.assertAlmostEqual(sum(alphas[-8:]) / 255, edge, delta=.01)

    def test_two_persistent_cells_share_one_surface_even_without_join(self):
        for fault in ('idstring', 'missing'):
            with self.subTest(fault=fault):
                lua = mounted_join(fault)
                lua.execute(r'''
                    assert(cell_registrations==1 and cell_creations==2, 'missing shared value texture')
                    local g=P._gauge
                    local hp, ar=g._health_value_bg,g._armor_value_bg
                    local queries_before=cell_queries
                    local function check()
                        assert(not g._health_value_frame and not g._armor_value_frame)
                        assert(hp==g._health_value_bg and ar==g._armor_value_bg)
                        for _,pair in ipairs({{hp,g.health_text},{ar,g.armor_text}}) do
                            local bg,num=pair[1],pair[2]
                            assert(bg._kind=='bitmap' and bg._texture==cell_path and bg:visible())
                            assert(table.concat(bg._texture_rect,',')=='0,0,64,32')
                            assert(bg:alpha()==.12 and bg:color().r==11/255 and bg:layer()<num:layer())
                            assert(math.abs(bg:w()-num:w()-8*g._reference_scale)<.01)
                            assert(math.abs(bg:x()+bg:w()/2-num:x()-num:w()/2)<.01)
                            assert(math.abs(bg:h()-38*P._layout_cache.e)<.01)
                            assert(math.abs(num:h()-bg:h())<.01 and math.abs(num:y()-bg:y())<.01)
                        end
                        assert(P:verify() and RT:_verify_local_backdrop())
                    end
                    check()
                    local damage=managers.player:player_unit():character_damage()
                    damage._health,damage._health_max=12345,20000
                    local w=hp:w()
                    RT:update(managers.hud,2,.1)
                    check();assert(hp:w()>w)
                    kyohud.settings.player_value_mode=2
                    RT:update(managers.hud,3,.1)
                    check();assert(g.health_text:text()=='123450')
                    kyohud.settings.hud_scale=.95
                    RT:refresh_settings(managers.hud)
                    RT:update(managers.hud,4,.1)
                    check();assert(cell_creations==2 and cell_queries==queries_before)
                    RT:rebuild(managers.hud)
                    assert(P:verify() and P._gauge~=g and cell_registrations==1 and cell_creations==4)
                ''')


class EquipmentTextureTests(unittest.TestCase):
    def test_refused_or_observably_stale_crop_cannot_certify_or_mix_styles(self):
        for refusal in ('false', 'noop', 'drift'):
            with self.subTest(refusal=refusal):
                lua = mounted_join('idstring')
                lua.globals().refusal = refusal
                lua.execute(r"""
                    local row=E._rows[4]
                    local icon=row._icon_descriptor
                    row:render('test','2',.15,true,icon)
                    local p=row._reveal_cut
                    assert(p._kind=='bitmap' and row:verify())
                    if refusal=='false' then
                        p.set_texture_rect=function() return false end
                        p.texture_rect=false
                    else
                        p.texture_rect=function(self) return unpack(self._texture_rect) end
                        p.set_texture_rect=function() end
                    end
                    if refusal=='drift' then
                        p._texture_rect[2]=0
                        assert(not row:verify(),'drifted slice certified')
                    else
                        assert(not row:animate_recharge('2',.75),'failed crop certified')
                    end
                    row:render('test','2',.75,true,icon)
                    assert(row:verify() and not alive(p))
                    assert(row._cell_left_cut._kind=='rect' and row._reveal_left._kind=='rect')
                    assert(row._value:text()=='2' and row._recharge_reveal:h()==row._root:h()*.75)
                """)

    def test_tinted_tile_and_vertical_slice_share_the_identical_mask(self):
        for fault in ('', 'missing', 'cap', 'crop'):
            with self.subTest(fault=fault):
                mounted_join('idstring',fault).execute(r"""
                    local function check(row,text,p,layer)
                        assert(row:verify() and row._value:text()==text and row._value:visible())
                        assert(row._root:visible() and row._value:layer()>layer)
                        local rv=row._recharge_reveal
                        assert(rv:visible() and rv:alpha()==1 and rv:layer()==layer)
                        assert(math.abs(rv:y()-row._root:h()*(1-p))<.001)
                        assert(math.abs(rv:h()-row._root:h()*p)<.001)
                        local l,b,r=row._reveal_left,row._reveal_bg,row._reveal_cut
                        assert(l and b and r and l:x()==0 and l:w()==b:x() and r:x()==b:x()+b:w())
                        assert(r:x()+r:w()==rv:w() and l:w()==8 and r:w()==8)
                        local skin=cell_fault=='' or (cell_fault=='crop' and p==0)
                        for _,q in ipairs({l,b,r}) do
                            assert(q:y()==0 and q:h()==rv:h() and not q._triangles)
                            assert(q:visible()==(p>0) and q:alpha()==.4 and q:color().g==.63)
                            if q~=b and skin then
                                assert(q._kind=='bitmap' and q:texture_width()==64)
                                if p>0 then
                                    local x,y,w,h=unpack(q._texture_rect)
                                    assert(x==(q==l and 11 or 45) and w==8)
                                    assert(math.abs(h-80*p)<1e-5 and math.abs(y+h-120)<1e-5)
                                end
                            else assert(q._kind=='rect') end
                        end
                        if row._cell_left_cut then
                            for _,side in ipairs({row._cell_left_cut,row._cell_cut}) do
                                assert(side._kind==l._kind and side:visible() and side:w()==8)
                                if skin then
                                    local x,y,w,h=unpack(side._texture_rect)
                                    assert(x==(side==row._cell_left_cut and 11 or 45))
                                    assert(y==40 and w==8 and h==80)
                                end
                            end
                        else assert(skin and row._cell_bg._kind=='bitmap') end
                    end
                    for _,i in ipairs({2,4}) do
                        local row=E._rows[i]
                        local text=row._value:text()
                        assert(text==(i==2 and '3|2' or '2'))
                        local icon=row._icon_descriptor
                        local previous, old_count
                        for _,p in ipairs({0,.001,.1,.5,.5,.99,1}) do
                            row:render('test',text,p,true,icon)
                            check(row,text,p,1)
                            if previous and cell_fault=='' then assert(previous==row._reveal_cut) end
                            previous=row._reveal_cut
                            if p==.5 and old_count then assert(old_count==slice_writes) end
                            if p==.5 then old_count=slice_writes end
                        end
                        if cell_fault=='' then
                            previous.texture_height=function() return 0 end
                            assert(not row:verify())
                            row:render('test',text,.3,true,icon)
                            assert(row:verify() and not alive(previous) and row._reveal_cut._kind=='rect')
                            assert(row._cell_left_cut._kind=='rect' and row._cell_cut._kind=='rect')
                        end
                        row:render('test',text,nil,true,icon)
                        assert(row:verify() and not row._recharge_reveal:visible())
                    end
                """)

    def test_standard_tiles_share_one_atlas_and_wide_cells_keep_exact_cuts(self):
        lua = mounted_join('idstring')
        lua.execute(r'''
            assert(tiles==3 and cell_registrations==1 and cell_queries==2, 'missing atlas reuse')
            local rows=E._rows
            local tile=rows[1]._cell_bg
            for _,i in ipairs({1,3,4}) do
                local row=rows[i]
                local bg=row._cell_bg
                assert(bg._kind=='bitmap' and bg._texture==cell_path and bg:parent()==row._root)
                assert(table.concat(bg._texture_rect,',')=='11,40,42,80')
                assert(bg:alpha()==.72 and bg:w()==row._root:w() and bg:h()==row._root:h())
                assert(not row._cell_left_cut and not row._cell_cut and row:verify())
            end
            local wide=rows[2]
            assert(wide._value:text()=='3|2' and wide._cell_left_cut:w()==8 and wide._cell_cut:w()==8)
            assert(wide._root:w()>42 and wide:verify())
            assert(wide._cell_left_cut._kind=='bitmap' and wide._cell_cut._kind=='bitmap')
            tile:set_alpha(.4)
            assert(not E:verify())
            RT:update(managers.hud,2,.1)
            assert(E:verify() and tile:alpha()==.72 and rows[1]._cell_bg==tile)
            kyohud.settings.hud_scale=.95
            RT:refresh_settings(managers.hud)
            RT:update(managers.hud,3,.1)
            assert(tiles==3 and E:verify() and rows[1]._cell_bg==tile and tile:w()==rows[1]._root:w())
            tile.texture_name=function() return 'wrong' end
            assert(not E:verify())
            RT:update(managers.hud,4,.1)
            assert(E:verify() and not alive(tile) and rows[1]._cell_cut and rows[1]._cell_left_cut)
            assert(rows[3]._cell_bg._kind=='bitmap' and P._gauge._health_value_bg._kind=='bitmap')
            assert(P:verify() and RT:_verify_local_backdrop() and cell_queries==2 and tiles==3)
        ''')

    def test_bad_texture_heights_fall_back_locally_without_retrying_good_tiles(self):
        mounted_join('idstring').execute('''
            local gauge, row = P._gauge, E._rows[1]
            local hp, tile = gauge._health_value_bg, row._cell_bg
            local other, join = E._rows[3]._cell_bg, RT._local_bg_rim
            assert(P:verify() and E:verify() and RT:_verify_local_backdrop())
            assert(hp._kind == 'bitmap' and tile._kind == 'bitmap' and other._kind == 'bitmap')
            RT:update(managers.hud, 7.1, .06)
            RT:update(managers.hud, 7.11, .01)
            assert(gauge._health_value_bg == hp and row._cell_bg == tile)
            tile.texture_height = function() return 0 end
            hp.texture_height = function() return 0 end
            assert(not P:verify() and not E:verify() and not RT:_verify_local_backdrop())
            for i = 1, 3 do
                RT:update(managers.hud, 7.1 + i * .1, .09)
                assert(P:verify() and E:verify() and RT:_verify_local_backdrop())
                assert(P._gauge == gauge and not alive(hp) and not alive(tile))
                assert(gauge._health_value_bg._kind == 'rect' and gauge._armor_value_bg._kind == 'rect')
                assert(row._cell_left_cut and row._cell_cut and E._rows[3]._cell_bg == other)
                assert(RT._local_bg_rim == join and cell_creations == 2 and tiles == 3)
            end
        ''')

    def test_tile_creation_failure_does_not_retry_or_disable_the_values(self):
        lua = mounted_join('', 'tile')
        lua.execute(r'''
            for i=1,5 do RT:update(managers.hud,1+i*.1,.1) end
            assert(tiles==3 and cell_creations==2 and cell_registrations==1)
            assert(P._gauge._health_value_bg._kind=='bitmap' and E:verify() and RT:_verify_local_backdrop())
            for i=1,4 do assert(E._rows[i]._cell_cut and E._rows[i]._cell_left_cut) end
        ''')


class JoinTextureTests(unittest.TestCase):
    def test_composed_layers_clear_screenflash_and_preserve_foreground_order(self):
        for mode in ('idstring', 'missing'):
            for scale in (.95, 1, 1.05):
                with self.subTest(mode=mode, scale=scale):
                    lua = mounted_join(mode, 'missing' if mode == 'missing' else '')
                    lua.globals().scale = scale
                    lua.execute(r'''
                        kyohud.settings.hud_scale=scale
                        RT:refresh_settings(managers.hud)
                        RT:update(managers.hud,2,.1)
                        local bg=RT._local_bg_panel
                        local function layer(p)
                            local level=0
                            while p~=RT._root_panel do
                                level=level+p:layer()
                                p=p:parent()
                            end
                            return level
                        end
                        local function check()
                            assert(RT:_verify_local_backdrop() and bg:visible())
                            local face=layer(RT._local_bg_cut)
                            local rim=layer(RT._local_bg_rim)
                            assert(face > -1 and layer(RT._local_bg_gear)==face, 'screenflash covers a face')
                            assert(layer(RT._local_bg_body)==face and rim>face, 'split footer or rim')
                            assert(layer(P._gauge._armor_bg)>face and layer(P._downs_text)>face)
                            assert(layer(W._cards[2]._mode_bg)>rim and layer(W._cards[2]._ammo_text)>rim)
                            assert(layer(E._rows[1]._cell_bg)>rim and layer(E._rows[1]._value)>rim)
                        end
                        check()
                        bg:set_layer(-1)
                        assert(not RT:_verify_local_backdrop(), 'bad layer accepted')
                        RT:update(managers.hud,2.1,.1)
                        assert(bg==RT._local_bg_panel)
                        check()
                    ''')

    def test_idle_backdrop_checks_each_owner_once_and_still_rejects_lost_coverage(self):
        for mode in ('idstring', 'missing'):
            with self.subTest(mode=mode):
                lua = mounted_join(mode, 'missing' if mode == 'missing' else '')
                lua.execute(r'''
                    assert(RT:_verify_local_backdrop())
                    local checks = {}
                    for _,module in ipairs({P,W,E}) do
                        local verify = module.verify
                        module.verify = function(self,...)
                            checks[self] = (checks[self] or 0) + 1
                            return verify(self,...)
                        end
                    end
                    assert(RT:_present_local_backdrop())
                    assert(checks[P]==1 and checks[W]==1 and checks[E]==1, 'duplicated owner checks')
                    E._root:set_visible(false)
                    assert(not RT:_present_local_backdrop() and not RT._local_backdrop_verified)
                    E._root:set_visible(true)
                    assert(RT:_present_local_backdrop() and RT:_verify_local_backdrop())
                ''')

    def test_join_height_loss_retires_bitmap_without_sampling_world_layers(self):
        mounted_join().execute('''
            local bg, join = RT._local_bg_panel, RT._local_bg_rim
            local reads = 0
            assert(join._kind == 'bitmap' and RT:_verify_local_backdrop())
            for _, p in ipairs({RT._local_bg_cut, RT._local_bg_gear, RT._local_bg_body, join}) do
                p.world_layer = function() reads = reads + 1; return 10 end
            end
            RT:update(managers.hud, 7.1, .05)
            RT:update(managers.hud, 7.11, .01)
            assert(RT:_verify_local_backdrop() and RT._local_bg_rim == join and reads == 0)
            join.texture_height = function() return 0 end
            assert(not RT:_verify_local_backdrop())
            RT:update(managers.hud, 7.2, .09)
            assert(RT:_verify_local_backdrop() and RT._local_bg_panel == bg and not alive(join))
            local mesh = assert(RT._local_bg_rim)
            assert(mesh._kind=='rect' and mesh:visible() and mesh:w()>0)
            RT:update(managers.hud, 7.3, .1)
            assert(RT._local_bg_rim == mesh and creations == 1 and reads == 0)
        ''')

    def test_diesel_texture_key_is_resolved_only_at_mount(self):
        lua = mounted_join('idstring')
        lua.execute(r'''
            local join=RT._local_bg_rim
            assert(registrations==1 and creations==1 and join:texture_name():key()==457)
            local old=RT._local_bg_panel
            for i=1,10 do RT:update(managers.hud,1+i*.1,.1) end
            assert(RT:_verify_local_backdrop() and RT._local_bg_rim==join)
            assert(resolutions==1, 're-resolved the texture on the stable path')
            ModPath='another_mod/'
            RT:rebuild(managers.hud)
            assert(not alive(old) and RT:_verify_local_backdrop() and RT._local_bg_rim~=join)
            assert(registrations==1 and creations==2 and RT._local_bg_rim:texture_name():key()==457)
            RT._local_bg_rim.texture_name=function() return {key=function() return 888 end} end
            assert(not RT:_verify_local_backdrop(), 'must check the live texture key')
            RT:update(managers.hud,3,.1)
            assert(RT:_verify_local_backdrop() and RT._local_bg_rim._kind=='rect')
        ''')

    def test_corrupt_files_never_reach_the_loader(self):
        for fault in ('format','truncated','cube','io'):
            with self.subTest(fault=fault):
                lua = mounted_join(fault)
                lua.execute(r'''
                    assert(closed and registrations==0 and creations==0 and not ignored,
                           'invalid DDS reached SuperBLT')
                    assert(RT:_verify_local_backdrop() and RT._local_bg_rim._kind=='rect')
                ''')

    def test_dds_header_colours_opening_and_filtered_edges(self):
        data = DDS.read_bytes()
        from generate_player_join import make_dds
        self.assertEqual(data, make_dds())
        header = struct.unpack_from('<32I', data)
        self.assertEqual(data[:4], b'DDS ')
        self.assertEqual(header[1:8], (124, 0x100f, 128, 64, 256, 0, 1))
        self.assertEqual(header[19:28], (32, 0x41, 0, 32, 0xff0000, 0xff00, 0xff, 0xff000000, 0x1000))
        self.assertEqual(len(data), 128 + 64 * 128 * 4)
        for y in range(128):
            row = data[128 + y * 256:128 + (y + 1) * 256]
            self.assertEqual(row[:4], bytes((34, 26, 18, 232)))
            self.assertEqual(row[-4:], bytes((34, 26, 18, 232)))
            alpha = row[3::4]
            clear = [i for i, a in enumerate(alpha) if not a]
            self.assertGreaterEqual(len(clear), 7)
            self.assertEqual(clear, list(range(clear[0], clear[-1] + 1)))
            if 12 <= y < 116:
                axis = 24 + (49 - (y + .5) * 98 / 128) * 26 / 98
                self.assertAlmostEqual((clear[0] + clear[-1] + 1) * 24 / 64, axis, delta=.5)
                self.assertLessEqual(len(clear), 9)
                self.assertTrue(any(0 < v < 224 for v in alpha[:clear[0]]))
                self.assertTrue(any(0 < v < 224 for v in alpha[clear[-1]+1:]))

    def test_join_is_a_single_persistent_strip_between_two_flats(self):
        lua = mounted_join()
        lua.execute(r'''
            assert(registrations==1 and creations==1, 'expected a registered DDS bitmap')
            assert(registered[1]==expected_texture and registered[2]=='texture' and registered[3]==expected_file)
            assert(ignored[1]==expected_texture and ignored[2]=='texture')
            local bg=RT._local_bg_panel
            local left,right,join=RT._local_bg_cut,RT._local_bg_gear,RT._local_bg_rim
            local function check()
                assert(RT:_verify_local_backdrop() and bg:visible() and W:verify() and E:verify())
                local g=RT:_local_backdrop_geometry()
                assert(join:texture_name()==expected_texture and join:alpha()==1 and join:color().r==1)
                assert(not left._triangles and not right._triangles and not RT._local_straight_join)
                assert(math.abs(join:w()-48*g.e)<.01 and math.abs(join:x()+join:w()/2-g.axis)<.01)
                assert(left:x()==0 and math.abs(left:w()-join:x())<.01)
                assert(math.abs(right:x()-join:x()-join:w())<.01 and math.abs(right:x()+right:w()-bg:w())<.01)
                for _,p in ipairs({left,right,join}) do
                    assert(p:visible() and p:y()==g.extra and p:h()==g.upper)
                end
                assert(RT._local_bg_body:y()>join:y()+join:h())
                assert(left==RT._local_bg_cut and right==RT._local_bg_gear and join==RT._local_bg_rim)
            end
            check()
            local lookups=queries
            local x=join:x()
            for i=1,5 do
                inventory:_native_set_equipped(i%2+1)
                RT:update(managers.hud,1+i*.1,.1)
                check(); assert(join:x()==x)
            end
            managers.player:_native_remove_equipment('trip_mine')
            RT:update(managers.hud,2,.1)
            check(); assert(join:x()>x)
            RT._parent_panel:set_shape(0,0,1280,720)
            kyohud.settings.hud_scale=.95
            RT:refresh_settings(managers.hud)
            RT:update(managers.hud,3,.1)
            check(); assert(queries==lookups and registrations==1 and creations==1)
            join:set_alpha(.2)
            assert(not RT:_verify_local_backdrop())
            RT:update(managers.hud,4,.1)
            check()
            join.texture_name=function() return 'lost' end
            assert(not RT:_verify_local_backdrop())
            RT:update(managers.hud,5,.1)
            assert(RT:_verify_local_backdrop() and RT._local_bg_cut._kind=='rect' and not alive(join))
            assert(RT._local_bg_panel==bg and not alive(left) and not alive(right))
        ''')

    def test_missing_or_unusable_texture_keeps_the_open_straight_join(self):
        for fault in ('missing','register','db','factory','dimensions','texture'):
            with self.subTest(fault=fault):
                lua = mounted_join(fault)
                lua.execute(r'''
                    assert(RT:_verify_local_backdrop() and RT._local_bg_gear._kind=='rect')
                    assert(registrations==(fault=='missing' and 0 or 1))
                    local attempted=fault=='factory' or fault=='dimensions' or fault=='texture'
                    assert(creations==(attempted and 1 or 0))
                    local lookups, count, registered_count = queries, creations, registrations
                    for i=1,10 do RT:update(managers.hud,1+i*.1,.1) end
                    assert(queries==lookups and registrations==registered_count and creations==count)
                    assert(RT:_verify_local_backdrop() and RT._local_bg_rim._kind=='rect')
                ''')
