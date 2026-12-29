-- SPDX-License-Identifier: MIT
-- Pixel 10 Pro Fold (rango):
-- DSI-1 (DSI0): cover google-rgeb 1080x2364@60, scale 2.4, normal
-- DSI-2 (DSI1): inner google-rgea 2152x2076@60, scale 2, transform = 3 (right-side-up)
local omarchy_monitor_scale = 2.4
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = omarchy_monitor_scale })

local omarchy_gdk_scale = 2
hl.env("GDK_SCALE", tostring(omarchy_gdk_scale))

-- Unbind Omarchy laptop lid/clamshell handlers; rango handles dual panels here.
if _G._omamobile_rango_monitors_loaded then
  return
end
_G._omamobile_rango_monitors_loaded = true
hl.unbind("switch:on:Lid Switch")
hl.unbind("switch:off:Lid Switch")
hl.unbind("switch:on:Apple SMC power/lid events")
hl.unbind("switch:off:Apple SMC power/lid events")

local active_panel = nil

local function activate_cover()
  if active_panel == "cover" then
    return
  end
  active_panel = "cover"
  -- Strictly non-overlapping: disable old panel first so dc9x00 active_mask resets cleanly.
  hl.monitor({ output = "DSI-2", disabled = true })
  hl.monitor({ output = "DSI-1", mode = "preferred", position = "0x0", scale = 2.4, disabled = false })
  hl.device({ name = "stmicroelectronics-fst2-touchscreen", output = "DSI-2", transform = 0, enabled = false })
  hl.device({ name = "synaptics-touchcomm-touchscreen", output = "DSI-1", transform = 0, enabled = true })
end

local function activate_inner()
  if active_panel == "inner" then
    return
  end
  local switching = (active_panel ~= nil)
  active_panel = "inner"
  -- Strictly non-overlapping: disable old panel first so dc9x00 active_mask resets cleanly.
  hl.monitor({ output = "DSI-1", disabled = true })
  hl.monitor({ output = "DSI-2", mode = "preferred", position = "0x0", scale = 2, transform = 3, disabled = false })
  if switching then
    os.execute("omarchy-brightness-display on >/dev/null 2>&1 &")
  end
  hl.device({ name = "synaptics-touchcomm-touchscreen", output = "DSI-1", transform = 0, enabled = false })
  hl.device({ name = "stmicroelectronics-fst2-touchscreen", output = "DSI-2", transform = 0, enabled = true })
end

local function read_lid_state()
  local handle = io.popen("/usr/lib/omamobile-device-rango/rango-lid-state 2>/dev/null")
  if not handle then
    return "open"
  end
  local state = handle:read("*l")
  handle:close()
  if state == "closed" then
    return "closed"
  end
  return "open"
end

if read_lid_state() == "closed" then
  activate_cover()
else
  activate_inner()
end

hl.bind("switch:on:gpio-keys", activate_cover, { locked = true })
hl.bind("switch:off:gpio-keys", activate_inner, { locked = true })
