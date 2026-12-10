from adistools.adisconfig import adisconfig

from sicken.config import Config
from sicken.events_redis import events
from sicken.paths import Paths


from pymongo import MongoClient
from redis import Redis
from json import loads, dumps
from uuid import uuid4
from time import sleep
from os import environ


class log_worker:
    project_name="sicken-log_worker"
    mongo_cli = None
    rabbitmq_conn = None

    def __init__(self):
        self._active=True
        self._sicken_session_uuid=environ.get("SICKEN_SESSION_UUID")

        self._config=Config(self)

        self._paths=Paths()
        self._redis_config=adisconfig(
            self._paths("REDIS_CONFIG_FILE")
            )

        self._init_mongo()
        self._init_redis()

        self._events=events(self, session_key=self._sicken_session_uuid)
        
    def _init_mongo(self):
        self._mongo_cli = MongoClient(
            self._config.mongo.host,
            self._config.mongo.port
        )
        self._mongo_db = self._mongo_cli[self._config.mongo.db]
        self._mongo_collection = self._mongo_db['logs']

    def _init_redis(self):
        self._redis=Redis(
            host=self._redis_config.redis.host,
            port=self._redis_config.redis.port,
            db=self._redis_config.redis.db,
            password=self._redis_config.redis.password
            )
        self._pubsub=self._redis.pubsub()
        self._pubsub.subscribe(f'logs_{self._sicken_session_uuid}')

    def _callback(self, msg):

        log_item_uuid = str(uuid4())
        msg['log_item_uuid'] = log_item_uuid

        self._mongo_collection.insert_one(msg)
        
        del msg['_id']


        self._events.event(
            event_name='gui_logs',
            event_data=msg)

        

    def _loop(self):
        while self._active:
            try:
                data=self._pubsub.get_message()
                if data and data['type']=='message':
                    message=loads(data['data'].decode('utf-8'))
                    self._callback(message)
            except:
                raise
                if self._log:
                    self._log.exception('Exception occured in events_listener loop')


            sleep(0.01)

    def start(self):
        self._loop()


if __name__ == "__main__":
    log_worker = log_worker()
    log_worker.start()
