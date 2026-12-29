-- SPDX-License-Identifier: MIT
-- Pixel 10 Pro Fold (rango): llvmpipe CPU compositing settings.
-- Disabling Hyprland color management avoids CPU shader overhead on 2152x2076 frames.
hl.config({
  render = {
    cm_enabled = false,
  },
  decoration = {
    blur = { enabled = false },
    shadow = { enabled = false },
  },
  animations = {
    enabled = false,
  },
  misc = {
    disable_hyprland_logo = true,
    disable_splash_rendering = true,
  },
})

pcall(dofile, "/usr/share/omamobile/hypr/rango-monitors.lua")
