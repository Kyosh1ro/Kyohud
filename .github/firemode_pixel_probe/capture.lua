-- Dev-only SuperBLT keybind. No updater, native writes, lease repairs or screenshot capture.
local function emit(s)
    if type(log) == "function" then log("[KyoHUD][FiremodePixels] " .. s) end
end
local function get(o, k, ...)
    if not o then return nil end
    local ok, a, b, c, d = pcall(function(obj, key, ...) return obj[key](obj, ...) end, o, k, ...)
    if ok then return a, b, c, d end
end
local function live(o)
    if not o then return false end
    local ok, result = pcall(alive, o)
    return ok and result == true
end
local function value(v)
    if v == nil then return "?" end
    return (tostring(v):gsub("[%c]", " "):sub(1, 96))
end
local function child(p, name)
    local o = get(p, "child", name)
    if live(o) and get(o, "parent") == p then return o end
end
local function bounds(o)
    local x, y, w, h = get(o, "world_shape")
    if type(x) == "number" and type(y) == "number" and type(w) == "number" and type(h) == "number" then
        return string.format("%g,%g,%g,%g", x, y, w, h)
    end
    return "?"
end

-- Numeric readback only: a zero product is not proof of invisible pixels.
local function ancestor_product(o)
    local product = 1
    for _ = 1, 16 do
        if not live(o) then return nil end
        local ok, a, parent = pcall(function(p) return p:alpha(), p:parent() end, o)
        if not ok or type(a) ~= "number" or a ~= a or a < 0 or a > 1 then return nil end
        product = product * a
        if parent == nil then return product end
        o = parent
    end
end

local hud = kyohud and kyohud.hud
local mgr = managers and managers.hud
local rt = hud and hud.runtime
local root = rt and rt._root_panel
if not mgr or not rt or not rt._mounted or rt._manager ~= mgr or not live(root) or IS_VR == true
    or child(rt._parent_panel, "kyohud_root_panel") ~= root then
    emit("no live desktop KyoHUD root"); return
end
local name = "kyohud_firemode_pixel_probe"
local previous = hud._dev_firemode_pixel_panel
if previous and live(previous) then
    if child(root, name) == previous then
        get(root, "remove", previous)
        if not live(previous) then hud._dev_firemode_pixel_panel = nil end
        return
    end
end
hud._dev_firemode_pixel_panel = nil

local entry = mgr._teammate_panels and HUDManager and mgr._teammate_panels[HUDManager.PLAYER_PANEL]
local W = hud.weapons
local snap = W and W._current_snapshot
local selected = snap and snap.selected
local card = W and W._cards and W._cards[selected]
local badge = card and card._mode_text
local native_player = entry and entry._player_panel
local weapons_panel = child(native_player, "weapons_panel")
emit("state=" .. value(get(managers.player, "current_state")) .. " selected=" .. value(selected)
    .. " badge=" .. value(get(badge, "text")) .. " badge_tree=" .. value(get(badge, "tree_visible"))
    .. " badge_alpha=" .. value(get(badge, "alpha")) .. " badge_product=" .. value(ancestor_product(badge))
    .. " badge_bounds=" .. bounds(badge)
    .. " native_player_matches=" .. value(live(native_player) and child(entry._panel, "player") == native_player))

-- Only KyoHUD's own records, once per keypress; don't build or refresh its lease index.
local group = rt._h5_groups and rt._h5_groups.local_p_w_selector
local tabs = rt._h5_groups and rt._h5_groups.local_p_w_tabs
local records = hud.native_visibility and hud.native_visibility._entries
local held = {}
local function owned(e, g)
    return g and not g._release_pending and entry and g.manager == mgr
        and g.entry_panel == entry._panel and g.root_gen == rt._generation
        and e.owner == g.owner and e.generation == g.generation
end
if type(records) == "table" then
    for i = 1, math.min(256, #records) do
        local e = records[i]
        if (owned(e, group) or owned(e, tabs)) and ((e.property == "alpha" and e.applied_value == 0)
            or (e.property == "visible" and e.applied_value == false)) then
            held[#held + 1] = e
        end
    end
end
local function lease(leaf, g)
    for _, e in ipairs(held) do if e.object == leaf then return "held property=" .. e.property end end
    if g and g._release_pending then return "pending" end
    return (type(records) ~= "table" or #records > 256) and "unknown" or "none"
end
local atlas = "guis/textures/pd2/hud_fireselector"
local known = {atlas, "guis/textures/pd2/hud_tabs", "guis/dlcs/pxp2/textures/pd2/hud_fireselector_volley",
    "guis/dlcs/pxp4/textures/pd2/hud_fireselector_supernova"}
local function texture(leaf)
    local tex = get(leaf, "texture_name")
    if type(tex) == "string" then return value(tex) end
    local key = get(tex, "key")
    if key ~= nil then
        for _, path in ipairs(known) do
            local ok, id = pcall(Idstring, path)
            if ok and get(id, "key") == key then return path end
        end
    end
    return value(key)
end
for slot, kind in ipairs({"secondary", "primary"}) do
    local sel = child(child(weapons_panel, kind .. "_weapon_panel"), "weapon_selection")
    local slot_data = snap and snap.slots and snap.slots[slot]
    for _, key in ipairs({"weapon_selection", "firemode_single", "firemode_auto"}) do
        local leaf = child(sel, key)
        local line = "leaf=" .. kind .. "/" .. key .. " "
        if leaf then
            line = line .. "texture=" .. texture(leaf) .. " blend=" .. value(get(leaf, "blend_mode"))
                .. " visible=" .. value(get(leaf, "visible")) .. " tree=" .. value(get(leaf, "tree_visible"))
                .. " alpha=" .. value(get(leaf, "alpha")) .. " ancestor_product=" .. value(ancestor_product(leaf))
                .. " bounds=" .. bounds(leaf) .. " lease=" .. lease(leaf, key == "weapon_selection" and tabs or group)
                .. " mode=" .. value(slot_data and slot_data.fire_mode)
        else
            line = line .. "missing"
        end
        emit(line)
    end
end

-- A positive control, an alpha-zero bitmap and a blank tile on identical white backgrounds.
-- The game supplies the original atlas; no game assets are bundled and no native object moves.
local tex, rect = get(tweak_data and tweak_data.hud_icons, "get_icon_data", "firemode_auto")
if tex ~= atlas or type(rect) ~= "table" or #rect ~= 4 then emit("controls unavailable: atlas"); return end
local ok_child, existing = pcall(function() return root:child(name) end)
if not ok_child or existing then emit("controls unavailable: name"); return end
local panel
local ok = pcall(function()
    local width, height = 216, 64
    panel = root:panel({name=name, layer=100, w=width, h=height,
        x=math.floor((root:w()-width)/2), y=math.floor(root:h()*.26)})
    for i, label in ipairs({"100 %", "0 %", "VIDE"}) do
        local x = (i-1)*72
        panel:rect({name="tile_"..i, x=x, y=0, w=70, h=height, color=Color(1,1,1), layer=0})
        panel:text({name="label_"..i, x=x, y=42, w=70, h=22, text=label, align="center", vertical="center",
            font="fonts/font_medium_mf", font_size=16, color=Color(0,0,0), layer=2})
        if i < 3 then
            local b = panel:bitmap({name="sample_"..i, x=x+27, y=3, w=16, h=36, blend_mode="mul",
                texture=tex, texture_rect=rect, color=Color(1,1,1), visible=true, layer=1})
            b:set_alpha(i == 1 and 1 or 0)
        end
    end
end)
if live(panel) and child(root, name) == panel then
    hud._dev_firemode_pixel_panel = panel
    if not ok then
        get(root, "remove", panel)
        if not live(panel) then hud._dev_firemode_pixel_panel = nil end
    end
end
if ok and hud._dev_firemode_pixel_panel == panel and live(panel) then
    local a, b = child(panel, "sample_1"), child(panel, "sample_2")
    emit("controls: atlas=" .. tex .. " alpha=" .. value(get(a, "alpha")) .. "/" .. value(get(b, "alpha"))
        .. " blend=" .. value(get(a, "blend_mode")) .. "/" .. value(get(b, "blend_mode")) .. " third=blank")
else
    emit("controls unavailable: construction")
end
