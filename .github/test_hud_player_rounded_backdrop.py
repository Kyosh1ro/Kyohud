"""Measure the live fallback faces, not their layout descriptor."""
import unittest
from test_hud_revised_e_composition import _crew_lua, SETUP, mounted


class RoundedBackdropGeometryTests(unittest.TestCase):

    def test_partial_join_removal_retries_without_adopting_foreign_rim(self):
        lua = mounted()
        lua.execute(r'''
            assert(RT:_verify_local_backdrop())
            local bg, left, right = RT._local_bg_panel, RT._local_bg_cut, RT._local_bg_gear
            local remove = bg.remove
            bg.remove = function(self, part)
                if part ~= right then return remove(self, part) end
            end
            managers.player:_native_remove_equipment('trip_mine')
            RT:update(managers.hud, 2, .1)
            assert(not bg:visible() and not alive(left) and alive(right))
            assert(P:verify() and W:verify() and E:verify())
            bg.remove = remove
            RT:update(managers.hud, 3, .1)
            assert(not alive(right) and RT:_verify_local_backdrop(), 'retry failed join retirement')

            local rim = RT._local_bg_rim
            local name = rim:name()
            bg:remove(rim)
            local foreign = bg:rect({name=name, x=37, w=15, h=10})
            foreign:set_alpha(.47)
            RT:update(managers.hud, 4, .1)
            assert(not bg:visible() and alive(foreign) and bg:child(name)==foreign)
            assert(foreign:x()==37 and foreign:alpha()==.47 and RT._local_bg_rim~=foreign)
            bg:remove(foreign)
            RT:update(managers.hud, 5, .1)
            assert(RT:_verify_local_backdrop() and RT._local_bg_panel==bg)
        ''')

    def test_only_moving_the_panel_does_not_rebuild_fractional_join(self):
        lua = mounted()
        lua.execute(r'''
            kyohud.settings.hud_scale=1.049
            RT:refresh_settings(managers.hud)
            assert(RT:_verify_local_backdrop())
            local bg, left, right, rim = RT._local_bg_panel, RT._local_bg_cut, RT._local_bg_gear, RT._local_bg_rim
            local old_x=bg:x()
            RT._parent_panel:set_shape(0,0,2560,1080)
            RT:refresh_settings(managers.hud)
            assert(RT:_verify_local_backdrop() and math.abs(bg:x()-old_x-640)<.05)
            assert(left==RT._local_bg_cut and right==RT._local_bg_gear and rim==RT._local_bg_rim,
                'world position is not part of local join geometry')
        ''')

    def test_open_seam_and_heart_count_containment(self):
        for width, height in ((1920, 1080), (1680, 1050), (1280, 720), (2560, 1440), (3440, 1440)):
            for scale in (.95, 1, 1.0041298879984, 1.05):
                with self.subTest(width=width, height=height, scale=scale):
                    lua = mounted()
                    lua.globals().pw = width
                    lua.globals().ph = height
                    lua.globals().requested_scale = scale
                    lua.execute(r'''
                        RT._parent_panel:set_shape(0, 0, pw, ph)
                        kyohud.settings.hud_scale = requested_scale
                        RT:refresh_settings(managers.hud)
                        RT:update(managers.hud, 2, .06)
                        local e = math.min(pw / 1920, ph / 1080) * requested_scale
                        local ge = (360 / 440) * e
                        local bg = RT._local_bg_panel
                        local body = RT._local_bg_body
                        local cut = RT._local_bg_cut
                        assert(bg ~= nil, 'RED: shared backdrop exists')
                        local bgw = bg:w()
                        local bgh = bg:h()
                        assert(body:y() > cut:h(), 'a full-height rectangle would seal the seam')
                        assert(body:x() == 0 and math.abs(body:w()-bgw)<.05)
                        assert(math.abs(body:y()+body:h()-bgh)<.05)
                        local gear, rim = assert(RT._local_bg_gear), assert(RT._local_bg_rim)
                        for _,face in ipairs({cut,gear,rim}) do
                            assert(face:visible() and face._kind=='rect' and face:y()==0)
                            assert(not face._triangles and math.abs(face:h()-76*e)<.05)
                            assert(face:w()>0 and face:x()>=0 and face:x()+face:w()<=bgw+.01)
                        end
                        local last=W._cards[1]._root
                        local a=W._root:x()+last:x()+last:w()-bg:x()
                        local b=E._root:x()-bg:x()
                        local x,z=cut:x()+cut:w(),gear:x()
                        assert(cut:x()==0 and math.abs(z+gear:w()-bgw)<.01)
                        assert(x>a and z<b,'join crosses a content cell')
                        assert(math.abs(z-x-7*e)<.01,'open seam')
                        assert(math.abs(x+z-a-b)<.01,'wrong axis')
                        assert(math.abs(rim:x()+rim:w()-x)<.01 and math.abs(rim:w()-e)<.01,'internal stroke')
                        local P = kyohud.hud.player
                        assert(P._downs_icon, 'RED: heart icon exists')
                        local hx = P._downs_icon:x()
                        local hy = P._downs_icon:y()
                        local hw = P._downs_icon:w()
                        local hh = P._downs_icon:h()
                        assert(math.abs(hw - 16 * e) < .05 and math.abs(hh - 16 * e) < .05)
                        local nx = P._downs_text:x()
                        local nw = P._downs_text:w()
                        assert(math.abs(nw-32*e)<.05)
                        assert(math.abs(P._gauge.root:x())<.05)
                        assert(math.abs(P._gauge.root:w()-426*e)<.05)
                        local center=P._root:x()+hx+hw/2
                        assert(math.abs(center-E._root:x()-E._root:w()-32*e)<.05)
                        assert(math.abs(P._root:w()-nx-nw-12*e)<.05)
                        assert(math.abs(nx+nw/2-hx-hw/2)<.05)
                        assert(hy+hh<P._downs_text:y())
                        local function world(p, axis)
                            local s = 0
                            while p do
                                s = s + p[axis](p)
                                p = p:parent()
                            end
                            return s
                        end
                        local bg_world_x = world(bg, "x")
                        local bg_world_y = world(gear, "y")
                        local bg_world_r = bg_world_x + bgw
                        local bg_world_b = bg_world_y + gear:h()
                        local heart_world_x = world(P._root, "x") + hx
                        local heart_world_y = world(P._root, "y") + hy
                        local heart_world_r = heart_world_x + hw
                        local heart_world_b = heart_world_y + hh
                        assert(heart_world_x >= bg_world_x - 0.05, 'RED: heart world x inside bg left')
                        assert(heart_world_y >= bg_world_y - 0.05, 'RED: heart world y inside bg top')
                        assert(heart_world_r <= bg_world_r + 0.05, 'RED: heart world right inside bg')
                        assert(heart_world_b <= bg_world_b + 0.05, 'RED: heart world bottom inside bg')
                        local count_world_x = world(P._root, "x") + nx
                        local count_world_y = world(P._root, "y") + P._downs_text:y()
                        local count_world_r = count_world_x + nw
                        local count_world_b = count_world_y + P._downs_text:h()
                        assert(count_world_x >= bg_world_x - 0.05, 'RED: count world x inside bg left')
                        assert(count_world_y >= bg_world_y - 0.05, 'RED: count world y inside bg top')
                        assert(count_world_r <= bg_world_r + 0.05, 'RED: count world right inside bg')
                        assert(count_world_b <= bg_world_b + 0.05, 'RED: count world bottom inside bg')
                        assert(P:verify(), 'RED: P verify')
                        assert(RT:_verify_local_backdrop(), 'RED: RT backdrop verify')
                    ''')

    def test_join_identity_stable_then_corrupted_shape_rejected_then_repaired(self):
        lua = mounted()
        lua.execute(r'''
            local cut = RT._local_bg_cut
            assert(cut._kind=='rect' and not cut._triangles)
            local original_Vector3 = Vector3
            local allocations = 0
            Vector3 = function(...) allocations = allocations + 1; return original_Vector3(...) end
            for i = 1, 5 do
                RT:update(managers.hud, 1 + i * 0.1, 0.06)
                assert(RT:_verify_local_backdrop(), 'RED: backdrop stable at step ' .. i)
            end
            assert(allocations == 0, 'RED: no Vector3 allocations during unchanged updates')
            assert(RT._local_bg_cut == cut, 'RED: same cut object after stable updates')
            assert(not cut._triangles and cut._kind=='rect')
            Vector3 = original_Vector3
            local body = RT._local_bg_body
            body:set_shape(body:x() + 50, body:y(), body:w(), body:h())
            assert(not RT:_verify_local_backdrop(), 'RED: corrupted body shape rejected')
            RT:update(managers.hud, 2, .06)
            assert(RT:_verify_local_backdrop(), 'RED: repaired by ordinary update')
            assert(RT._local_bg_body == body, 'RED: same body primitive after repair')
            assert(RT._local_bg_cut == cut, 'RED: same cut primitive after repair')
            local cut2 = RT._local_bg_cut
            local sx, sy, sw, sh = cut2:x(), cut2:y(), cut2:w(), cut2:h()
            cut2:set_shape(sx + 99, sy, sw, sh)
            assert(not RT:_verify_local_backdrop(), 'RED: corrupted cut shape rejected')
            RT:update(managers.hud, 3, .06)
            assert(RT:_verify_local_backdrop(), 'RED: cut repaired by ordinary update')
            assert(RT._local_bg_cut == cut2, 'RED: same cut identity after shape repair')
        ''')


    def test_native_construction_bounds_bg_panel_and_cut_rect(self):
        lua, crew_ok, weapons_ok, equipment_ok = _crew_lua()
        assert crew_ok and weapons_ok and equipment_ok
        lua.execute(r'''
            local Panel_mt = getmetatable(panel_double)
            local orig_panel = Panel_mt.__index.panel
            local orig_rect = Panel_mt.__index.rect
            captured_bg_panels = {}
            captured_cut_rects = {}
            captured_bg_cfgs = {}
            captured_cut_cfgs = {}
            Panel_mt.__index.panel = function(self, cfg)
                if type(cfg) == "table" and cfg.name == "kyohud_shared_bg_panel" then
                    local snap = {x=cfg.x, y=cfg.y, w=cfg.w, h=cfg.h}
                    captured_bg_cfgs[#captured_bg_cfgs + 1] = snap
                end
                local ch = orig_panel(self, cfg)
                if type(cfg) == "table" and cfg.name == "kyohud_shared_bg_panel" then
                    captured_bg_panels[#captured_bg_panels + 1] = ch
                end
                return ch
            end
            Panel_mt.__index.rect = function(self, cfg)
                if type(cfg) == "table" and cfg.name == "kyohud_shared_bg_cut" then
                    local snap = {x=cfg.x, y=cfg.y, w=cfg.w, h=cfg.h}
                    captured_cut_cfgs[#captured_cut_cfgs + 1] = snap
                end
                local ch = orig_rect(self, cfg)
                if type(cfg) == "table" and cfg.name == "kyohud_shared_bg_cut" then
                    captured_cut_rects[#captured_cut_rects + 1] = ch
                end
                return ch
            end
        ''')
        lua.execute(SETUP)
        lua.execute(r'''
            assert(#captured_bg_panels >= 1, 'RED: bg panel factory captured')
            assert(#captured_bg_cfgs >= 1, 'RED: bg panel cfg captured')
            local bg = RT._local_bg_panel
            assert(bg == captured_bg_panels[1], 'RED: captured bg panel is RT bg')
            local bgx = bg:x()
            local bgy = bg:y()
            local bgw = bg:w()
            local bgh = bg:h()
            assert(type(bgx) == 'number' and bgx == bgx and bgx ~= math.huge and bgx ~= -math.huge, 'RED: bg panel x finite')
            assert(type(bgy) == 'number' and bgy == bgy and bgy ~= math.huge and bgy ~= -math.huge, 'RED: bg panel y finite')
            assert(type(bgw) == 'number' and bgw == bgw and bgw ~= math.huge and bgw ~= -math.huge, 'RED: bg panel w finite')
            assert(type(bgh) == 'number' and bgh == bgh and bgh ~= math.huge and bgh ~= -math.huge, 'RED: bg panel h finite')
            assert(bgx >= 0, 'RED: bg panel x non-negative')
            assert(bgy >= 0, 'RED: bg panel y non-negative')
            assert(bgw > 0, 'RED: bg panel w positive')
            assert(bgh > 0, 'RED: bg panel h positive')

            local first_bg_cfg = captured_bg_cfgs[1]
            assert(type(first_bg_cfg.x) == 'number' and first_bg_cfg.x == first_bg_cfg.x, 'RED: first bg_cfg x explicit number')
            assert(type(first_bg_cfg.y) == 'number' and first_bg_cfg.y == first_bg_cfg.y, 'RED: first bg_cfg y explicit number')
            assert(type(first_bg_cfg.w) == 'number' and first_bg_cfg.w == first_bg_cfg.w and first_bg_cfg.w > 0, 'RED: first bg_cfg w explicit number')
            assert(type(first_bg_cfg.h) == 'number' and first_bg_cfg.h == first_bg_cfg.h and first_bg_cfg.h > 0, 'RED: first bg_cfg h explicit number')
            assert(math.abs(first_bg_cfg.x - bgx) < .05, 'RED: first bg_cfg x equals actual bg x')
            assert(math.abs(first_bg_cfg.y - bgy) < .05, 'RED: first bg_cfg y equals actual bg y')
            assert(math.abs(first_bg_cfg.w - bgw) < .05, 'RED: first bg_cfg w equals actual bg w')
            assert(math.abs(first_bg_cfg.h - bgh) < .05, 'RED: first bg_cfg h equals actual bg h')

            assert(#captured_cut_rects >= 1, 'RED: cut rect factory captured')
            assert(#captured_cut_cfgs >= 1, 'RED: cut rect cfg captured')
            local cut = RT._local_bg_cut
            assert(cut == captured_cut_rects[1], 'RED: captured cut is RT cut')
            assert(math.abs(cut:x() - 0) < .05, 'RED: cut rect constructor x=0')
            assert(math.abs(cut:y() - 0) < .05, 'RED: cut rect constructor y=0')
            assert(cut:w()<bgw and math.abs(cut:w()-RT:_local_backdrop_geometry().axis+3.5)<.05, 'RED: cut rect constructor w before gap')
            assert(math.abs(cut:h() - 76) < .05 and cut:h()<bgh, 'upper join height')

            local first_cut_cfg = captured_cut_cfgs[1]
            assert(type(first_cut_cfg.x) == 'number' and first_cut_cfg.x == first_cut_cfg.x, 'RED: first cut_cfg x explicit number')
            assert(type(first_cut_cfg.y) == 'number' and first_cut_cfg.y == first_cut_cfg.y, 'RED: first cut_cfg y explicit number')
            assert(type(first_cut_cfg.w) == 'number' and first_cut_cfg.w == first_cut_cfg.w and first_cut_cfg.w > 0, 'RED: first cut_cfg w explicit number')
            assert(type(first_cut_cfg.h) == 'number' and first_cut_cfg.h == first_cut_cfg.h and first_cut_cfg.h > 0, 'RED: first cut_cfg h explicit number')
            assert(math.abs(first_cut_cfg.x - 0) < .05, 'RED: first cut_cfg x equals 0')
            assert(math.abs(first_cut_cfg.y - 0) < .05, 'RED: first cut_cfg y equals 0')
            assert(math.abs(first_cut_cfg.w - cut:w()) < .05, 'RED: first cut_cfg w equals cut width')
            assert(math.abs(first_cut_cfg.h - cut:h()) < .05, 'constructor matches upper join')

            local rect_count_before = #captured_cut_rects
            local cfg_count_before = #captured_cut_cfgs

            RT._parent_panel:set_shape(0, 0, 1680, 1050)
            kyohud.settings.hud_scale = 1.0
            RT:refresh_settings(managers.hud)
            RT:update(managers.hud, 2, .06)

            assert(#captured_cut_rects > rect_count_before, 'RED: cut rect recreated after resize')
            assert(#captured_cut_cfgs > cfg_count_before, 'RED: cut rect cfg recreated after resize')
            local new_cut = captured_cut_rects[#captured_cut_rects]
            local new_bg = RT._local_bg_panel
            local new_bgw = new_bg:w()
            local new_bgh = new_bg:h()
            assert(new_cut ~= cut, 'RED: new cut is different object after resize')
            assert(math.abs(new_cut:x() - 0) < .05, 'RED: new cut rect constructor x=0')
            assert(math.abs(new_cut:y() - 0) < .05, 'RED: new cut rect constructor y=0')
            assert(new_cut:w()<new_bgw and math.abs(new_cut:w()-RT:_local_backdrop_geometry().axis+3.5*W._layout_cache.e) < .05, 'RED: new cut rect constructor w matches new cut')
            assert(math.abs(new_cut:h() - 76*W._layout_cache.e) < .05 and new_cut:h()<new_bgh)

            local last_cut_cfg = captured_cut_cfgs[#captured_cut_cfgs]
            assert(math.abs(last_cut_cfg.x - 0) < .05, 'RED: last cut_cfg x equals 0')
            assert(math.abs(last_cut_cfg.y - 0) < .05, 'RED: last cut_cfg y equals 0')
            assert(math.abs(last_cut_cfg.w - new_cut:w()) < .05, 'RED: last cut_cfg w equals new cut width')
            assert(math.abs(last_cut_cfg.h - new_cut:h()) < .05, 'resized constructor matches join')
        ''')

    def test_backdrop_margin_and_content_origin_alignment(self):
        for width, height in ((1920, 1080), (1680, 1050), (1280, 720)):
            for scale in (.95, 1, 1.05):
                with self.subTest(width=width, height=height, scale=scale):
                    lua = mounted()
                    lua.globals().pw = width
                    lua.globals().ph = height
                    lua.globals().requested_scale = scale
                    lua.execute(r'''
                        RT._parent_panel:set_shape(0, 0, pw, ph)
                        kyohud.settings.hud_scale = requested_scale
                        RT:refresh_settings(managers.hud)
                        RT:update(managers.hud, 2, .06)
                        local e = math.min(pw / 1920, ph / 1080) * requested_scale
                        local bg = RT._local_bg_panel
                        local W_root = W._root
                        local P_root = P._root
                        local gauge = P._gauge
                        assert(bg ~= nil, 'RED: shared backdrop exists')
                        assert(W_root ~= nil and P_root ~= nil, 'RED: W and P roots exist')
                        assert(P:verify(), 'RED: P verify')
                        assert(W:verify(), 'RED: W verify')
                        assert(math.abs(bg:x() - W_root:x()) < .05,
                            'RED: bg x == W root x, got bg_x=' .. bg:x() .. ' W_x=' .. W_root:x())
                        assert(math.abs(bg:w()-W_root:w()-46*e)<.05,'44e downs column + 2e margin')
                        assert(math.abs(gauge.root:w() - 426 * e) < .05, 'RED: gauge w426e')
                        local avbg = gauge._armor_value_bg
                        assert(avbg ~= nil, 'RED: armor value bg exists')
                        local armor_cell_world_right = P_root:x() + gauge.root:x() + avbg:x() + avbg:w()
                        local function world_x(p)
                            local s = 0
                            while p do
                                s = s + p:x()
                                p = p:parent()
                            end
                            return s
                        end
                        local bg_world_right = world_x(bg) + bg:w()
                        local W_world_right = world_x(W_root) + W_root:w()
                        local margin = bg_world_right - W_world_right
                        assert(margin >= 2 * e - .05,
                            'RED: backdrop margin >= 2e, got ' .. margin .. ' expected >= ' .. 2 * e)
                        assert(math.abs(margin-46*e)<.05,'downs column plus right margin')
                        assert(math.abs(bg_world_right-world_x(P_root)-P_root:w())<.05)
                    ''')


if __name__ == '__main__':
    unittest.main()
