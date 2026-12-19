"""Colour theme for the Sicken desktop GUI.

The palette mirrors the public website (`sicken_website/assets/style.css`) and
the web interface worker (`workers/sicken-webinterface/static/css/style.css`),
so the desktop GUI, the browser interface and the site look like one product.
"""

import wx

try:
	import wx.html2
	WEBVIEW_TYPES=(wx.html2.WebView,)
except Exception:
	WEBVIEW_TYPES=()


# --- palette (same values as the website) -------------------------------
BG=(7, 8, 11)             # #07080b
BG_ALT=(10, 12, 17)       # #0a0c11
PANEL=(14, 17, 24)        # #0e1118
PANEL_2=(17, 21, 30)      # #11151e
BORDER=(26, 27, 30)       # rgba(255,255,255,.075) over BG
BORDER_STRONG=(44, 46, 51)

TEXT=(221, 228, 238)      # #dde4ee
TEXT_DIM=(168, 178, 194)  # #a8b2c2
MUTED=(125, 135, 152)     # #7d8798

ACCENT=(129, 90, 156)     # #815a9c
ACCENT_DEEP=(109, 74, 134)  # #6d4a86
ACCENT_2=(183, 142, 214)  # #b78ed6

OK=(111, 185, 140)
WARN=(240, 176, 63)       # #f0b03f (site --warn)
ERR=(217, 122, 122)

LOG_LEVEL_COLOURS={
	'DEBUG': MUTED,
	'INFO': TEXT_DIM,
	'SUCCESS': OK,
	'WARNING': WARN,
	'ERROR': ERR,
	'FATAL': ERR,
	}


def colour(rgb)->wx.Colour:
	return wx.Colour(*rgb)


def blend(foreground, background, alpha:float)->tuple:
	"""Blends two RGB tuples - used for the subtle row tints."""
	return tuple(int(round(background[i]+(foreground[i]-background[i])*alpha)) for i in range(3))


def _safe(function, *args):
	try:
		return function(*args)
	except Exception:
		return None


def style_grid(grid):
	grid.SetDefaultCellBackgroundColour(colour(PANEL))
	grid.SetDefaultCellTextColour(colour(TEXT))
	grid.SetLabelBackgroundColour(colour(PANEL_2))
	grid.SetLabelTextColour(colour(TEXT_DIM))
	_safe(grid.SetGridLineColour, colour(BORDER))
	_safe(grid.SetSelectionBackground, colour(ACCENT))
	_safe(grid.SetSelectionForeground, wx.WHITE)
	_safe(grid.SetCellHighlightPenWidth, 0)


def style_list(ctrl):
	ctrl.SetBackgroundColour(colour(PANEL))
	ctrl.SetForegroundColour(colour(TEXT))


def style_text(ctrl):
	ctrl.SetBackgroundColour(colour(PANEL_2))
	ctrl.SetForegroundColour(colour(TEXT))


def style_tree(ctrl):
	ctrl.SetBackgroundColour(colour(PANEL))
	ctrl.SetForegroundColour(colour(TEXT))


def style_button(button):
	_safe(button.SetBackgroundColour, colour(ACCENT))
	_safe(button.SetForegroundColour, wx.WHITE)


def _style_children(window):
	for child in window.GetChildren():
		if isinstance(child, wx.grid.Grid):
			style_grid(child)
		elif isinstance(child, wx.ListCtrl):
			style_list(child)
		elif isinstance(child, wx.TextCtrl):
			style_text(child)
		elif isinstance(child, wx.TreeCtrl):
			style_tree(child)
		elif isinstance(child, wx.Button):
			style_button(child)
		elif isinstance(child, wx.CheckBox):
			_safe(child.SetForegroundColour, colour(TEXT_DIM))
		elif isinstance(child, wx.Choice):
			_safe(child.SetBackgroundColour, colour(PANEL_2))
			_safe(child.SetForegroundColour, colour(TEXT))
		elif WEBVIEW_TYPES and isinstance(child, WEBVIEW_TYPES):
			pass  # the web view paints its own colours (chat.view)
		else:
			_safe(child.SetBackgroundColour, colour(BG))
			_safe(child.SetForegroundColour, colour(TEXT))

		_style_children(child)


def apply_theme(window):
	"""Recursively paints a window (frame, panel, dialog) with the theme."""
	_safe(window.SetBackgroundColour, colour(BG))
	_safe(window.SetForegroundColour, colour(TEXT))
	_style_children(window)

	return window
