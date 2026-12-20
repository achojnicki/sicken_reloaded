from adistools.adisconfig import adisconfig

from sicken.log import Log
from sicken.config import Config
from sicken.paths import Paths

from eventlet import wsgi, monkey_patch
from eventlet import debug as eventlet_debug
from json import loads, dumps
from time import sleep, time
from uuid import uuid4
from threading import Lock

eventlet_debug.hub_prevent_multiple_readers(False)
monkey_patch()

from sicken.events_redis import events, events_listener
from flask import Flask, render_template, request
from flask_socketio import SocketIO
from engineio.payload import Payload

from os import environ



import functools

class agent_server:
	project_name="sicken-agent_server"

	NO_AGENTS_ONLINE_DESCRIPTION="No connection with the VM. No agents online."
	PROCESS_UNKNOWN_DESCRIPTION="The process with the given process_uuid is unknown to the agent_server. It was probably never spawned or the agent_server has been restarted since it was spawned."

	# an agent that does not ping for that many seconds is removed from the list of the online agents
	AGENT_PING_TIMEOUT=10

	def __init__(self, application, socketio):
		self.application=application
		self.socketio=socketio

		self._sicken_session_uuid=environ.get("SICKEN_SESSION_UUID")


		self._config=Config(self)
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

		self._log.info('Initialising sicken-agent_server worker')

		self.application.config['SECRET_KEY'] = self._config.agent_server.secret

		self._commands={}
		self._commands_lock=Lock()
		
		self._processes={}
		self._processes_lock=Lock()

		self._agents={}
		self._sid2agent_uuid={}

		self._agents_lock=Lock()
		self._sid2agent_uuid_lock=Lock()

		self._events=events(
			root=self, 
			session_key=self._sicken_session_uuid)
		self._events_listener=events_listener(self, session_key=self._sicken_session_uuid)


		self._events_listener.register_event("sicken-agent_command_execution_requests", self._command_execution_request)
		self._events_listener.register_event("sicken-agent_spawn_proceses_requests", self._spawn_process_request)
		self._events_listener.register_event("sicken-agent_terminal_snapshot_requests", self._terminal_snapshot_request)
		self._events_listener.register_event("sicken-agent_terminal_characters_requests", self._terminal_characters_request)

		self.bind_socketio_events()

		self._log.success('Worker sicken-agent_server initialised successfully')


	def start(self):
		try:
			self.socketio.start_background_task(target=self._events_listener.loop)
			self.socketio.start_background_task(target=self._agents_checker)

			self.socketio.run(self.application, host=self._config.agent_server.host, port=self._config.agent_server.port)
		except:
			raise




	
	def _agents_checker(self):
		while True:
			try:
				for agent_uuid in list(self._agents):
					with self._agents_lock:
						agent=self._agents.get(agent_uuid)

					if agent is None or not agent['last_ping']:
						continue

					elapsed=time()-agent['last_ping']

					if elapsed<self.AGENT_PING_TIMEOUT:
						continue

					self._log.warning(f"the agent {agent_uuid} (sid: {agent['sid']}) has not pinged for {elapsed:.1f} seconds - removing it from the list of the online agents")

					with self._sid2agent_uuid_lock:
						self._sid2agent_uuid.pop(agent['sid'], None)

					with self._agents_lock:
						self._agents.pop(agent_uuid, None)
			except Exception as exception:
				self._log.warning(f'The agents checker failed: {exception}')

			self.socketio.sleep(1)

	def _connect(self):
		pass

	def _agent_connect(self):
		agent_uuid=str(uuid4())

		with self._agents_lock:
			self._agents[agent_uuid]={"agent_uuid": agent_uuid,"sid": request.sid,  "last_ping": None}

		with self._sid2agent_uuid_lock:
			self._sid2agent_uuid[request.sid]=agent_uuid
	
		self._events.event(
				event_name="agent_connected",
				event_data={
					"agent_uuid": agent_uuid,
					"agent_sid": request.sid,
					"agent_remote_addr": request.remote_addr,
					"status": "Success",
					"status_description": f"A VM agent has connected. agent_uuid:{agent_uuid} remote_addr: {request.remote_addr}" 
					}
				)

		self._log.info(f'agent_connect  {agent_uuid} {request.sid} {request.remote_addr}')



	def _ping(self, data=None):
		with self._sid2agent_uuid_lock:
			agent_uuid=self._sid2agent_uuid.get(request.sid)

		if agent_uuid is None:
			return

		with self._agents_lock:
			agent=self._agents.get(agent_uuid)

			if agent is not None:
				agent['last_ping']=time()


	def _disconnect(self, reason=None):
		sid=request.sid

		with self._sid2agent_uuid_lock:
			agent_uuid=self._sid2agent_uuid.pop(sid, None)

		if agent_uuid is None:
			self._log.info(f'a client disconnected. sid: {sid}, reason: {reason}')
			return

		with self._agents_lock:
			self._agents.pop(agent_uuid, None)

		self._log.warning(f'the agent {agent_uuid} (sid: {sid}) has disconnected. Reason: {reason}')

	def _agents_sids(self):
		with self._agents_lock:
			return [self._agents[agent_uuid]['sid'] for agent_uuid in self._agents]

	def _process_error_response(self, process_uuid, command, status_description, exit_code=None):
		self._log.warning(f'Reporting a process error. process_uuid: {process_uuid}, status_description: {status_description}')
		self._events.event(
			event_name="terminal_snapshot",
			event_data={
				"process_uuid": process_uuid,
				"command": command,
				"terminal_snapshot": None,
				"status": "Error",
				"status_description": status_description,
				"exit_code": exit_code
				}
			)

	def _spawn_process_request(self, data):
		process_uuid=data['process_uuid']
		command=data['command']

		with self._processes_lock:
			self._processes[process_uuid]={
				"process_uuid": process_uuid,
				"command": command
			}

		sids=self._agents_sids()

		if not sids:
			self._log.warning(f'A spawn process request received, but there are no agents online. process_uuid: {process_uuid}, command: {command}')
			self._process_error_response(
				process_uuid=process_uuid,
				command=command,
				status_description=self.NO_AGENTS_ONLINE_DESCRIPTION
				)
			return

		for sid in sids:
			self.socketio.emit(
				'spawn_process_request',
					{
					"process_uuid": process_uuid,
					"command": command
					},
				to=sid
				)

	def _terminal_snapshot_request(self, data):
		process_uuid=data['process_uuid']

		with self._processes_lock:
			process=self._processes.get(process_uuid)

		if process is None:
			self._log.warning(f'A terminal snapshot request received for an unknown process. process_uuid: {process_uuid}')
			self._process_error_response(
				process_uuid=process_uuid,
				command=None,
				status_description=self.PROCESS_UNKNOWN_DESCRIPTION
				)
			return

		sids=self._agents_sids()

		if not sids:
			self._log.warning(f'A terminal snapshot request received, but there are no agents online. process_uuid: {process_uuid}')
			self._process_error_response(
				process_uuid=process_uuid,
				command=process['command'],
				status_description=self.NO_AGENTS_ONLINE_DESCRIPTION
				)
			return

		for sid in sids:
			self.socketio.emit(
				'terminal_snapshot_request',
					{
					"process_uuid": process_uuid,
					},
				to=sid
				)

	def _terminal_characters_request(self, data):
		process_uuid=data['process_uuid']
		characters_string=data['characters_string']

		with self._processes_lock:
			process=self._processes.get(process_uuid)

		sids=self._agents_sids()

		if not sids:
			self._log.warning(f'A terminal characters request received, but there are no agents online. process_uuid: {process_uuid}')
			self._process_error_response(
				process_uuid=process_uuid,
				command=process['command'] if process else None,
				status_description=self.NO_AGENTS_ONLINE_DESCRIPTION
				)
			return

		if process is None:
			self._log.warning(f'A terminal characters request received for an unknown process. process_uuid: {process_uuid}')
			self._process_error_response(
				process_uuid=process_uuid,
				command=None,
				status_description=self.PROCESS_UNKNOWN_DESCRIPTION
				)
			return

		for sid in sids:
			self.socketio.emit(
				'terminal_characters_request',
					{
					"process_uuid": process_uuid,
					"characters_string": characters_string
					},
				to=sid
				)

	def _process_terminal_snapshot_response(self, data):
		self._events.event(
			event_name="terminal_snapshot",
			event_data={
				"process_uuid": data['process_uuid'],
				"command": data.get('command'),
				"terminal_snapshot": data.get('terminal_snapshot'),
				"status": data.get('status'),
				"status_description": data.get('status_description'),
				"exit_code": data.get('exit_code')
				}
			)

	def _command_execution_request(self, data):
		command_uuid=data['command_uuid']
		timeout=data['timeout']
		with self._commands_lock:
			self._commands[data['command_uuid']]={
				"command_uuid": data['command_uuid'],
				"command": data["command"],
				"exitcode": None,
				"stdout": None,
				"stderr": None,
				"timeout": timeout
			}

		sids=self._agents_sids()

		if sids:
			for sid in sids:
				self.socketio.emit(
					'command_request',
						{
						"command_uuid": self._commands[command_uuid]['command_uuid'],
						"command": self._commands[command_uuid]['command'],
						"timeout": self._commands[command_uuid]['timeout']
						},
					to=sid
					)
		else:
			self._log.warning(f'A command execution request received, but there are no agents online. command_uuid: {command_uuid}')
			self._events.event(
				event_name="command_executed",
				event_data={
					"command_uuid": data['command_uuid'],
					"command": data['command'],
					"exit_code": None,
					"stdout": None,
					"stderr": None,
					"status": "Error",
					"status_description": self.NO_AGENTS_ONLINE_DESCRIPTION
					}
				)


	def _command_response(self, data):
		self._events.event(
			event_name="command_executed",
			event_data={
				"command_uuid": data['command_uuid'],
				"command": data['command'],
				"exit_code": data['exit_code'],
				"stdout": data['stdout'],
				"stderr": data['stderr'],
				"status": data['status'],
				"status_description": data['status_description']
				}
			)

	def bind_socketio_events(self):
		self.socketio.on_event('connect', self._connect, namespace="/")
		self.socketio.on_event('disconnect', self._disconnect, namespace="/")

		self.socketio.on_event('agent_connect', self._agent_connect, namespace="/")
		self.socketio.on_event('agent_ping', self._ping, namespace="/")
		self.socketio.on_event('command_response', self._command_response, namespace="/")
		self.socketio.on_event('terminal_snapshot_response', self._process_terminal_snapshot_response, namespace="/")




if __name__=="__main__":
	app = Flask(__name__)
	Payload.max_decode_packets = 5000
	socketio = SocketIO(
		app,
		cors_allowed_origins="*",
		max_http_buffer_size=200 * 1024 * 1024
		)

	bns=agent_server(app, socketio)
	bns.start()
