from adistools.adisconfig import adisconfig

from sicken.config import Config
from sicken.log import Log
from sicken.events_redis import events, events_listener
from sicken.DB import DB
from sicken.exceptions import ChatNotFoundException
from sicken.memories import Memories
from sicken.paths import Paths

from constants import SYSTEM_MESSAGE

from openai import OpenAI
from pika import BlockingConnection, PlainCredentials, ConnectionParameters
from json import loads, dumps
from pprint import pprint
from pathlib import Path
from uuid import uuid4
from time import time
from os import environ



class Classification:
	project_name="sicken-classification"

	def __init__(self):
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


		self._db=DB(self)
		self._events=events(self, session_key=self._sicken_session_uuid)
		self._events_listener=events_listener(self, session_key=self._sicken_session_uuid)


		self._events_listener.register_event("sicken-classification_requests", self._classification_request)
		
		self._openai=OpenAI(
			api_key=self._config.deepseek.api_key, 
			base_url="https://api.deepseek.com")
		

		self._memories=Memories(self)
		
		self._classifications=dumps(self._db.get_classifications())



	def _build_prompt(self, msg):
		try:
			prompt=[]
			prompt.append(
				{"role": "system", "content": SYSTEM_MESSAGE.replace('<!_categories_!>', self._classifications)}
				)
			prompt.append({"role": "user", "content": dumps(msg)})

			return prompt
		except:
			self._log.exception('Exception ocured in the build_prompt')


	def _get_model_response(self, prompt):
		try:
			self._log.info('Calling an DeepSeek LLM for classification')
			completion=self._openai.chat.completions.create(
				model=self._config.sicken.model,
				seed=self._config.sicken.seed,
				messages=prompt
			)

			self._log.success('Received response')
			resp=completion.choices[0].message.content
			return resp

		except:
			self._log.exception('Exception occured')

	def _classification_request(self, message):
		try:
			self._log.info('Received classification request')

			if message:
				self._log.debug(message)
				response_uuid=str(uuid4())

				prompt=self._build_prompt(msg=message)
				self._log.debug(prompt)


				response=self._get_model_response(
						prompt=prompt
					)
				response=loads(response)
				self._log.debug(response)

				self._log.info(f'DeepSeek LLM found {len(response["classifications"])} classification{"s" if len(response["classifications"])>1 else ""} in the message.')
				for classification in response['classifications']:
					self._memories._add_memory(
						profile_user_name=message['profile_user_name'],
						profile_platform=message['profile_platform'],
						classification_uuid=classification['classification_uuid'],
						memory_value=classification['memory_value'],
						sickens_comment=classification['sickens_comment']
						)

				if len(response['classifications'])>0:
					self._log.success('Memories saved.')
		except:
			self._log.exception('Exception occured')

	def start(self):
		self._events_listener.loop()



if __name__=="__main__":
	classification=Classification()
	classification.start()
