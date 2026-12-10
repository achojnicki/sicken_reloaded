from .constants import LEVEL_DEBUG, LEVEL_INFO, LEVEL_WARNING, LEVEL_FATAL, LEVEL_ERROR, LEVEL_SUCCESS
import sys

class adislog_methods:
    def debug(self,*args):
        self._message(LEVEL_DEBUG,*args)
    
    def info(self,*args):
        self._message(LEVEL_INFO,*args)
        
    def warning(self,*args):
        self._message(LEVEL_WARNING,*args)
    
    def error(self,*args):
        self._message(LEVEL_ERROR,*args)
    
    def fatal(self,*args):
        self._message(LEVEL_FATAL,*args)
    
    def success(self,*args):
        self._message(LEVEL_SUCCESS,*args)
         
    def exception(self, message, as_fatal=True):
        excpt=self._probes.exception()
        print(excpt)
        self._message(
            log_level=4 if as_fatal else 3,
            log_item=message,
            exception_data=excpt
            )

    def exception_hook(self, ex_type, ex_value, ex_traceback):
        excpt=self._probes.exception(
            ex_type=ex_type, ex_value=ex_value, ex_traceback=ex_traceback)

        self._message(
            log_level=4,
            log_item='Uncaught exception',
            exception_data=excpt,
            depth=2
            )

        sys.__excepthook__(ex_type, ex_value, ex_traceback)


        
