from adistools.adisconfig import adisconfig

from sicken.config import Config
from sicken.log import Log
from sicken.paths import Paths
from sicken.events_redis import events, events_listener

from webui import create_app, EventHub
from webui_store import MemoryStore, SICKEN_AUTHOR

from collections import deque
from os import environ
from redis import Redis
from socket import create_connection
from threading import Thread
from time import time, sleep


MAX_LOG_MESSAGE_LENGTH=8000


class LocalLog:
	"""Minimal stand-in for the sicken Log, used while Redis is unreachable."""
	def __init__(self, project_name, debug=False):
		self._project_name=project_name
		self._debug=debug

	def _emit(self, level, message, exception_data=None):
		print(f'[{self._project_name}] [{level}] {message}', flush=True)
		if exception_data:
			print(exception_data, flush=True)

	def debug(self, message):
		if self._debug:
			self._emit('DEBUG', message)

	def info(self, message): self._emit('INFO', message)
	def success(self, message): self._emit('SUCCESS', message)
	def warning(self, message): self._emit('WARNING', message)
	def error(self, message): self._emit('ERROR', message)
	def fatal(self, message): self._emit('FATAL', message)

	def exception(self, message, as_fatal=True):
		from traceback import format_exc
		self._emit('EXCEPTION', message, format_exc())


class LogBridge:
	"""Never lets a logging failure (e.g. a Redis hiccup) kill the worker."""
	def __init__(self, primary=None, fallback=None):
		self._primary=primary
		self._fallback=fallback

	def _dispatch(self, method, *args):
		if self._primary is not None:
			try:
				getattr(self._primary, method)(*args)
				return
			except Exception:
				pass

		getattr(self._fallback, method)(*args)

	def debug(self, *args): self._dispatch('debug', *args)
	def info(self, *args): self._dispatch('info', *args)
	def success(self, *args): self._dispatch('success', *args)
	def warning(self, *args): self._dispatch('warning', *args)
	def error(self, *args): self._dispatch('error', *args)
	def fatal(self, *args): self._dispatch('fatal', *args)
	def exception(self, *args): self._dispatch('exception', *args)


class Sicken_webinterface:
	project_name="sicken-webinterface"

	def __init__(self):
		self._active=True
		self._started_at=time()

		self._sicken_session_uuid=environ.get("SICKEN_SESSION_UUID")

		self._config=Config(self)
		self._paths=Paths()
		self._redis_config=adisconfig(
			self._paths("REDIS_CONFIG_FILE")
			)

		self._redis_client=Redis(
			host=self._redis_config.redis.host,
			port=self._redis_config.redis.port,
			db=self._redis_config.redis.db,
			password=self._redis_config.redis.password,
			socket_connect_timeout=1,
			socket_timeout=1
			)

		self._redis_available=self._ping_redis()

		self._log=LogBridge(
			primary=Log(
				parent=self,
				redis_host=self._redis_config.redis.host,
				redis_port=self._redis_config.redis.port,
				redis_db=self._redis_config.redis.db,
				redis_passwd=self._redis_config.redis.password,
				debug=self._config.log.debug,
				) if self._redis_available else None,
			fallback=LocalLog(self.project_name, debug=self._config.log.debug)
			)

		self._log.info('Initialising sicken-webinterface worker')

		self._started_at=time()
		self._log_buffer=deque(maxlen=1000)
		self._hub=EventHub()

		self._db=self._connect_db()
		self._mongo_available=self._db is not None

		if self._mongo_available:
			self._store=self._db
			self._log.info(f'Connected to MongoDB at {self._config.mongo.host}:{self._config.mongo.port}')
		else:
			self._store=MemoryStore()
			self._log.warning('MongoDB is not available. Falling back to the in-memory chat store (chats will not survive a restart).')

		self._events=None
		self._events_listener=None
		self._events_available=False

		if self._redis_available:
			self._init_events()
		else:
			self._log.warning(f'Redis is not available at {self._redis_config.redis.host}:{self._redis_config.redis.port}. The interface will start in a read-only/degraded mode.')

		self._app=create_app(self)

		self._log.success('Worker sicken-webinterface initialised successfully')


	def _ping_redis(self):
		try:
			self._redis_client.ping()
			return True
		except Exception as exception:
			print(f'Could not reach Redis: {exception}', flush=True)
			return False


	def redis_healthy(self)->bool:
		"""Live check used by the health endpoint and before publishing."""
		try:
			return bool(self._redis_client.ping())
		except Exception:
			return False


	def _connect_db(self):
		host=self._config.mongo.host
		port=int(self._config.mongo.port)

		try:
			with create_connection((host, port), timeout=2):
				pass
		except OSError as exception:
			print(f'Could not reach MongoDB at {host}:{port}: {exception}', flush=True)
			return None

		try:
			from sicken.DB import DB

			db=DB(self)
			db.get_chats()
			return db
		except Exception as exception:
			print(f'MongoDB is not usable: {exception}', flush=True)
			return None


	def _init_events(self):
		try:
			self._events=events(self, session_key=self._sicken_session_uuid)
			self._events_listener=events_listener(self, session_key=self._sicken_session_uuid)

			self._events_listener.register_event("sicken-gui_responses", self._on_response)
			self._events_listener.register_event("sicken-gui_logs", self._on_log)
			self._events_listener.register_event("sicken-gui_commands_feedback", self._on_command_feedback)
			self._events_listener.register_event("sicken-agent_connected_feedback", self._on_agent_connected)

			self._events_available=True
		except Exception as exception:
			self._log.exception('Could not initialise the events module')


	def _listener_loop(self):
		while self._active:
			try:
				self._events_listener.loop()
			except Exception:
				self._log.exception('The events listener loop stopped. Restarting in 5 seconds...')
				sleep(5)


	def _on_response(self, message):
		if not message:
			return

		speech=message.get('speech') or message.get('message')
		if not speech:
			return

		self._hub.publish('response', {
			'response_uuid': message.get('response_uuid'),
			'chat_uuid': message.get('chat_uuid'),
			# The LLM worker echoes the *user's* message_author back in the
			# request_responded event (it is used for correlation), so it must
			# not be used as the author of the reply - the answer is Sicken's.
			'message_author': SICKEN_AUTHOR,
			'speech': speech,
			'gesture': message.get('gesture'),
			'timestamp': time()
			})


	def _on_log(self, message):
		if not message:
			return

		# Some workers log whole prompts / tool payloads. Keeping those in the
		# buffer costs a lot of memory and makes the drawer crawl - trim them.
		text=message.get('message') or ''
		if len(text)>MAX_LOG_MESSAGE_LENGTH:
			text=text[:MAX_LOG_MESSAGE_LENGTH]+f' [...] ({len(text)} chars)'

		entry={
			'project_name': message.get('project_name'),
			'log_level': message.get('log_level'),
			'message': text,
			'timestamp': message.get('timestamp') or time(),
			'strtime': message.get('strtime'),
			'caller': message.get('caller'),
			'system': message.get('system'),
			'has_exception': bool(message.get('exception_data'))
			}

		self._log_buffer.append(entry)
		self._hub.publish('log', entry)


	def _on_command_feedback(self, message):
		if not message or not message.get('message'):
			return

		self._hub.publish('system', {
			'message': message.get('message'),
			'escape': bool(message.get('escape')),
			'chat_uuid': message.get('chat_uuid'),
			'timestamp': time()
			})


	def _on_agent_connected(self, message):
		if not message:
			return

		self._hub.publish('system', {
			'message': message.get('status_description') or 'Agent connected.',
			'escape': True,
			'timestamp': time()
			})


	def start(self):
		if self._events_listener:
			listener=Thread(target=self._listener_loop, daemon=True)
			listener.start()

		host=self._config.webinterface.host
		port=int(self._config.webinterface.port)

		self._log.success(f'Starting the web interface at http://{host}:{port}')
		self._app.run(
			host=host,
			port=port,
			threaded=True,
			debug=False,
			use_reloader=False
			)


if __name__=="__main__":
	worker=Sicken_webinterface()
	worker.start()
