from adistools.adisconfig import adisconfig

from sicken.config import Config
from sicken.log import Log
from sicken.events_redis import events, events_listener
from sicken.DB import DB
from sicken.paths import Paths

from json import loads, dumps
from yaml import safe_load
from uuid import uuid4
from time import time
from os import environ

from firecrawl import Firecrawl
from firecrawl.v2.utils.error_handler import BadRequestError, WebsiteNotSupportedError, InternalServerError

class Web_worker:
	project_name="sicken-web_worker"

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


		self._log.info('Initialising sicken-web_worker worker')

		self._db=DB(self)
		self._events=events(self, session_key=self._sicken_session_uuid)
		self._events_listener=events_listener(self, session_key=self._sicken_session_uuid)

		self._events_listener.register_event("sicken-search_requests", self._search_request)
		self._events_listener.register_event("sicken-scrape_requests", self._scrape_request)
		


		self._firecrawl=Firecrawl(api_key=self._config.firecrawl.api_key)


		self._log.success('Worker sicken-web_worker initialised successfully')

			
	def _send_search_feedback(self, message, search_status, search_results):
		try:
			self._events.event(
				event_name='search_feedback',
				event_data={
					"search_uuid": message.get('search_uuid'),
					"search_query": message.get('search_query'),
					"search_results_limit": message.get('search_results_limit'),
					"search_status": search_status,
					"search_results": search_results
				})
		except:
			self._log.exception('Failed to emit the search_feedback event')


	def _send_scrape_feedback(self, message, scrape_status, scrape_result):
		try:
			self._events.event(
				event_name='scrape_feedback',
				event_data={
					"scrape_status": scrape_status,
					"scrape_uuid": message.get('scrape_uuid'),
					"scrape_url": message.get('scrape_url'),
					"scrape_result": scrape_result
				})
		except:
			self._log.exception('Failed to emit the scrape_feedback event')


	def _search_request(self, data):
		message=data

		try:
			results=self._firecrawl.search(
				query=message['search_query'], 
				limit=message['search_results_limit']
				)

			search_results=[]
			for result in results.web:
				search_results.append(dict(result))

			self._send_search_feedback(message, "Success", search_results)

		except Exception:
			self._log.exception('Exception occured while performing the web search')
			self._send_search_feedback(message, "Failed", None)


	def _scrape_request(self, data):
		message=data

		try:
			result=self._firecrawl.scrape(
				url=message['scrape_url'],
				formats=['markdown']
				)

			self._send_scrape_feedback(message, "Success", result.markdown)
			self._log.success(f'Webpage {message["scrape_url"]} scraped successfully.')

		except BadRequestError as e:
			self._send_scrape_feedback(message, "Failed", None)
			self._log.warning(f'Scrapping webpage {message["scrape_url"]} failed. Error message: {str(e.args[0])}')

		except WebsiteNotSupportedError as e:
			self._send_scrape_feedback(message, "Failed", None)
			self._log.warning(f'Scrapping webpage {message["scrape_url"]} failed. Error message: {str(e.args[0])}')

		except InternalServerError as e:
			self._send_scrape_feedback(message, "Failed", None)
			self._log.warning(f'Scrapping webpage {message["scrape_url"]} failed. Error message: {str(e.args[0])}')

		except Exception:
			self._log.exception('Exception occured while scraping the webpage')
			self._send_scrape_feedback(message, "Failed", None)


	def start(self):
		self._events_listener.loop()


if __name__=="__main__":
	web_worker=Web_worker()
	web_worker.start()
