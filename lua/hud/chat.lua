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
    if not alive(scroll) or scroll:parent() ~= out or scroll:w() ~= width then return end
    if width == STOCK or (width == WIDE and out == M.output and chat == M.owner) then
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

local function invalidate()
    if kyohud.RequestFeedLayout then kyohud.RequestFeedLayout() end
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
    if not enabled() or p.hud ~= rt._manager or p.hud._hud_chat ~= chat or p.hud._hud_chat_ingame ~= chat
        or p.parent ~= chat._hud_panel or chat._layout_output_panel ~= layout or not alive(out) then return end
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
            return native._layout_output_panel(self.view, ...)
        end
    end
    return class._layout_output_panel(chat, ...)
end

function M:release(restore)
    local chat = self.owner
    if not chat then return end
    if rawget(chat, "_layout_output_panel") == layout then
        chat._layout_output_panel = nil
        if restore then
            local ok, out, width = pcall(surface, chat)
            -- The receiver is already stock. A disappearing text metric
            -- must not prevent the rest of the HUD from unmounting.
            if ok and out == self.output and width == WIDE then pcall(native._layout_output_panel, chat, true) end
        end
    end
    self.owner, self.output, self.view = nil, nil, nil
    if restore then invalidate() end
end

function M:refresh()
    local chat = rt._manager and rt._manager._hud_chat_ingame
    if self.owner and self.owner ~= chat then self:release(false) end
    if not enabled() then return self:release(true) end
    if type(chat) ~= "table" or rawget(chat, "_layout_output_panel") ~= (self.owner and layout) then return end
    local ok, out, width, reading = pcall(surface, chat)
    if not ok or not out or reading then return end
    if not self.owner then
        self.owner, self.output = chat, out
        self.view = setmetatable({owner=chat, _output_width=WIDE, set_scroll_indicators=indicators}, {__index=chat})
        chat._layout_output_panel = layout
    end
    if width == STOCK and #chat._lines > 0 then
        -- Protect only our extra reflow. Normal receive_message calls
        -- retain their own error and return semantics, without replay.
        invalidate()
        if not pcall(native._layout_output_panel, self.view, true) then self:release(true) end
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
