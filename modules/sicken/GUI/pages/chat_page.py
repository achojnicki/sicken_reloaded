from html import escape
from pathlib import Path
from pprint import pformat, pprint
from time import strftime

import wx
import wx.html2
import wx.stc
import mistune


class Chat_Page(wx.Panel):
	def __init__(self, root, parent, frame):
		self._root=root
		self._parent=parent
		self._frame=frame
		wx.Panel.__init__(self, parent)


		self._view_path=Path(self._root._paths('VIEWS_DIR')).joinpath('gui').joinpath('chat.view')

		self.chat_template=open(self._view_path,'r').read()
		self.sizer=wx.BoxSizer(wx.VERTICAL)        

		self.html=wx.html2.WebView.New(self)
		self.html.SetPage(self.chat_template,"")
		self.html.EnableContextMenu(self._root._config.chat.allow_context_menu)
		self.html.EnableAccessToDevTools(self._root._config.chat.allow_inspect)

		self.textctrl=wx.TextCtrl(self,
			id=wx.ID_ANY,
			pos=wx.DefaultPosition,
			size=wx.DefaultSize,
			style=wx.TE_PROCESS_ENTER
			)

		self._cleanup_button=wx.Button(self, label="Fix Tool Calls")
		self._new_chat_button=wx.Button(self, label="New Chat")
		self._screenshot_button=wx.Button(self, label="Screenshot")
		self._autoscroll_checkbox=wx.CheckBox(self, label='Autoscroll')
		self._autoscroll_checkbox.SetValue(True)


		self._bottom_bar_sizer=wx.BoxSizer(wx.HORIZONTAL)
		self._bottom_bar_sizer.Add(self._autoscroll_checkbox, 0, wx.EXPAND)
		self._bottom_bar_sizer.AddStretchSpacer(1)
		self._bottom_bar_sizer.Add(self._new_chat_button, 0, wx.EXPAND)
		self._bottom_bar_sizer.Add(self._cleanup_button, 0, wx.EXPAND)
		self._bottom_bar_sizer.Add(self._screenshot_button, 0, wx.EXPAND)


		self.sizer.Add(self.html, 1, wx.EXPAND)
		self.sizer.Add(self._bottom_bar_sizer, 0, wx.EXPAND)
		self.sizer.Add(self.textctrl, 0, wx.EXPAND)
		self.SetSizer(self.sizer)
	
		self.Bind(wx.EVT_TEXT_ENTER, self.enter_event, self.textctrl)
		self.Bind(wx.EVT_CHECKBOX, self._on_autoscroll_toggle, self._autoscroll_checkbox)
		self.Bind(wx.EVT_BUTTON, self._on_remove_tool_calls, self._cleanup_button)
		self.Bind(wx.EVT_BUTTON, self._on_new_chat, self._new_chat_button)
		self.Bind(wx.EVT_BUTTON, self._on_start_capture, self._screenshot_button)

		

		self._markdown=mistune.create_markdown(plugins=['table','url','task_lists','def_list','mark','superscript','subscript','strikethrough'])
		self.Show(True)



	def _on_new_chat(self, event=None):
		s='clean_chat();'
		self.html.RunScript(s)

		self._root._set_chat_uuid()

	def _on_remove_tool_calls(self, event=None):
		chat_uuid=self._root._chat_uuid
		chat=self._root._db.get_chat_messages(chat_uuid=chat_uuid, del_id=False)

		if chat[-1]['message_author'] =='tool_calls':
			self._root._db.remove_chat_message(_id=chat[-1]['_id'])

		self.resume(chat_uuid=chat_uuid)



	def _on_autoscroll_toggle(self, event=None):
		state=str(self._autoscroll_checkbox.GetValue()).lower()
		self.html.RunScript(f"autoscroll={state};""")


	def resume(self, chat_uuid):
		chat=self._root._db.get_chat_messages(chat_uuid=chat_uuid)

		s='clean_chat();'
		self.html.RunScript(s)

		self._root._chat_uuid=chat_uuid

		for message in chat:
			if message['message_author']=='Sicken.ai':

				if 'reasoning_content' in message and message['reasoning_content']:
					self.add_sickens_message(message=message['reasoning_content'], callafter=False)

				if 'speech' in message and message['speech']:
					self.add_sickens_message(message=message['speech'], callafter=False)

			elif message['message_author']=='function':
				self.add_system_message(pformat(message['message']), esc=True, callafter=False)

			elif message['message_author']=='tool_calls':
				if 'reasoning_content' in message and message['reasoning_content']:
					self.add_sickens_message(message=message['reasoning_content'], callafter=False)

				self.add_system_message(pformat(message['tool_calls']), esc=True, callafter=False)

			else:
				self.add_user_message(message['message'])

		self._parent.SetSelection(0)

		self.Layout()
		self.Update()

	def enter_event(self, event):
		msg=self.textctrl.GetValue()
		if msg!='':
			if not self._root._chat_uuid:
				self._root._set_chat_uuid()
				self._root._sicken_gui._historic_chats_page._propagate_chats()

			self.textctrl.SetValue("")
			self.add_user_message(msg)

			if msg[0]!='/':
				self._root._events.event(
						event_name="message_entered",
						event_data={
							"chat_uuid": self._root._chat_uuid,
							"message_author": self._root._config.user.username,
							"message_source": "sicken-gui",
							"message": msg 
							}
						)
			else:
				cmd, args=self.parse_command(msg)
				self._root._events.event(
						event_name="command_entered",
						event_data={
							"chat_uuid": self._root._chat_uuid,
							"message_author": self._root._config.user.username,
							"message_source": "sicken-gui",
							"cmd": cmd,
							"args": args
						  }
						)
			
	def add_user_message(self, message):
		message=message.replace('\\',"&#92;")
		message=message.replace('\n','\\n') 
		message=message.replace('\r','\\r') 
		message=escape(message)
		self.html.RunScript('add_user_message("{0}");'.format(message))

	def add_sickens_message(self, message, callafter=True):
		#message=message.replace('\r','')
		#message=message.replace('\t','')

		#message=self._markdown_escaper.escape(message)
		
		message=self._markdown(message)
		message=message.replace('\\',"&#92;")
		message=message.replace('\n','\\n') 
		message=message.replace('\r','\\r') 
		message=message.replace('"',"'")


		s='add_sickens_message("{0}");'.format(message)
		if callafter:
			wx.CallAfter(self.html.RunScript, s)
		else:
			self.html.RunScript(s)

	def add_system_message(self, message, esc=True, callafter=True):
		message=message.replace('\r','')
		message=message.replace('\t','\\t')
		
		if esc:
			message=escape(message)
			message=message.replace('\\',"&#92;")

		message=message.replace('\n','<br>')

		s='add_system_message("{0}");'.format(message)
		if callafter:
			wx.CallAfter(self.html.RunScript, s)
		else:
			self.html.RunScript(s)




	def _on_start_capture(self, event):
		hide_sb_js = """
		(function() {
			var style = document.createElement('style');
			style.id = '__hide_sb_style';
			style.innerHTML = '#chat_container::-webkit-scrollbar { display: none !important; } #chat_container { scrollbar-width: none !important; scroll-behavior: auto !important; }';
			document.head.appendChild(style);
		})();
		"""
		self.html.RunScript(hide_sb_js)
		
		_, total_h_str = self.html.RunScript("document.getElementById('chat_container').scrollHeight.toString();")
		_, view_h_str = self.html.RunScript("document.getElementById('chat_container').clientHeight.toString();")
		_, view_w_str = self.html.RunScript("document.getElementById('chat_container').clientWidth.toString();")
		_, rect_top_str = self.html.RunScript("document.getElementById('chat_container').getBoundingClientRect().top.toString();")
		_, rect_left_str = self.html.RunScript("document.getElementById('chat_container').getBoundingClientRect().left.toString();")
		
		total_h = int(float(total_h_str))
		view_h = int(float(view_h_str))
		view_w = int(float(view_w_str))
		offset_y = int(float(rect_top_str))
		offset_x = int(float(rect_left_str))
		
		scale = self.GetContentScaleFactor()
		
		full_bmp = wx.Bitmap(int(view_w * scale), int(total_h * scale))
		full_dc = wx.MemoryDC(full_bmp)
		
		# Start capture at Y = 0
		wx.CallLater(100, self._capture_slice, 0, view_h, total_h, view_w, offset_x, offset_y, scale, full_dc, full_bmp)

	def _capture_slice(self, current_y, view_h, total_h, view_w, offset_x, offset_y, scale, full_dc, full_bmp):
		scroll_js = f"""
		var d = document.getElementById('chat_container');
		d.scrollTop = {current_y};
		"""
		self.html.RunScript(scroll_js)
		
		wx.CallLater(150, self._grab_and_advance, current_y, view_h, total_h, view_w, offset_x, offset_y, scale, full_dc, full_bmp)

	def _grab_and_advance(self, requested_y, view_h, total_h, view_w, offset_x, offset_y, scale, full_dc, full_bmp):
		_, actual_y_str = self.html.RunScript("document.getElementById('chat_container').scrollTop.toString();")
		actual_y = int(float(actual_y_str))
		
		screen_x, screen_y = self.html.ClientToScreen((offset_x, offset_y))
		screen_dc = wx.ScreenDC()
		
		full_dc.Blit(
			0, int(actual_y * scale),
			int(view_w * scale), int(view_h * scale),
			screen_dc,
			int(screen_x * scale), int(screen_y * scale)
		)
		
		next_y = requested_y + view_h
		if next_y < total_h:
			self._capture_slice(next_y, view_h, total_h, view_w, offset_x, offset_y, scale, full_dc, full_bmp)
		else:
			full_dc.SelectObject(wx.NullBitmap)
			cleanup_js = """
			var s = document.getElementById('__hide_sb_style');
			if (s) s.remove();
			var d = document.getElementById('chat_container');
			d.scrollTop = 0;
			"""
			self.html.RunScript(cleanup_js)
			filename = strftime(self._root._paths('SCREENSHOTS_DIR') + "Sicken_screenshot_%Y-%m-%d_%H-%M-%S.png")

			img = full_bmp.ConvertToImage()

			img.SetOption(wx.IMAGE_OPTION_PNG_FORMAT, wx.PNG_TYPE_PALETTE)
			img.SetOption(wx.IMAGE_OPTION_PNG_COMPRESSION_LEVEL, 9)

			img.SaveFile(filename, wx.BITMAP_TYPE_PNG)
			wx.MessageBox(f"Screenshot saved to {filename}", "Done")