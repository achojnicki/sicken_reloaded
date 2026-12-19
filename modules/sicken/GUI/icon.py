"""Window icon for the Sicken desktop GUI.

Uses the same mark as the web interface (workers/sicken-webinterface/static/img/logo.svg),
rasterised into files/sicken/views/gui/logo.{ico,png}.
"""

from pathlib import Path

import wx


def _icon_files(root):
	base=Path(root._paths('VIEWS_DIR')).joinpath('gui')
	return base.joinpath('logo.ico'), base.joinpath('logo.png')


def set_window_icon(window, root)->bool:
	"""Sets the window (and taskbar) icon. Never raises - the GUI must not
	depend on the icon file being present."""
	ico_file, png_file=_icon_files(root)

	try:
		if ico_file.is_file():
			window.SetIcons(wx.IconBundle(str(ico_file)))
			return True
	except Exception:
		pass

	try:
		if png_file.is_file():
			window.SetIcon(wx.Icon(str(png_file)))
			return True
	except Exception:
		pass

	return False
