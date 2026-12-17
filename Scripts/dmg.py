"""Finder layout for dmgbuild."""
files = ["build/universal/技能开关.app"]
symlinks = {"Applications": "/Applications"}
icon = files[0] + "/Contents/Resources/Switch.icns"
background = "build/install.tiff"
icon_locations = {"技能开关.app": (156, 194), "Applications": (484, 194)}
window_rect = ((160, 145), (640, 380))
icon_size = 110
text_size = 14
format = "UDZO"
filesystem = "HFS+"
