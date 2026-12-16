-- SuperBLT executes keybinds independently of RequiredScript.
local kd = rawget(_G, "KyoDebug")
if type(kd) == "table" and type(kd.mark) == "function" then
    pcall(kd.mark, kd)
end
