-- Desktop heist chat only. HUDChat still creates, measures, scrolls and fades
-- every line; the editor and the separate camera receiver stay native.
if RequiredScript ~= "lib/managers/hudmanagerpd2" or _G.IS_VR then return end
local H, class = kyohud and kyohud.hud, HUDChat
if not H or not H.runtime or H.chat or type(class) ~= "table" or not HUDManager
    or type(HUDManager._create_hud_chat) ~= "function" or not Hooks or not Hooks.PostHook
    or not Hooks.GetFunction or not debug or not debug.getinfo then return end

local STOCK, WIDE = 300, 380
local native = {}
for _, key in ipairs({"init", "receive_message", "_layout_output_panel", "_layout_input_panel", "set_scroll_indicators"}) do
    local fn = Hooks:GetFunction(class, key)
    if type(fn) ~= "function" or fn ~= class[key] then return end
    local ok, info = pcall(debug.getinfo, fn, "S")
    if not ok or not info or type(info.source) ~= "string" or
        info.source:lower():gsub("\\", "/"):gsub("^[@=]", ""):gsub("%.lua$", "") ~= "lib/managers/hud/hudchat" then return end
    native[key] = fn
end

local M, rt = {}, H.runtime
H.chat = M
local function enabled()
    return rt._mounted and not _G.IS_VR and kyohud.settings.enable_hud_foundation == true
        and kyohud.settings.enable_wide_chat == true
end

local function layout(chat, ...)
    return M:layout(chat, ...)
end

-- Only admit the stock writer and its original safe-area hierarchy. An
-- instance supplied by another HUD is not ours to reformat or restore.
local function surface(chat)
    local hud = managers and managers.hud
    if not hud or hud ~= rt._manager or hud._hud_chat_ingame ~= chat or hud._hud_chat_access == chat
        or HUDChat ~= class or getmetatable(chat) ~= class or chat._ws ~= hud._saferect
        or not ChatManager or chat._channel_id ~= ChatManager.GAME or chat._output_width ~= STOCK
        or chat._panel_width ~= 500 or type(chat._lines) ~= "table" then return end
    for key, fn in pairs(native) do
        if class[key] ~= fn or (key ~= "_layout_output_panel" and chat[key] ~= fn) then return end
    end
    local root, panel, input = chat._hud_panel, chat._panel, chat._input_panel
    if root ~= rt._parent_panel or not alive(root) or not alive(panel) or not alive(input)
        or root:child("chat_panel") ~= panel or panel:parent() ~= root or panel:w() ~= 500
        or panel:child("input_panel") ~= input or input:parent() ~= panel or input:w() ~= 500 then return end
    local out = panel:child("output_panel")
    if not alive(out) or out:parent() ~= panel or not (out:x() >= 0 and out:x() + WIDE <= panel:w()) then return end
    local scroll = out:child("scroll_panel")
    local width = out:w()
    local aligned = alive(scroll) and scroll:parent() == out and scroll:w() == width
    -- Once displaced, a new line or a different geometry ends our claim
    -- on the old 380. A later 380 can belong to the other writer.
    if out == M.yielded_output and (not aligned or width ~= WIDE
            or M.wide_tail ~= (chat._lines[#chat._lines] or chat._lines)) then
        M.wide_tail = nil
    end
    if not aligned then return end
    if width == STOCK or (width == WIDE and M.wide_tail and ((out == M.output and chat == M.owner)
            or (out == M.yielded_output and chat == M.stock_chat))) then
        -- Stock preserves a scrolled top, even if a shorter history would
        -- now end above the viewport bottom. Wait for the reader to leave.
        return out, width, width == STOCK and chat._focus and scroll:bottom() ~= out:h()
    end
end

-- A pre/post pair cannot undo a temporary field on a throwing layout. Use
-- one private receiver for this non-yielding method instead. Delegate the
-- indicator pass on the real receiver, including its native input layout.
local function indicators(view, ...)
    return view.owner:set_scroll_indicators(...)
end

local function widen(view, ...)
    -- receive_message appends before layout. Keep identity only, no text.
    local lines = view.owner._lines
    M.wide_tail = lines[#lines] or lines
    return native._layout_output_panel(view, ...)
end

local function invalidate()
    M.check_dialogue = true
    if kyohud.RequestFeedLayout then kyohud.RequestFeedLayout() end
end

-- A late instance override owns the slot. Keep only the old viewport
-- for read-only placement; never restore, invoke or wrap the new writer.
function M:_yield_layout()
    self.stock_chat, self.stock_output = self.owner, self.output
    self.yielded_output = self.output
    self.owner, self.output, self.view = nil, nil, nil
    invalidate()
end

-- HUDChat:receive_message appends a row before starting its fade. Read
-- only the tail identity (never the text); sample alpha until both fades end.
local function occupied(chat, out)
    if not alive(out) then return false end
    local input = chat._input_panel
    local editing = chat._focus or (alive(input) and input:visible() and input:alpha() > 0)
    return editing or (#chat._lines > 0 and out:visible() and out:alpha() > 0), editing
end

function M:sync_dialogue()
    if self.owner and rawget(self.owner, "_layout_output_panel") ~= layout then self:_yield_layout() end
    if not kyohud.settings.enable_buffs and not kyohud.settings.enable_killfeed then return end
    local hud = rt._manager
    local chat = hud and hud._hud_chat_ingame
    local lines = chat and hud._hud_chat == chat and getmetatable(chat) == class and chat._lines
    local tail = type(lines) == "table" and lines[#lines] or nil
    if not self.check_dialogue and self.last_line == tail and not (lines and chat._focus) then return end
    local incoming = tail and tail ~= self.last_line
    self.last_line = tail
    local out = self.output
    if lines and not self.owner then
        -- Observing this surface does not grant ownership of its layout.
        if self.stock_chat ~= chat then self.yielded_output, self.wide_tail = nil, nil end
        if self.stock_chat ~= chat or not self.stock_output then
            local ok, node = pcall(surface, chat)
            self.stock_chat, self.stock_output = chat, ok and node or nil
        end
        out = self.stock_output
    end
    local busy, editing = false, false
    if lines and out then
        local ok, visible, input = pcall(occupied, chat, out)
        busy = ok and (visible or incoming) or false
        editing = ok and input or false
    end
    -- With stock width there is no layout wrapper. A second message or
    -- the wider editor changes the occupied area even if chat stays busy.
    -- Coalesce with the ordinary draw; do not touch HUDChat or its text.
    if not self.owner and kyohud.RequestFeedLayout and (busy ~= (self.covers_dialogue == true)
            or (busy and incoming) or editing ~= (self.stock_editing == true)) then
        kyohud.RequestFeedLayout()
    end
    self.stock_editing = not self.owner and editing or false
    self.check_dialogue = busy
    if busy ~= self.covers_dialogue then
        self.covers_dialogue = busy
        local sm = managers.subtitle
        if kyohud._subtitle_changed and type(sm) == "table" then
            kyohud._subtitle_changed(rawget(sm, "__presenter"))
        end
    end
end

local function region(p, reserve, panel, node)
    local x, y = panel:x() + node:x(), panel:y() + node:y()
    local right, bottom = x + node:w(), y + node:h()
    if x >= 0 and y >= 0 and right > x and bottom > y and right <= p.w and bottom <= p.h then
        reserve(p, x, y, right, bottom, "chat")
    end
end

-- Only the message viewport and the visible editor occupy space. Neither
-- the 500-high host nor the lines scrolled outside the viewport do.
function M:reserve(p, reserve)
    local chat, out = self.owner, self.output
    if not chat and self.covers_dialogue then
        chat, out = self.stock_chat, self.stock_output
        -- A foreign instance method can still paint stock geometry. Check
        -- the live viewport, even after the method has been handed back.
        if not chat or not out or surface(chat) ~= out then return end
    elseif not chat or not enabled() or chat._layout_output_panel ~= layout then return end
    if p.hud ~= rt._manager or p.hud._hud_chat ~= chat or p.hud._hud_chat_ingame ~= chat
        or p.parent ~= chat._hud_panel or not alive(out) then return end
    local input, panel = chat._input_panel, chat._panel
    local messages = #chat._lines > 0 and (chat._focus or out:alpha() > 0)
    local editing = alive(input) and (chat._focus or input:alpha() > 0)
    if not (messages or editing) or not alive(panel) or not panel:visible() or panel:alpha() <= 0
        or panel:parent() ~= p.parent or not alive(p.parent) or p.parent:child("chat_panel") ~= panel then return end
    if messages and out:visible() and panel:child("output_panel") == out then region(p, reserve, panel, out) end
    if editing and input:visible() and panel:child("input_panel") == input then region(p, reserve, panel, input) end
end

function M:layout(chat, ...)
    if self.owner == chat and chat._layout_output_panel == layout and enabled() then
        local ok, out, _, reading = pcall(surface, chat)
        if ok and out == self.output and not reading then
            invalidate()
            return widen(self.view, ...)
        end
    end
    return class._layout_output_panel(chat, ...)
end

function M:release(restore)
    local chat, previous = self.owner, self.output
    if self.yielded_output then chat, previous = self.stock_chat, self.yielded_output end
    if chat then
        local writer = rawget(chat, "_layout_output_panel")
        if restore and writer ~= nil and writer ~= layout then
            -- Disabling the foundation unmounts our panels, not HUDChat.
            -- Retain the displaced viewport until remount or real teardown.
            if self.owner then self:_yield_layout() end
            self.check_dialogue, self.covers_dialogue, self.stock_editing = true, nil, nil
            return
        end
        if writer == layout then chat._layout_output_panel = nil end
        -- The other mod can hand back the saved wrapper or the empty slot.
        -- Only reflow the very same live viewport; never do so on teardown.
        if restore then
            local ok, out, width = pcall(surface, chat)
            if ok and out == previous and width == WIDE then pcall(native._layout_output_panel, chat, true) end
        end
    end
    self.owner, self.output, self.view, self.yielded_output = nil, nil, nil, nil
    self.stock_chat, self.stock_output, self.stock_editing, self.wide_tail = nil, nil, nil, nil
    if not restore then self.last_line = nil end
    self.check_dialogue, self.covers_dialogue = true, nil
    if restore and chat then invalidate() end
end

function M:refresh()
    local chat = rt._manager and rt._manager._hud_chat_ingame
    local current = self.owner or self.stock_chat
    if current and current ~= chat then self:release(false) end
    if type(chat) ~= "table" then return end
    local writer = rawget(chat, "_layout_output_panel")
    if self.owner and writer ~= layout then self:_yield_layout() end
    if writer ~= nil and (writer ~= layout or not (self.owner or self.yielded_output)) then return end
    if not enabled() then return self:release(true) end
    local ok, out, width, reading = pcall(surface, chat)
    if not ok or not out or reading then return end
    if not self.owner then
        self.stock_chat, self.stock_output, self.yielded_output = nil, nil, nil
        self.owner, self.output = chat, out
        self.view = setmetatable({owner=chat, _output_width=WIDE, set_scroll_indicators=indicators}, {__index=chat})
        chat._layout_output_panel = layout
    end
    if width == STOCK and #chat._lines > 0 then
        -- Protect only our extra reflow. Normal receive_message calls
        -- retain their own error and return semantics, without replay.
        invalidate()
        if not pcall(widen, self.view, true) then self:release(true) end
    end
end

Hooks:PostHook(HUDManager, "_create_hud_chat", "KH_HeistChat", function(hud)
    if rt._manager == hud then M:refresh() end
end)
if type(HUDManager.set_chat_focus) == "function" then
    Hooks:PostHook(HUDManager, "set_chat_focus", "KH_HeistChatFocus", function(hud, focus)
        if rt._manager ~= hud or hud._hud_chat ~= hud._hud_chat_ingame then return end
        if not focus and not M.owner and enabled() then M:refresh() end
        if M.owner then invalidate() end
    end)
end
