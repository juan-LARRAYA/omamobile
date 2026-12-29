-- SPDX-License-Identifier: MIT
-- hypr/phone.lua's 1Password hotkey override under a stub of Hyprland's Lua
-- API (hl.*) and Omarchy's helpers (o.*): when 1Password is installed and the
-- owner has not bound SUPER + SHIFT + SLASH in bindings.lua, route it through
-- omamobile-launch so it picks up the fitted .desktop entry; leave it alone
-- when 1Password is absent or the owner has their own binding.
-- SCENARIO: installed, own, commented, absent
-- Run from the package directory: SCENARIO=... HOME=... lua test/phone-1password.lua
local scenario = os.getenv("SCENARIO")
local noop = function() end
local binds = {}
local function dsp(name) return function(arg) return { dsp = name, arg = arg } end end
hl = {
  config = noop, window_rule = noop, layer_rule = noop, animation = noop, curve = noop, device = noop,
  unbind = function(keys)
    local kept = {}
    for _, b in ipairs(binds) do if b.keys ~= keys then kept[#kept + 1] = b end end
    binds = kept
  end,
  dsp = { window = { cycle_next = dsp("cycle_next"), bring_to_top = dsp("bring_to_top") }, focus = dsp("focus") },
}
o = {
  bind = function(keys, description, dispatcher, opts)
    binds[#binds + 1] = { keys = keys, description = description, dispatcher = dispatcher, opts = opts or {} }
  end,
  launch_on_start = noop,
  cmd_present = function(cmd) return cmd == "1password" and scenario ~= "absent" end,
}
-- Omarchy's default binding (default/hypr/bindings/applications.lua)
o.bind("SUPER + SHIFT + SLASH", "Passwords", { omarchy = "1password" })
if scenario == "own" then
  hl.unbind("SUPER + SHIFT + SLASH")
  o.bind("SUPER + SHIFT + SLASH", "My passwords", "keepassxc")
end
dofile("hypr/phone.lua")

local failed = false
local function check(ok, what)
  if ok then print("ok - " .. scenario .. ": " .. what) else print("not ok - " .. scenario .. ": " .. what); failed = true end
end
local found = {}
for _, b in ipairs(binds) do
  if b.keys == "SUPER + SHIFT + SLASH" then found[#found + 1] = b end
end
if scenario == "installed" or scenario == "commented" then
  check(#found == 1 and found[1].dispatcher == "omamobile-launch app 1password",
    "routes SUPER + SHIFT + SLASH through omamobile-launch")
elseif scenario == "own" then
  check(#found == 1 and found[1].dispatcher == "keepassxc",
    "preserves the owner's own SUPER + SHIFT + SLASH binding")
elseif scenario == "absent" then
  check(#found == 1 and type(found[1].dispatcher) == "table" and found[1].dispatcher.omarchy == "1password",
    "leaves Omarchy's installer hotkey untouched when 1Password is not installed")
else
  check(false, "unknown scenario")
end
os.exit(failed and 1 or 0)
