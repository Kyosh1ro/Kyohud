-- Only descendants of the hidden, KyoHUD-owned root are constructed here.
local V = {}
V.__index = V
local DASH = "—"
local function loc(key, args) return managers.localization:text(key, args) end
local function upper(key) return managers.localization:to_upper_text(key) end
local function cash(n) return managers.experience:cash_string(n) end

local function cell(p, key, x, y, w, h, size, color, align, wrap)
    local text = p:text({name = key, text = "", x = x, y = y, w = w, h = h, font_size = size,
        font = tweak_data.menu.pd2_medium_font, color = color, layer = 2, align = align or "left",
        vertical = "center", wrap = wrap == true, word_wrap = wrap == true})
    return {p = text, size = size}
end

local function member(parent, key, p)
    return alive(parent) and alive(p) and parent:child(key) == p and p:parent() == parent
end

local function wave_cell(parent, key, ...)
    local c = cell(parent, key, ...)
    c.parent, c.key = parent, key
    return c
end

local function measured_fit(p)
    local _, _, w, h = p:text_rect()
    return w > 0 and h > 0 and w <= p:w()+0.5 and h <= p:h()+0.5, w, h
end

-- Tracker descriptions are previews. Only at mount, after the full text fails
-- at the minimum font, search a bounded prefix. Keep names and numbers exact.
local function fit_description(p, source)
    local lo, hi, best = 1, math.min(#source - 1, 1024), nil
    while lo <= hi do
        local mid = math.floor((lo + hi) / 2)
        local cut = mid
        while cut > 0 do -- do not split a UTF-8 code point
            local next_byte = source:byte(cut + 1)
            if next_byte < 128 or next_byte >= 192 then break end
            cut = cut - 1
        end
        local prefix = source:sub(1, cut):gsub("%s+$", "")
        if not source:sub(#prefix+1, #prefix+1):match("%s") then
            prefix = prefix:match("^(.*%S)%s+%S+$") or prefix -- whole words when possible
        end
        local candidate = prefix .. "..."
        p:set_text(candidate)
        if p:text() ~= candidate then return false end
        if measured_fit(p) then
            if prefix ~= "" then best = candidate end
            lo = mid + 1
        else hi = mid - 1 end
    end
    if not best then return false end
    p:set_text(best)
    return p:text() == best and measured_fit(p)
end

-- Never silently ellipsize a build, name or counter. Use the original Tab if
-- even its compact type size will not fit; measure only when the text changes.
function V:put(c, value, allow_excerpt)
    if c.value == value then return end
    local p, size = c.p, c.size
    local str = value ~= nil and tostring(value) or DASH
    if c.parent and not member(c.parent, c.key, p) then self.fits = false; return end
    p:set_text(str)
    c.value = value
    if c.parent and not member(c.parent, c.key, p) then self.fits = false; return end
    if p:text() ~= str then self.fits = false; return end
    if str == "" then return end
    local minimum = math.min(size, 13)
    while true do
        -- Cells start at nominal size. Repair drift and shrink as needed,
        -- but don't invalidate the text layout just to reapply that size.
        if size ~= c.size or p:font_size() ~= size then
            if c.parent and not member(c.parent, c.key, p) then self.fits = false; return end
            p:set_font_size(size)
        end
        local fits, w, h = measured_fit(p)
        if fits then return w end
        if size == minimum then
            if allow_excerpt and w > 0 and w < math.huge and h > 0 and h < math.huge and fit_description(p, str) then return end
            self.fits = false; return
        end
        size = math.max(minimum, size - 2)
    end
end

local function icon(parent, name, x, y, size, texture, atlas)
    if not texture then return nil end
    return parent:bitmap({name = name, x = x, y = y, w = size, h = size, texture = texture,
        texture_rect = atlas, layer = 2, color = Color.white})
end

-- Compact team grid sizing. The first column is measured against the fixed
-- 15-value skill string (re-measured one point smaller only if the wider font
-- would exceed the target) and the perk column against the longest actual
-- translated deck plus its header.
local SKILLS_SIZE = 14
local HEAD_SIZE = 15
local PERK_SIZE = 17
local STAT_SIZE = 21
local PING_SIZE = 17
local FIRST_MAX = 400
local SKILLS_SAMPLE = "M:00 00 00  E:00 00 00  T:00 00 00  G:00 00 00  F:00 00 00"

-- Weapon thumbnails are the stock 256x128 inventory icons shown at 2:1 in two
-- lanes (primary left, secondary right). Bitmaps are owned by KyoHUD, lazily
-- created and reused; a native id is resolved only when it changes.
local WEAPON_LANE_W = 60
local WEAPON_LANE_H = 30
local WEAPON_LANE_GAP = 6
local ARMOR_SIZE, BADGE_W, BADGE_H = 30, 20, 17
local ICON_RETRY, ICON_MAX_FAILS = 1, 30

local function measure_text(m, str, size)
    if not m or str == nil or str == "" then return 0 end
    m:set_text(str)
    if m:text() ~= str then return 0 end
    m:set_font_size(size)
    local _, _, w = m:text_rect()
    if type(w) ~= "number" or w <= 0 or w >= math.huge then return 0 end
    return w
end

local function blackmarket_icon_path(method, id)
    if type(id) ~= "string" or id == "" then return nil end
    local bm = managers and managers.blackmarket
    if not bm or type(bm[method]) ~= "function" then return nil end
    local ok, path = pcall(bm[method], bm, id)
    if not ok or type(path) ~= "string" or path == "" then return nil end
    return path
end

local function texture_exists(path)
    if type(path) ~= "string" or path == "" then return false end
    local ok, has = pcall(function() return DB:has(Idstring("texture"), Idstring(path)) end)
    if not ok then return false end
    return has == true
end

local function set_bitmap_image(bmp, path)
    if not bmp then return false end
    if type(bmp.set_image) == "function" then
        if pcall(bmp.set_image, bmp, path) then return true end
    end
    if type(bmp.set_texture) == "function" then
        if pcall(bmp.set_texture, bmp, path) then return true end
    end
    return false
end

local function reposition(cell, x, w)
    cell.p:set_x(x)
    cell.p:set_w(w)
end

local FOOTER_FONT, VALUE_GAP, GROUP_GAP = 16, 5, 12

local function footer_text(view, c, value)
    value = value:gsub("[\r\n]+", " ")
    if c.value == value then return end
    c.p:set_text(value)
    if c.p:text() ~= value then view.fits = false; return end
    c.value, c.measured_at, view.xp.dirty = value, nil, true
end

-- Five unwrapped text runs, three groups: song | level and progress | estimate.
-- Try the largest common type size first. Only a changed publication can
-- trigger this fit; the crew's width and the tracker cards never move with it.
local function fit_footer(view)
    local x, music = view.xp, view.music
    local gaps = music.value ~= "" and 2 or 1
    for size = FOOTER_FONT, 13, -1 do
        local used, tallest = 2 * VALUE_GAP, 0
        for _, c in ipairs(x.cells) do
            if c.measured_at ~= size then
                local p = c.p
                p:set_font_size(size)
                if c.value == "" then c.advance, c.ink_h = 0, 0
                else
                    p:set_w(x.width) -- measure uncropped, not inside last tick's cell
                    local _, _, w, h = p:text_rect()
                    if not (w > 0 and w < math.huge and h > 0 and h < math.huge) then
                        return false
                    end
                    c.advance, c.ink_h = math.ceil(w), h
                    if size == 13 and (c.advance > x.width or h > x.text_h + .5) then
                        return false
                    end
                end
                c.measured_at = size
            end
            used, tallest = used + c.advance, math.max(tallest, c.ink_h)
        end
        if used + gaps * GROUP_GAP <= x.width and tallest <= x.text_h + .5 then
            local gap = math.floor((x.width - used) / gaps)
            local start = music.value ~= "" and music.advance + gap or 0
            local progress_w = x.heading.advance + VALUE_GAP + x.points.advance
            local gain_x = x.width - x.estimate.advance
            reposition(music, 0, music.advance)
            reposition(x.heading, start, x.heading.advance)
            reposition(x.points, start + x.heading.advance + VALUE_GAP, x.points.advance)
            reposition(x.label, gain_x - VALUE_GAP - x.label.advance, x.label.advance)
            reposition(x.estimate, gain_x, x.estimate.advance)
            x.track:set_x(start); x.track:set_w(progress_w)
            x.bar:set_x(start); x.bar:set_w(math.floor(progress_w * x.ratio))
            x.dirty = false
            return true
        end
    end
    return false
end

-- Match the assault corner's two finite-wave modes even when that custom
-- block is disabled. Clients can receive the HUD relay before Skirmish sync;
-- drop-ins can have GroupAI state before either has a positive number.
local function wave_number(v)
    local corner = v.hud._hud_assault_corner
    local total = managers.job:current_level_wave_count()
    if not corner or corner._max_waves ~= total or not (total >= 1 and total % 1 == 0) then return end
    local n
    if not Network:is_server() then
        n = corner._wave_number
        if n == 0 and v.holdout then n = managers.skirmish:current_wave_number() end
        if n == nil then return end
    end
    if not n or n == 0 then n = managers.groupai:state():get_assault_number() end
    if type(n) ~= "number" or n < 0 or n > total or n % 1 ~= 0 then return end
    return n, total
end

local function valid_label(s)
    return type(s) == "string" and s:find("%S") ~= nil and not s:find("ERROR:", 1, true)
end

local function wave_ink(c, parent)
    local p = c.p
    return c.parent == parent and member(parent, c.key, p)
        and p:visible() and p:alpha() > 0 and p:text() == c.value
end

local function wave_header(self)
    local header = self.header_panel
    return member(self.canvas, "header", header) and header:visible() and header:alpha() > 0
        and member(header, "loot", self.loot_panel) and self.loot_panel:visible() and self.loot_panel:alpha() > 0
end

-- Visible stock Skirmish uses current ransom, not a potential payout.
-- The same read serves the synchronous loot relay and the slow refresh.
function V:ransom()
    if not wave_header(self) then return false end
    local amount = managers.skirmish:current_ransom_amount()
    if type(amount) ~= "number" or not (amount >= 0 and amount < math.huge) then return false end
    if self.ransom_amount ~= amount then
        local value = cash(amount)
        if not valid_label(value) then return false end
        self:put(self.payout, value)
        self.ransom_amount = amount
    end
    return self.fits and wave_ink(self.payout, self.header_panel) and wave_ink(self.instant, self.header_panel)
end

-- Keep objective rows above the team board. Retain the cells on the press,
-- not the source: the game mutates and retires entries without a TAB event.
function V:wave_objectives()
    local rows, count = self.objectives, 0
    for _, data in pairs(managers.objectives:get_active_objectives()) do
        count = count + 1
        local y = self.board_top - count * 64
        if y < 4 or not valid_label(data.text) then return false end
        local row = rows[count]
        if not row then
            local w, key = self.board_width, "objective_" .. count
            if self.canvas:child(key) then return false end
            local p = self.canvas:panel({name=key, x=self.board_x, y=y, w=w, h=60})
            if not member(self.canvas, key, p) then return false end
            p:rect({x=0, y=0, w=w, h=60, color=Color(.88,.04,.065,.08), layer=0})
            row = {panel=p, key=key, title=wave_cell(p,"title",12,1,w-24,21,18,self.accent),
                detail=wave_cell(p,"detail",12,22,w-24,37,16,self.ink,nil,true)}
            rows[count] = row
        end
        if not member(self.canvas, row.key, row.panel) or not alive(row.title.p) or not alive(row.detail.p) then return false end
        self:put(row.title, data.text)
        self:put(row.detail, data.description or "")
        if not self.fits or not member(self.canvas, row.key, row.panel) then return false end
        if not row.panel:visible() then row.panel:show() end
        if row.panel:parent() ~= self.canvas or not row.panel:visible() or not (row.panel:alpha() > 0)
            or not wave_ink(row.title, row.panel) or not wave_ink(row.detail, row.panel) then return false end
    end
    for i = count + 1, #rows do
        local p = rows[i].panel
        if not member(self.canvas, rows[i].key, p) then return false end
        if p:visible() then p:hide(); if p:visible() then return false end end
    end
    return true
end

function V:waves(level, changed)
    local skirmish = managers.skirmish
    if self.holdout then
        if level.group_ai_state ~= "skirmish" then return false end
        local key = skirmish:is_weekly_skirmish() and "hud_weekly_skirmish" or "hud_skirmish"
        if changed or self.mode_key ~= key then
            local mode, ransom = upper(key), upper("hud_skirmish_ransom")
            if not valid_label(mode) or not valid_label(ransom) then return false end
            self:put(self.mode, mode)
            self:put(self.instant, ransom)
            self.mode_key, self.ransom_amount = key, nil
        end
        if not alive(self.loot_panel) or not self.loot_panel:visible() or not (self.loot_panel:alpha() > 0)
            or not wave_ink(self.mode, self.loot_panel) or not self:ransom() then return false end
    elseif level.group_ai_state ~= "safehouse" or managers.job:current_level_id() ~= "chill_combat" then
        return false
    end
    local n, total = wave_number(self)
    if not n then return false end
    if changed or n ~= self.number or total ~= self.total then
        self.wave = upper("ky_tab_wave") .. " " .. n .. "/" .. total
        self.number, self.total = n, total
    end
    return self:wave_objectives()
end

function V:header()
    local job = managers.job
    local level = job:current_level_data()
    if not level or not level.name_id then return false end
    if not job:current_stage_data() then return false end
    local stars = job:current_difficulty_stars()
    local id = tweak_data.difficulties[stars + 2]
    local difficulty_id, one_down = tweak_data.difficulty_name_ids[id], Global.game_settings.one_down
    local stage, days = job:current_stage(), #job:current_job_chain_data()
    local changed = self.localization ~= managers.localization
    local old_wave = self.wave
    if self.objectives and (not wave_header(self) or not self:waves(level, changed)) then return false end
    if changed or self.level_name ~= level.name_id then
        local title = self.title
        if title.parent and not member(title.parent, title.key, title.p) then return false end
        title.p:set_w(self.title_width)
        title.value = nil
        local width = self:put(title, loc(level.name_id))
        if width then
            if title.parent and not member(title.parent, title.key, title.p) then return false end
            title.p:set_w(math.min(self.title_width, math.ceil(width) + 1))
            self.ghost:set_x(title.p:right() + 5)
        end
        self.level_name = level.name_id
    end
    if self.objectives and not wave_ink(self.title, self.header_panel) then return false end
    if changed or old_wave ~= self.wave or self.stage ~= stage or self.days ~= days or self.difficulty_id ~= difficulty_id or self.one_down ~= one_down then
        local difficulty = upper(difficulty_id)
        if one_down then difficulty = difficulty .. " · " .. loc("menu_one_down") end
        local day = self.wave or loc("hud_days_title", {DAY = stage, DAYS = days})
        local prefix = day .. "   /   "
        self:put(self.meta, self.holdout and day or prefix .. difficulty)
        if not self.fits then return false end
        if not self.holdout and self.meta.p.set_range_color and tweak_data.screen_colors.risk then
            if self.objectives and not member(self.header_panel, self.meta.key, self.meta.p) then return false end
            self.meta.p:set_range_color(utf8.len(prefix), utf8.len(self.meta.value), tweak_data.screen_colors.risk)
        end
        self.stage, self.days, self.difficulty_id, self.one_down = stage, days, difficulty_id, one_down
    end
    if self.objectives and not wave_ink(self.meta, self.header_panel) then return false end
    self.localization = managers.localization
    local state = managers.groupai:state()
    local shadow = state:whisper_mode()
    local ghostable = job:is_level_ghostable(job:current_level_id()) and true or false
    if self.ghostable ~= ghostable then
        if ghostable then self.ghost:show() else self.ghost:hide() end
        self.ghostable = ghostable
    end
    if ghostable then
        local color = shadow and self.risk_blue or tweak_data.screen_colors.important_1
        if self.ghost_color ~= color then self.ghost:set_color(color); self.ghost_color = color end
    end
    if self.shadow ~= shadow or changed or self.context_due then
        if self.shadow ~= shadow or changed then
            self:put(self.context, upper(shadow and "ky_tab_pagers" or "ky_tab_converts"))
            if self.pager_icon then self.pager_icon:set_visible(shadow) end
            if self.joker_icon then self.joker_icon:set_visible(not shadow) end
        end
        self.shadow, self.context_due = shadow, false
        if shadow then
            local pager = tweak_data.player.alarm_pager
            local chances = managers.player:has_category_upgrade("player", "corpse_alarm_pager_bluff")
                and pager.bluff_success_chance_w_skill or pager.bluff_success_chance
            local max = #chances
            for i, chance in ipairs(chances) do if chance == 0 then max = i-1; break end end
            self:put(self.context_count, state:get_nr_successful_alarm_pager_bluffs() .. "/" .. max)
        else
            local player = managers.player
            local count = player.num_local_minions and player:num_local_minions()
            self:put(self.context_count, count or 0)
        end
    end
    return self.fits
end

function V:refresh_loot(defer)
    if self.holdout then return defer or self:ransom() end -- first read in header()
    local loot = managers.loot
    local req, bonus = loot:get_mandatory_bags_data(), loot:get_secured_bonus_bags_amount()
    local bags = req and req.amount and req.amount > 0 and (loot:get_secured_mandatory_bags_amount() .. "/" .. req.amount
        .. (bonus > 0 and ("+" .. bonus) or "")) or tostring(bonus)
    self:put(self.loot[1], bags); self:put(self.loot[2], managers.player:get_body_bags_amount())
    -- Sample both totals on every notification, even when the bag count is
    -- unchanged. Only the formatted text is reusable for this press.
    local small = loot:get_real_total_small_loot_value()
    if self.instant.value == nil or self.small_amount ~= small then
        self:put(self.instant, self.cash_label .. "  " .. cash(small))
        self.small_amount = small
    end
    self.bags = bags
    self.pending_payout = defer
    if defer then self:put(self.payout, DASH) else self:read_payout() end
    return self.fits
end

-- A rapid reopen can reuse a confirmed payout. Events always read through;
-- a hit never extends the original deadline, even across many short presses.
function V:read_payout(reopen)
    local money, job, loot = managers.money, managers.job, managers.loot
    local now = Application:time()
    local contract = job:current_job_id()
    local stage, id, stars = job:current_stage(), job:current_level_id(), job:current_difficulty_stars()
    local shadow = managers.groupai:state():whisper_mode()
    local previous = self.data.payout
    local getter = money.get_potential_payout_from_current_stage
    local payout
    if reopen and previous and now and now >= previous.time and now - previous.time < 1
        and previous.shadow == shadow and previous.money == money and previous.getter == getter and previous.loot == loot
        and previous.job == job and previous.contract == contract and previous.stage == stage and previous.id == id and previous.stars == stars
        and previous.bags == self.bags and previous.small == self.small_amount then
        payout = previous.value
        self.recheck_payout = true
    else
        self.data.payout, self.recheck_payout = nil, nil
        payout = getter(money)
        if now and now >= 0 and now < math.huge and type(payout) == "number" and payout >= 0 and payout < math.huge then
            -- Reuse the private record only after the getter and validation.
            local record = self._payout_record or {}
            self._payout_record = record
            record.money, record.shadow, record.getter, record.loot = money, shadow, getter, loot
            record.job, record.contract, record.stage, record.id, record.stars = job, contract, stage, id, stars
            record.bags, record.small, record.value, record.time = self.bags, self.small_amount, payout, now
            self.data.payout = record
        end
    end
    if self.payout.value == nil or self.payout_amount ~= payout then
        self:put(self.payout, loc("hud_day_payout", {MONEY = cash(payout)}))
        self.payout_amount = payout
    end
end

-- Incomplete job/profile data can make a native estimate unavailable mid-heist.
local function read_xp(xp, fn, ...)
    if type(fn) ~= "function" then return end
    local ok, n = pcall(fn, xp, ...)
    if ok and type(n) == "number" and n >= 0 and n < math.huge then return math.floor(n) end
end

local function xp_number(xp, key, ...)
    return read_xp(xp, xp and xp[key], ...)
end

function V:experience()
    local xp, x = managers.experience, self.xp
    local level, cap = xp_number(xp, "current_level"), xp_number(xp, "level_cap")
    -- The opening pass paints actual progress only. Do not query mission,
    -- contract or alarm state for a projection we cannot publish yet.
    local gain
    if not self.pending_payout then
        -- Reuse a recent projection on rapid reopens. Recheck the cheap mission
        -- amount every second, and bound staleness for other XP multipliers.
        local mission = xp_number(xp, "mission_xp")
        local job, previous = managers.job, self.data.estimate
        local now = Application:time()
        local contract = job:current_job_id()
        local stage, id, stars = job:current_stage(), job:current_level_id(), job:current_difficulty_stars()
        local shadow = managers.groupai:state():whisper_mode()
        local getter = xp.get_xp_dissected
        if previous and now and now >= previous.time and now - previous.time < 5
            and previous.shadow == shadow and previous.bags == self.bags
            and previous.manager == xp and previous.getter == getter
            and previous.mission == mission and previous.level == level and previous.job == job
            and previous.contract == contract and previous.stage == stage and previous.id == id and previous.stars == stars
            and previous.payout == self.payout_amount and previous.small == self.small_amount then
            gain = previous.gain
        else
            self.data.estimate = nil
            gain = read_xp(xp, getter, true, 0, true)
            if gain and now and now >= 0 and now < math.huge and mission and level then
                local record = self._estimate_record or {}
                self._estimate_record = record
                record.manager, record.getter, record.shadow, record.bags = xp, getter, shadow, self.bags
                record.time, record.mission, record.level, record.job = now, mission, level, job
                record.contract, record.stage, record.id, record.stars = contract, stage, id, stars
                record.payout, record.small, record.gain = self.payout_amount, self.small_amount, gain
                self.data.estimate = record
            end
        end
    end
    local capped = level and cap and cap > 0 and level >= cap
    local pool = capped and (xp_number(xp, "current_rank") or 0) > 0
    local amount, total
    if pool then
        amount, total = xp_number(xp, "get_current_prestige_xp"), xp_number(xp, "get_max_prestige_xp")
    elseif level and cap and not capped then
        amount, total = xp_number(xp, "next_level_data_current_points"), xp_number(xp, "next_level_data_points")
    end
    if not x.ready or level ~= x.level or capped ~= x.capped or pool ~= x.pool or amount ~= x.amount or total ~= x.total then
        x.level, x.capped, x.pool, x.amount, x.total = level, capped, pool, amount, total
        local title = pool and x.pool_label or x.title
        footer_text(self, x.heading, level and (title .. " · " .. x.level_label .. " " .. level) or title)
        local value, ratio = DASH, 0
        if amount and total and total > 0 and amount <= total then
            value, ratio = xp:experience_string(amount) .. " / " .. xp:experience_string(total) .. " XP", amount / total
        elseif capped and not pool then value, ratio = x.maximum, 1 end
        footer_text(self, x.points, value)
        if x.ratio ~= ratio then x.ratio, x.dirty = ratio, true end
    end
    if not x.ready or gain ~= x.gain then
        footer_text(self, x.estimate, gain and ("+" .. xp:experience_string(gain) .. " XP") or DASH); x.gain = gain
    end
    x.ready = true
end

function V:crew()
    local src = self.data:rows(self.hud, self.roster)
    if not src then return false end
    if not next(src) then return false end
    local p1 = src[1] and src[1].perk or ""
    local p2 = src[2] and src[2].perk or ""
    local p3 = src[3] and src[3].perk or ""
    local p4 = src[4] and src[4].perk or ""
    if self._perk1 ~= p1 or self._perk2 ~= p2 or self._perk3 ~= p3 or self._perk4 ~= p4
        or self.row_w ~= self._col_rw then
        self._perk1, self._perk2, self._perk3, self._perk4 = p1, p2, p3, p4
        local perks = self.perks
        perks[1], perks[2], perks[3], perks[4] = p1, p2, p3, p4
        local previous = self.cols
        self:compute_columns()
        if self.initial_layout then
            self:_build_rows(self.initial_layout)
            self.initial_layout = nil
        elseif previous.perk ~= self.cols.perk or previous.x_ping ~= self.cols.x_ping then
            self:_apply_columns(previous)
        end
    end
    local now = self.roster.now
    for i = 1, 4 do
        local r, v = self.rows[i], src[i]
        -- A complete AI row is static until its assigned loadout changes.
        -- Missing textures retain their own retry path, without polling the unit.
        local bot = v and v.bot_source
        if not bot or r.painted_bot ~= bot or r.color ~= v.color then
            if v then
                self:put(r.name, v.name); self:put(r.skills, v.ai and self.ai or v.skills or DASH)
                self:put(r.perk, v.perk or DASH); self:put(r.ping, v.ping and (v.ping .. " ms") or DASH)
                self:put(r.kills, v.kills or DASH); self:put(r.specials, v.specials or DASH)
                local name_color = v.name_color or v.color
                if r.name_color ~= name_color then
                    r.name.p:set_color(name_color); r.name_color = name_color
                end
                if r.color ~= v.color then r.rule:set_color(v.color); r.color = v.color end
            end
            self:render_weapons(r, v, now)
            self:render_armor(r, v, now)
            if r.shown ~= (v ~= nil) then r.p:set_visible(v ~= nil); r.shown = v ~= nil end
            r.painted_bot = bot and (not v.primary_weapon or r.wp.path)
                and (not v.bot_ability or r.ws.bot) and (not v.bot_boost or r.vest.bot) and bot or nil
        end
    end
    return self.fits
end

function V:progress(a)
    local prog = a.spec
    if not prog then return end
    local max = type(prog.max) == "function" and prog:max() or prog.max
    local percent = max == nil
    max = max or 1
    if type(max) ~= "number" or max <= 0 then self.fits = false; return end
    local v = a.info.awarded and max or prog:get()
    if type(v) ~= "number" or v ~= v then self.fits = false; return end
    v = math.max(0, math.min(v, max))
    if a.last ~= v or a.max ~= max then
        self:put(a.value, percent and string.format("%d%%", 100*v/max) or string.format("%d / %d", v, max))
        a.fill:set_w(a.width*v/max); a.last, a.max = v, max
    end
end

function V:add_track(panel, id)
    local v = tweak_data.achievement.visual[id]
    local info = managers.achievment:get_info(id)
    local w = panel:w()
    local art = icon(panel, "icon", 6, 8, 36, tweak_data.hud_icons:get_icon_or(v.icon_id, "guis/dlcs/unfinished/textures/placeholder"))
    if not art then return false end
    if not info.awarded then
        art:set_alpha(.28)
        icon(panel, "locked", 6, 8, 36, "guis/dlcs/trk/textures/pd2/lock")
    end
    self:put(cell(panel,"title",50,2,w-58,23,20,self.ink),loc(v.name_id))
    self:put(cell(panel,"description",50,24,w-58,34,16,self.soft,nil,true),loc(v.desc_id),true)
    if v.progress then
        local a = {spec = v.progress, info = info, width = w-126}
        local bar = {x = 50, y = 65, w = a.width, h = 3, color = self.muted, layer = 1}
        panel:rect(bar); bar.w, bar.color, bar.layer = 0, self.accent, 2
        a.fill = panel:rect(bar)
        a.value = cell(panel,"amount",w-74,56,66,18,14,self.ink,"right")
        self:progress(a)
        if v.progress.update == "realtime" then self.realtime[#self.realtime+1] = a
        elseif v.progress.update == "second" then self.seconds[#self.seconds+1] = a end
    end
    return self.fits
end

function V:refit_footer()
    self.fits = fit_footer(self)
end

function V:update(t, dt)
    self.elapsed = self.elapsed + (dt or 0)
    self.slow = self.slow + (dt or 0)
    self.xp_elapsed = self.xp_elapsed + (dt or 0)
    for i = 1, #self.realtime do self:progress(self.realtime[i]) end
    if self.slow >= 1 or t == nil then
        self.slow, self.context_due = 0, true
        for i = 1, #self.seconds do self:progress(self.seconds[i]) end
    end
    -- Only a timed update consumes a pending stage. Release destroys the view
    -- and cancels both stages; an authoritative loot event supersedes payout.
    local paid = false
    if t ~= nil and self.pending_payout then
        self.pending_payout, paid = nil, true
        self:read_payout(true)
    elseif t ~= nil and self.pending_xp then
        self.pending_xp, self.xp_elapsed = nil, 0
        self:experience()
    end
    if t ~= nil and self.elapsed < .25 then
        if self.xp.dirty then self:refit_footer() end
        return self.fits, false
    end
    self.elapsed = 0
    if managers.mutators:are_mutators_active() then return false, true end
    if managers.crime_spree:is_active() then return false, true end
    if self.holdout ~= (managers.skirmish:is_skirmish() == true) then return false, true end
    if not paid and self.xp_elapsed >= 1 then
        if self.recheck_payout then
            self:read_payout()
            self.pending_xp = true
        else
            self.xp_elapsed = 0
            self:experience()
        end
    end
    local track = managers.music:current_track_string()
    if self.track ~= track then footer_text(self, self.music, track and track ~= "" and (self.music_label .. "  " .. track) or ""); self.track = track end
    if self.fits and self.xp.dirty then self:refit_footer() end
    return self:header() and self:crew(), true
end

-- Retain only the fixed advances from a successful press. Recheck a font
-- sample on this workspace; actual cells and perk names still fit live.
local function measure_grid(self, root)
    local m, previous = self.measure, self.data.tab_grid
    self.data.tab_grid = nil
    local sample = measure_text(m, SKILLS_SAMPLE, SKILLS_SIZE)
    local font, w, h = tweak_data.menu.pd2_medium_font, root:w(), root:h()
    if previous and previous.font == font and previous.sample == sample
            and previous.w == w and previous.h == h and previous.deck == self.perk_label
            and previous.kill == self.kills_label and previous.special == self.specials_label
            and previous.protection == self.armor_label and previous.latency == self.ping_label then
        return previous
    end
    local valid = sample > 0
    local function tw(str, size)
        local width = measure_text(m, str, size)
        if not (width > 0) then valid = false end
        return width
    end
    local skills_tw = sample
    if skills_tw + 20 > FIRST_MAX then skills_tw = tw(SKILLS_SAMPLE, SKILLS_SIZE - 1) end
    local first = skills_tw + 20
    local perk_min = tw(self.perk_label, HEAD_SIZE) + 8
    local kills = math.max(tw("8888", STAT_SIZE), tw(self.kills_label, HEAD_SIZE)) + 8
    local specials = math.max(tw("888", STAT_SIZE), tw(self.specials_label, HEAD_SIZE)) + 8
    local armor = math.max(ARMOR_SIZE, tw(self.armor_label, HEAD_SIZE)) + 8
    local ping = math.max(tw("888 ms", PING_SIZE), tw(self.ping_label, HEAD_SIZE)) + 8
    local weapons = WEAPON_LANE_W * 2 + WEAPON_LANE_GAP + 8
    return {font = font, w = w, h = h, sample = sample, valid = valid,
        deck = self.perk_label, kill = self.kills_label, special = self.specials_label,
        protection = self.armor_label, latency = self.ping_label,
        first = first, perk_min = perk_min, kills = kills, specials = specials, armor = armor,
        ping = ping, weapons = weapons, fixed = first + kills + specials + weapons + armor + ping}
end

-- Keep both weapon lanes, armor and ping distinct. The deck may wrap inside
-- its existing two-line row without resizing the board during a press.
function V:compute_columns()
    local g, rw = self.grid, self.row_w
    local first, kills, specials, weapons, armor, ping = g.first, g.kills, g.specials, g.weapons, g.armor, g.ping
    local fixed, perk = g.fixed, g.perk_min
    for i = 1, #self.perks do
        perk = math.max(perk, measure_text(self.measure, self.perks[i], PERK_SIZE) + 8)
    end
    local budget = rw - fixed
    if budget < g.perk_min then
        self.fits = false
    end
    perk = math.max(g.perk_min, math.min(perk, budget))
    local gap = math.max(0, rw - fixed - perk) / 6
    local x_perk = first + gap
    local x_kills = x_perk + perk + gap
    local x_specials = x_kills + kills + gap
    local x_weapons = x_specials + specials + gap
    local x_armor = x_weapons + weapons + gap
    local x_ping = rw - ping
    self.weapons_x = x_weapons
    self.cols = {first = first, perk = perk, kills = kills, specials = specials, weapons = weapons,
        armor = armor, ping = ping, x_perk = x_perk, x_kills = x_kills,
        x_specials = x_specials, x_weapons = x_weapons, x_armor = x_armor, x_ping = x_ping}
    self._col_rw = rw
end

local BOT_INSET = (WEAPON_LANE_W - WEAPON_LANE_H) / 2

-- Only the perk column can change width. Moving the fixed-width cells
-- doesn't invalidate their fitted text, even when a peer changes deck.
function V:_apply_columns(previous)
    local c = self.cols
    local resize = previous.perk ~= c.perk
    if resize then
        self.h_perk.p:set_w(c.perk - 6)
        self.h_perk.value = nil
        self:put(self.h_perk, self.perk_label)
    end
    self.h_perk.p:set_x(8 + c.x_perk)
    self.h_kills.p:set_x(8 + c.x_kills)
    self.h_specials.p:set_x(8 + c.x_specials)
    self.h_weapons.p:set_x(8 + c.x_weapons)
    self.h_armor.p:set_x(8 + c.x_armor)
    if previous.x_ping ~= c.x_ping then self.h_ping.p:set_x(8 + c.x_ping) end
    for i = 1, 4 do
        local r = self.rows[i]
        if resize then r.perk.p:set_w(c.perk - 6); r.perk.value = nil end
        r.perk.p:set_x(c.x_perk)
        r.kills.p:set_x(c.x_kills)
        r.specials.p:set_x(c.x_specials)
        r.armor:set_x(c.x_armor)
        if previous.x_ping ~= c.x_ping then r.ping.p:set_x(c.x_ping) end
        if r.wp.bmp then r.wp.bmp:set_x(self.weapons_x + r.wp.rel_x) end
        if r.ws.bmp then r.ws.bmp:set_x(self.weapons_x + r.ws.rel_x) end
        if r.ws.bot then r.ws.bot:set_x(self.weapons_x + r.ws.rel_x + BOT_INSET) end
    end
end

local function paint_icon(parent, lane, path, x, y, w, h)
    if not path or not texture_exists(path) then return false end
    if not lane.bmp then
        lane.bmp = parent:bitmap({name=lane.name,x=x,y=y,w=w,h=h,texture=path,layer=2,color=Color.white})
        return lane.bmp ~= nil
    end
    if not set_bitmap_image(lane.bmp, path) then return false end
    lane.bmp:set_visible(true)
    return true
end

local function loadout_icon(parent, lane, id, now, method, x, y, w, h, fallback)
    if id == lane.id then
        if not id or lane.path then return lane.path end
        if lane.retry and now and now < lane.retry then return end
        if lane.fails >= ICON_MAX_FAILS then return end
    else
        lane.id, lane.path, lane.retry, lane.fails = id, nil, nil, 0
        lane.placeholder = nil
    end
    if id then
        local path = blackmarket_icon_path(method, id)
        if paint_icon(parent, lane, path, x, y, w, h) then
            lane.path, lane.placeholder = path, nil
            return path
        end
        lane.fails = lane.fails + 1
        lane.retry = now and now + ICON_RETRY or nil
        -- Keep the real ID pending; a fallback must never enter the risk calculation.
        if fallback and fallback ~= id then
            if lane.placeholder then return end
            if paint_icon(parent, lane, blackmarket_icon_path(method, fallback), x, y, w, h) then
                lane.placeholder = true
                return
            end
        end
    end
    if lane.bmp then lane.bmp:set_visible(false) end
end

local function bot_icon(parent, lane, name, id, x, size, now)
    if lane.bot_id ~= id then
        if lane.bot then parent:remove(lane.bot) end
        lane.bot_id, lane.bot, lane.bot_retry = id, nil, nil
    end
    if not id or lane.bot or (lane.bot_retry and now and now < lane.bot_retry) then return end
    lane.bot_retry = now and now + ICON_RETRY
    local icons = tweak_data.hud_icons
    if not icons then return end
    local ok, path, rect = pcall(icons.get_icon_data, icons, id)
    if ok and texture_exists(path) then
        lane.bot = icon(parent, name, x, 2, size, path, rect)
    end
end

function V:render_weapons(row, v, now)
    local human = v and not v.ai
    local primary = v and (v.primary_weapon or (human and "amcar")) or nil
    local secondary = human and (v.secondary_weapon or "glock_17") or nil
    loadout_icon(row.p, row.wp, primary, now, "get_weapon_icon_path", self.weapons_x, 2,
        WEAPON_LANE_W, WEAPON_LANE_H, human and "amcar")
    loadout_icon(row.p, row.ws, secondary, now, "get_weapon_icon_path", self.weapons_x + row.ws.rel_x, 2,
        WEAPON_LANE_W, WEAPON_LANE_H, "glock_17")
    if (v and v.ai) or row.ws.bot_id then
        bot_icon(row.p, row.ws, "bot_ability", v and v.bot_ability,
            self.weapons_x + row.ws.rel_x + BOT_INSET, WEAPON_LANE_H, now)
    end
end

function V:render_armor(row, v, now)
    local path = loadout_icon(row.armor, row.vest, v and v.armor, now, "get_armor_icon", row.art_x, 2, ARMOR_SIZE, ARMOR_SIZE)
    if (v and v.ai) or row.vest.bot_id then
        bot_icon(row.armor, row.vest, "bot_boost", v and v.bot_boost, row.art_x, ARMOR_SIZE, now)
    end
    local risk = path and v and v.detection_risk
    local color = risk and (not self.shadow and self.risk_gray or v.detection_maxed and self.risk_red or self.risk_blue)
    if row.risk == risk and row.risk_color == color then return end
    if risk then
        self:put(row.detection, risk)
        if row.risk_color ~= color then row.detection.p:set_color(color) end
    end
    row.badge:set_visible(risk ~= nil)
    row.risk, row.risk_color = risk, color
end

function V.create(root, hud, data, build)
    local tracked = managers.achievment:get_tracked_fill()
    if type(tracked) ~= "table" or #tracked > 4 then
        return
    end
    local self = setmetatable({hud = hud, data = data, fits = true, elapsed = 0, slow = 0, xp_elapsed = 1, rows = {}, loot = {},
        realtime = {}, seconds = {}, ink = Color.white, soft = Color(.76,.81,.82), muted = Color(.25,.32,.34),
        accent = kyohud.HUD_ACCENT_COLOR, ai = loc("ky_hud_crew_ai"), cash_label = loc("hud_instant_cash")}, V)
    self.perk_label = upper("ky_tab_perk")
    self.kills_label = upper("ky_tab_kills")
    self.specials_label = upper("ky_tab_specials")
    self.weapons_label = upper("ky_tab_weapons")
    self.armor_label = upper("ky_hud_player_armor")
    self.risk_gray = Color(.82,.82,.82)
    self.risk_red = Color(255,255,42,0) / 255 -- vanilla maximum detection
    self.risk_blue = tweak_data.screen_colors.ghost_color or Color(255,76,166,255) / 255
    self.ping_label = upper("ky_tab_ping")
    self.section_label = upper("ky_tab_team") .. " / " .. upper("ky_tab_skills")
    self.measure = root:text({name = "measure", text = "", font = tweak_data.menu.pd2_medium_font,
        font_size = SKILLS_SIZE, x = 0, y = 0, w = root:w(), h = 1, wrap = false, word_wrap = false})
    self.measure:set_visible(false)
    local grid = measure_grid(self, root)
    self.grid = grid
    local preferred = 16 + self.grid.fixed + math.max(96, self.grid.perk_min)
    local b = build(root, #tracked, preferred)
    if not b then return end
    local w = b.header:w()
    local job = managers.job
    self.holdout = managers.skirmish:is_skirmish() == true
    if self.holdout or job:current_level_id() == "chill_combat" then
        self.objectives, self.header_panel, self.loot_panel = {}, b.header, b.loot
        self.canvas, self.board_x, self.board_top, self.board_width = root, b.header:x(), b.header:y(), w
    end
    local mid, pay = math.floor(w*.27), b.loot:right()+6
    local header_cell = self.objectives and wave_cell or cell
    self.title = header_cell(b.header,"heist",12,2,mid-18,28,25,self.ink,nil,true)
    self.meta = header_cell(b.header,"day_risk",12,30,mid-18,19,16,self.accent)
    self.title_width = self.title.p:w()
    self.ghost = icon(b.header,"stealth",mid,8,16,"guis/textures/pd2/cn_minighost")
    local symbol_y, symbol_size = 25, 16
    local cx, cw = mid + 20, b.loot:x() - mid - 24
    self.context = cell(b.header,"context",cx,2,cw,18,15,self.soft)
    local function context_icon(name, texture, rect)
        if texture_exists(texture) then return icon(b.header,name,cx,b.loot:y()+symbol_y,symbol_size,texture,rect) end
    end
    local pager = kyohud:GetPagerIconDescriptor()
    self.pager_icon = context_icon("pager_icon", pager.texture, pager.rect)
    self.joker_icon = context_icon("joker_icon", kyohud.get_icon_data({skill_id="joker",skills_new={6,8}}))
    self.context_count = cell(b.header,"context_count",cx+20,b.loot:y()+20,cw-20,26,21,self.ink)
    self.payout = header_cell(b.header,"payout",pay,3,w-pay-12,25,21,self.ink,"right")
    self.instant = header_cell(b.header,"instant_cash",pay,28,w-pay-12,20,16,self.soft,"right")

    local panel = b.summary
    local width, text_h = panel:w(), panel:h() - 2
    local x = {width=width, text_h=text_h, title=upper("ky_tab_xp"), level_label=loc("ky_tab_level"),
        maximum=loc("ky_tab_level_cap"), pool_label=upper("ky_tab_pool")}
    self.xp = x
    self.music = cell(panel,"track",0,0,width,text_h,FOOTER_FONT,self.soft)
    self.music.value = ""
    self.music_label = upper("menu_es_playing_track")
    x.heading = cell(panel,"section",0,0,width,text_h,FOOTER_FONT,self.accent)
    x.points = cell(panel,"points",0,0,width,text_h,FOOTER_FONT,self.ink)
    x.label = cell(panel,"estimate_label",0,0,width,text_h,FOOTER_FONT,self.soft)
    x.estimate = cell(panel,"estimate",0,0,width,text_h,FOOTER_FONT,self.ink)
    x.cells = {self.music, x.heading, x.points, x.label, x.estimate}
    footer_text(self, x.label, upper("ky_tab_estimate"))
    x.track = panel:rect({name="xp_track",x=0,y=text_h,w=0,h=2,color=self.muted,layer=1})
    x.bar = panel:rect({name="xp_fill",x=0,y=text_h,w=0,h=2,color=self.accent,layer=2})

    if self.holdout then
        self.mode = wave_cell(b.loot,"mode",0,0,b.loot:w()-4,b.loot:h(),19,self.accent,"center",true)
    else
        local keys = {"hud_stats_bags_secured", "hud_body_bags"}
        local cw = math.floor(b.loot:w()/2)
        for i, key in ipairs(keys) do
            local lx = (i-1)*cw
            self:put(cell(b.loot,"label"..i,lx,2,cw-4,18,15,self.soft),upper(key))
            if not icon(b.loot,"symbol"..i,lx,symbol_y,symbol_size,tweak_data.hud_icons:get_icon_data(i==1 and "bag_icon" or "equipment_body_bag")) then
                return
            end
            self.loot[i] = cell(b.loot,"value"..i,lx+20,20,cw-24,26,21,self.ink)
        end
    end
    -- Construct the cells at their final widths on the first live roster
    -- read instead of painting a provisional grid and immediately refitting it.
    self.row_w, self.initial_layout = b.rows[1]:w(), b
    self.perks, self.roster = {}, {rows = {}}
    self:put(cell(b.footer,"section",12,0,w-24,19,16,self.accent),upper("hud_stats_tracked"))
    if #tracked == 0 then
        self:put(cell(b.footer,"empty",12,19,w-24,21,17,self.soft,nil,true),loc("hud_stats_no_tracked"))
    else
        for i, id in ipairs(tracked) do if not self:add_track(b.tracks[i],id) then return end end
    end

    if self:refresh_loot(true) and self:update() then
        if grid.valid then data.tab_grid = grid end
        self.pending_xp = true
        return self
    end
end

function V:_build_rows(b)
    local c = self.cols
    self.h_section = cell(b.team,"section",20,1,c.first-18,20,16,self.accent)
    self:put(self.h_section, self.section_label)
    self.h_perk = cell(b.team,"deck_label",8+c.x_perk,1,c.perk-6,20,15,self.soft)
    self:put(self.h_perk, self.perk_label)
    self.h_kills = cell(b.team,"column_kills",8+c.x_kills,1,c.kills-6,20,15,self.soft,"right")
    self:put(self.h_kills, self.kills_label)
    self.h_specials = cell(b.team,"column_specials",8+c.x_specials,1,c.specials-6,20,15,self.soft,"right")
    self:put(self.h_specials, self.specials_label)
    self.h_weapons = cell(b.team,"column_weapons",8+c.x_weapons,1,c.weapons-6,20,15,self.soft)
    self:put(self.h_weapons, self.weapons_label)
    self.h_armor = cell(b.team,"column_armor",8+c.x_armor,1,c.armor-6,20,15,self.soft,"center")
    self:put(self.h_armor, self.armor_label)
    self.h_ping = cell(b.team,"ping_label",8+c.x_ping,1,c.ping-6,20,15,self.soft,"right")
    self:put(self.h_ping, self.ping_label)
    for i, p in ipairs(b.rows) do
        local h = p:h()
        local r = {p = p, rule = p:rect({x=0,y=3,w=3,h=h-6,color=self.accent,layer=2})}
        r.name = cell(p,"name",12,0,c.first-18,18,18,self.ink)
        r.skills = cell(p,"skills",12,18,c.first-18,16,14,self.soft)
        r.perk = cell(p,"perk",c.x_perk,0,c.perk-6,h,17,self.ink,nil,true)
        r.kills = cell(p,"kills",c.x_kills,0,c.kills-6,h,21,self.ink,"right")
        r.specials = cell(p,"specials",c.x_specials,0,c.specials-6,h,21,self.ink,"right")
        r.armor = p:panel({name="armor",x=c.x_armor,y=0,w=c.armor-6,h=h})
        r.art_x = math.floor((r.armor:w() - ARMOR_SIZE)/2)
        r.vest = {name="worn_armor", fails=0}
        r.badge = r.armor:panel({name="risk_badge",x=r.art_x+ARMOR_SIZE-BADGE_W,y=2+ARMOR_SIZE-BADGE_H,
            w=BADGE_W,h=BADGE_H,layer=3,visible=false})
        r.badge:rect({name="contrast",w=BADGE_W,h=BADGE_H,color=Color(.82,.025,.035,.04),layer=0})
        r.detection = cell(r.badge,"detection",0,0,BADGE_W,BADGE_H,16,self.ink,"center")
        r.ping = cell(p,"ping",c.x_ping,0,c.ping-6,h,17,self.ink,"right")
        r.wp = {id = nil, path = nil, bmp = nil, fails = 0, retry = nil, rel_x = 0, name = "wpri"}
        r.ws = {id = nil, path = nil, bmp = nil, fails = 0, retry = nil, rel_x = WEAPON_LANE_W + WEAPON_LANE_GAP, name = "wsec"}
        self.rows[i] = r
    end
end

kyohud.team_tab_view = V
return V
