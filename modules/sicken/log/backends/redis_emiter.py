from ..constants import MSG_FORMAT, LOG_LEVELS

from json import dumps
from redis import Redis


class redis_emiter:
	_redis_host=None
	_redis_port=None
	_redis_db=None
	_redis_passwd=None

	def __init__(self,
				 _redis_host,
				 _redis_port,
				 _redis_db,
				 _redis_passwd,
				 _redis_event="logs",
				 **kwargs
				 ):
		 
		self._redis_host=_redis_host
		self._redis_port=_redis_port
		self._redis_db=_redis_db
		self._redis_passwd=_redis_passwd
		self._redis_event=_redis_event

		self._open_redis_connection()

	
	def _open_redis_connection(self):
		self._redis=Redis(
			host=self._redis_host,
			port=self._redis_port,
			db=self._redis_db,
			password=self._redis_passwd
			)

	def _close_rabbitmq_connection(self):
		self._redis.close()

	def _emit_message(self, message):
		message=dumps(message)

		self._redis.publish(self._redis_event,message)

	def emit(self,msg):
		attempts=0

		while attempts<10:
			try:		
				self._emit_message(msg)
				return
				
			#except exceptions.StreamLostError:
			#	self._close_rabbitmq_connection()

			except:
				raise
				
			attempts+=1
	
		
