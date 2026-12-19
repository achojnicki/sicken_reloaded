from adistools.adisconfig import adisconfig

from sicken.config import Config
from sicken.log import Log
from sicken.GUI.GUI import Sicken_GUI
from sicken.events_redis import events, events_listener
from sicken.DB import DB
from sicken.paths import Paths

from uuid import uuid4
from time import time
from threading import Thread
from json import loads
from os import environ


import wx


class Sicken:
	project_name="sicken-gui"
	def __init__(self):
		self._active=True
		self._config=Config(self)
		self._sicken_session_uuid=environ.get("SICKEN_SESSION_UUID")


		self._paths=Paths()
		self._redis_config=adisconfig(
			self._paths("REDIS_CONFIG_FILE")
			)

		self._log=Log(
			parent=self,
			redis_host=self._redis_config.redis.host,
			redis_port=self._redis_config.redis.port,
			redis_db=self._redis_config.redis.db,
			redis_passwd=self._redis_config.redis.password,
			debug=self._config.log.debug,
			)

		self._log.info('Initialising sicken-gui')
		
		self._app=wx.App()

		self._events=events(self, session_key=self._sicken_session_uuid)
		self._events_listener=events_listener(self, session_key=self._sicken_session_uuid)

		self._events_listener.register_event("sicken-gui_responses", self._gui_response)
		self._events_listener.register_event("sicken-gui_logs", self._logs)
		self._events_listener.register_event("sicken-agent_connected_feedback", self._agent_connected_feedback)
		self._events_listener.register_event("sicken-gui_commands_feedback", self._command_feedback)

		
		self._db=DB(self)

		self._sicken_gui=Sicken_GUI(self)
		self._chat_uuid=None


		

		self._exception_warning_showed=False
		self._log.success('Worker sicken-gui initialised successfully')


	def _set_chat_uuid(self):
		self._chat_uuid=str(uuid4())
		self._db.create_chat(
			chat_uuid=self._chat_uuid,
			chat_created=time()
			)


	def _is_current_chat(self, message):
		"""True when the event belongs to the chat currently shown in the GUI.

		Events carrying a chat_uuid (answers and command feedback of the LLM
		workers) belong to that chat only - the answers and the feedback of
		other chats running in the same session must not be shown in the
		chat that is currently open.  Events without a chat_uuid (e.g. the
		agent_connected feedback) are broadcast to every chat.
		"""
		chat_uuid=message.get('chat_uuid')

		if not chat_uuid:
			return True

		return chat_uuid==self._chat_uuid

	def _command_feedback(self, message):
		if message and message.get('message'):
			if not self._is_current_chat(message):
				return

			self._sicken_gui._chat_page.add_system_message(message['message'], esc=message.get('escape', True))

	def _gui_response(self, message):
		if message and message.get('speech'):
			if not self._is_current_chat(message):
				return

			self._sicken_gui._chat_page.add_sickens_message(message['speech'])

	def _agent_connected_feedback(self, message):
		if message:
			self._sicken_gui._chat_page.add_system_message(message['status_description'], esc=True)


	def _logs(self, message):
		if message:
			wx.CallAfter(
				self._sicken_gui._logs_page._add_item,
				message)
			if message['exception_data'] and not self._exception_warning_showed:
				self._exception_warning_showed=True
				wx.CallAfter(wx.MessageBox, "Exception occured.", "Error", wx.OK|wx.ICON_ERROR)

	def start(self):
		self._sicken_gui.Show()

		t=Thread(target=self._events_listener.loop, args=[])
		t.daemon=True
		t.start()

		self._app.MainLoop()

if __name__=="__main__":
	app=Sicken()
	app.start()