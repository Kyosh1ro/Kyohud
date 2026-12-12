-- Offline LuaJIT spike. Nothing here registers a game hook or an updater.
local M = {}
local Interaction = {}
Interaction.__index = Interaction
local ROOT = "kyohud_interaction_spike"
local FLASH_TIME = 0.6
local upper = utf8 and utf8.to_upper or string.upper

local function finite(n)
    return type(n) == "number" and n == n and math.abs(n) < math.huge
end

function Interaction:resize()
    if not alive(self._parent) or not alive(self._root) then return false end
    local w, h = self._parent:w(), self._parent:h()
    if not finite(w) or not finite(h) or w < 64 or h < 96 then return false end
    local width = math.min(w * 0.6, 560)
    local x, y = (w - width) / 2, h / 2 + 28
    self._root:set_shape(x, y, width, 54)
    self._prompt:set_shape(0, 0, width, 32)
    self._track:set_shape(0, 38, width, 8)
    self._fill:set_shape(0, 38, width * self._ratio, 8)
    self._flash:set_shape(0, 38, width, 8)
    self._width = width
    return self._root:w() == width and self._root:h() == 54
end

function Interaction:show_interact(data)
    local text = upper(data.text or "Press 'F' to interact")
    if self._text ~= text then self._prompt:set_text(text); self._text = text end
    self._prompt:set_visible(true)
end

function Interaction:remove_interact()
    self._prompt:set_visible(false)
end

function Interaction:_set_ratio(ratio)
    if self._ratio ~= ratio then
        self._fill:set_shape(0, 38, self._width * ratio, 8)
        self._ratio = ratio
    end
    self._fill:set_visible(self._active and ratio > 0)
end

function Interaction:show_interaction_bar(current, total)
    self._active = true
    self:_set_ratio(0)
    self._track:set_visible(true)
end

function Interaction:set_interaction_bar_width(current, total)
    if not self._active or not finite(current) or not finite(total) or total <= 0 then return end
    local ratio = current <= 0 and 0 or current >= total and 1 or current / total
    if ratio ~= self._ratio then self:_set_ratio(ratio) end
end

function Interaction:hide_interaction_bar(complete)
    self._active = false
    self:_set_ratio(0)
    self._track:set_visible(false)
    self._remaining = complete and FLASH_TIME or 0
    if complete then self._flash:set_alpha(1) end
    self._flash:set_visible(not not complete)
end

-- Only the harness drives this finite visual animation. The bar itself is fed by relays.
function Interaction:advance_completion(dt)
    if self._remaining == 0 then return false end
    if finite(dt) and dt > 0 then
        self._remaining = math.max(0, self._remaining - dt)
        self._flash:set_alpha(self._remaining / FLASH_TIME)
        if self._remaining == 0 then self._flash:set_visible(false) end
    end
    return self._remaining > 0
end

function Interaction:reset()
    self:remove_interact()
    self:hide_interaction_bar(false)
end

local function owned_child(parent, name, child)
    return alive(child) and child:parent() == parent and parent:child(name) == child
end

-- The factory has no unit/tweak argument in the game. Only the offline, isolated
-- drill rehearsal can supply this qualification in advance; normal setup is native.
local Drill = setmetatable({}, { __index = Interaction })
Drill.__index = Drill

local function render_drill(self, method, ...)
    local root = self._root
    if not owned_child(self._parent, ROOT, root) or not root:visible() or root:alpha() <= 0
        or root:w() ~= self._width or root:h() ~= 54
        or not owned_child(root, "prompt", self._prompt) or not owned_child(root, "track", self._track)
        or not owned_child(root, "fill", self._fill) or not owned_child(root, "flash", self._flash) then return false end
    if self._publication and type(self._publication.text) ~= "string" then return false end
    method(self, ...)
    local prompt = self._prompt
    if prompt:visible() ~= (self._publication ~= nil) then return false end
    if self._publication and (prompt:text() ~= self._text or prompt:alpha() <= 0
        or prompt:w() ~= self._width or prompt:h() ~= 32) then return false end
    if not self._total then return not self._track:visible() and not self._fill:visible() end
    local width = self._width * math.min(1, math.max(0, self._current / self._total))
    return self._track:visible() and self._track:alpha() > 0 and self._track:w() == self._width and self._track:h() == 8
        and self._fill:visible() == (width > 0) and self._fill:alpha() > 0 and self._fill:h() == 8
        and math.abs(self._fill:w() - width) < 0.01
end

local function drill_relay(self, method, ...)
    local manager, parent, root = self._manager, self._parent, self._root
    if manager._hud_interaction ~= self or self._hud.panel ~= parent or not alive(parent) then return end
    local ok, drawn = pcall(render_drill, self, method, ...)
    if ok and drawn then return end

    -- Stock init removes existing interact[_invalid]_text by name. Never use it
    -- to take over another writer, or touch a different/dead workspace.
    if parent:child("interact_text") or parent:child("interact_invalid_text") then return end
    if alive(root) or parent:child(ROOT) then
        if not owned_child(parent, ROOT, root) then return end
        parent:remove(root)
        if parent:child(ROOT) then return end
    end

    self._original(manager, self._hud)
    local native = manager._hud_interaction
    self._native = native
    -- Restore presentation only. The new stock circle ignores the tuple at
    -- construction; it needs the width publication in this very same dispatch.
    if self._publication then native:show_interact(self._publication) end
    if self._total then
        native:show_interaction_bar(self._current, self._total)
        native:set_interaction_bar_width(self._current, self._total)
    elseif method == Interaction.hide_interaction_bar and (...) then
        native:hide_interaction_bar(true) -- stock end animation, not a game result
    end
end

function Drill:show_interact(data)
    self._publication = { text = data.text, icon = data.icon }
    drill_relay(self, Interaction.show_interact, data)
end

function Drill:remove_interact()
    self._publication = nil
    drill_relay(self, Interaction.remove_interact)
end

function Drill:show_interaction_bar(current, total)
    self._current, self._total = current, total
    drill_relay(self, Interaction.show_interaction_bar, current, total)
end

function Drill:set_interaction_bar_width(current, total)
    if self._total and finite(current) and finite(total) and total > 0 then
        self._current, self._total = current, total
    end
    drill_relay(self, Interaction.set_interaction_bar_width, current, total)
end

function Drill:hide_interaction_bar(complete)
    self._current, self._total = nil, nil
    drill_relay(self, Interaction.hide_interaction_bar, complete)
end

local function make_factory(original, eligible, drill)
    local rehearsal
    return function(manager, ...)
        local existing = manager._hud_interaction
        if rehearsal and existing and rehearsal._manager == manager and (existing == rehearsal or existing == rehearsal._native) then
            return -- repeated setup must not replace the live stock circle either
        end
        if getmetatable(existing) == Interaction and existing._manager == manager then
            return
        end
        if eligible ~= true or existing ~= nil then return original(manager, ...) end

        local hud = ...
        local parent, root
        local ok, instance = pcall(function()
            hud = hud or manager:script(PlayerBase.PLAYER_INFO_HUD_PD2)
            parent = hud and hud.panel
            if not alive(parent) or parent:child(ROOT) ~= nil
                or parent:child("interact_text") ~= nil or parent:child("interact_invalid_text") ~= nil then return end
            root = parent:panel({ name = ROOT, layer = 2, visible = false })
            if not owned_child(parent, ROOT, root) then return end
            local font = tweak_data.hud_present
            local prompt = root:text({ name = "prompt", text = "", visible = false,
                font = font.text_font, font_size = font.text_size, align = "center", valign = "center",
                color = Color(1, 1, 1, 1) })
            local track = root:rect({ name = "track", visible = false, color = Color(0.65, 0, 0, 0) })
            local fill = root:rect({ name = "fill", layer = 1, visible = false, color = Color(1, 1, 1, 1) })
            local flash = root:rect({ name = "flash", layer = 2, visible = false, color = Color(1, 1, 1, 1) })
            if not owned_child(root, "prompt", prompt) or not owned_child(root, "track", track)
                or not owned_child(root, "fill", fill) or not owned_child(root, "flash", flash) then return end
            local adapter = setmetatable({ _manager = manager, _parent = parent, _root = root,
                _prompt = prompt, _track = track, _fill = fill, _flash = flash,
                _active = false, _ratio = 0, _remaining = 0 }, Interaction)
            if not adapter:resize() then return end
            root:set_visible(true)
            if root:visible() ~= true then return end
            if drill then
                adapter._original, adapter._hud = original, hud
                rehearsal = setmetatable(adapter, Drill)
            end
            return adapter
        end)
        if ok and instance then
            manager._hud_interaction = instance
            return
        end

        if root then
            pcall(function()
                if alive(parent) and owned_child(parent, ROOT, root) then
                    root:set_visible(false)
                    parent:remove(root)
                end
            end)
        end
        return original(manager, ...)
    end
end

function M.make_factory(original, eligible)
    return make_factory(original, eligible, false) -- original construction-only experiment
end

function M.make_drill_factory(original, consent, scene)
    if consent ~= true or type(scene) ~= "table" or scene.level_id ~= "ukrainian_job"
        or scene.tweak_data ~= "drill_jammed" or scene.whisper_mode ~= false or scene.stock_desktop ~= true then
        return original
    end
    return make_factory(original, true, true)
end

return M
