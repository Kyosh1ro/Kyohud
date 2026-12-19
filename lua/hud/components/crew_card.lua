kyohud = kyohud or {}
Kyosh1roHUD = Kyosh1roHUD or kyohud
if Kyosh1roHUD ~= kyohud then
    Kyosh1roHUD = kyohud
end

kyohud.hud = kyohud.hud or {}

local FONT = "fonts/font_medium_mf"

local WHITE = Color(1, 1, 1)
local DIM = Color(0.7, 0.7, 0.7)
local HP_HI = Color(0.2, 0.8, 0.2)
local HP_MID = Color(1, 0.85, 0.2)
local HP_LO = Color(0.9, 0.2, 0.2)
local ARMOR_CLR = Color(0.4, 0.6, 0.9)
local WARN = Color(1, 0.85, 0.2)
local BAR_BG = Color(0.15, 0.15, 0.15)
local BACKDROP = Color(0.02, 0.025, 0.03)
local HP_TRACK_SHADE = 0.25
local CREW_RED = Color(1, 111 / 255, 101 / 255)
local CREW_RED_TRACK = Color(103 / 255, 42 / 255, 42 / 255)
local RANK_CLR = Color(166 / 255, 171 / 255, 177 / 255)
local FIXED_BLUE = Color(0.35, 0.70, 0.95)
local INTERACT_FILL = Color(1, 0.60, 0.10)
local INTERACT_FILL_ALPHA = 0.45

local STATE_HEADER_E = 30
local STATE_BG_H_E = 28
local STATE_TEXT_Y_E = 2
local STATE_TEXT_H_E = 24
local STATE_TEXT_FONT_E = 18
local STATE_ICON_SZ_E = 38
local RECHARGE = Color(0.82, 0.87, 0.90)
local STROKE_W_E = 1
local STROKE_CLR = Color(0.7, 0.2, 0.18)
local STROKE_ALPHA = 0.3
local COND_CLR = Color(0.9, 0.25, 0.2)

local DECK_ORANGE = Color(1, 0.60, 0.10)
local DECK_BLUE = Color(0.35, 0.70, 0.95)
local MANIAC_TOTAL_CLR = Color(0.15, 0.35, 0.70)
local MANIAC_CURRENT_CLR = Color(0.35, 0.65, 1.0)
local DECK_YELLOW = Color(1, 0.85, 0.20)
local DECK_RED = Color(1, 0.20, 0.15)
local DECK_GREEN = Color(0.25, 0.85, 0.35)
local DECK_CYAN = Color(0.20, 0.85, 0.90)
local DECK_BAR_BG = Color(0.10, 0.10, 0.12)

local DECK_PRIM_KEYS = {
    "_deck_hacker_fill", "_deck_hacker_text",
    "_deck_absorb_top", "_deck_absorb_bottom",
    "_deck_absorb_left", "_deck_absorb_right",
    "_deck_absorb_armor", "_deck_absorb_hp",
    "_deck_dodge", "_deck_dodge_text",
    "_deck_maniac", "_deck_maniac_bg",
    "_deck_stoic_bg", "_deck_stoic_fill", "_deck_stoic_text",
    "_deck_copr_bg", "_deck_copr_fill", "_deck_copr_text",
    "_deck_delayed_armor", "_deck_delayed_health",
    "_deck_damage_top", "_deck_damage_bottom",
    "_deck_damage_left", "_deck_damage_right",
}

local NORMALIZE_ALPHA_KEYS = {
    "_name_text", "_peer_dot", "_rank_text",
    "_hp_bg", "_health_fill", "_health_text",
    "_ar_bg", "_armor_fill", "_armor_text", "_weapon_text",
    "_reserve_text", "_inactive_ammo_text",
    "_equipment_text", "_cables_text", "_projectile_text",
    "_deployable_icon", "_cables_icon", "_projectile_icon",
    "_interaction_text", "_status_text",
    "_downs_icon", "_downs_text", "_downs_label",
}

local RH = {0.20, 0.17, 0.16, 0.17, 0.15, 0.15}

local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

local function clamp01(v)
    if not finite(v) then return 1 end
    if v < 0 then return 0 end
    if v > 1 then return 1 end
    return v
end

local function live(p)
    if p == nil or type(alive) ~= "function" then return false end
    local ok, result = pcall(alive, p)
    return ok and result == true
end

-- A single float32 round-trip can differ by up to 2^-24 in relative
-- terms. Keep zero exact; never use the much wider layout proof tolerance.
local function same_float(actual, wanted)
    return actual == wanted or (finite(actual) and math.abs(actual - wanted) <= math.abs(wanted) * 6e-8)
end

-- Read a fresh Diesel tuple for each paint and each proof. Never use a
-- previously rendered box in place of the live bounds, even within a tick.
local function live_shape(p)
    local get = p.shape
    if get ~= nil then return get(p) end
    return p:x(), p:y(), p:w(), p:h()
end

local function shape(p, x, y, w, h)
    local px, py, pw, ph = live_shape(p)
    if not same_float(px, x) or not same_float(py, y)
        or not same_float(pw, w) or not same_float(ph, h) then
        p:set_shape(x, y, w, h)
        return -- a setter is not proof; _fit must read the resulting bounds
    end
    return pw, ph
end

-- Font is immutable in the constructor. Do not call Diesel's font()/set_font()
-- bindings here, including for readback.
local function set_font_size(p, size)
    if not same_float(p:font_size(), size) then p:set_font_size(size) end
end

local function set_alpha(p, alpha)
    -- Diesel stores floats. A readback of .3 or .65 need not be bit exact.
    if alpha == 1 then
        if p:alpha() ~= 1 then p:set_alpha(1) end
    else
        local actual = p:alpha()
        if not finite(actual) or math.abs(actual - alpha) > 0.00001 then p:set_alpha(alpha) end
    end
end

local function remove_owned(parent, root)
    if not live(parent) or not live(root) then return end
    pcall(function()
        if parent:child(root:name()) == root then
            parent:remove(root)
        end
    end)
end

local function near(a, b)
    return finite(a) and finite(b) and math.abs(a - b) <= 0.5
end

local function matches_shape(p, box)
    local x, y, w, h = live_shape(p)
    return near(x, box.x) and near(y, box.y) and near(w, box.w) and near(h, box.h)
end

local function color_near(a, b)
    return finite(a) and finite(b) and math.abs(a - b) <= 0.02
end

local function trim_utf8(text)
    local n = #text
    while n > 0 and text:byte(n) >= 128 and text:byte(n) < 192 do
        n = n - 1
    end
    return text:sub(1, n - 1)
end

local ROMAN_VALS = {1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1}
local ROMAN_SYMS = {"M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"}
local ROMAN_MAX = 3999

local _roman_cache = {}
local function to_roman(num)
    if _roman_cache[num] then return _roman_cache[num] end
    if not finite(num) or num <= 0 or num > ROMAN_MAX then return nil end
    local n = math.floor(num)
    local r = ""
    for i = 1, #ROMAN_VALS do
        while n >= ROMAN_VALS[i] do
            r = r .. ROMAN_SYMS[i]
            n = n - ROMAN_VALS[i]
        end
    end
    _roman_cache[num] = r
    return r
end

local function fmt_rank_level(actor)
    if actor.ai then return "" end
    local rank = actor.rank
    local level = actor.level
    local has_rank = finite(rank) and rank > 0
    local has_level = finite(level)
    if has_rank and has_level then
        local roman = to_roman(math.floor(rank))
        if roman then
            return roman .. "\194\183" .. math.floor(level)
        end
        return math.floor(rank) .. "\194\183" .. math.floor(level)
    elseif has_rank then
        local roman = to_roman(math.floor(rank))
        if roman then
            return roman
        end
        return tostring(math.floor(rank))
    elseif has_level then
        return tostring(math.floor(level))
    end
    return ""
end

local function measure(p)
    if type(p.text_rect) ~= "function" then return nil end
    local _, _, w, h = p:text_rect()
    if not (finite(w) and finite(h)) then return nil end
    return w, h
end

local function fmt_pct(ratio)
    if ratio == nil then return "--" end
    if not finite(ratio) then return "--" end
    if ratio < 0 or ratio > 1 then return "--" end
    return math.floor(ratio * 100 + 0.5) .. "%"
end

local function hp_color(ratio)
    if ratio == nil then return DIM end
    if not finite(ratio) then return DIM end
    if ratio > 0.6 then return HP_HI end
    if ratio > 0.3 then return HP_MID end
    return HP_LO
end

local function loc_name(character_name)
    if type(character_name) ~= "string" or character_name == "" then return nil end
    local ok, result = pcall(function()
        return managers.localization:text("menu_" .. character_name)
    end)
    if ok and type(result) == "string" and result ~= "" then
        return result
    end
    return nil
end

local function localized(key, fallback)
    local ok, text = pcall(function() return managers.localization:text(key) end)
    if ok and type(text) == "string" and text ~= "" and text ~= key then return text end
    return fallback or key
end

local function loc_interaction(td)
    if type(td) ~= "string" or td == "" then return td or "?" end
    local ok, text = pcall(function()
        local it = type(tweak_data) == "table" and tweak_data.interaction or nil
        local entry = type(it) == "table" and it[td] or nil
        if type(entry) ~= "table" then return td end
        local key = entry.action_text_id or entry.text_id
        if type(key) ~= "string" or key == "" then return td end
        return managers.localization:text(key)
    end)
    if ok and type(text) == "string" and text ~= "" then return text end
    return td
end

local function fmt_name(actor)
    if actor.ai then
        local display = loc_name(actor.character_name) or actor.name
        return display or "AI"
    end
    local n = actor.name
    if n == nil then return "--" end
    return n
end

local function fmt_ammo_value(v)
    if finite(v) and v >= 0 then
        return string.format("%03d", math.floor(v))
    end
    return "---"
end

local _icon_cache = {}

local function resolve_icon(icon_id)
    if type(icon_id) ~= "string" or icon_id == "" then return nil end
    local cached = _icon_cache[icon_id]
    if cached then return cached end
    -- The HUD may mount before the atlas or DB. Do not cache that as a
    -- missing resource for the rest of the session.
    if not DB or not Idstring or not tweak_data or not tweak_data.hud_icons then return end
    local result = nil
    pcall(function()
        if type(tweak_data) ~= "table" or type(tweak_data.hud_icons) ~= "table" then
            error("no hud_icons")
        end
        local path, rect = tweak_data.hud_icons:get_icon_data(icon_id)
        if type(path) ~= "string" or path == "" then error("bad path") end
        if type(rect) ~= "table" then error("bad rect") end
        local r1, r2, r3, r4 = rect[1], rect[2], rect[3], rect[4]
        if not (finite(r1) and finite(r2) and finite(r3) and finite(r4)) then
            error("bad rect nums")
        end
        if r3 <= 0 or r4 <= 0 then error("bad rect dims") end
        if type(DB) ~= "table" and type(DB) ~= "userdata" then error("no DB") end
        if type(DB.has) ~= "function" then error("no DB.has") end
        local tex_ids = Idstring("texture")
        local path_ids = Idstring(path)
        if not DB:has(tex_ids, path_ids) then error("not in DB") end
        result = {ok = true, texture = path, rect = {r1, r2, r3, r4}}
    end)
    if not result then
        result = {ok = false}
    end
    _icon_cache[icon_id] = result
    return result
end

local function lookup_dep_icon_id(actor)
    local ok, id = pcall(function()
        local dep = actor.equipment and actor.equipment.deployable
        if not dep or not dep.id then return nil end
        local td = tweak_data.equipments[dep.id]
        return td and td.icon or nil
    end)
    return ok and id or nil
end

local function lookup_pj_icon_id(actor)
    local ok, id = pcall(function()
        local pj = actor.equipment and actor.equipment.projectile
        if not pj or not pj.id then return nil end
        local bm = tweak_data.blackmarket
        local tdp = bm and bm.projectiles and bm.projectiles[pj.id]
        return tdp and tdp.icon or nil
    end)
    return ok and id or nil
end

local function fmt_qty(amount)
    if finite(amount) and amount >= 0 then return tostring(math.floor(amount)) end
    return "--"
end

local function fmt_qty_cb(amount)
    if finite(amount) and amount >= 0 then return tostring(math.floor(amount)) end
    if amount == -1 then return "\226\136\158" end
    return ""
end

local function fmt_equipment(actor, di_actual, cb_actual, pj_actual)
    local eq = actor.equipment
    if not eq then return "--", "", "--" end
    local dep = eq.deployable
    local eq_str = "--"
    local dep_suffix
    if di_actual then
        eq_str = fmt_qty(dep and dep.amount)
    elseif dep then
        dep_suffix = " x" .. fmt_qty(dep.amount)
        eq_str = (dep.name_id and localized(dep.name_id) or dep.id or "?") .. dep_suffix
    end
    local cb = eq.cable_ties
    local cb_str = ""
    if cb_actual then
        cb_str = fmt_qty_cb(cb and cb.amount)
    elseif cb and finite(cb.amount) and cb.amount >= 0 then
        cb_str = "x" .. math.floor(cb.amount)
    elseif cb and cb.amount == -1 then
        cb_str = "\226\136\158"
    end
    local pj = eq.projectile
    local pj_str = "--"
    local pj_suffix
    if pj and pj_actual then
        pj_str = fmt_qty(pj.amount)
    elseif pj and finite(pj.amount) and pj.amount >= 0 then
        pj_suffix = " charge" .. math.floor(pj.amount)
        pj_str = (pj.kind or "?") .. pj_suffix
    end
    return eq_str, cb_str, pj_str, dep_suffix, pj_suffix
end

local function fmt_interaction(actor, t)
    local inter = actor.interaction
    if not inter then return "", nil end
    if not inter.enabled then return "", nil end
    if inter.success then return "", nil end
    local td = inter.tweak_data_id or "?"
    local label = loc_interaction(td)
    local dur = inter.duration
    local start = inter.started_t
    if not finite(dur) or dur <= 0 then return label, nil end
    if not finite(start) then return label, nil end
    if not finite(t) then t = 0 end
    local elapsed = t - start
    local frac = math.min(1, math.max(0, elapsed / dur))
    local pct = math.floor(frac * 100)
    return label .. " " .. pct .. "%", frac
end

local function fmt_status(actor)
    if actor.ai == true or actor.condition_icon == "mugshot_normal" then return "" end
    local ct = actor.condition_text
    local cp = actor.phase
    if type(ct) == "string" and ct ~= "" and ct ~= "normal" then return ct end
    if type(cp) == "string" and cp ~= "" and cp ~= "normal" then return cp end
    local icon = actor.condition_icon
    if icon == "mugshot_downed" or icon == "mugshot_cuffed" or icon == "mugshot_in_custody" then
        return icon:sub(9)
    elseif icon == "mugshot_swansong" then
        return "swansong"
    end
    return ""
end

local function peer_palette(card, actor)
    local c = actor.color
    local r, g, b = 1, 1, 1
    if type(c) == "table" and finite(c.r) and finite(c.g) and finite(c.b) then
        r, g, b = c.r, c.g, c.b
    end
    -- Match the stock brown swatch, not a peer number or an arbitrary custom red.
    if not actor.ai and math.abs(r * 255 - 178) < .5 and math.abs(g * 255 - 104) < .5
        and math.abs(b * 255 - 89) < .5 then return CREW_RED, CREW_RED_TRACK end
    local palette = card._palette
    if not palette or palette.r ~= r or palette.g ~= g or palette.b ~= b then
        palette = {r=r, g=g, b=b, ink=Color(r, g, b),
            track=Color(r * HP_TRACK_SHADE, g * HP_TRACK_SHADE, b * HP_TRACK_SHADE)}
        card._palette = palette
    end
    return palette.ink, palette.track
end

local function store_color(c)
    return {r = c and c.r or 0, g = c and c.g or 0, b = c and c.b or 0}
end

local function read_texture_name(p) return p:texture_name() end
local function read_id_key(id) return id:key() end

local function _obs_tex_key(bm)
    local ok, tn = pcall(read_texture_name, bm)
    if not ok or tn == nil then return nil end
    if type(tn) == "string" then return tn end
    local got_key, k = pcall(read_id_key, tn)
    return got_key and k or nil
end

-- Paths come from the resolved HUD resources. Only the expected identifier
-- is stable: always read the bitmap itself when verifying a binding.
local _expected_key_cache = {}

local function _expected_tex_key(path)
    if type(path) ~= "string" or path == "" then return nil end
    local cached = _expected_key_cache[path]
    if cached ~= nil then return cached end
    local key = nil
    pcall(function()
        local expected = Idstring(path)
        if type(expected) == "string" then return end
        key = expected:key()
    end)
    if key then
        _expected_key_cache[path] = key
    end
    return key or nil
end

local function _des_tex_key(res)
    if not res or not res.ok then return nil end
    local k = _expected_tex_key(res.texture)
    if k then return k end
    return res.texture
end

local function _tex_matches(p, expected)
    if type(expected) ~= "string" then return false end
    local ok, tn = pcall(read_texture_name, p)
    if not ok then return false end
    if type(tn) == "string" then return tn == expected end
    if tn == nil then return false end
    local got_key, actual = pcall(read_id_key, tn)
    if not got_key or not actual then return false end
    local expected_key = _expected_tex_key(expected)
    if expected_key == nil then return false end
    return actual == expected_key
end

local function set_visible(bm, wanted)
    if bm:visible() ~= wanted then
        bm:set_visible(wanted)
        if bm:visible() ~= wanted then error("visibility no-op") end
    end
end

local function write_color(widget, color)
    local actual = widget:color()
    if not actual or actual.r ~= color.r or actual.g ~= color.g or actual.b ~= color.b then
        widget:set_color(color)
    end
end

local function _bind_icon(self, bm, cfield, res, want)
    if not want then
        self[cfield] = nil
        return true
    end
    if not res or not res.ok then
        self[cfield] = nil
        return true
    end
    local dk = _des_tex_key(res)
    local cached = self[cfield]
    local needs_bind = true
    if cached and cached.t == res.texture
        and cached.rx == res.rect[1] and cached.ry == res.rect[2]
        and cached.rw == res.rect[3] and cached.rh == res.rect[4] then
        local obs = _obs_tex_key(bm)
        if obs and dk and obs == dk then
            needs_bind = false
        end
    end
    if needs_bind then
        -- Keep a verified, unchanged bitmap visible. Hide and read back
        -- only the bitmap that is about to receive a texture or atlas crop.
        set_visible(bm, false)
        local ok = pcall(function()
            bm:set_image(res.texture, res.rect[1], res.rect[2], res.rect[3], res.rect[4])
        end)
        if not ok then return false end
        local obs = _obs_tex_key(bm)
        if not (obs and dk and obs == dk) then return false end
        self[cfield] = {
            t = res.texture,
            rx = res.rect[1], ry = res.rect[2],
            rw = res.rect[3], rh = res.rect[4],
        }
    end
    return true
end

local _HEART_TEX = "guis/dlcs/chico/textures/pd2/specialization/icons_atlas"
local _HEART_RECT = {64, 0, 64, 64}
local _heart_res = nil
local _heart_resolved = false
local function resolve_heart()
    if _heart_resolved then return _heart_res end
    if not DB or not Idstring then return end
    _heart_resolved = true
    _heart_res = {ok = false}
    pcall(function()
        if type(DB) ~= "table" and type(DB) ~= "userdata" then error("no DB") end
        if type(DB.has) ~= "function" then error("no DB.has") end
        local can_call_idstring = false
        if type(Idstring) == "function" then
            can_call_idstring = true
        elseif type(Idstring) == "table" then
            local mt = getmetatable(Idstring)
            if mt and mt.__call then can_call_idstring = true end
        end
        if not can_call_idstring then error("no callable Idstring") end
        local tex_id = Idstring("texture")
        local path_id = Idstring(_HEART_TEX)
        if not DB:has(tex_id, path_id) then error("not in DB") end
        _heart_res = {ok = true, texture = _HEART_TEX, rect = {_HEART_RECT[1], _HEART_RECT[2], _HEART_RECT[3], _HEART_RECT[4]}}
    end)
    return _heart_res
end

local CC = {}
local Card = {}
Card.__index = Card

function CC.new(parent, name)
    if not live(parent) then return nil end
    local ok_e, existing = pcall(function()
        return parent:child(name)
    end)
    if not ok_e or existing then return nil end

    local self = setmetatable({_parent = parent, _key = name, _cache = {}, _geo = nil, _exp = nil}, Card)
    local ok = pcall(function()
        self.root = parent:panel({name = name, layer = 1})
        self.root:set_visible(false)

        self._backdrop = self.root:rect({name = name .. "_bg", layer = -1, color = Color(0.02, 0.025, 0.03)})

        self._name_text = self.root:text({name = name .. "_nm", font = FONT, layer = 2, text = ""})
        self._peer_dot = self.root:rect({name = name .. "_pd", layer = 2, color = WHITE})
        self._rank_text = self.root:text({name = name .. "_rnk", font = FONT, layer = 2, text = ""})

        self._ar_bg = self.root:rect({name = name .. "_arbg", layer = 0, color = BAR_BG})
        self._armor_fill = self.root:rect({name = name .. "_arfl", layer = 1, color = ARMOR_CLR})
        self._hp_bg = self.root:rect({name = name .. "_hpbg", layer = 2, color = BAR_BG})
        self._health_fill = self.root:rect({name = name .. "_hpfl", layer = 3, color = HP_HI})
        self._health_text = self.root:text({name = name .. "_hptx", font = FONT, layer = 3, text = ""})
        self._armor_text = self.root:text({name = name .. "_artx", font = FONT, layer = 3, text = ""})

        self._weapon_text = self.root:text({name = name .. "_wp", font = FONT, layer = 2, text = ""})
        self._reserve_text = self.root:text({name = name .. "_rv", font = FONT, layer = 2, text = ""})
        self._inactive_ammo_text = self.root:text({name = name .. "_iaw", font = FONT, layer = 2, text = ""})

        self._equipment_text = self.root:text({name = name .. "_dp", font = FONT, layer = 2, text = ""})
        self._cables_text = self.root:text({name = name .. "_cb", font = FONT, layer = 2, text = ""})
        self._projectile_text = self.root:text({name = name .. "_pj", font = FONT, layer = 2, text = ""})

        self._deployable_icon = self.root:bitmap({name = name .. "_di", layer = 2, visible = false})
        self._cables_icon = self.root:bitmap({name = name .. "_ci", layer = 2, visible = false})
        self._projectile_icon = self.root:bitmap({name = name .. "_pi", layer = 2, visible = false})

        self._interaction_text = self.root:text({name = name .. "_itx", font = FONT, layer = 2, text = ""})
        self._interaction_fill = self.root:rect({name = name .. "_itfl", layer = 1, visible = false})
        self._status_text = self.root:text({name = name .. "_st", font = FONT, layer = 2, text = ""})

        self._downs_icon = self.root:bitmap({name = name .. "_dwni", layer = 2, visible = false})
        self._downs_text = self.root:text({name = name .. "_dwnt", font = FONT, layer = 2, text = ""})
        self._downs_label = self.root:text({name = name .. "_dwnl", font = FONT, layer = 2, text = ""})

        self._state_bg = self.root:rect({name = name .. "_stbg", layer = 0, color = Color(0.02, 0.025, 0.03), visible = false})
        self._condition_icon = self.root:bitmap({name = name .. "_condi", layer = 2, visible = false})
        self._recharge_fill = self.root:rect({name = name .. "_recharge", layer = 3, color = RECHARGE, visible = false})
        -- Bind each edge's tint on first use. A shared constructor color can
        -- otherwise carry one edge's opacity into a different card.
        self._down_top = self.root:rect({name = name .. "_dnt", layer = 4, visible = false})
        self._down_bottom = self.root:rect({name = name .. "_dnb", layer = 4, visible = false})
        self._down_left = self.root:rect({name = name .. "_dnl", layer = 4, visible = false})
        self._down_right = self.root:rect({name = name .. "_dnr", layer = 4, visible = false})

        self._deck_hacker_fill = self.root:rect({name = name .. "_dhf", layer = 3, color = DECK_ORANGE, visible = false})
        self._deck_hacker_text = self.root:text({name = name .. "_dht", font = FONT, layer = 4, text = ""})
        self._deck_absorb_top = self.root:rect({name = name .. "_dat", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_absorb_bottom = self.root:rect({name = name .. "_dab", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_absorb_left = self.root:rect({name = name .. "_dal", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_absorb_right = self.root:rect({name = name .. "_dar", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_absorb_armor = self.root:rect({name = name .. "_daa", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_absorb_hp = self.root:rect({name = name .. "_dah", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_dodge = self.root:rect({name = name .. "_ddg", layer = 3, color = DECK_BLUE, visible = false})
        self._deck_dodge_text = self.root:text({name = name .. "_ddgt", font = FONT, layer = 4, text = ""})
        self._deck_maniac_bg = self.root:rect({name = name .. "_dmnbg", layer = 4, color = MANIAC_TOTAL_CLR, visible = false})
        self._deck_maniac = self.root:rect({name = name .. "_dmn", layer = 5, color = MANIAC_CURRENT_CLR, visible = false})
        self._deck_stoic_bg = self.root:rect({name = name .. "_dsb", layer = 3, color = DECK_BAR_BG, visible = false})
        self._deck_stoic_fill = self.root:rect({name = name .. "_dsf", layer = 3, color = DECK_YELLOW, visible = false})
        self._deck_stoic_text = self.root:text({name = name .. "_dst", font = FONT, layer = 4, text = ""})
        self._deck_copr_bg = self.root:rect({name = name .. "_dcb", layer = 3, color = DECK_BAR_BG, visible = false})
        self._deck_copr_fill = self.root:rect({name = name .. "_dcf", layer = 3, color = DECK_CYAN, visible = false})
        self._deck_copr_text = self.root:text({name = name .. "_dct", font = FONT, layer = 4, text = ""})
        self._deck_delayed_armor = self.root:rect({name = name .. "_dda", layer = 3, color = DECK_RED, visible = false})
        self._deck_delayed_health = self.root:rect({name = name .. "_ddh", layer = 3, color = DECK_RED, visible = false})
        self._deck_damage_top = self.root:rect({name = name .. "_dmt", layer = 4, color = DECK_RED, visible = false})
        self._deck_damage_bottom = self.root:rect({name = name .. "_dmb", layer = 4, color = DECK_RED, visible = false})
        self._deck_damage_left = self.root:rect({name = name .. "_dml", layer = 4, color = DECK_RED, visible = false})
        self._deck_damage_right = self.root:rect({name = name .. "_dmr", layer = 4, color = DECK_RED, visible = false})
    end)

    if not ok or not self.root then
        remove_owned(parent, self.root)
        return nil
    end

    return self
end

function Card:set_geometry(x, y, w, h, raster)
    if not (finite(x) and finite(y) and finite(w) and finite(h) and w > 0 and h > 0) then
        self._geo = nil
        return
    end
    local has_raster = type(raster) == "table" and finite(raster.scale) and raster.scale > 0
        and finite(raster.x) and finite(raster.y)
    local geo = self._geo
    if geo and geo.x == x and geo.y == y and geo.w == w and geo.h == h then
        if has_raster then
            local r = geo.raster
            if r and r.scale == raster.scale and r.x == raster.x and r.y == raster.y then
                return
            end
        elseif geo.raster == nil then
            return
        end
    end
    if not geo then
        geo = {}
        self._geo = geo
    end
    geo.x = x
    geo.y = y
    geo.w = w
    geo.h = h
    if has_raster then
        local r = geo.raster
        if r then
            r.scale = raster.scale
            r.x = raster.x
            r.y = raster.y
        else
            geo.raster = {scale = raster.scale, x = raster.x, y = raster.y}
        end
    else
        geo.raster = nil
    end
    if live(self.root) then
        pcall(shape, self.root, x, y, w, h)
    end
end

local BODY_PRIM_KEYS = {
    "root", "_backdrop", "_name_text", "_peer_dot", "_rank_text",
    "_hp_bg", "_health_fill", "_health_text", "_ar_bg", "_armor_fill", "_armor_text",
    "_weapon_text", "_reserve_text", "_inactive_ammo_text",
    "_equipment_text", "_cables_text", "_projectile_text",
    "_deployable_icon", "_cables_icon", "_projectile_icon",
    "_interaction_text", "_interaction_fill", "_status_text",
    "_downs_icon", "_downs_text", "_downs_label", "_recharge_fill",
    "_state_bg", "_condition_icon", "_down_top", "_down_bottom", "_down_left", "_down_right",
}

-- A missing handle or a thrown alive() aborts the same read-only pass.
-- Protect the pass, not every single handle; never retain its verdict.
local function live_primitives(card, keys)
    for i = 1, #keys do
        local p = card[keys[i]]
        if p == nil or alive(p) ~= true then return false end
    end
    return true
end

local function all_live(card)
    return live_primitives(card, BODY_PRIM_KEYS) and live_primitives(card, DECK_PRIM_KEYS)
end

function Card:_all_live()
    if type(alive) ~= "function" then return false end
    local ok, result = pcall(all_live, self)
    return ok and result == true
end

function Card:_rows(body_offset)
    local h = self._geo.h
    local offset = finite(body_offset) and body_offset or 0
    local rows = self._rows_table
    if rows and self._rows_h == h and self._rows_offset == offset then
        return rows
    end
    if not rows then
        rows = {}
        for i = 1, 6 do rows[i] = {y = 0, h = 0} end
    end
    local y = offset
    for i = 1, 6 do
        local rh = h * RH[i]
        rows[i].y = y
        rows[i].h = rh
        y = y + rh
    end
    self._rows_table = rows
    self._rows_h = h
    self._rows_offset = offset
    return rows
end

function Card:_fit(p, key, text, size, allow_trim, suffix, budget_w, budget_h, measured)
    self._cache = self._cache or {}
    local c = self._cache[key]
    local pw, ph = budget_w or p:w(), budget_h or p:h()
    if not c or c.src ~= text or c.sz ~= size or c.pw ~= pw or c.ph ~= ph then
        -- Tight counters shrink to the ink after fitting. Only reopen the
        -- measuring box on a miss, never as an intermediate frame write.
        if budget_w and not measured then shape(p, p:x(), p:y(), pw, ph) end
        local fitted, fsize = text, size
        set_font_size(p, fsize)
        if p:text() ~= fitted then p:set_text(fitted) end
        local tw, th = measure(p)
        if tw and (tw > pw or th > ph) then
            fsize = math.max(10 * self._geo.h / 120, math.min(size, size * math.min(pw / math.max(tw, 1), ph / math.max(th, 1))))
            set_font_size(p, fsize)
            tw, th = measure(p)
            if allow_trim or suffix then
                local remaining = suffix and text:sub(1, #text - #suffix) or text
                while tw and tw > pw and #remaining > 0 do
                    remaining = trim_utf8(remaining)
                    fitted = remaining .. "..." .. (suffix or "")
                    p:set_text(fitted)
                    tw, th = measure(p)
                end
                if tw and tw > pw and suffix then
                    local bare = suffix:gsub("^%s+", "")
                    fitted = bare
                    p:set_text(fitted)
                    tw, th = measure(p)
                end
            end
        end
        c = {src = text, sz = size, pw = pw, ph = ph, text = fitted, fsize = fsize, ink_w = tw}
        self._cache[key] = tw and c or nil
    end
    if p:text() ~= c.text then p:set_text(c.text) end
    set_font_size(p, c.fsize)
    return c
end

-- Nominal and fitted widths differ when the header frees the last column.
-- Keep one nominal measurement per counter, not a history of ammo values.
-- _fit repairs the live text/size and verify still measures every label.
local function nominal_width(self, p, key, text, size)
    local c = self._cache[key]
    if c and c.src == text and c.sz == size then return c.width end
    set_font_size(p, size)
    if p:text() ~= text then p:set_text(text) end
    local width = measure(p)
    if width then
        c = c or {}
        c.src, c.sz, c.width = text, size, width
        self._cache[key] = c
    end
    return width
end

function Card:set_perkdeck(data)
    self._perkdeck = type(data) == "table" and data or nil
end

-- Plain-value comparison and snapshot of the small deck input table.
local function deck_same(a, b, depth)
    if a == b then return true end
    if type(a) ~= "table" or type(b) ~= "table" or depth > 3 then return false end
    for k, v in pairs(a) do
        if not deck_same(v, b[k], depth + 1) then return false end
    end
    for k in pairs(b) do
        if a[k] == nil then return false end
    end
    return true
end

local function deck_copy(v, depth)
    if type(v) ~= "table" or depth > 3 then return v end
    local out = {}
    for k, item in pairs(v) do out[k] = deck_copy(item, depth + 1) end
    return out
end

function Card:_hide_perkdeck_prims()
    for _, key in ipairs(DECK_PRIM_KEYS) do
        local p = self[key]
        if p ~= nil and live(p) then
            pcall(set_visible, p, false)
        end
    end
end

-- Render the owned, per-deck remote indicators. All primitives live under the
-- card root and are verified by Card:verify_deck; none of them participate in
-- the actor-content normalization pass because they carry their own alpha.
local function render_perkdeck(self)
    local g = self._geo
    if not g then
        self:_hide_perkdeck_prims()
        self._deck_exp = nil
        self._deck_hidden = nil
        self._deck_rendered = nil
        return false
    end
    local body_exp = self._exp
    if not body_exp
        or not body_exp.hp_bg_geo or not body_exp.ar_bg_geo or not body_exp.health_text_geo then
        self:_hide_perkdeck_prims()
        self._deck_exp = nil
        self._deck_hidden = nil
        self._deck_rendered = nil
        return false
    end
    local data = self._perkdeck
    if not (type(data) == "table" and data.active == true)
        and self._deck_hidden == true and self._deck_exp ~= nil then
        if self:verify_deck() == true then return true, true end
    end
    local hp_geo = body_exp.hp_bg_geo
    local ar_geo = body_exp.ar_bg_geo
    local ht_geo = body_exp.health_text_geo
    local rendered_from = self._deck_rendered
    local body_prev = rendered_from and rendered_from.body
    local body_same = false
    if body_prev then
        body_same = near(body_prev.hp_x, hp_geo.x) and near(body_prev.hp_y, hp_geo.y)
            and near(body_prev.hp_w, hp_geo.w) and near(body_prev.hp_h, hp_geo.h)
            and near(body_prev.ar_x, ar_geo.x) and near(body_prev.ar_y, ar_geo.y)
            and near(body_prev.ar_w, ar_geo.w) and near(body_prev.ar_h, ar_geo.h)
            and near(body_prev.ht_x, ht_geo.x) and near(body_prev.ht_y, ht_geo.y)
            and near(body_prev.ht_w, ht_geo.w) and near(body_prev.ht_h, ht_geo.h)
    end
    if self._deck_exp ~= nil and rendered_from ~= nil
        and rendered_from.w == g.w and rendered_from.h == g.h
        and body_same and rendered_from.armor_known == body_exp.armor_known
        and deck_same(rendered_from.data, data, 0) then
        if self:verify_deck() == true then return true, true end
    end
    local exp = {}
    local rendered = pcall(function()
        local w = g.w
        local h = g.h
        local e = h / 120
        local ax = ar_geo.x
        local aw = ar_geo.w
        local ah = ar_geo.h
        local ay = ar_geo.y
        local ix = hp_geo.x
        local iy = hp_geo.y
        local iw = hp_geo.w
        local ih = hp_geo.h
        local r1_y = ht_geo.y


        -- A changing ratio does not invalidate the other indicators. Keep
        -- only the identity and desired visibility of hidden leaves; the
        -- verifier still checks each one, even between presentations.
        local function rect(key, p, x, y, ww, hh, color, alpha, visible, value, size)
            if not visible then
                set_visible(p, false)
                local previous = self._deck_exp and self._deck_exp[key]
                exp[key] = previous and previous.prim == p and previous.visible == false and previous
                    or {prim = p, visible = false}
                return
            end
            if not (finite(x) and finite(y) and finite(ww) and finite(hh)) then
                x, y, ww, hh = 0, 0, 0, 0
            end
            if ww < 0 then ww = 0 end
            if hh < 0 then hh = 0 end
            shape(p, x, y, ww, hh)
            local fit = value ~= nil and self:_fit(p, key, value, size, false)
            local a = finite(alpha) and alpha or 1
            local showing = p:visible() == true
            -- Bind a private tint before the first alpha write. On a live
            -- indicator only a changed RGB or alpha needs a setter.
            if showing then write_color(p, color) else p:set_color(color) end
            set_alpha(p, a)
            if not showing then p:set_visible(true) end
            -- Compare live values to the intent, not to the result of a
            -- possibly refused write. verify_deck tolerates float rounding.
            exp[key] = {
                prim = p, kind = fit and "text" or "rect",
                geo = {x = x, y = y, w = ww, h = hh},
                color = store_color(color), alpha = a, visible = true,
                text = fit and fit.text, fsize = fit and fit.fsize,
            }
        end

        local function text(key, p, value, size, x, y, ww, hh, color, alpha, visible)
            rect(key, p, x, y, ww, hh, color, alpha, visible, value, size)
        end

        local hacker = type(data) == "table" and data.hacker or nil
        local absorption = data and data.absorption
        local dodge = type(data) == "table" and data.dodge or nil
        local maniac = type(data) == "table" and data.maniac or nil
        local stoic = type(data) == "table" and data.stoic or nil
        local copr = type(data) == "table" and data.copr or nil
        local delayed = type(data) == "table" and data.delayed or nil
        local damage = type(data) == "table" and data.damage or nil

        local hacker_active = type(hacker) == "table" and hacker.active == true
        local hacker_ratio = clamp01(type(hacker) == "table" and hacker.ratio or 1)
        rect("deck_hacker_fill", self._deck_hacker_fill,
            ax, ay + ah * 0.55, aw * hacker_ratio, ah * 0.4, DECK_ORANGE, 0.9, hacker_active)
        -- Use the gap between the name row and the armor track. The right
        -- half already carries the equipment amounts and the condition icon.
        text("deck_hacker_text", self._deck_hacker_text,
            hacker_active and hacker.text or "", 10 * e,
            ax, r1_y, aw, ay - r1_y, DECK_ORANGE, 1, hacker_active)

        -- Overlay the existing armor rim, without extending its silhouette
        -- or covering the HP interior. Maniac retains the higher layer.
        local absorb = body_exp.armor_visible and absorption ~= nil
        local hp_right, hp_bottom = ix + iw, iy + ih
        rect("deck_absorb_top", self._deck_absorb_top,
            ax, ay, aw, iy - ay, DECK_BLUE, 0.75, absorb)
        rect("deck_absorb_bottom", self._deck_absorb_bottom,
            ax, hp_bottom, aw, ay + ah - hp_bottom, DECK_BLUE, 0.75, absorb)
        rect("deck_absorb_left", self._deck_absorb_left,
            ax, iy, ix - ax, ih, DECK_BLUE, 0.75, absorb)
        rect("deck_absorb_right", self._deck_absorb_right,
            hp_right, iy, ax + aw - hp_right, ih, DECK_BLUE, 0.75, absorb)
        local shield = absorb and absorption.shield
        local health = absorb and absorption.health
        rect("deck_absorb_armor", self._deck_absorb_armor,
            ax, hp_bottom, aw * (shield or 0), ay + ah - hp_bottom, DECK_BLUE, 1, not not shield)
        rect("deck_absorb_hp", self._deck_absorb_hp,
            ix, iy, iw * (health or 0), 2 * e, DECK_BLUE, 1, not not health)

        local custom = type(dodge) == "table" and dodge.active and dodge.ratio or nil
        rect("deck_dodge", self._deck_dodge,
            ix, iy, iw * (custom or 0), ih, DECK_BLUE, 0.75, custom ~= nil)
        text("deck_dodge_text", self._deck_dodge_text,
            custom and dodge.text or "", 14 * e,
            ix, iy, iw, ih, DECK_BLUE, 1, custom ~= nil)

        -- Keep the immediate total and animated current on the upper armor
        -- edge, with the same left origin and scale as the armor track.
        local maniac_active = type(maniac) == "table" and maniac.active == true
        local maniac_current = maniac_active and maniac.ratio or nil
        local maniac_total = maniac_active and maniac.total_ratio or nil
        local maniac_h = iy - ay
        rect("deck_maniac_bg", self._deck_maniac_bg,
            ax, ay, aw * (maniac_total or 0), maniac_h, MANIAC_TOTAL_CLR, 0.3, maniac_total ~= nil)
        rect("deck_maniac", self._deck_maniac,
            ax, ay, aw * (maniac_current or 0), maniac_h, MANIAC_CURRENT_CLR, 0.65, maniac_current ~= nil)

        local stoic_active = type(stoic) == "table" and stoic.active == true
        local capacity = stoic and stoic.capacity
        local stoic_y = ay + ah + e
        rect("deck_stoic_bg", self._deck_stoic_bg,
                ax, stoic_y, aw * (capacity or 0), 3 * e, DECK_BAR_BG, 1, capacity ~= nil)
        rect("deck_stoic_fill", self._deck_stoic_fill,
            ax, stoic_y, aw * (stoic_active and stoic.ratio or 0), 3 * e, DECK_YELLOW, 0.9, stoic_active)
        text("deck_stoic_text", self._deck_stoic_text,
            stoic_active and stoic.text or "", 14 * e,
            ax + aw * 0.55, stoic_y - e, aw * 0.45, 12 * e, DECK_YELLOW, 1, stoic_active)

        local copr_active = type(copr) == "table" and copr.active == true

        local copr_y = ay + ah + 5 * e
        rect("deck_copr_bg", self._deck_copr_bg,
            ax, copr_y, aw, 3 * e, DECK_BAR_BG, 1, copr_active)
        rect("deck_copr_fill", self._deck_copr_fill,
            ax, copr_y, aw, 3 * e, DECK_CYAN, 0.9, copr_active)
        text("deck_copr_text", self._deck_copr_text,
            copr_active and copr.text or "", 14 * e,
            ax + aw * 0.55, copr_y - e, aw * 0.45, 12 * e, DECK_CYAN, 1, copr_active)

        local delayed_armor = type(delayed) == "table" and finite(delayed.armor) and delayed.armor or nil
        local delayed_health = type(delayed) == "table" and finite(delayed.health) and delayed.health or nil
        rect("deck_delayed_armor", self._deck_delayed_armor,
            ix, iy + ih - 2 * e, iw * clamp01(delayed_armor or 0), 2 * e,
            DECK_RED, 0.85, delayed_armor ~= nil)
        rect("deck_delayed_health", self._deck_delayed_health,
            ix, iy + ih - 4 * e, iw * clamp01(delayed_health or 0), 2 * e,
            DECK_RED, 0.85, delayed_health ~= nil)

        local damage_active = body_exp.armor_known and type(damage) == "table" and damage.active == true
        local damage_alpha = clamp01(type(damage) == "table" and damage.alpha or 1)
        -- The real armor rim includes the header offset and pixel snapping.
        -- Never frame the card or cover the health interior with an impact.
        rect("deck_damage_top", self._deck_damage_top,
            ax, ay, aw, iy - ay, DECK_RED, damage_alpha, damage_active)
        rect("deck_damage_bottom", self._deck_damage_bottom,
            ax, hp_bottom, aw, ay + ah - hp_bottom, DECK_RED, damage_alpha, damage_active)
        rect("deck_damage_left", self._deck_damage_left,
            ax, ay, ix - ax, ah, DECK_RED, damage_alpha, damage_active)
        rect("deck_damage_right", self._deck_damage_right,
            hp_right, ay, ax + aw - hp_right, ah, DECK_RED, damage_alpha, damage_active)
    end)
    if not rendered then
        self:_hide_perkdeck_prims()
        self._deck_exp = nil
        self._deck_hidden = nil
        self._deck_rendered = nil
        return false
    end
    self._deck_exp = exp
    self._deck_hidden = not (type(data) == "table" and data.active == true)
    self._deck_rendered = {
        w = g.w, h = g.h, armor_known = body_exp.armor_known,
        data = deck_copy(data, 0),
        body = {
            hp_x = hp_geo.x, hp_y = hp_geo.y, hp_w = hp_geo.w, hp_h = hp_geo.h,
            ar_x = ar_geo.x, ar_y = ar_geo.y, ar_w = ar_geo.w, ar_h = ar_geo.h,
            ht_x = ht_geo.x, ht_y = ht_geo.y, ht_w = ht_geo.w, ht_h = ht_geo.h,
        },
    }
    return true
end

Card._render_perkdeck = render_perkdeck

local function verify_deck_expected(exp)
    if type(alive) ~= "function" then return false end
    for _, ent in pairs(exp) do
        local p = ent.prim
        if p == nil or alive(p) ~= true then return false end
        if ent.visible ~= true then
            -- A hidden primitive draws nothing: proving it is still hidden
            -- is the whole proof. Its stale shape and colour are rewritten
            -- by the full render before it is ever shown again.
            if p:visible() ~= false then
                return false
            end
        else
            local geo = ent.geo
            if not matches_shape(p, geo) then
                return false
            end
            if p:visible() ~= ent.visible then
                return false
            end
            if not color_near(p:alpha(), ent.alpha) then
                return false
            end
            if ent.color then
                -- Already inside the protected pass: a failing read fails the proof.
                local c = p:color()
                if not c or not color_near(c.r or 0, ent.color.r)
                    or not color_near(c.g or 0, ent.color.g)
                    or not color_near(c.b or 0, ent.color.b) then
                    return false
                end
            end
            if ent.kind == "text" then
                if p:text() ~= ent.text then
                    return false
                end
                if not near(p:font_size(), ent.fsize) then
                    return false
                end
                if ent.visible then
                    local tw, th = measure(p)
                    if not tw then
                        return false
                    end
                    if tw > p:w() + 0.5 or th > p:h() + 0.5 then
                        return false
                    end
                end
            end
        end
    end
    return true
end

local function verify_deck(self)
    local data = self._perkdeck
    local exp = self._deck_exp
    if not exp then
        return not (type(data) == "table" and data.active == true)
    end
    local worked, result = pcall(verify_deck_expected, exp)
    return worked and result == true
end

Card.verify_deck = verify_deck

-- Only the built-in read-only fast path can provide a proof for this call.
-- A wrapper may mutate after the render, and a rewrite always needs readback.
function CC._render_and_verify_deck(card)
    local render = card._render_perkdeck
    local verify = card.verify_deck
    local ok, _, steady = pcall(render, card)
    if not ok then return false end
    if steady == true and render == render_perkdeck
        and verify == verify_deck and card.verify_deck == verify_deck then
        return true
    end
    return type(card.verify_deck) == "function" and card:verify_deck() == true
end

-- Reuse only the card's rectangle storage. Colors, optional textures and
-- the receipt itself belong to one presentation; verify() still reads live UI.
local function expect_rect(exp, key, x, y, w, h)
    local box = exp._rects[key]
    if not box then box = {}; exp._rects[key] = box end
    box.x, box.y, box.w, box.h = x, y, w, h
    exp[key] = box
end

-- Lightweight readback between presentations, without remeasuring text.
local function displayed(root, p, box)
    return box and live(p) and p:parent() == root and p:visible() and p:alpha() > 0
        and box.w > 0 and box.h > 0 and matches_shape(p, box)
end

local function displayed_text(root, p, box, fitted)
    return fitted and fitted.text ~= "" and displayed(root, p, box) and p:alpha() == 1
        and p:text() == fitted.text and near(p:font_size(), fitted.fsize)
end

local function matches_condition(p, res)
    if not _tex_matches(p, res.texture) then return false end
    -- Diesel does not always expose the getter. In that case the exact
    -- observed setter and the successful hidden bind supply crop identity.
    if type(p.texture_rect) ~= "function" then return true end
    local x, y, w, h = p:texture_rect()
    return x == res.rect[1] and y == res.rect[2] and w == res.rect[3] and h == res.rect[4]
end

local function status_caption(s, base, seconds)
    if s.base ~= base or s.displayed_seconds ~= seconds then
        s.base, s.displayed_seconds = base, seconds
        s.suffix = seconds and ("   " .. seconds .. " s")
        s.caption = s.suffix and (base .. s.suffix) or base
    end
    return s.caption, s.suffix
end

-- The native timer can tick or stop between two card presentations. Update
-- only its label on a changed sample, preserving the existing header budget.
function Card:sync_timer(s, seconds)
    local caption, suffix = status_caption(s, s.base, seconds)
    local p, exp = self._status_text, self._exp
    local fitted = self:_fit(p, "st", caption, STATE_TEXT_FONT_E * self._geo.h / 120, true, suffix)
    local w, h = measure(p)
    if not w or w > p:w() + 0.5 or h > p:h() + 0.5
        or not displayed_text(self.root, p, exp.status_text_geo, fitted)
        or (suffix and fitted.text:sub(-#suffix) ~= suffix) then return false end
    s.seconds, exp.status_text = seconds, fitted
    return true
end

-- If the native clock has to stay visible, yield only the seconds. Retry a
-- refused handoff at the next presentation, not on every throttled frame.
function Card:yield_timer(clock, conflict)
    local s = self._transient
    if not s or not s.clock_targets or s.clock_targets[1] ~= clock then return end
    if conflict then s.clock_conflict = clock else s.clock_targets = nil end
    local ok, cleared = pcall(self.sync_timer, self, s, nil)
    if not ok or not cleared then pcall(set_visible, self._status_text, false) end
end

-- Yield just the replaced state channels if their native counterpart cannot
-- be qualified. Keep the card, world marker and unrelated allies untouched.
function Card:yield_state()
    local exp, s = self._exp, self._transient
    if not exp then return false end
    local icon = self._condition_icon
    if icon:visible() ~= false then
        icon:set_visible(false)
        if icon:visible() ~= false then return false end
    end
    exp.condition_icon_visible = false
    if s and s.clock_targets then self:yield_timer(s.clock_targets[1], false) end
    return true
end

function Card:state_displayed(parent, s)
    local exp, root = self._exp, self.root
    local bound, res = self._condition_ic, _icon_cache[s.kind]
    if not exp or not exp.condition_icon_visible or exp.condition ~= s.kind or not bound or not res or not res.ok
        or bound.t ~= res.texture or bound.rx ~= res.rect[1] or bound.ry ~= res.rect[2]
        or bound.rw ~= res.rect[3] or bound.rh ~= res.rect[4]
        or root:parent() ~= parent or root:alpha() ~= 1
        or not displayed(root, self._condition_icon, exp.condition_icon_geo)
        or not color_near(self._condition_icon:alpha(), exp.condition_icon_alpha)
        or not matches_condition(self._condition_icon, res) or not matches_condition(s.icon, res)
        or not displayed(root, self._state_bg, exp.state_bg_geo)
        or not displayed_text(root, self._status_text, exp.status_text_geo, exp.status_text) then return false end
    return not s.suffix or exp.status_text.text:sub(-#s.suffix) == s.suffix
end

function Card:totals_displayed(s)
    local exp = self._exp
    return exp.inactive_ammo_text.text == s.totals and exp.inactive_ammo_text_visible
        and displayed_text(self.root, self._inactive_ammo_text, exp.inactive_ammo_text_geo, exp.inactive_ammo_text)
end

function Card:revive_displayed(s)
    local exp = self._exp
    return tonumber(exp.downs_text.text) == s.downs
        and displayed_text(self.root, self._downs_text, exp.downs_text_geo, exp.downs_text)
        and (exp.downs_icon_visible and displayed(self.root, self._downs_icon, exp.downs_icon_geo)
            or exp.downs_label_visible and displayed_text(self.root, self._downs_label, exp.downs_label_geo, exp.downs_label))
end

function Card:show_recharge(parent, leaf, ratio)
    local exp, root = self._exp, self.root
    local icon, bar = self._projectile_icon, self._recharge_fill
    if not exp or not exp.projectile_icon_visible or root:parent() ~= parent or root:alpha() ~= 1
        or not displayed(root, icon, exp.projectile_icon_geo)
        or not _tex_matches(icon, exp.projectile_icon_texture)
        or not displayed_text(root, self._projectile_text, exp.projectile_text_geo, exp.projectile_text)
        or not _tex_matches(leaf, "guis/textures/pd2/hud_cooldown_timer")
        or not live(bar) or bar:parent() ~= root then return false end
    local box = exp.projectile_icon_geo
    local e = self._geo.h / 120
    local x, y = box.x, box.y + box.h + e * 0.5
    local w, h = math.max(e, box.w * ratio), math.max(1, 2 * e)
    if y + h > root:h() or x + w > root:w() then return false end
    shape(bar, x, y, w, h)
    set_visible(bar, true)
    local c = bar:color()
    local bx, by, bw, bh = live_shape(bar)
    return c and color_near(c.r, RECHARGE.r) and color_near(c.g, RECHARGE.g)
        and color_near(c.b, RECHARGE.b) and bar:alpha() == 1
        and near(bx, x) and near(by, y) and near(bw, w) and near(bh, h) and bw > 0 and bh > 0
end

function Card:hide_recharge()
    if live(self._recharge_fill) and self._recharge_fill:parent() == self.root then
        set_visible(self._recharge_fill, false)
    end
end

local function stroke(exp, key, widget, active, x, y, w, h)
    if not active then x, y, w, h = 0, 0, 0, 0 end
    shape(widget, x, y, w, h)
    if active then write_color(widget, STROKE_CLR) end
    set_alpha(widget, active and STROKE_ALPHA or 1)
    set_visible(widget, active)
    expect_rect(exp, key, x, y, w, h)
end

local function downed_border(card, exp, active, e, y, w, h)
    local sw = STROKE_W_E * e
    stroke(exp, "down_top_geo", card._down_top, active, 0, y, w, sw)
    stroke(exp, "down_bottom_geo", card._down_bottom, active, 0, y + h - sw, w, sw)
    stroke(exp, "down_left_geo", card._down_left, active, 0, y, sw, h)
    stroke(exp, "down_right_geo", card._down_right, active, w - sw, y, sw, h)
    local rgb = active and store_color(STROKE_CLR) or nil
    local alpha = active and STROKE_ALPHA or 1
    exp.down_top_visible, exp.down_top_color, exp.down_top_alpha = active, rgb, alpha
    exp.down_bottom_visible, exp.down_bottom_color, exp.down_bottom_alpha = active, rgb, alpha
    exp.down_left_visible, exp.down_left_color, exp.down_left_alpha = active, rgb, alpha
    exp.down_right_visible, exp.down_right_color, exp.down_right_alpha = active, rgb, alpha
end

local function render_header(self, exp, e, w, state_right, status_str, suffix, int_str, int_frac, white_rgb)
    local int_visible, status_visible = int_str ~= "", status_str ~= ""
    local state_font = STATE_TEXT_FONT_E * e
    local state_text_y = STATE_TEXT_Y_E * e
    local state_text_h = STATE_TEXT_H_E * e
    local active = int_visible or status_visible
    local bg_w, bg_h = active and w or 0, active and STATE_BG_H_E * e or 0
    shape(self._state_bg, 0, 0, bg_w, bg_h)
    write_color(self._state_bg, BACKDROP)
    set_alpha(self._state_bg, 0.65)
    set_visible(self._state_bg, active)
    expect_rect(exp, "state_bg_geo", 0, 0, bg_w, bg_h)
    exp.state_bg_visible = active

    local fill_w = int_visible and finite(int_frac) and int_frac > 0 and int_frac * w or 0
    shape(self._interaction_fill, 0, 0, fill_w, bg_h)
    write_color(self._interaction_fill, INTERACT_FILL)
    set_alpha(self._interaction_fill, INTERACT_FILL_ALPHA)
    set_visible(self._interaction_fill, fill_w > 0)
    expect_rect(exp, "interaction_fill_geo", 0, 0, fill_w, bg_h)
    exp.interaction_fill_visible = fill_w > 0
    exp.interaction_fill_color = store_color(INTERACT_FILL)
    exp.interaction_fill_alpha = INTERACT_FILL_ALPHA

    local st_x, st_w = active and 2 * e or 0, 0
    local it_x, it_w = int_visible and 2 * e or 0, 0
    if status_visible and int_visible then
        it_w = (state_right - 8 * e) * 0.5
        st_x, st_w = it_w + 6 * e, it_w
    elseif status_visible then
        st_w = state_right - 4 * e
    elseif int_visible then
        it_w = w - 4 * e
    end
    if st_w < 0 or it_w < 0 then error("state budget exhausted") end

    local fit_w, fit_h = shape(self._status_text, st_x, state_text_y, st_w, state_text_h)
    write_color(self._status_text, WARN)
    set_visible(self._status_text, status_visible)
    exp.status_text = self:_fit(self._status_text, "st", status_str, state_font, true, suffix, fit_w, fit_h, true)
    expect_rect(exp, "status_text_geo", st_x, state_text_y, st_w, state_text_h)
    exp.status_text_visible = status_visible
    exp.status_text_color = store_color(WARN)

    fit_w, fit_h = shape(self._interaction_text, it_x, state_text_y, it_w, state_text_h)
    write_color(self._interaction_text, WHITE)
    set_visible(self._interaction_text, int_visible)
    exp.interaction_text = self:_fit(self._interaction_text, "itx", int_str, state_font, true, nil, fit_w, fit_h, true)
    expect_rect(exp, "interaction_text_geo", it_x, state_text_y, it_w, state_text_h)
    exp.interaction_text_visible = int_visible
    exp.interaction_text_color = white_rgb
end

local function render_condition(self, exp, e, column_x, column_w, body_offset, backdrop_h, condition, t)
    local ci = self._condition_icon
    if not exp.condition then
        set_visible(ci, false)
        if ci:alpha() ~= 1 then ci:set_alpha(1) end
        shape(ci, 0, 0, 0, 0)
        expect_rect(exp, "condition_icon_geo", 0, 0, 0, 0)
        exp.condition_icon_visible, exp.condition_icon_alpha = false, 1
        return
    end
    local downed_decor = exp.condition == "mugshot_downed"
    local state_icon_sz = math.min(STATE_ICON_SZ_E * e, column_w - 4 * e, backdrop_h - 4 * e)
    local x = column_x + (column_w - state_icon_sz) * 0.5
    local y = body_offset + (backdrop_h - state_icon_sz) * 0.5
    shape(ci, x, y, state_icon_sz, state_icon_sz)
    local tint = downed_decor and COND_CLR or WHITE
    write_color(ci, tint)
    local a = downed_decor and (0.775 + 0.225 * math.cos(math.pi * (finite(t) and t or 0))) or 1
    set_alpha(ci, a)
    set_visible(ci, true)
    expect_rect(exp, "condition_icon_geo", x, y, state_icon_sz, state_icon_sz)
    exp.condition_icon_visible = true
    exp.condition_icon_color = store_color(tint)
    exp.condition_icon_alpha = a
    exp.condition_icon_texture = condition.texture
end

local function card_world_position(root)
    return root:world_x(), root:world_y()
end

-- Keep the protected paint pass independent of later updates. Pass the
-- prepared state directly, without a shared scratchpad or a closure per card.
local function paint_card(self, actor, t, exp, g, w, e, rows, body_offset,
    is_bot, in_custody, state, state_active, downed_decor, condition,
    status_str, suffix, int_str, int_frac)
    local not_bot = not is_bot
    local ammo_visible = not_bot and not in_custody
    local left_w = (w - 12 * e) * 0.52
    local right_x = left_w + 12 * e
    local right_w = w - right_x

    -- One state column inside the body. The last equipment and heart
    -- borrow the header only if the replacement icon actually bound.
    local column = condition and condition.ok and state_active
        and _bind_icon(self, self._condition_icon, "_condition_ic", condition, true)
    local state_right = w
    local column_w = math.min(right_w / 3, 54 * e)
    local column_x = w - column_w
    exp.condition = column and actor.condition_icon or nil
    shape(self.root, g.x, g.y - body_offset, w, g.h + body_offset)
    if self.root:visible() ~= true then self.root:set_visible(true) end
    if self.root:alpha() ~= 1 then self.root:set_alpha(1) end
    expect_rect(exp, "root", g.x, g.y - body_offset, w, g.h + body_offset)

    local r0 = rows[1]
    local name_str = fmt_name(actor)
    local rank_str = fmt_rank_level(actor)

    local peer_clr, peer_track = peer_palette(self, actor)

    local dot_size = 10 * (w / 280)
    local dot_x = 2

    local rank_sz = r0.h * 0.65
    set_font_size(self._rank_text, rank_sz)
    if self._rank_text:text() ~= rank_str then self._rank_text:set_text(rank_str) end
    local rank_ink_w, rank_ink_h = measure(self._rank_text)
    if not (rank_ink_w and rank_ink_h) then
        error("rank measure failed")
    end
    local rank_w = rank_ink_w
    local rank_x = left_w - 2 - rank_w
    local rank_y = r0.y
    shape(self._rank_text, rank_x, rank_y, rank_w, r0.h)
    set_visible(self._rank_text, not_bot)
    exp.rank_text_visible = not_bot
    pcall(write_color, self._rank_text, RANK_CLR)
    expect_rect(exp, "rank_text_geo", rank_x, rank_y, rank_w, r0.h)
    exp.rank_text = {text = rank_str, fsize = rank_sz}
    exp.rank_text_color = store_color(RANK_CLR)

    local name_x, name_w
    if is_bot then
        name_x = 2
        name_w = w - 4
    else
        name_x = dot_x + dot_size + 2
        name_w = rank_x - name_x - 2
        if name_w <= 0 then
            error("name budget exhausted")
        end
    end
    local fit_w, fit_h = shape(self._name_text, name_x, r0.y, name_w, r0.h)
    set_visible(self._name_text, true)
    expect_rect(exp, "name_text_geo", name_x, r0.y, name_w, r0.h)
    exp.name_text = self:_fit(self._name_text, "nm", name_str, 20 * e, true, nil, fit_w, fit_h, true)
    local name_clr = is_bot and FIXED_BLUE or peer_clr
    pcall(write_color, self._name_text, name_clr)
    exp.name_color = store_color(name_clr)

    local nm_tr_x, nm_tr_y, nm_tr_w, nm_tr_h = self._name_text:text_rect()
    if not (finite(nm_tr_y) and finite(nm_tr_h)) then nm_tr_y, nm_tr_h = 0, r0.h end
    local name_ink_cy = r0.y + nm_tr_y + nm_tr_h * 0.5
    local dot_y = name_ink_cy - dot_size * 0.5
    shape(self._peer_dot, dot_x, dot_y, dot_size, dot_size)
    set_visible(self._peer_dot, not_bot)
    exp.peer_dot_visible = not_bot
    pcall(write_color, self._peer_dot, peer_clr)
    expect_rect(exp, "peer_dot_geo", dot_x, dot_y, dot_size, dot_size)
    exp.peer_dot_color = is_bot and store_color(peer_clr) or exp.name_color

    local r1 = rows[2]
    local r2 = rows[3]
    local hp_data = actor.health
    local hp_valid = hp_data and hp_data.valid == true
    local hp_ratio = hp_valid and hp_data.ratio or nil
    local hp_str = fmt_pct(hp_ratio)
    local ar_data = actor.armor
    local ar_valid = ar_data and ar_data.valid == true
    local ar_ratio = ar_valid and ar_data.ratio or nil
    local ar_str = fmt_pct(ar_ratio)
    local armor_visible = not actor.ai

    local hp_fill_w, ar_fill_w, hp_bg_x, hp_bg_y, hp_bg_w, hp_bg_h
    local ar_bg_x, ar_bg_y, ar_bg_w, ar_bg_h

    if is_bot then
        local bar_w = 0.30 * (left_w - 8 * e)
        local bar_h = r1.h * 0.60
        local bar_y = r1.y + r1.h * 0.20
        hp_fill_w = 0
        if hp_valid and finite(hp_ratio) then
            hp_fill_w = math.max(0, math.min(1, hp_ratio)) * bar_w
        end
        ar_bg_x = 0; ar_bg_y = 0; ar_bg_w = 0; ar_bg_h = 0
        hp_bg_x = 2; hp_bg_y = bar_y; hp_bg_w = bar_w; hp_bg_h = bar_h
        ar_fill_w = 0
    else
        local outer_x = 4 * e
        local outer_w = left_w - 8 * e
        local outer_h = 18 * e
        local region_y = r1.y
        local region_h = r1.h + r2.h
        local outer_y = region_y + (region_h - outer_h) * 0.5
        local inner_x = outer_x + 2 * e
        local inner_y = outer_y + 2 * e
        local inner_w = outer_w - 4 * e
        local inner_h = 14 * e

        -- Round in screen pixels, not logical HUD units. Derive the outer
        -- height from the inner height and equal insets to preserve borders.
        local raster = g.raster
        if raster then
            local mapped, wx, wy = pcall(card_world_position, self.root)
            if mapped and finite(wx) and finite(wy) then
                local ps = raster.scale
                local inset = math.max(1, math.floor(2 * e * ps + 0.5))
                local inner_pixels = math.max(1, math.floor(14 * e * ps + 0.5))
                outer_x = (math.floor(raster.x + (wx + outer_x) * ps + 0.5) - raster.x) / ps - wx
                outer_y = (math.floor(raster.y + (wy + outer_y) * ps + 0.5) - raster.y) / ps - wy
                outer_w = math.max(2 * inset + 1, math.floor(outer_w * ps + 0.5)) / ps
                outer_h = (inner_pixels + 2 * inset) / ps
                inner_x = outer_x + inset / ps
                inner_y = outer_y + inset / ps
                inner_w = outer_w - 2 * inset / ps
                inner_h = inner_pixels / ps
            end
        end

        ar_bg_x = outer_x; ar_bg_y = outer_y; ar_bg_w = outer_w; ar_bg_h = outer_h
        hp_bg_x = inner_x; hp_bg_y = inner_y; hp_bg_w = inner_w; hp_bg_h = inner_h

        ar_fill_w = 0
        if ar_valid and finite(ar_ratio) then
            ar_fill_w = math.max(0, math.min(1, ar_ratio)) * outer_w
        end
        hp_fill_w = 0
        if hp_valid and finite(hp_ratio) then
            hp_fill_w = math.max(0, math.min(1, hp_ratio)) * inner_w
        end
    end

    local ar_fill_clr = is_bot and ARMOR_CLR or WHITE
    pcall(write_color, self._ar_bg, BAR_BG)
    shape(self._ar_bg, ar_bg_x, ar_bg_y, ar_bg_w, ar_bg_h)
    set_visible(self._ar_bg, armor_visible)
    pcall(write_color, self._armor_fill, ar_fill_clr)
    shape(self._armor_fill, ar_bg_x, ar_bg_y, ar_fill_w, ar_bg_h)
    set_visible(self._armor_fill, armor_visible)
    local hp_bg_clr = is_bot and BAR_BG or peer_track
    pcall(write_color, self._hp_bg, hp_bg_clr)
    shape(self._hp_bg, hp_bg_x, hp_bg_y, hp_bg_w, hp_bg_h)
    set_visible(self._hp_bg, true)

    -- Name and health use the same ink. Share RGB only in this receipt;
    -- verify still reads each primitive independently.
    local hp_clr = name_clr
    shape(self._health_fill, hp_bg_x, hp_bg_y, hp_fill_w, hp_bg_h)
    pcall(write_color, self._health_fill, hp_clr)
    set_visible(self._health_fill, true)
    expect_rect(exp, "hp_bg_geo", hp_bg_x, hp_bg_y, hp_bg_w, hp_bg_h)
    exp.hp_bg_color = store_color(hp_bg_clr)
    expect_rect(exp, "health_fill_geo", hp_bg_x, hp_bg_y, hp_fill_w, hp_bg_h)
    exp.health_fill_color = exp.name_color
    expect_rect(exp, "ar_bg_geo", ar_bg_x, ar_bg_y, ar_bg_w, ar_bg_h)
    exp.ar_bg_color = store_color(BAR_BG)
    expect_rect(exp, "armor_fill_geo", ar_bg_x, ar_bg_y, ar_fill_w, ar_bg_h)
    exp.armor_fill_color = store_color(ar_fill_clr)
    exp.armor_visible = armor_visible
    exp.armor_known = armor_visible and ar_valid and finite(ar_ratio) or false

    local hp_tx_x = w * 0.60
    local hp_tx_w = w * 0.40
    fit_w, fit_h = shape(self._health_text, hp_tx_x, r1.y, hp_tx_w, r1.h)
    expect_rect(exp, "health_text_geo", hp_tx_x, r1.y, hp_tx_w, r1.h)
    set_visible(self._health_text, false)
    exp.health_text_visible = false
    exp.health_text = self:_fit(self._health_text, "hp", hp_str, r1.h * 0.78, false, nil, fit_w, fit_h, true)
    pcall(write_color, self._health_text, hp_clr)
    exp.health_text_color = exp.health_fill_color

    local ar_tx_x = w * 0.60
    local ar_tx_w = w * 0.40
    fit_w, fit_h = shape(self._armor_text, ar_tx_x, r2.y, ar_tx_w, r2.h)
    set_visible(self._armor_text, false)
    exp.armor_text_visible = false
    expect_rect(exp, "armor_text_geo", ar_tx_x, r2.y, ar_tx_w, r2.h)
    exp.armor_text = self:_fit(self._armor_text, "ar", ar_str, r2.h * 0.78, false, nil, fit_w, fit_h, true)
    pcall(write_color, self._armor_text, ar_fill_clr)
    exp.armor_text_color = exp.armor_fill_color

    local wp = actor.weapon
    local ammo = wp and wp.ammo
    local clip_val = ammo and ammo.current_clip
    local res_val = ammo and ammo.reserve
    local clip_str = not in_custody and fmt_ammo_value(clip_val) or ""
    local res_str = not in_custody and ("/" .. fmt_ammo_value(res_val)) or ""

    -- Secondary weapon slot ammo (humans only): shown next to the primary
    -- clip/reserve at the same nominal font, never invented.
    local custody_totals = in_custody and state and state.totals or nil
    local ia_str = custody_totals or ""
    if ammo_visible then
        local wp_sel = wp and wp.selection_index
        local other = (wp_sel == 1 and 2) or (wp_sel == 2 and 1) or nil
        local ia_data = other and actor.ammo_slots and actor.ammo_slots[other] or nil
        ia_str = fmt_ammo_value(ia_data and ia_data.current_clip)
            .. "/" .. fmt_ammo_value(ia_data and ia_data.reserve)
    end

    local ammo_y = r0.y
    local ammo_h = r0.h
    local desired_sz = 22 * e
    local clip_gap = 4 * e
    local heart_gap = 6 * e
    local heart_sz_val = 22 * e
    local count_gap = 3 * e
    local count_sz = 20 * e

    local heart_res = not_bot and resolve_heart()
    local heart_visible = false
    if heart_res and heart_res.ok then
        heart_visible = _bind_icon(self, self._downs_icon, "_heart_ic", heart_res, true)
    end
    if not heart_visible then self._heart_ic = nil end

    local downs = actor.downs or (state and state.downs)
    local count_str
    if finite(downs) and downs >= 0 then
        count_str = tostring(math.floor(downs))
    else
        count_str = "--"
    end

    local count_ink_w = nominal_width(self, self._downs_text, "downs_width", count_str, count_sz) or 20 * e

    local count_x = w - count_ink_w - 7.5 * e
    local heart_x = count_x - heart_sz_val - count_gap
    local count_y = column and (STATE_BG_H_E * e - ammo_h) * 0.5 or ammo_y
    local heart_cy = count_y + ammo_h * 0.5

    local label_visible = not_bot and not heart_visible
    local ammo_right_budget
    local white_rgb = store_color(WHITE)
    local dim_rgb = store_color(DIM)

    if heart_visible then
        ammo_right_budget = heart_x - heart_gap
    elseif label_visible then
        local label_sz = 16 * e
        local label_ink_w = nominal_width(self, self._downs_label, "label_width", "DOWN", label_sz) or 30 * e
        local label_x = count_x - count_gap - label_ink_w
        shape(self._downs_label, label_x, count_y, label_ink_w + 0.5 * e, ammo_h)
        set_visible(self._downs_label, true)
        exp.downs_label = self:_fit(self._downs_label, "dwl", "DOWN", label_sz, false)
        pcall(write_color, self._downs_label, DIM)
        expect_rect(exp, "downs_label_geo", label_x, count_y, label_ink_w + 0.5 * e, ammo_h)
        exp.downs_label_visible = true
        exp.downs_label_color = dim_rgb
        ammo_right_budget = label_x - heart_gap
    else
        ammo_right_budget = right_x + right_w
    end

    if not label_visible then
        local label_sz = 16 * e
        exp.downs_label = self:_fit(self._downs_label, "dwl", "", label_sz, false)
        shape(self._downs_label, heart_x, ammo_y, 0, ammo_h)
        set_visible(self._downs_label, false)
        pcall(write_color, self._downs_label, DIM)
        expect_rect(exp, "downs_label_geo", heart_x, ammo_y, 0, ammo_h)
        exp.downs_label_visible = false
        exp.downs_label_color = dim_rgb
    end

    if column then
        state_right = ammo_right_budget
        ammo_right_budget = column_x - 2 * e
    end
    local ammo_avail = ammo_right_budget - right_x
    if ammo_avail < 20 * e then ammo_avail = 20 * e end

    local common_sz = desired_sz
    if ammo_visible then
        local clip_mw = nominal_width(self, self._weapon_text, "clip_width", clip_str, desired_sz)
        local res_mw = nominal_width(self, self._reserve_text, "reserve_width", res_str, desired_sz)
        local ia_mw = nominal_width(self, self._inactive_ammo_text, "other_width", ia_str, desired_sz)
        if clip_mw and res_mw and ia_mw then
            local total = clip_mw + clip_gap + res_mw + clip_gap + ia_mw
            if total > ammo_avail then
                common_sz = desired_sz * ammo_avail / total
            end
        end
    end

    set_visible(self._weapon_text, ammo_visible)
    exp.weapon_text_visible = ammo_visible
    exp.weapon_text = self:_fit(self._weapon_text, "wp", clip_str, common_sz, false, nil, ammo_avail, ammo_h)
    pcall(write_color, self._weapon_text, WHITE)
    exp.weapon_text_color = white_rgb
    local clip_ink_w = exp.weapon_text.ink_w or ammo_avail
    shape(self._weapon_text, right_x, ammo_y, clip_ink_w + 0.5 * e, ammo_h)
    expect_rect(exp, "weapon_text_geo", right_x, ammo_y, clip_ink_w + 0.5 * e, ammo_h)

    local res_x = right_x + clip_ink_w + 0.5 * e + clip_gap
    local res_avail = ammo_right_budget - res_x
    if res_avail < 10 * e then res_avail = 10 * e end
    set_visible(self._reserve_text, ammo_visible)
    exp.reserve_text_visible = ammo_visible
    exp.reserve_text = self:_fit(self._reserve_text, "rv", res_str, common_sz, false, nil, res_avail, ammo_h)
    pcall(write_color, self._reserve_text, DIM)
    exp.reserve_text_color = dim_rgb
    local res_ink_w = exp.reserve_text.ink_w or res_avail
    shape(self._reserve_text, res_x, ammo_y, res_ink_w + 0.5 * e, ammo_h)
    expect_rect(exp, "reserve_text_geo", res_x, ammo_y, res_ink_w + 0.5 * e, ammo_h)

    local ia_x = custody_totals and right_x or (res_x + res_ink_w + 0.5 * e + clip_gap)
    local ia_avail = ammo_right_budget - ia_x
    if ia_avail < 10 * e then ia_avail = 10 * e end
    set_visible(self._inactive_ammo_text, ammo_visible or custody_totals ~= nil)
    exp.inactive_ammo_text_visible = ammo_visible or custody_totals ~= nil
    exp.inactive_ammo_text = self:_fit(self._inactive_ammo_text, "iaw", ia_str, common_sz, false, nil, ia_avail, ammo_h)
    pcall(write_color, self._inactive_ammo_text, DIM)
    exp.inactive_ammo_text_color = dim_rgb
    local ia_ink_w = exp.inactive_ammo_text.ink_w or ia_avail
    shape(self._inactive_ammo_text, ia_x, ammo_y, ia_ink_w + 0.5 * e, ammo_h)
    expect_rect(exp, "inactive_ammo_text_geo", ia_x, ammo_y, ia_ink_w + 0.5 * e, ammo_h)

    shape(self._downs_icon, heart_x, heart_cy - heart_sz_val * 0.5, heart_sz_val, heart_sz_val)
    set_visible(self._downs_icon, heart_visible == true)
    pcall(write_color, self._downs_icon, WHITE)

    expect_rect(exp, "downs_icon_geo", heart_x, heart_cy - heart_sz_val * 0.5, heart_sz_val, heart_sz_val)
    exp.downs_icon_visible = heart_visible
    exp.downs_icon_color = white_rgb
    if heart_visible and heart_res then
        exp.downs_icon_texture = heart_res.texture
    end

    set_visible(self._downs_text, not_bot)
    exp.downs_text_visible = not_bot
    exp.downs_text = self:_fit(self._downs_text, "dwt", count_str, count_sz, false, nil, count_ink_w + 0.5 * e, ammo_h)
    pcall(write_color, self._downs_text, WHITE)
    exp.downs_text_color = white_rgb
    local count_ink_w2 = exp.downs_text.ink_w or count_ink_w
    shape(self._downs_text, count_x, count_y, count_ink_w2 + 0.5 * e, ammo_h)
    expect_rect(exp, "downs_text_geo", count_x, count_y, count_ink_w2 + 0.5 * e, ammo_h)

    local eq_x = right_x
    local eq_w = right_w / 3
    local cb_x = right_x + right_w / 3
    local cb_w = right_w / 3
    local pj_x = right_x + 2 * right_w / 3
    local pj_w = right_w / 3
    if column then
        pj_w = math.min(pj_w, 55 * e)
        pj_x = state_right - pj_w
        state_right = pj_x - 4 * e
    end
    local eq_sz = 20 * e

    local dep_icon_vis = false
    local cb_icon_vis = false
    local pj_icon_vis = false
    local dep_res, cb_res, pj_res

    if not_bot then
        local dep_icon_id = lookup_dep_icon_id(actor)
        if dep_icon_id then
            dep_res = resolve_icon(dep_icon_id)
            if dep_res and dep_res.ok then dep_icon_vis = true end
        end
        local has_cable = actor.equipment and actor.equipment.cable_ties ~= nil
        if has_cable then
            cb_res = resolve_icon("equipment_cable_ties")
            if cb_res and cb_res.ok then cb_icon_vis = true end
        end
        local pj_icon_id = lookup_pj_icon_id(actor)
        if pj_icon_id then
            pj_res = resolve_icon(pj_icon_id)
            if pj_res and pj_res.ok then pj_icon_vis = true end
        end
    end

    local icon_sz = 22 * e

    local eq_ref_cy
    if is_bot then
        eq_ref_cy = hp_bg_y + hp_bg_h * 0.5
    else
        -- Anchor equipment at the TOP of the armor gauge instead of its
        -- center, reserving the lower half for the Kingpin/Hacker ACTIVE
        -- bar that appears in the ally HUD.
        eq_ref_cy = ar_bg_y + ar_bg_h * 0.25
    end
    local eq_text_y = eq_ref_cy - r1.h * 0.5
    local icon_y = eq_ref_cy - icon_sz * 0.5

    local di_x = eq_x
    local di_y = icon_y
    local ci_x = cb_x
    local ci_y = icon_y
    local pi_x = pj_x
    local pi_y = column and e or icon_y
    local pj_text_y = column and (STATE_BG_H_E * e - r1.h) * 0.5 or eq_text_y
    shape(self._deployable_icon, di_x, di_y, icon_sz, icon_sz)
    shape(self._cables_icon, ci_x, ci_y, icon_sz, icon_sz)
    shape(self._projectile_icon, pi_x, pi_y, icon_sz, icon_sz)

    local all_bound = true
    if not _bind_icon(self, self._deployable_icon, "_di_ic", dep_res, dep_icon_vis) then
        all_bound = false
    end
    if not _bind_icon(self, self._cables_icon, "_ci_ic", cb_res, cb_icon_vis) then
        all_bound = false
    end
    if not _bind_icon(self, self._projectile_icon, "_pj_ic", pj_res, pj_icon_vis) then
        all_bound = false
    end

    local di_actual = all_bound and dep_icon_vis
    local cb_actual = all_bound and cb_icon_vis
    local pj_actual = all_bound and pj_icon_vis

    local disp_eq, disp_cb, disp_pj, disp_eq_suffix, disp_pj_suffix =
        fmt_equipment(actor, di_actual, cb_actual, pj_actual)

    set_visible(self._deployable_icon, di_actual)
    set_visible(self._cables_icon, cb_actual)
    set_visible(self._projectile_icon, pj_actual)

    expect_rect(exp, "deployable_icon_geo", di_x, di_y, icon_sz, icon_sz)
    exp.deployable_icon_visible = di_actual
    expect_rect(exp, "cables_icon_geo", ci_x, ci_y, icon_sz, icon_sz)
    exp.cables_icon_visible = cb_actual
    expect_rect(exp, "projectile_icon_geo", pi_x, pi_y, icon_sz, icon_sz)
    exp.projectile_icon_visible = pj_actual
    if di_actual and dep_res then
        exp.deployable_icon_texture = dep_res.texture
    end
    if cb_actual and cb_res then
        exp.cables_icon_texture = cb_res.texture
    end
    if pj_actual and pj_res then
        exp.projectile_icon_texture = pj_res.texture
    end

    pcall(write_color, self._deployable_icon, WHITE)
    pcall(write_color, self._cables_icon, WHITE)
    pcall(write_color, self._projectile_icon, WHITE)
    exp.deployable_icon_color = white_rgb
    exp.cables_icon_color = white_rgb
    exp.projectile_icon_color = white_rgb

    local eq_tx_x, eq_tx_w = eq_x, eq_w
    local cb_tx_x, cb_tx_w = cb_x, cb_w
    local pj_tx_x, pj_tx_w = pj_x, pj_w
    local icon_margin = 2

    if di_actual then
        eq_tx_x = eq_x + icon_sz + icon_margin
        eq_tx_w = eq_x + eq_w - eq_tx_x
        if eq_tx_w < 0 then eq_tx_w = 0 end
    end
    if cb_actual then
        cb_tx_x = cb_x + icon_sz + icon_margin
        cb_tx_w = cb_x + cb_w - cb_tx_x
        if cb_tx_w < 0 then cb_tx_w = 0 end
    end
    if pj_actual then
        pj_tx_x = pj_x + icon_sz + icon_margin
        pj_tx_w = pj_x + pj_w - pj_tx_x
        if pj_tx_w < 0 then pj_tx_w = 0 end
    end

    local equipment_w, equipment_h = shape(self._equipment_text, eq_tx_x, eq_text_y, eq_tx_w, r1.h)
    local cables_w, cables_h = shape(self._cables_text, cb_tx_x, eq_text_y, cb_tx_w, r1.h)
    local projectile_w, projectile_h = shape(self._projectile_text, pj_tx_x, pj_text_y, pj_tx_w, r1.h)

    exp.equipment_text = self:_fit(self._equipment_text, "dp", disp_eq, eq_sz, false, disp_eq_suffix, equipment_w, equipment_h, true)
    exp.cables_text = self:_fit(self._cables_text, "cb", disp_cb, eq_sz, false, nil, cables_w, cables_h, true)
    exp.projectile_text = self:_fit(self._projectile_text, "pj", disp_pj, eq_sz, true, disp_pj_suffix, projectile_w, projectile_h, true)

    set_visible(self._equipment_text, not_bot)
    set_visible(self._cables_text, not_bot)
    set_visible(self._projectile_text, not_bot)

    expect_rect(exp, "equipment_text_geo", eq_tx_x, eq_text_y, eq_tx_w, r1.h)
    expect_rect(exp, "cables_text_geo", cb_tx_x, eq_text_y, cb_tx_w, r1.h)
    expect_rect(exp, "projectile_text_geo", pj_tx_x, pj_text_y, pj_tx_w, r1.h)

    pcall(write_color, self._equipment_text, DIM)
    pcall(write_color, self._cables_text, DIM)
    pcall(write_color, self._projectile_text, DIM)
    exp.equipment_text_color = dim_rgb
    exp.cables_text_color = dim_rgb
    exp.projectile_text_color = dim_rgb

    local body_bottom = is_bot and (hp_bg_y + hp_bg_h)
        or math.max(ar_bg_y + ar_bg_h, eq_text_y + r1.h, icon_y + icon_sz)

    local content_bottom = math.max(r0.y + r0.h, body_bottom)
    local backdrop_w = w
    if is_bot then
        local name_ink = measure(self._name_text)
        if not name_ink then error("name measure failed") end
        backdrop_w = math.min(w, math.max(name_x + name_ink, hp_bg_x + hp_bg_w) + 2 * e)
    end
    local backdrop_h = content_bottom - body_offset + 2 * e
    if backdrop_h > g.h then error("crew content exceeds card") end
    shape(self._backdrop, 0, body_offset, backdrop_w, backdrop_h)
    write_color(self._backdrop, BACKDROP)
    set_alpha(self._backdrop, 0.65)
    set_visible(self._backdrop, true)
    expect_rect(exp, "backdrop_geo", 0, body_offset, backdrop_w, backdrop_h)

    render_header(self, exp, e, w, state_right, status_str, suffix, int_str, int_frac, white_rgb)
    render_condition(self, exp, e, column_x, column_w, body_offset, backdrop_h, condition, t)
    downed_border(self, exp, downed_decor, e, body_offset, backdrop_w, backdrop_h)
end

function Card:update(actor, t)
    actor = actor or {}
    self._rects = self._rects or {}
    local exp = {_rects = self._rects}
    self._exp = nil -- no previous/partial receipt during painting or after failure
    if not self._geo then
        pcall(function() self.root:set_visible(false) end)
        return false
    end
    if not self:_all_live() then return false end

    local g = self._geo
    local w = g.w
    local e = g.h / 120
    local is_bot = actor.ai == true
    local not_bot = not is_bot
    local in_custody = not_bot and actor.condition_icon == "mugshot_in_custody"
    local int_str = ""
    local int_frac = nil
    if not_bot then
        int_str, int_frac = fmt_interaction(actor, t)
    end
    local status_str = fmt_status(actor)
    local state_active = int_str ~= "" or status_str ~= ""
    local downed_decor = (actor.condition_icon == "mugshot_downed") and not_bot
    local condition = (downed_decor or in_custody) and not actor.condition_unverified and resolve_icon(actor.condition_icon)
    local state = self._transient
    local suffix
    if state then status_str, suffix = status_caption(state, status_str, state.seconds) end
    local body_offset = state_active and STATE_HEADER_E * e or 0
    local carry = kyohud.hud.carry
    local carry_text = not_bot and not in_custody and actor.carry_label or nil
    local shown = carry and (carry_text or self._carry_badge)
        and carry:present(self, self.root, carry_text, 0, body_offset, w, e, false)
    self._carry_h = shown and carry.HEIGHT * e or 0
    body_offset = body_offset + self._carry_h

    local rows = self:_rows(body_offset)

    local ok = pcall(paint_card, self, actor, t, exp, g, w, e, rows, body_offset,
        is_bot, in_custody, state, state_active, downed_decor, condition,
        status_str, suffix, int_str, int_frac)

    if ok then
        -- Normalize only our own primitives; color alpha shares the Diesel channel.
        for _, key in ipairs(NORMALIZE_ALPHA_KEYS) do
            if not pcall(set_alpha, self[key], 1) then ok = false end
        end
    end
    if ok then
        self._exp = exp
        local deck_ok = pcall(self._render_perkdeck, self)
        if not deck_ok then self._deck_exp = nil end
        return true
    end
    pcall(function() self.root:set_visible(false) end)
    self._exp = nil
    return false
end

-- Protect each live read independently so one broken getter does not skip
-- the remaining checks. Reuse the reader, never its result.
local function fetch_color(p, field)
    if field then p = p[field] end
    return p:color()
end

local function safe_color(p, field)
    local ok, color = pcall(fetch_color, p, field)
    if ok then return color end
end

-- Evaluate every live read even after a mismatch. Only code is shared;
-- nested proofs have independent boolean accumulators.
local function checked(result, condition)
    return result and not not condition
end

local function chk_text(p, e, geo_e, color_e, visible_e)
    local result = true
    if visible_e == nil then visible_e = true end
    result = checked(result, p:visible() == visible_e)
    result = checked(result, p:alpha() == 1)

    if e then
        result = checked(result, p:text() == e.text)
        result = checked(result, near(p:font_size(), e.fsize))
    end
    if color_e then
        local c = safe_color(p)
        if c then
            result = checked(result, color_near(c.r or 0, color_e.r))
            result = checked(result, color_near(c.g or 0, color_e.g))
            result = checked(result, color_near(c.b or 0, color_e.b))
        else
            result = false
        end
    end
    local tw, th = measure(p)
    -- Read the actual dimensions after measuring the ink, then use
    -- that same live geometry for placement and bounds inside this proof.
    local x, y, pw, ph = live_shape(p)
    result = checked(result, near(x, geo_e.x) and near(y, geo_e.y))
    result = checked(result, near(pw, geo_e.w) and near(ph, geo_e.h))
    if tw then
        result = checked(result, tw <= pw + 0.5)
        result = checked(result, th <= ph + 0.5)
    else
        result = false
    end
    return result
end

local function chk_icon(p, geo_e, vis_e, tex_e, color_e)
    local result = true
    result = checked(result, matches_shape(p, geo_e))
    result = checked(result, p:visible() == vis_e)
    result = checked(result, p:alpha() == 1)
    if color_e then
        local c = safe_color(p)
        if c then
            result = checked(result, color_near(c.r or 0, color_e.r))
            result = checked(result, color_near(c.g or 0, color_e.g))
            result = checked(result, color_near(c.b or 0, color_e.b))
        else
            result = false
        end
    end
    if tex_e then
        result = checked(result, _tex_matches(p, tex_e))
    end
    return result
end

local function chk_stroke(root, p, geo_e, vis_e, color_e, alpha_e)
    local result = true
    result = checked(result, p:parent() == root)
    result = checked(result, p:visible() == vis_e)
    result = checked(result, matches_shape(p, geo_e))
    result = checked(result, color_near(p:alpha(), alpha_e))
    if color_e then
        local c = safe_color(p)
        if c then
            result = checked(result, color_near(c.r or 0, color_e.r))
            result = checked(result, color_near(c.g or 0, color_e.g))
            result = checked(result, color_near(c.b or 0, color_e.b))
        else
            result = false
        end
    end
    return result
end

local function verify_card(self)
    local result = true
    local exp = self._exp

    result = checked(result, matches_shape(self.root, exp.root))
    result = checked(result, self.root:visible() == true)
    result = checked(result, self.root:alpha() == 1)

    local bg = self._backdrop
    local bg_geo = exp.backdrop_geo
    result = checked(result, bg:parent() == self.root and bg:visible() == true)
    result = checked(result, matches_shape(bg, bg_geo))
    result = checked(result, color_near(bg:alpha(), 0.65))
    local bg_color = bg:color()
    result = checked(result, bg_color ~= nil and color_near(bg_color.r, 0.02)
        and color_near(bg_color.g, 0.025) and color_near(bg_color.b, 0.03))

    result = chk_text(self._name_text, exp.name_text, exp.name_text_geo, exp.name_color) and result

    result = checked(result, matches_shape(self._peer_dot, exp.peer_dot_geo))
    result = checked(result, self._peer_dot:visible() == exp.peer_dot_visible)
    result = checked(result, self._peer_dot:alpha() == 1)
    local pdc = safe_color(self, "_peer_dot")
    if pdc then
        result = checked(result, color_near(pdc.r or 0, exp.peer_dot_color.r))
        result = checked(result, color_near(pdc.g or 0, exp.peer_dot_color.g))
        result = checked(result, color_near(pdc.b or 0, exp.peer_dot_color.b))
    else
        result = false
    end

    result = chk_text(self._rank_text, exp.rank_text, exp.rank_text_geo, exp.rank_text_color, exp.rank_text_visible) and result

    result = checked(result, matches_shape(self._hp_bg, exp.hp_bg_geo))
    result = checked(result, self._hp_bg:visible() == true)
    local hpbgc = safe_color(self, "_hp_bg")
    if hpbgc then
        result = checked(result, color_near(hpbgc.r or 0, exp.hp_bg_color.r))
        result = checked(result, color_near(hpbgc.g or 0, exp.hp_bg_color.g))
        result = checked(result, color_near(hpbgc.b or 0, exp.hp_bg_color.b))
    else
        result = false
    end

    result = checked(result, matches_shape(self._health_fill, exp.health_fill_geo))
    result = checked(result, self._health_fill:visible() == true)
    local hfc = safe_color(self, "_health_fill")
    if hfc then
        result = checked(result, color_near(hfc.r or 0, exp.health_fill_color.r))
        result = checked(result, color_near(hfc.g or 0, exp.health_fill_color.g))
        result = checked(result, color_near(hfc.b or 0, exp.health_fill_color.b))
    else
        result = false
    end

    result = chk_text(self._health_text, exp.health_text, exp.health_text_geo, exp.health_text_color, exp.health_text_visible) and result

    result = checked(result, matches_shape(self._ar_bg, exp.ar_bg_geo))
    result = checked(result, self._ar_bg:visible() == exp.armor_visible)
    local arbgc = safe_color(self, "_ar_bg")
    if arbgc then
        result = checked(result, color_near(arbgc.r or 0, exp.ar_bg_color.r))
        result = checked(result, color_near(arbgc.g or 0, exp.ar_bg_color.g))
        result = checked(result, color_near(arbgc.b or 0, exp.ar_bg_color.b))
    else
        result = false
    end

    result = checked(result, matches_shape(self._armor_fill, exp.armor_fill_geo))
    result = checked(result, self._armor_fill:visible() == exp.armor_visible)
    local afc = safe_color(self, "_armor_fill")
    if afc then
        result = checked(result, color_near(afc.r or 0, exp.armor_fill_color.r))
        result = checked(result, color_near(afc.g or 0, exp.armor_fill_color.g))
        result = checked(result, color_near(afc.b or 0, exp.armor_fill_color.b))
    else
        result = false
    end

    result = chk_text(self._armor_text, exp.armor_text, exp.armor_text_geo, exp.armor_text_color, exp.armor_text_visible) and result
    result = chk_text(self._weapon_text, exp.weapon_text, exp.weapon_text_geo, exp.weapon_text_color, exp.weapon_text_visible) and result
    result = chk_text(self._reserve_text, exp.reserve_text, exp.reserve_text_geo, exp.reserve_text_color, exp.reserve_text_visible) and result
    result = chk_text(self._inactive_ammo_text, exp.inactive_ammo_text, exp.inactive_ammo_text_geo, exp.inactive_ammo_text_color, exp.inactive_ammo_text_visible) and result
    result = chk_text(self._equipment_text, exp.equipment_text, exp.equipment_text_geo, exp.equipment_text_color, exp.armor_visible) and result
    result = chk_text(self._cables_text, exp.cables_text, exp.cables_text_geo, exp.cables_text_color, exp.armor_visible) and result
    result = chk_text(self._projectile_text, exp.projectile_text, exp.projectile_text_geo, exp.projectile_text_color, exp.armor_visible) and result

    result = chk_icon(self._deployable_icon, exp.deployable_icon_geo, exp.deployable_icon_visible,
        exp.deployable_icon_texture, exp.deployable_icon_color) and result
    result = chk_icon(self._cables_icon, exp.cables_icon_geo, exp.cables_icon_visible,
        exp.cables_icon_texture, exp.cables_icon_color) and result
    result = chk_icon(self._projectile_icon, exp.projectile_icon_geo, exp.projectile_icon_visible,
        exp.projectile_icon_texture, exp.projectile_icon_color) and result

    result = chk_text(self._interaction_text, exp.interaction_text, exp.interaction_text_geo, exp.interaction_text_color, exp.interaction_text_visible) and result
    result = chk_text(self._status_text, exp.status_text, exp.status_text_geo, exp.status_text_color, exp.status_text_visible) and result

    result = chk_icon(self._downs_icon, exp.downs_icon_geo, exp.downs_icon_visible,
        exp.downs_icon_texture, exp.downs_icon_color) and result
    result = chk_text(self._downs_text, exp.downs_text, exp.downs_text_geo, exp.downs_text_color, exp.downs_text_visible) and result
    result = chk_text(self._downs_label, exp.downs_label, exp.downs_label_geo, exp.downs_label_color, exp.downs_label_visible) and result

    local sbg = self._state_bg
    local sbg_geo = exp.state_bg_geo
    result = checked(result, sbg:parent() == self.root)
    result = checked(result, sbg:visible() == exp.state_bg_visible)
    result = checked(result, matches_shape(sbg, sbg_geo))
    result = checked(result, color_near(sbg:alpha(), 0.65))
    local sbg_color = sbg:color()
    result = checked(result, sbg_color ~= nil and color_near(sbg_color.r, 0.02)
        and color_near(sbg_color.g, 0.025) and color_near(sbg_color.b, 0.03))

    local ifl = self._interaction_fill
    local ifl_geo = exp.interaction_fill_geo
    result = checked(result, ifl:parent() == self.root)
    result = checked(result, ifl:visible() == exp.interaction_fill_visible)
    result = checked(result, matches_shape(ifl, ifl_geo))
    result = checked(result, color_near(ifl:alpha(), exp.interaction_fill_alpha))
    local ifl_color = ifl:color()
    result = checked(result, ifl_color ~= nil and color_near(ifl_color.r, exp.interaction_fill_color.r)
        and color_near(ifl_color.g, exp.interaction_fill_color.g)
        and color_near(ifl_color.b, exp.interaction_fill_color.b))

    local ci = self._condition_icon
    local ci_geo = exp.condition_icon_geo
    result = checked(result, ci:parent() == self.root)
    result = checked(result, ci:visible() == exp.condition_icon_visible)
    result = checked(result, matches_shape(ci, ci_geo))
    result = checked(result, color_near(ci:alpha(), exp.condition_icon_alpha))
    if exp.condition_icon_color then
        local cic = safe_color(ci)
        if cic then
            result = checked(result, color_near(cic.r or 0, exp.condition_icon_color.r))
            result = checked(result, color_near(cic.g or 0, exp.condition_icon_color.g))
            result = checked(result, color_near(cic.b or 0, exp.condition_icon_color.b))
        else
            result = false
        end
    end
    if exp.condition_icon_texture then
        result = checked(result, _tex_matches(ci, exp.condition_icon_texture))
    end

    result = chk_stroke(self.root, self._down_top, exp.down_top_geo, exp.down_top_visible, exp.down_top_color, exp.down_top_alpha) and result
    result = chk_stroke(self.root, self._down_bottom, exp.down_bottom_geo, exp.down_bottom_visible, exp.down_bottom_color, exp.down_bottom_alpha) and result
    result = chk_stroke(self.root, self._down_left, exp.down_left_geo, exp.down_left_visible, exp.down_left_color, exp.down_left_alpha) and result
    result = chk_stroke(self.root, self._down_right, exp.down_right_geo, exp.down_right_visible, exp.down_right_color, exp.down_right_alpha) and result
    return result
end

function Card:verify()
    if not self:_all_live() then return false end
    if not self._geo then return false end
    if not self._exp then return false end
    local worked, result = pcall(verify_card, self)

    if not worked then return false end
    if not self:verify_deck() then result = false end
    return result
end

function Card:destroy()
    if live(self._parent) and live(self.root) then
        remove_owned(self._parent, self.root)
    end
    self.root = nil
    self._backdrop = nil
    self._parent = nil
    self._name_text = nil
    self._peer_dot = nil
    self._rank_text = nil
    self._hp_bg = nil
    self._health_fill = nil
    self._health_text = nil
    self._ar_bg = nil
    self._armor_fill = nil
    self._armor_text = nil
    self._weapon_text = nil
    self._reserve_text = nil
    self._inactive_ammo_text = nil
    self._equipment_text = nil
    self._cables_text = nil
    self._projectile_text = nil
    self._deployable_icon = nil
    self._cables_icon = nil
    self._projectile_icon = nil
    self._di_ic = nil
    self._ci_ic = nil
    self._pj_ic = nil
    self._interaction_text = nil
    self._interaction_fill = nil
    self._status_text = nil
    self._downs_icon = nil
    self._downs_text = nil
    self._downs_label = nil
    self._heart_ic = nil
    self._condition_ic = nil
    self._state_bg = nil
    self._condition_icon = nil
    self._recharge_fill = nil
    self._transient = nil
    self._down_top = nil
    self._down_bottom = nil
    self._down_left = nil
    self._down_right = nil
    self._deck_hacker_fill = nil
    self._deck_hacker_text = nil
    self._deck_absorb_top = nil
    self._deck_absorb_bottom = nil
    self._deck_absorb_left = nil
    self._deck_absorb_right = nil
    self._deck_absorb_armor = nil
    self._deck_absorb_hp = nil
    self._deck_dodge = nil
    self._deck_dodge_text = nil
    self._deck_maniac = nil
    self._deck_maniac_bg = nil
    self._deck_stoic_bg = nil
    self._deck_stoic_fill = nil
    self._deck_stoic_text = nil
    self._deck_copr_bg = nil
    self._deck_copr_fill = nil
    self._deck_copr_text = nil
    self._deck_delayed_armor = nil
    self._deck_delayed_health = nil
    self._deck_damage_top = nil
    self._deck_damage_bottom = nil
    self._deck_damage_left = nil
    self._deck_damage_right = nil
    self._perkdeck = nil
    self._deck_exp = nil
    self._deck_hidden = nil
    self._cache = nil
    self._geo = nil
    self._rects, self._palette = nil, nil
    self._rows_table = nil
    self._rows_h = nil
    self._rows_offset = nil
    self._exp = nil
end

kyohud.hud.crew_card = CC
return CC
