from .constants import LOG_LEVELS
from .methods import adislog_methods 
from .exceptions import EXCEPTION_BACKEND_DO_NOT_EXISTS
from .probes import Probes

from pprint import pformat
from datetime import datetime

import sys

class Log(adislog_methods):
    _time_format="%d/%m/%Y %H:%M:%S"

    def __init__(self,
                 debug:bool=False,
                 backends:list or array=['redis_emitter'],
                 redis_host=None,
                 redis_port=None,
                 redis_db=None,
                 redis_passwd=None,
                 redis_event='logs',
                 parent=None,
                 catchall=True
                 ):
        self._parent=parent

        redis_event=f"logs_{self._parent._sicken_session_uuid}"

        self._probes=Probes(self)
        self._backends=[]
        self._debug=debug
        
        if catchall:
            sys.excepthook=self.exception_hook

        
        for a in backends:
            o=None        
            
            if a == 'redis_emitter':
                from .backends import redis_emiter
                o=redis_emiter.redis_emiter(
                    _redis_host=redis_host,
                    _redis_port=redis_port,
                    _redis_db=redis_db,
                    _redis_passwd=redis_passwd,
                    _redis_event=redis_event
                    )
            
            
            else:
                raise EXCEPTION_BACKEND_DO_NOT_EXISTS
            
            if o:
                self._backends.append(o)
            


    def _message(self,log_level:int, log_item, exception_data=None, depth=3):
        if log_level >0 or self._debug: 
            time=datetime.now()

            if type(log_item) is str:
                message=log_item
            
            elif type(log_item) is tuple or type(log_item) is list:
                message=pformat(log_item)
                
            elif type(log_item) is dict:
                message=pformat(log_item)
            
            elif type(log_item) is int:
                message=log_item
                
            elif type(log_item) is bytes or type(log_item) is bytearray:
                message=log_item.decode('utf-8')

            else:
                message=str(log_item) 
            

            msg={
                "project_name": self._parent.project_name,
                "log_level": LOG_LEVELS[log_level],
                "message": message, 
                "strtime": time.strftime(self._time_format),
                "timestamp":time.timestamp(),
                "system": {
                    "node": self._probes.node,
                    "pid": self._probes.pid,
                    "ppid": self._probes.ppid,
                    "cwd": self._probes.cwd,
                },
                "caller": self._probes.caller(depth),
                "app_specific":self._probes.parent,
                "exception_data": exception_data

            }

            self._emit_to_backends(msg)


    def _emit_to_backends(self, msg):
        for backend in self._backends:
            backend.emit(msg)


