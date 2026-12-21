from adisconfig import adisconfig
from adislog import adislog

from argparse import ArgumentParser
from os import environ, read, write, close, makedirs, chdir
from os.path import abspath, dirname, expanduser, isfile, join
from platform import system
from select import select
from signal import SIGTERM, SIGINT, signal
from subprocess import Popen, PIPE, TimeoutExpired
from sys import stdout, stderr
from tempfile import gettempdir
from threading import Thread, Event, Lock
from time import sleep, monotonic
from uuid import uuid4

import socketio
import pyte
import psutil

# spawn_process and the terminal tools (lookup_process, send_process_characters)
# are built on the Unix pseudo terminal (pty) mechanics, which do not exist on
# Windows. The capability is detected once, at import time. When pty is not
# available the agent still works - the LLM keeps execute_command for running
# commands, and every attempt to use spawn_process is answered with an error
# explaining that the tool is unavailable on this platform.
try:
	import pty
	import fcntl, termios
	from os import setsid
	TERMINAL_SUPPORTED=True
except ImportError:
	TERMINAL_SUPPORTED=False

IS_WINDOWS=system()=='Windows'

AGENT_DIRECTORY=dirname(abspath(__file__))
DEFAULT_CONFIG_PATH=join(AGENT_DIRECTORY,'config.yaml')

SOCKETIO_URL='ws://{server_addr}:{server_port}/socket.io/'

REPLACE_MAP={
	"\\n": '\n',
	"\\r": '\r',
	"\\t": "\t",
	"\\x01": chr(0x01),
	"\\x02": chr(0x02),
	"\\x03": chr(0x03),
	"\\x04": chr(0x04),
	"\\x05": chr(0x05),
	"\\x06": chr(0x06),
	"\\x07": chr(0x07),
	"\\x08": chr(0x08),
	"\\x09": chr(0x09),
	"\\x0A": chr(0x0A),
	"\\x0a": chr(0x0A),
	"\\x0B": chr(0x0B),
	"\\x0b": chr(0x0B),
	"\\x0C": chr(0x0C),
	"\\x0c": chr(0x0C),
	"\\x0D": chr(0x0D),
	"\\x0d": chr(0x0D),
	"\\x0E": chr(0x0E),
	"\\x0e": chr(0x0E),
	"\\x0F": chr(0x0F),
	"\\x0f": chr(0x0f),
	"\\x10": chr(0x10),
	"\\x11": chr(0x11),
	"\\x12": chr(0x12),
	"\\x13": chr(0x13),
	"\\x14": chr(0x14),
	"\\x15": chr(0x15),
	"\\x16": chr(0x16),
	"\\x17": chr(0x17),
	"\\x18": chr(0x18),
	"\\x19": chr(0x19),
	"\\x1A": chr(0x1A),
	"\\x1a": chr(0x1A),
	"\\x00": chr(0x00),
	"\\x1b": chr(0x1B),
	"\\x1B": chr(0x1B),
	"\\x1c": chr(0x1C),
	"\\x1C": chr(0x1C),
	"\\x1d": chr(0x1D),
	"\\x1D": chr(0x1D),
	"\\x1e": chr(0x1E),
	"\\x1E": chr(0x1E),
	"\\x1f": chr(0x1F),
	"\\x1F": chr(0x1F),
	"\\x7f": chr(0x7F),
	"\\x7F": chr(0x7F),
	"\\e": chr(0x1B),
	"\\E": chr(0x1B),
}


class shutdown_requested(Exception):
	"""Raised from the signal handler to break the main loop cleanly."""

	pass


class terminal_unsupported(Exception):
	"""Raised when a Unix terminal (pty) based feature is requested on a platform that does not provide one (Windows)."""

	pass


class sicken_agent:
	PROCESS_UNKNOWN_DESCRIPTION="The agent has no process with the given process_uuid. It was probably never spawned or the agent has been restarted since it was spawned."

	SPAWN_PROCESS_UNSUPPORTED_DESCRIPTION=(
		"The spawn_process tool is unavailable on this agent - it is running on Windows, "
		"where the Unix terminal (pty) mechanics spawn_process is based on do not exist. "
		"No process was spawned. Use the execute_command tool instead to run this command."
	)
	TERMINAL_UNSUPPORTED_DESCRIPTION=(
		"The spawn_process and terminal tools are unavailable on this agent - it is running on Windows, "
		"where the Unix terminal (pty) mechanics they are based on do not exist. "
		"No process was spawned, so there is no terminal to look at or send characters to. "
		"Use the execute_command tool instead to run commands."
	)

	DEFAULT_RECONNECT=True
	DEFAULT_RECONNECT_ATTEMPTS=0
	DEFAULT_RECONNECT_DELAY=1
	DEFAULT_RECONNECT_DELAY_MAX=10
	DEFAULT_PING_INTERVAL=1
	DEFAULT_PING_TIMEOUT=10
	DEFAULT_TERMINAL_COLS=120
	DEFAULT_TERMINAL_ROWS=70
	# HOME and PATH passed to the processes spawned on the agent. The defaults are
	# platform specific - on Windows they come from the environment of the user
	# running the agent, on the Unix systems they are the classic values.
	DEFAULT_HOME=(environ.get('USERPROFILE') or expanduser('~')) if IS_WINDOWS else '/home/sicken'
	DEFAULT_PATH=environ.get('PATH','') if IS_WINDOWS else '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'

	SHUTDOWN_PROCESS_GRACE_TIME=5
	SHUTDOWN_DISCONNECT_GRACE_TIME=5
	CONNECT_WAIT_TIMEOUT=10
	CONNECTION_CHECK_INTERVAL=0.5

	def __init__(self, config_path=None):
		self._active=True
		self._exit_code=0
		self._shutdown_event=Event()

		self._config_path=config_path if config_path else DEFAULT_CONFIG_PATH
		self._config=adisconfig(self._config_path)

		self._log=adislog(
			project_name='sicken-agent',
			backends=self._log_backends(),
			log_file=self._cfg('log','file'),
			debug=bool(self._cfg('log','debug',False))
			)

		self._log.info(f'Initialising sicken-agent (configuration: {self._config_path})')

		self._socketio=None

		self._processes={}
		self._processes_lock=Lock()

		self._reconnect=bool(self._cfg('sicken_agent','reconnect',self.DEFAULT_RECONNECT))
		self._reconnect_delay=float(self._cfg('sicken_agent','reconnect_delay',self.DEFAULT_RECONNECT_DELAY))
		self._reconnect_delay_max=float(self._cfg('sicken_agent','reconnect_delay_max',self.DEFAULT_RECONNECT_DELAY_MAX))
		self._ping_interval=float(self._cfg('sicken_agent','ping_interval',self.DEFAULT_PING_INTERVAL))
		self._ping_timeout=float(self._cfg('sicken_agent','ping_timeout',self.DEFAULT_PING_TIMEOUT))

		if self._ping_interval<=0:
			self._ping_interval=self.DEFAULT_PING_INTERVAL
		if self._ping_timeout<self._ping_interval:
			self._ping_timeout=self._ping_interval

		# monotonic() time of the last proof that the agent server is alive
		self._last_pong=monotonic()
		# set by the ping watchdog when the connection is considered dead
		self._reconnect_requested=Event()

		if self._reconnect_delay<0:
			self._reconnect_delay=0
		if self._reconnect_delay_max<self._reconnect_delay:
			self._reconnect_delay_max=self._reconnect_delay

		self._session_uuid=str(uuid4())
		# gettempdir() gives /tmp on the Unix systems and the user's temporary
		# directory on Windows - the agent must not assume that /tmp exists.
		self._session_directory=join(gettempdir(), f'sicken_{self._session_uuid}')
		makedirs(self._session_directory, exist_ok=True)
		chdir(self._session_directory)

		if not TERMINAL_SUPPORTED:
			self._log.warning(f'spawn_process and the terminal tools are unavailable on this platform ({system()}) - they are based on the Unix terminal (pty) mechanics. The LLM will be told to use execute_command instead.')

		self._log.success('Agent sicken-agent initialised successfully')


	def _cfg(self, section, key, default=None):
		try:
			section_data=self._config[section]
		except KeyError:
			return default

		if section_data is None:
			return default

		value=section_data.get(key, default)

		return default if value is None else value


	def _log_backends(self):
		backends=['terminal_colorful']

		if self._cfg('log','file'):
			backends.append('file_plain')

		return backends


	@property
	def server_url(self):
		return SOCKETIO_URL.format(
			server_addr=self._cfg('sicken_agent','server_addr','127.0.0.1'),
			server_port=self._cfg('sicken_agent','server_port',9999)
			)


	def _make_client(self):
		# The socket.io client's own reconnection is disabled on purpose: it
		# retries silently (the library logging is turned off), it never gives up
		# and - when the connection dies in a way the library cannot see (a broken
		# write loop, a black-holed TCP connection) - the client keeps reporting
		# itself as connected forever. The reconnection is handled by
		# _connection_loop, which always rebuilds the client from scratch and logs
		# every attempt.
		client=socketio.Client(
			logger=False,
			engineio_logger=False,
			handle_sigint=False,
			reconnection=False
			)

		# Every handler is bound to its own client object, so events coming from a
		# client that has already been dropped are ignored.
		client.on('connect', handler=lambda: self._on_connect(client), namespace="/")
		client.on('disconnect', handler=lambda reason=None: self._on_disconnect(client, reason), namespace="/")
		client.on('command_request', namespace="/", handler=self._execute_command)
		client.on('spawn_process_request', namespace="/", handler=self.spawn_process)
		client.on('terminal_snapshot_request', namespace="/", handler=self.process_terminal_snapshot_request)
		client.on('terminal_characters_request', namespace="/", handler=self.terminal_characters)

		return client


	def _on_connect(self, client=None):
		if client is not None and client is not self._socketio:
			return

		self._last_pong=monotonic()
		self._log.success(f'Connected to the agent server at:{self.server_url}')
		self._register_agent()


	def _on_disconnect(self, client=None, reason=None):
		if not self._active:
			self._log.info('Disconnected from the agent server')
			return

		if client is not None and client is not self._socketio:
			self._log.debug(f'Ignoring the disconnect of an already dropped connection ({reason})')
			return

		if self._reconnect:
			self._log.warning(f'Connection with the agent server is gone ({reason}). Reconnecting...')
		else:
			self._log.warning(f'Connection with the agent server is gone ({reason}). Reconnection is disabled.')


	def _register_agent(self):
		try:
			self._socketio.emit('agent_connect', namespace="/")
			self._log.info('Registered with the agent server (agent_connect sent)')
		except Exception as exception:
			self._log.warning(f'Failed to register with the agent server: {exception}')


	def _send_terminal_unsupported_error(self, process_uuid, command=None, status_description=None):
		status_description=status_description if status_description else self.TERMINAL_UNSUPPORTED_DESCRIPTION

		self._log.warning(f'Rejecting a terminal tool request - the platform does not support the Unix terminal (pty) mechanics. process_uuid: {process_uuid}, command: {command}')
		self._send_process_error(
			process_uuid=process_uuid,
			command=command,
			status_description=status_description
			)

	def spawn_process(self, data):
		process_uuid=data['process_uuid']
		command=data['command']

		if not TERMINAL_SUPPORTED:
			self._send_terminal_unsupported_error(
				process_uuid=process_uuid,
				command=command,
				status_description=self.SPAWN_PROCESS_UNSUPPORTED_DESCRIPTION
				)
			return

		self._log.info(f'Spawning new process. process_uuid: {process_uuid}, command: {command}')
		try:
			self._spawn_process(
				process_uuid=process_uuid,
				cmd=command
				)
		except terminal_unsupported:
			self._send_terminal_unsupported_error(
				process_uuid=process_uuid,
				command=command,
				status_description=self.SPAWN_PROCESS_UNSUPPORTED_DESCRIPTION
				)
		except Exception as exception:
			self._log.exception(f'Failed to spawn the process. process_uuid: {process_uuid}, command: {command}')
			self._send_process_error(
				process_uuid=process_uuid,
				command=command,
				status_description=f"Failed to spawn the process on the agent: {exception}"
				)

	def _spawn_process(self,process_uuid, cmd):
		if not TERMINAL_SUPPORTED:
			raise terminal_unsupported(self.SPAWN_PROCESS_UNSUPPORTED_DESCRIPTION)

		cols=int(self._cfg('terminal','cols',self.DEFAULT_TERMINAL_COLS))
		rows=int(self._cfg('terminal','rows',self.DEFAULT_TERMINAL_ROWS))

		master_fd, slave_fd = pty.openpty()

		def preexec():
			setsid()  # new session
			fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)

		terminal=pyte.Screen(cols, rows)
		stream=pyte.Stream(terminal)

		process=Popen(
			[cmd],
			env={
				"TERM": "vt100",
				"COLUMNS": str(cols),
				"LINES": str(rows),
				"HOME": self._cfg('terminal','home',environ.get('HOME',self.DEFAULT_HOME)),
				"PATH": self._cfg('terminal','path',self.DEFAULT_PATH)
			},
			shell=True,
			stdin=slave_fd,
			stdout=slave_fd,
			stderr=slave_fd,
			close_fds=True,
			preexec_fn=preexec
		)

		close(slave_fd)

		stdout_lock=Lock()


		with self._processes_lock:
			self._processes[process_uuid]={
				"process_uuid": process_uuid,
				"command": cmd,
				"process": process,
				"pty_master_fd": master_fd,
				"pty_slave_fd": slave_fd,
				"terminal": terminal,
				"terminal_stream": stream,
				"terminal_lock": stdout_lock,
				"status": "Running",
				"exit_code": False
			}


	def _terminal_updater_thread(self):
		while True:
			for process_uuid in dict(self._processes):
				process=self._processes[process_uuid]

				with process['terminal_lock']:
					r, _, _ = select([process['pty_master_fd']], [], [], 0.1)

					if process['pty_master_fd'] in r:
						try:
							data=read(process['pty_master_fd'], 4096)
							if not data:
								continue

							process['terminal_stream'].feed(data.decode(errors='ignore'))
						except OSError:
							if process['process'].poll()!=None:

								process['status']="Exited"
								process['exit_code']=process['process'].returncode

			sleep(0.01)

	def terminal_characters(self, data):
		process_uuid=data['process_uuid']
		characters_string=data['characters_string']

		if not TERMINAL_SUPPORTED:
			self._send_terminal_unsupported_error(process_uuid=process_uuid)
			return

		with self._processes_lock:
			process=self._processes.get(process_uuid)

		if process is None:
			self._log.warning(f'Got a terminal characters request for an unknown process. process_uuid: {process_uuid}')
			self._send_process_error(
				process_uuid=process_uuid,
				command=None,
				status_description=self.PROCESS_UNKNOWN_DESCRIPTION
				)
			return

		self._send_string(process_uuid, characters_string)


	def _send_string(self, process_uuid, characters_string):
		with self._processes_lock:
			process=self._processes.get(process_uuid)

		if process is None:
			self._log.warning(f'Cannot send characters to an unknown process. process_uuid: {process_uuid}')
			self._send_process_error(
				process_uuid=process_uuid,
				command=None,
				status_description=self.PROCESS_UNKNOWN_DESCRIPTION
				)
			return

		for x in REPLACE_MAP:
			characters_string=characters_string.replace(x,REPLACE_MAP[x])

		characters_string=characters_string.encode('utf-8')
		try:
			with process['terminal_lock']:
				write(process['pty_master_fd'], characters_string)
		except OSError as exception:
			self._log.warning(f'Failed to send characters to the process. process_uuid: {process_uuid}')
			self._send_process_error(
				process_uuid=process_uuid,
				command=process['command'],
				status_description=f"Failed to send characters to the process: {exception}"
				)


	def process_terminal_snapshot_request(self, data):
		process_uuid=data['process_uuid']

		if not TERMINAL_SUPPORTED:
			self._send_terminal_unsupported_error(process_uuid=process_uuid)
			return

		with self._processes_lock:
			process=self._processes.get(process_uuid)

		if process is None:
			self._log.warning(f'Got a terminal snapshot request for an unknown process. process_uuid: {process_uuid}')
			self._send_process_error(
				process_uuid=process_uuid,
				command=None,
				status_description=self.PROCESS_UNKNOWN_DESCRIPTION
				)
			return

		snapshot=self._screen_snapshot(process_uuid)

		self._log.info(f'Sicken requested a snapshot of the terminal. process_uuid: {process["process_uuid"]}')
		self._send_process_response(
			process_uuid=process['process_uuid'],
			command=process['command'],
			terminal_snapshot=snapshot,
			status=process['status'],
			status_description=None,
			exit_code=process['exit_code']
			)

	def _screen_snapshot(self, process_uuid):
		process=self._processes[process_uuid]

		with process['terminal_lock']:
			return process['terminal'].display

	def _send_process_response(self, process_uuid, command, terminal_snapshot, status, status_description, exit_code):
		self._emit(
			'terminal_snapshot_response',
			{
				"process_uuid": process_uuid,
				"command": command,
				"terminal_snapshot": terminal_snapshot,
				"status": status,
				"status_description": status_description,
				"exit_code": exit_code
			})

	def _send_process_error(self, process_uuid, command, status_description):
		self._log.warning(f'Reporting a process error. process_uuid: {process_uuid}, status_description: {status_description}')
		self._send_process_response(
			process_uuid=process_uuid,
			command=command,
			terminal_snapshot=None,
			status="Error",
			status_description=status_description,
			exit_code=None
			)

	def _emit(self, event, data=None):
		socketio_client=self._socketio

		if socketio_client is None or not socketio_client.connected:
			self._log.warning(f'Cannot send the {event} event - the agent is not connected with the agent server')
			return False

		try:
			socketio_client.emit(event, data, namespace="/")
			return True
		except Exception as exception:
			self._log.warning(f'Failed to send the {event} event to the agent server: {exception}')
			return False


	def connect(self):
		self._log.info(f'Connecting to the agent server at:{self.server_url}')
		self._socketio.connect(
			self.server_url,
			wait_timeout=self.CONNECT_WAIT_TIMEOUT,
			retry=False
			)


	def _pong(self, *arguments):
		self._last_pong=monotonic()


	def _ping(self):
		while self._active:
			socketio_client=self._socketio

			if socketio_client is not None and socketio_client.connected:
				self._log.debug('Pinging server')
				try:
					# The agent server acknowledges the ping. The acknowledgement
					# is the only proof that the connection is really alive - a
					# socket.io client that reports itself as connected can be
					# sending into a black hole.
					socketio_client.emit('agent_ping', namespace="/", callback=self._pong)
				except Exception as exception:
					self._log.warning(f'Failed to ping the agent server: {exception}')

				self._check_connection_liveness()

			self._shutdown_event.wait(timeout=self._ping_interval)


	def _check_connection_liveness(self):
		if self._reconnect_requested.is_set():
			return

		elapsed=monotonic()-self._last_pong

		if elapsed<self._ping_timeout:
			return

		self._log.warning(f'The agent server has not acknowledged a ping for {elapsed:.1f} seconds. The connection is dead - dropping it and reconnecting.')
		self._reconnect_requested.set()


	def ping(self):
		t=Thread(target=self._ping, args=())
		t.daemon=True
		t.start()

	def terminal_updater_thread(self):
		t=Thread(target=self._terminal_updater_thread, args=())
		t.daemon=True
		t.start()


	def _install_signal_handlers(self):
		for signal_number in (SIGTERM, SIGINT):
			try:
				signal(signal_number, self._handle_signal)
			except (ValueError, OSError) as exception:
				self._log.warning(f'Failed to install the handler for the signal {signal_number}: {exception}')

	def _handle_signal(self, signal_number, frame):
		self._active=False
		self._shutdown_event.set()

		raise shutdown_requested(f'Received the signal {signal_number}')


	def _shutdown(self):
		self._active=False
		self._shutdown_event.set()
		self._reconnect_requested.set()

		if self._socketio is not None:
			self._log.info('Disconnecting from the agent server')

		self._drop_client(wait_timeout=self.SHUTDOWN_DISCONNECT_GRACE_TIME)

		self._terminate_processes()

		self._log.info('sicken-agent stopped')


	def _terminate_processes(self):
		with self._processes_lock:
			processes=dict(self._processes)

		if not processes:
			return

		for process_uuid in processes:
			process=processes[process_uuid]

			if process['process'].poll() is not None:
				continue

			self._log.info(f'Terminating a spawned process. process_uuid: {process_uuid}, command: {process["command"]}')
			try:
				process['process'].terminate()
			except Exception as exception:
				self._log.warning(f'Failed to terminate the process. process_uuid: {process_uuid}, exception: {exception}')

		deadline=monotonic()+self.SHUTDOWN_PROCESS_GRACE_TIME
		while monotonic()<deadline:
			if all(processes[process_uuid]['process'].poll() is not None for process_uuid in processes):
				break

			sleep(0.1)

		for process_uuid in processes:
			process=processes[process_uuid]

			if process['process'].poll() is None:
				self._log.warning(f'Killing a spawned process. process_uuid: {process_uuid}, command: {process["command"]}')
				try:
					process['process'].kill()
				except Exception:
					pass

			pty_master_fd=process.get('pty_master_fd')

			# a process spawned on a platform without the pty mechanics has no
			# master fd to close
			if pty_master_fd is None:
				continue

			try:
				close(pty_master_fd)
			except Exception:
				pass


	def _connection_loop(self):
		reconnect_attempts=int(self._cfg('sicken_agent','reconnect_attempts',self.DEFAULT_RECONNECT_ATTEMPTS))
		delay=self._reconnect_delay
		attempts=0

		while self._active:
			self._reconnect_requested.clear()
			self._socketio=self._make_client()

			try:
				self.connect()
			except shutdown_requested:
				raise
			except Exception as exception:
				self._log.warning(f'Could not connect to the agent server at:{self.server_url}. Reason: {exception}')
				self._drop_client()

				if not self._reconnect:
					self._log.warning('Reconnection is disabled. Exitting...')
					self._exit_code=1
					return

				attempts+=1

				if reconnect_attempts and attempts>=reconnect_attempts:
					self._log.warning(f'Giving up after {attempts} failed connection attempts. Exitting...')
					self._exit_code=1
					return

				self._log.info(f'The next connection attempt will be made in {delay:.1f} seconds')
				if self._shutdown_event.wait(timeout=delay):
					return

				delay=min(delay*2, self._reconnect_delay_max)
				continue

			delay=self._reconnect_delay
			attempts=0

			self._wait_for_the_connection_to_end()

			if not self._active:
				return

			self._drop_client()

			if not self._reconnect:
				self._log.warning('Disconnected from the agent server. Reconnection is disabled. Exitting...')
				self._exit_code=1
				return

			self._log.info(f'Disconnected from the agent server. Reconnecting in {delay:.1f} seconds')
			if self._shutdown_event.wait(timeout=delay):
				return


	def _wait_for_the_connection_to_end(self):
		while self._active:
			socketio_client=self._socketio

			if socketio_client is None or not socketio_client.connected:
				return

			if self._reconnect_requested.is_set():
				return

			if self._shutdown_event.wait(timeout=self.CONNECTION_CHECK_INTERVAL):
				return


	def _drop_client(self, wait_timeout=0):
		socketio_client=self._socketio
		self._socketio=None

		if socketio_client is None:
			return

		def disconnect():
			try:
				if socketio_client.connected:
					socketio_client.disconnect()
			except Exception as exception:
				self._log.debug(f'Ignoring the error while disconnecting: {exception}')

		# disconnect() joins the socket.io threads, so it can block for a long time
		# (or forever) on a dead transport. It is always done in a background
		# thread - the agent must never wait for a connection that is gone.
		thread=Thread(target=disconnect, args=())
		thread.daemon=True
		thread.start()

		if wait_timeout>0:
			thread.join(timeout=wait_timeout)


	def start(self):
		self._install_signal_handlers()
		if TERMINAL_SUPPORTED:
			self.terminal_updater_thread()
		self.ping()

		try:
			self._connection_loop()
		except shutdown_requested as exception:
			self._log.info(f'{exception} - shutting down the agent')
		except KeyboardInterrupt:
			self._log.info('Interrupted - shutting down the agent')
		finally:
			self._shutdown()

		return self._exit_code

	def _execute_command(self, data):
		command_uuid=data['command_uuid']
		cmd=data['command']
		timeout=data['timeout']
		p=Popen(
				cmd,
				shell=True,
				stdout=PIPE,
				stderr=PIPE,
				)
		self._log.info(f'Execution request received. command_uuid: {command_uuid}, cmd: {cmd} ')
		try:
			stdout, stderr=p.communicate(timeout=timeout)

			exit_code=p.returncode
			if exit_code==0:
				self._log.success(f"Execution of command succeeded. exit_code: {exit_code}, stdout: {stdout}, stderr: {stderr}")
			else:
				self._log.warning(f"A non-zero exit code: {exit_code}. exit_code: {exit_code}, stdout: {stdout}, stderr: {stderr}")

			self._emit(
				'command_response',
				{
					"command_uuid": command_uuid,
					"command": cmd,
					"exit_code": exit_code,
					"stdout": stdout.decode('utf-8', errors="ignore"),
					"stderr": stderr.decode('utf-8', errors="ignore"),
					"status": "Success",
					"status_description": "Command successfully executed by the agent in the VM."
				})


		except TimeoutExpired:
			self._log.warning(f"Execution of command command_uuid:{command_uuid} cmd:{cmd} timeouted.")
			
			if self._cfg('sicken_agent','kill_on_timeout',False):
				parent = psutil.Process(p.pid)
				for child in parent.children(recursive=True): 
					try:
						child.kill()
					except:
						pass
				try:		
					parent.kill()
				except:
					pass

				while p.poll()==None:
					sleep(0.1)

				stdout, stderr=p.communicate()
				exit_code=p.returncode
			else:
				stdout=""
				stderr=""
				exit_code=""

			self._emit(
				'command_response',
				{
					"command_uuid": command_uuid,
					"command": cmd,
					"exit_code": exit_code,
					"stdout": stdout.decode('utf-8', errors="replace") if type(stdout) is not str else stdout,
					"stderr": stderr.decode('utf-8', errors="replace") if type(stderr) is not str else stderr,
					"status": "Error",
					"status_description": "Timeout: Execution of process took too long to finish execution."
				})


def parse_arguments():
	parser=ArgumentParser(
		description='Sicken.ai VM agent (sicken-agent). Runs in the foreground and reconnects to the agent server automatically.'
		)

	parser.add_argument(
		'--config',
		default=DEFAULT_CONFIG_PATH,
		help=f'Path to the agent configuration file (default: {DEFAULT_CONFIG_PATH})'
		)

	return parser.parse_args()


if __name__=="__main__":
	for stream in (stdout, stderr):
		try:
			stream.reconfigure(line_buffering=True)
		except Exception:
			pass

	arguments=parse_arguments()
	config_path=abspath(arguments.config)

	if not isfile(config_path):
		print(f'The configuration file {config_path} does not exist. Exitting.')
		exit(1)

	app=sicken_agent(config_path=config_path)
	exit(app.start())
