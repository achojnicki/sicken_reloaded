from adistools.adisconfig import adisconfig

from sicken.config import Config
from sicken.log import Log
from sicken.events_redis import events, events_listener
from sicken.DB import DB
from sicken.memories import Memories
from sicken.knowledge import Knowledge
from sicken.exceptions import ChatNotFoundException
from sicken.paths import Paths


from openai import OpenAI
from json import loads, dumps
from pathlib import Path
from uuid import uuid4
from time import time, sleep
from threading import Thread, Lock, Event
from os import environ


from constants import SYSTEM_MESSAGE, FUNCTIONS, TOOLS,COMMAND_EXECUTE_REQUEST, COMMAND_EXECUTE_ERROR, COMMAND_EXECUTE_FEEDBACK, SPAWN_PROCESS_FEEDBACK, PROCESS_LOOKUP_FEEDBACK, PROCESS_LOOKUP_ERROR, SLEEP_FEEDBACK, CHARACTERS_FEEDBACK, CHARACTERS_ERROR, SEARCH_FEEDBACK, SCRAPE_FEEDBACK, SEARCH_ERROR, SCRAPE_ERROR, SPAWN_PROCESS_ERROR, SUBAGENT_SYSTEM_MESSAGE, SUBAGENT_SPAWN_FEEDBACK, SUBAGENT_TOOL_FEEDBACK, SUBAGENT_RESULT_FEEDBACK, SUBAGENT_ERROR, SUBAGENT_LOOKUP_FEEDBACK
SEARCH_RESPONSE_TIMEOUT=120
SCRAPE_RESPONSE_TIMEOUT=300
LOOKUP_PROCESS_RESPONSE_TIMEOUT=60
COMMAND_RESPONSE_TIMEOUT_SLACK=60
SUBAGENT_RESULT_TIMEOUT=3600
SUBAGENT_MAX_ITERATIONS=25
SUBAGENT_PROGRESS_LIMIT=25
SUBAGENT_TOOL_NAMES=["spawn_subagent", "lookup_subagent"]


class LlamaCpp_LLM_Commands:
	project_name="sicken-llamacpp_llm_commands"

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

		self._log.info('Initialising module sicken-llamacpp_commands worker')

		self._events=events(self, session_key=self._sicken_session_uuid)
		self._events_listener=events_listener(self, session_key=self._sicken_session_uuid)

		self._events_listener.register_event('sicken-response_requests',self._response_request, True)
		self._events_listener.register_event('sicken-agent_command_execution_response',self._command_handler, True)
		self._events_listener.register_event('sicken-agent_terminal_snapshot_response',self._snapshot_handler, True)
		self._events_listener.register_event('sicken-search_feedback',self._search_handler, True)
		self._events_listener.register_event('sicken-scrape_feedback',self._scrape_handler, True)


		self._db=DB(self)

		self._deepseek=OpenAI(
			api_key=self._config.llamacpp.api_key, 
			base_url=self._config.llamacpp.base_url,
			timeout=3600
			)

		self._memories=Memories(self)
		self._knowledge=Knowledge(self)

		self._commands={}
		self._commands_lock=Lock()

		self._processes={}
		self._processes_lock=Lock()

		self._scrapes={}
		self._scrapes_lock=Lock()

		self._searches={}
		self._searches_lock=Lock()

		self._subagents={}
		self._subagent_events={}
		self._subagents_lock=Lock()

		self._log.success('Worker sicken-llamacpp_llm_commands initialised successfully')


	def _scrape_handler(self, message):
		scrape_uuid=message['scrape_uuid']

		self._log.success(f'Received a scrape request\'s response. scrape_uuid: {message['scrape_uuid']}, scrape_url:{message['scrape_url']}, scrape_status: {message['scrape_status']}')

		with self._scrapes_lock:
			if scrape_uuid in self._scrapes:
				self._scrapes[scrape_uuid]['received']=True
				self._scrapes[scrape_uuid]['scrape_uuid']=message['scrape_uuid']
				self._scrapes[scrape_uuid]['scrape_url']=message['scrape_url']
				self._scrapes[scrape_uuid]['scrape_status']=message['scrape_status']
				self._scrapes[scrape_uuid]['scrape_result']=message['scrape_result']



	def _search_handler(self, message):
		search_uuid=message['search_uuid']

		self._log.success(f'Received a search request\'s response. search_uuid: {message['search_uuid']}, search_query:{message['search_query']}')

		with self._searches_lock:
			if search_uuid in self._searches:
				self._searches[search_uuid]['received']=True
				self._searches[search_uuid]['search_uuid']=message['search_uuid']
				self._searches[search_uuid]['search_query']=message['search_query']
				self._searches[search_uuid]['search_results_limit']=message['search_results_limit']
				self._searches[search_uuid]['search_results']=message['search_results']
				self._searches[search_uuid]['search_status']=message.get('search_status')


	def _command_handler(self, message):
		command_uuid=message['command_uuid']

		self._log.success(f'Received a command execution request\'s response. command_uuid: {message['command_uuid']}, status:{message['status']}')


		with self._commands_lock:
			if command_uuid in self._commands:
				self._commands[command_uuid]['executed']=True
				self._commands[command_uuid]['exit_code']=message['exit_code']
				self._commands[command_uuid]['stdout']=message['stdout']
				self._commands[command_uuid]['stderr']=message['stderr']
				self._commands[command_uuid]['status']=message['status']
				self._commands[command_uuid]['status_description']=message['status_description']


	def _snapshot_handler(self, message):
		process_uuid=message['process_uuid']

		self._log.success(f'Received a terminal snapshot request\'s response. process_uuid: {message['process_uuid']}')


		with self._processes_lock:
			if process_uuid in self._processes:
				self._processes[process_uuid]['received']=True
				self._processes[process_uuid]['terminal_snapshot']=message['terminal_snapshot']
				self._processes[process_uuid]['status']=message.get('status')
				self._processes[process_uuid]['status_description']=message.get('status_description')
				self._processes[process_uuid]['exit_code']=message.get('exit_code')
				
	def _build_prompt(self,chat_uuid, msg=None):
		try:
			prompt=[]
			prompt.append(
				{"role": "system", "content": SYSTEM_MESSAGE.replace("<__username__>", self._config.user.admin_username)}
				)

			previous_messages=self._db.get_chat_messages(
				chat_uuid=chat_uuid
				)


			for message in previous_messages:
				del message['chat_uuid']
				if message['message_author'] == 'Sicken.ai':
					m={"role": "assistant"}
					if "speech" in message:
						m["content"]=message['speech']
					else:
						m["content"]=""
					if "reasoning_content" in message:
						m["reasoning_content"]=message['reasoning_content']
					prompt.append(m)

				elif message['message_author'] == 'function':
					message_json_parsed=dumps(message['message'])
					m={
						"role": "tool" if self._config.llamacpp.use_tools_calls else "function",
						"name": message['func_name'],
						"content": message_json_parsed if message_json_parsed else "",
					}

						
					if self._config.llamacpp.use_tools_calls:
						m['type']='function_tool_output'
						m['tool_call_id']=message['call_id']

					prompt.append(m)


				elif message['message_author']=='tool_calls':
					m={"role": "assistant", "content": "", "tool_calls": message['tool_calls']}

					if "reasoning_content" in message:
						m["reasoning_content"]=message['reasoning_content']
					
					prompt.append(m)

				else:
					prompt.append(
						{"role": "user", "content": dumps(message)}
						)
			if msg:
				if self._config.sicken.include_memories:
					msg['memories']=dumps(self._memories._get_user_memories(
						profile_user_name=msg['message_author'],
						profile_platform=msg['message_source']))
				if self._config.sicken.include_knowledge:
					msg['knowledge']=dumps(self._knowledge._get_knowledge())

				self._db.add_chat_message(
					chat_uuid=msg['chat_uuid'],
					message_author=msg['message_author'],
					message_source=msg['message_source'],
					msg=msg['message']
					)

				prompt.append({"role": "user", "content": dumps(msg)})

			return prompt
		except:
			self._log.exception('Exception ocured in the build_prompt')


	def _get_model_response(self, prompt, tools=None, functions=None):
		try:
			self._log.info('Calling an DeepSeek LLM for response')

			args={
				"model":self._config.sicken.model,
				"seed":self._config.sicken.seed,
				"top_p":self._config.sicken.top_p,
				"top_logprobs":self._config.sicken.top_logprobs,
				"max_tokens": self._config.llamacpp.max_tokens,
				"messages": prompt,
			}
			if self._config.llamacpp.use_tools_calls:
				args['tools']=tools if tools is not None else TOOLS
			else:
				args['functions']=functions if functions is not None else FUNCTIONS
				args['function_call']="auto"

			completion=self._deepseek.chat.completions.create(**args)
			self._log.success('Received response')
		   
			resp=completion.choices[0].message
			return resp
		except:
			self._log.exception('Exception occured')


	def _execute_command(self, command, timeout): 
		try:
			timeout=int(timeout)
		except (TypeError, ValueError):
			timeout=60

		command_uuid=str(uuid4())
		with self._commands_lock:
			self._commands[command_uuid]={
				"command_uuid": command_uuid,
				"executed": False,
				"command": command,
				"exit_code": None,
				"stdout": None,
				"stderr": None,
				"status": None,
				"status_description": None,
				"timeout": timeout
			}

		offline_description=self._worker_offline_description(
			"sicken-agent_command_execution_requests",
			"sicken-agent_server",
			"execute_command"
			)
		if offline_description:
			with self._commands_lock:
				del self._commands[command_uuid]

			return {
				"command_uuid": command_uuid,
				"command": command,
				"exit_code": None,
				"stdout": None,
				"stderr": None,
				"status": "Error",
				"status_description": offline_description,
				"timeout": timeout
				}

		self._events.event(
			event_name="execute_command",
			event_data={
				"command_uuid": command_uuid,
				"command": command,
				"timeout": timeout
				}
			)

		deadline=time()+timeout+COMMAND_RESPONSE_TIMEOUT_SLACK

		while True:
			if self._commands[command_uuid]['executed']:
				break

			if time()>deadline:
				with self._commands_lock:
					del self._commands[command_uuid]

				return {
					"command_uuid": command_uuid,
					"command": command,
					"exit_code": None,
					"stdout": None,
					"stderr": None,
					"status": "Error",
					"status_description": f"The sicken-agent_server did not respond within {timeout+COMMAND_RESPONSE_TIMEOUT_SLACK} seconds.",
					"timeout": timeout
					}

			sleep(0.1)

		return self._commands[command_uuid]

	def _search(self, search_query, search_results_limit): 
		search_uuid=str(uuid4())

		with self._searches_lock:
			self._searches[search_uuid]={
				"search_uuid": search_uuid,
				"received": False,
				"search_query": search_query,
				"search_results_limit": search_results_limit,
				"search_status": None,
				"search_results": None
			}

		offline_description=self._worker_offline_description(
			"sicken-search_requests",
			"sicken-web_worker",
			"search_web"
			)
		if offline_description:
			with self._searches_lock:
				del self._searches[search_uuid]

			return {
				"search_uuid": search_uuid,
				"search_query": search_query,
				"search_results_limit": search_results_limit,
				"search_results": None,
				"status": "Error",
				"status_description": offline_description
				}

		self._events.event(
			event_name="search",
			event_data={
				"search_uuid": search_uuid,
				"search_query": search_query,
				"search_results_limit": search_results_limit
				}
			)

		deadline=time()+SEARCH_RESPONSE_TIMEOUT

		while True:
			if self._searches[search_uuid]['received']:
				break

			if time()>deadline:
				with self._searches_lock:
					del self._searches[search_uuid]

				return {
					"search_uuid": search_uuid,
					"search_query": search_query,
					"search_results_limit": search_results_limit,
					"search_results": None,
					"status": "Error",
					"status_description": f"The sicken-web_worker did not respond within {SEARCH_RESPONSE_TIMEOUT} seconds."
					}

			sleep(0.1)

		with self._searches_lock:
			search=self._searches.pop(search_uuid)

		search.pop('received', None)

		if search.get('search_status') == "Failed":
			search['status']="Error"
			search['status_description']="The sicken-web_worker failed to perform the web search."
		else:
			search['status']="Success"
			search['status_description']=None

		return search

	def _scrape(self, scrape_url): 
		scrape_uuid=str(uuid4())

		with self._scrapes_lock:
			self._scrapes[scrape_uuid]={
				"scrape_uuid": scrape_uuid,
				"received": False,
				"scrape_url": scrape_url,
				"scrape_result": None,
				"scrape_status": None
			}

		offline_description=self._worker_offline_description(
			"sicken-scrape_requests",
			"sicken-web_worker",
			"scrape_webpage"
			)
		if offline_description:
			with self._scrapes_lock:
				del self._scrapes[scrape_uuid]

			return {
				"scrape_uuid": scrape_uuid,
				"scrape_url": scrape_url,
				"scrape_status": None,
				"scrape_result": None,
				"status": "Error",
				"status_description": offline_description
				}

		self._events.event(
			event_name="scrape",
			event_data={
				"scrape_uuid": scrape_uuid,
				"scrape_url": scrape_url
				}
			)

		deadline=time()+SCRAPE_RESPONSE_TIMEOUT

		while True:
			if self._scrapes[scrape_uuid]['received']:
				break

			if time()>deadline:
				with self._scrapes_lock:
					del self._scrapes[scrape_uuid]

				return {
					"scrape_uuid": scrape_uuid,
					"scrape_url": scrape_url,
					"scrape_status": None,
					"scrape_result": None,
					"status": "Error",
					"status_description": f"The sicken-web_worker did not respond within {SCRAPE_RESPONSE_TIMEOUT} seconds."
					}

			sleep(0.1)

		with self._scrapes_lock:
			scrape=self._scrapes.pop(scrape_uuid)

		scrape.pop('received', None)

		if scrape.get('scrape_status') == "Failed":
			scrape['status']="Error"
			scrape['status_description']="The sicken-web_worker failed to scrape the webpage."
		else:
			scrape['status']="Success"
			scrape['status_description']=None

		return scrape

	def _spawn_process(self, command):
		process_uuid=str(uuid4())

		offline_description=self._worker_offline_description(
			"sicken-agent_spawn_proceses_requests",
			"sicken-agent_server",
			"spawn_process"
			)
		if offline_description:
			return {
				"process_uuid": process_uuid,
				"status": "Error",
				"status_description": offline_description
				}

		with self._processes_lock:
			self._processes[process_uuid]={
				"process_uuid": process_uuid,
				"command": command,
				"received": False,
				"terminal_snapshot": None,
				"status": None,
				"status_description": None,
				"exit_code": None
			}

		self._events.event(
			event_name="spawn_process",
			event_data={
				"process_uuid": process_uuid,
				"command": command
				}
			)
		return {"process_uuid": process_uuid}

	def _send_characters(self, characters_string, process_uuid):
		with self._processes_lock:
			if process_uuid not in self._processes:
				return {
					"process_uuid": process_uuid,
					"status": "Error",
					"status_description": "The process with the given process_uuid is unknown. It was probably never spawned by Sicken or the LLM worker has been restarted since it was spawned."
					}

			self._processes[process_uuid]["status"]=None
			self._processes[process_uuid]["status_description"]=None
			self._processes[process_uuid]["exit_code"]=None

		offline_description=self._worker_offline_description(
			"sicken-agent_terminal_characters_requests",
			"sicken-agent_server",
			"send_process_characters"
			)
		if offline_description:
			return {
				"process_uuid": process_uuid,
				"status": "Error",
				"status_description": offline_description
				}

		self._events.event(
			event_name="send_characters",
			event_data={
				"process_uuid": process_uuid,
				"characters_string": characters_string
				}
			)

		return {
			"process_uuid": process_uuid,
			"status": "Success",
			"status_description": None
			}

	def _lookup_process(self, process_uuid): 
		with self._processes_lock:
			process=self._processes.get(process_uuid)

		if process is None:
			return {
				"process_uuid": process_uuid,
				"command": None,
				"received": False,
				"terminal_snapshot": None,
				"status": "Error",
				"status_description": "The process with the given process_uuid is unknown. It was probably never spawned by Sicken or the LLM worker has been restarted since it was spawned.",
				"exit_code": None
				}

		offline_description=self._worker_offline_description(
			"sicken-agent_terminal_snapshot_requests",
			"sicken-agent_server",
			"lookup_process"
			)
		if offline_description:
			return {
				"process_uuid": process_uuid,
				"command": process['command'],
				"received": False,
				"terminal_snapshot": None,
				"status": "Error",
				"status_description": offline_description,
				"exit_code": None
				}

		with self._processes_lock:
			self._processes[process_uuid]["received"]=False
			self._processes[process_uuid]["terminal_snapshot"]=None 
			self._processes[process_uuid]["status"]=None
			self._processes[process_uuid]["status_description"]=None
			self._processes[process_uuid]["exit_code"]=None


		self._events.event(
			event_name="lookup_process",
			event_data={
				"process_uuid": process_uuid,
				}
			)

		deadline=time()+LOOKUP_PROCESS_RESPONSE_TIMEOUT

		while True:
			if self._processes[process_uuid]['received']:
				with self._processes_lock:
					process=self._processes[process_uuid].copy()
				break

			if time()>deadline:
				return {
					"process_uuid": process_uuid,
					"command": process['command'],
					"received": False,
					"terminal_snapshot": None,
					"status": "Error",
					"status_description": f"The sicken-agent_server did not respond within {LOOKUP_PROCESS_RESPONSE_TIMEOUT} seconds.",
					"exit_code": None
					}

			sleep(0.1)

		if process_uuid in self._processes:
			with self._processes_lock:
				self._processes[process_uuid]["received"]=False
				self._processes[process_uuid]["terminal_snapshot"]=None 
		return process

	def _truncate(self, text, limit):
		if not isinstance(text, str):
			text=dumps(text)

		if len(text)<=limit:
			return text

		return text[:limit]+"... [truncated]"

	def _subagent_tools(self, use_tools_calls):
		"""Returns the tool definitions a subagent may use - the main model's tools without the subagent tools."""
		if use_tools_calls:
			return [tool for tool in TOOLS if tool['function']['name'] not in SUBAGENT_TOOL_NAMES]

		return [function for function in FUNCTIONS if function['name'] not in SUBAGENT_TOOL_NAMES]

	def _build_subagent_prompt(self, task):
		return [
			{"role": "system", "content": SUBAGENT_SYSTEM_MESSAGE.replace("<__username__>", self._config.user.admin_username)},
			{"role": "user", "content": task}
			]

	def _subagent_snapshot(self, subagent_uuid):
		"""Builds a copy of a subagent entry that is safe to hand over to the model."""
		subagent=self._subagents.get(subagent_uuid)

		if subagent is None:
			return {
				"subagent_uuid": subagent_uuid,
				"task": None,
				"status": "Error",
				"status_description": "The subagent with the given subagent_uuid is unknown. It was probably never spawned or the LLM worker has been restarted since it was spawned.",
				"iterations": None,
				"max_iterations": None,
				"progress": None,
				"result": None
				}

		return {
			"subagent_uuid": subagent['subagent_uuid'],
			"task": subagent['task'],
			"status": subagent['status'],
			"status_description": subagent['status_description'],
			"iterations": subagent['iterations'],
			"max_iterations": subagent['max_iterations'],
			"progress": list(subagent['progress']),
			"result": subagent['result']
			}

	def _command_feedback(self, message, chat_uuid=None, escape=True):
		try:
			self._events.event(
				event_name="command_feedback",
				event_data={
					"message": message,
					"escape": escape,
					"chat_uuid": chat_uuid
					}
				)
		except Exception:
			self._log.exception('Exception occured while emitting the command feedback')

	def _subagent_feedback(self, message, chat_uuid=None):
		self._command_feedback(message, chat_uuid=chat_uuid)

	def _spawn_subagent(self, task, report_results=True, max_iterations=None, chat_uuid=None):
		subagent_uuid=str(uuid4())

		try:
			max_iterations=int(max_iterations)
		except (TypeError, ValueError):
			max_iterations=SUBAGENT_MAX_ITERATIONS

		if max_iterations<1:
			max_iterations=SUBAGENT_MAX_ITERATIONS

		if isinstance(report_results, str):
			report_results=report_results.strip().lower() not in ("false", "0", "no", "none", "off", "")

		with self._subagents_lock:
			self._subagents[subagent_uuid]={
				"subagent_uuid": subagent_uuid,
				"task": task,
				"chat_uuid": chat_uuid,
				"report_results": bool(report_results),
				"max_iterations": max_iterations,
				"status": "Running",
				"status_description": None,
				"iterations": 0,
				"progress": [],
				"result": None
				}
			self._subagent_events[subagent_uuid]=Event()

		self._subagent_feedback(
			SUBAGENT_SPAWN_FEEDBACK.format(subagent_uuid=subagent_uuid, task=task),
			chat_uuid=chat_uuid
			)

		thread=Thread(target=self._run_subagent, args=[subagent_uuid])
		thread.daemon=True
		thread.start()

		return subagent_uuid

	def _subagent_tool(self, subagent_uuid, func_name, func_args):
		with self._subagents_lock:
			chat_uuid=self._subagents[subagent_uuid].get('chat_uuid') if subagent_uuid in self._subagents else None

		self._subagent_feedback(
			SUBAGENT_TOOL_FEEDBACK.format(subagent_uuid=subagent_uuid, func_name=func_name),
			chat_uuid=chat_uuid
			)

		try:
			result=self._exec_function(func_name, func_args, chat_uuid=chat_uuid)
		except Exception as exception:
			self._log.exception(f'Exception occured while executing the {func_name} tool in a subagent')
			result={
				"status": "Error",
				"status_description": f"Execution of the {func_name} tool failed: {exception}"
				}

		status=result.get('status') if isinstance(result, dict) else None

		with self._subagents_lock:
			if subagent_uuid in self._subagents:
				progress=self._subagents[subagent_uuid]['progress']
				progress.append({
					"iteration": self._subagents[subagent_uuid]['iterations'],
					"tool": func_name,
					"status": status
					})
				while len(progress)>SUBAGENT_PROGRESS_LIMIT:
					progress.pop(0)

		return result

	def _run_subagent(self, subagent_uuid):
		result=None
		status="Success"
		status_description=None

		try:
			with self._subagents_lock:
				if subagent_uuid not in self._subagents:
					return

				task=self._subagents[subagent_uuid]['task']
				max_iterations=self._subagents[subagent_uuid]['max_iterations']

			use_tools_calls=self._config.llamacpp.use_tools_calls

			if use_tools_calls:
				subagent_tools=self._subagent_tools(use_tools_calls)
				subagent_functions=None
			else:
				subagent_tools=None
				subagent_functions=self._subagent_tools(use_tools_calls)

			prompt=self._build_subagent_prompt(task=task)

			for iteration in range(max_iterations):
				with self._subagents_lock:
					self._subagents[subagent_uuid]['iterations']=iteration+1

				resp=self._get_model_response(
					prompt=prompt,
					tools=subagent_tools,
					functions=subagent_functions
					)

				if resp is None:
					raise Exception("The LLM did not return a response for the subagent")

				reasoning_content=resp.reasoning_content if hasattr(resp, "reasoning_content") else None
				tool_calls=getattr(resp, "tool_calls", None)
				function_call=getattr(resp, "function_call", None)

				if tool_calls:
					assistant_message={
						"role": "assistant",
						"content": resp.content if resp.content else "",
						"tool_calls": resp.dict()['tool_calls']
						}

					if reasoning_content:
						assistant_message['reasoning_content']=reasoning_content

					prompt.append(assistant_message)

					for tool_call in tool_calls:
						func_name=tool_call.function.name

						try:
							func_args=loads(tool_call.function.arguments)
						except Exception:
							self._log.exception('Exception occured while parsing the subagent tool call arguments')
							func_args={}

						result=self._subagent_tool(subagent_uuid=subagent_uuid, func_name=func_name, func_args=func_args)

						prompt.append({
							"role": "tool",
							"name": func_name,
							"type": "function_tool_output",
							"tool_call_id": tool_call.id,
							"content": dumps(result)
							})

					continue

				elif function_call:
					assistant_message={
						"role": "assistant",
						"content": "",
						"function_call": {
							"name": function_call.name,
							"arguments": function_call.arguments
							}
						}

					if reasoning_content:
						assistant_message['reasoning_content']=reasoning_content

					prompt.append(assistant_message)

					func_name=function_call.name

					try:
						func_args=loads(function_call.arguments)
					except Exception:
						self._log.exception('Exception occured while parsing the subagent function call arguments')
						func_args={}

					result=self._subagent_tool(subagent_uuid=subagent_uuid, func_name=func_name, func_args=func_args)

					prompt.append({
						"role": "function",
						"name": func_name,
						"content": dumps(result)
						})

					continue

				else:
					result=resp.content
					break
			else:
				status="Error"
				status_description=f"The subagent did not finish the task within {max_iterations} iterations."

		except Exception as exception:
			self._log.exception('Exception occured while running a subagent')
			status="Error"
			status_description=str(exception)

		finally:
			with self._subagents_lock:
				if subagent_uuid in self._subagents:
					self._subagents[subagent_uuid]['status']=status
					self._subagents[subagent_uuid]['status_description']=status_description
					self._subagents[subagent_uuid]['result']=result

				snapshot=self._subagent_snapshot(subagent_uuid)
				chat_uuid=self._subagents[subagent_uuid].get('chat_uuid') if subagent_uuid in self._subagents else None
				done_event=self._subagent_events.get(subagent_uuid)

			if snapshot['status'] == 'Error':
				self._subagent_feedback(
					SUBAGENT_ERROR.format(subagent_uuid=subagent_uuid, status_description=snapshot['status_description']),
					chat_uuid=chat_uuid
					)
			else:
				self._subagent_feedback(
					SUBAGENT_RESULT_FEEDBACK.format(
						subagent_uuid=subagent_uuid,
						task=snapshot['task'],
						result=self._truncate(snapshot['result'], 2000),
						chat_uuid=chat_uuid
						)
					)

			if done_event:
				done_event.set()

	def _worker_offline_description(self, destination, worker_name, tool_name):
		"""Returns an error description when the worker handling the destination is offline, None otherwise."""
		try:
			if self._events.event_bus_consumers()<1:
				return f"The sicken-events_redis worker is not online, so the events cannot be delivered. The {tool_name} tool cannot be executed."

			if self._events.destination_consumers(destination)<1:
				return f"The {worker_name} is not online. The {tool_name} tool cannot be executed."

		except Exception:
			self._log.exception('Exception occured while checking the availability of the workers')
			return None

		return None

	def _exec_function(self, func_name, func_args, chat_uuid=None):
		if func_name=="execute_command":
			self._command_feedback(COMMAND_EXECUTE_REQUEST.format(command=func_args['command']), chat_uuid=chat_uuid)
			result=self._execute_command(
				command=func_args['command'],
				timeout=func_args['timeout']
				)


			if result['status'] == 'Success':
				self._command_feedback(COMMAND_EXECUTE_FEEDBACK.format(**result), chat_uuid=chat_uuid)
			else:
				self._command_feedback(COMMAND_EXECUTE_ERROR.format(status_description=result['status_description']), chat_uuid=chat_uuid)

		elif func_name=="spawn_process":
			result=self._spawn_process(
				command=func_args['command']
				)

			if result.get('status') == 'Error':
				self._command_feedback(SPAWN_PROCESS_ERROR.format(status_description=result['status_description']), chat_uuid=chat_uuid)
			else:
				self._command_feedback(SPAWN_PROCESS_FEEDBACK.format(command=func_args['command'], **result), chat_uuid=chat_uuid)

		elif func_name=="lookup_process":
			result=self._lookup_process(
				process_uuid=func_args['process_uuid']
				)

			if result['status'] == 'Error':
				self._command_feedback(PROCESS_LOOKUP_ERROR.format(status_description=result['status_description']), chat_uuid=chat_uuid)
			else:
				self._command_feedback(PROCESS_LOOKUP_FEEDBACK, chat_uuid=chat_uuid)

		elif func_name=="sleep":
			result=SLEEP_FEEDBACK.format(seconds=func_args['seconds'])
			self._command_feedback(SLEEP_FEEDBACK.format(seconds=func_args['seconds']), chat_uuid=chat_uuid)

			sleep(func_args['seconds'])


		elif func_name=="send_process_characters":
			result=self._send_characters(
				process_uuid=func_args['process_uuid'],
				characters_string=func_args['characters_string']
				)

			if result['status'] == 'Error':
				self._command_feedback(CHARACTERS_ERROR.format(status_description=result['status_description']), chat_uuid=chat_uuid)
			else:
				result=CHARACTERS_FEEDBACK.format(characters_string=func_args['characters_string'], process_uuid=func_args['process_uuid'])

				self._command_feedback(CHARACTERS_FEEDBACK.format(characters_string=func_args['characters_string'], process_uuid=func_args['process_uuid']), chat_uuid=chat_uuid)

		elif func_name=="search_web":
			result=self._search(
				search_query=func_args['search_query'],
				search_results_limit=func_args['search_results_limit']
				)

			if result.get('status') == 'Error':
				self._command_feedback(SEARCH_ERROR.format(status_description=result['status_description']), chat_uuid=chat_uuid)
			else:
				self._command_feedback(SEARCH_FEEDBACK.format(search_query=func_args['search_query']), chat_uuid=chat_uuid)
		
		elif func_name=="scrape_webpage":
			result=self._scrape(
				scrape_url=func_args['scrape_url']
				)

			if result.get('status') == 'Error':
				self._command_feedback(SCRAPE_ERROR.format(status_description=result['status_description']), chat_uuid=chat_uuid)
			else:
				self._command_feedback(SCRAPE_FEEDBACK.format(scrape_url=func_args['scrape_url']), chat_uuid=chat_uuid)

		
		elif func_name=="spawn_subagent":
			subagent_uuid=self._spawn_subagent(
				task=func_args['task'],
				report_results=func_args.get('report_results', True),
				max_iterations=func_args.get('max_iterations'),
				chat_uuid=chat_uuid
				)

			with self._subagents_lock:
				subagent=self._subagents[subagent_uuid]
				report_results=subagent['report_results']
				done_event=self._subagent_events.get(subagent_uuid)

			if not report_results:
				with self._subagents_lock:
					result=self._subagent_snapshot(subagent_uuid)

				return result

			finished=done_event.wait(timeout=SUBAGENT_RESULT_TIMEOUT) if done_event else False

			with self._subagents_lock:
				result=self._subagent_snapshot(subagent_uuid)

			if not finished:
				result['status']="Error"
				result['status_description']=f"The subagent did not finish the task within {SUBAGENT_RESULT_TIMEOUT} seconds. It is still working in the background - check it with the lookup_subagent tool using the subagent_uuid {subagent_uuid}."

				self._subagent_feedback(
					SUBAGENT_ERROR.format(subagent_uuid=subagent_uuid, status_description=result['status_description']),
					chat_uuid=chat_uuid
					)

			return result

		elif func_name=="lookup_subagent":
			subagent_uuid=func_args['subagent_uuid']

			with self._subagents_lock:
				result=self._subagent_snapshot(subagent_uuid)

			if result.get('status') == 'Error':
				self._subagent_feedback(
					SUBAGENT_ERROR.format(subagent_uuid=subagent_uuid, status_description=result['status_description']),
					chat_uuid=chat_uuid
					)
			else:
				self._subagent_feedback(
					SUBAGENT_LOOKUP_FEEDBACK.format(subagent_uuid=subagent_uuid, status=result['status']),
					chat_uuid=chat_uuid
					)

			return result

		return result

	def _response_request(self, message):
		try:		
			self._log.info(f'Received response request. chat_uuid: {message['chat_uuid']},')
			

			if message:
				self._log.debug(message)
				response_uuid=str(uuid4())
				prompt=self._build_prompt(chat_uuid=message['chat_uuid'],msg=message)
				while True:
					self._log.info(prompt)
					resp=self._get_model_response(
						prompt=prompt
						)
					self._log.info(resp)


					if hasattr(resp,"reasoning_content") and resp.reasoning_content:
						self._log.info('reasoning_content found')
						self._events.event(
							event_name="request_responded",
							event_data={
								"response_uuid": response_uuid,
								"chat_uuid": message['chat_uuid'],
								"message_author":message['message_author'],
								"message": message['message'],
								"speech": resp.reasoning_content,
								}
							)

					if not resp.function_call and not resp.tool_calls:
						self._log.info('Not a function or a tool call message')
						response=resp.content
						if hasattr(resp, "reasoning_content"):
							reasoning_content=resp.reasoning_content
						else:
							reasoning_content=""

						self._db.add_chat_message(
							chat_uuid=message['chat_uuid'],
							message_author='Sicken.ai',
							message_source='DeepSeek',
							speech=response,
							reasoning_content=reasoning_content
							)
						break

					elif resp.function_call:
						self._log.info('Function call message')
						func_name = resp.function_call.name
						func_args = loads(resp.function_call.arguments)

						try:
							result=self._exec_function(func_name, func_args, chat_uuid=message['chat_uuid'])
						except Exception as exception:
							self._log.exception(f'Exception occured while executing the {func_name} tool')
							result={"status": "Error", "status_description": f"Execution of the {func_name} tool failed: {exception}"}

						self._db.add_chat_message(
								chat_uuid=message['chat_uuid'],
								message_author='function',
								message_source=None,
								msg=result,
								func_name=func_name,
								reasoning_content=resp.reasoning_content
								)
						prompt=self._build_prompt(chat_uuid=message['chat_uuid'])

					elif resp.tool_calls:
						self._log.info('Tool call message')
						if hasattr(resp, "reasoning_content") and resp.reasoning_content:
							self._db.add_chat_message(
									chat_uuid=message['chat_uuid'],
									message_author='tool_calls',
									message_source=None,
									tool_calls=resp.dict()['tool_calls'],
									reasoning_content=resp.reasoning_content
									)

						for tool_call in resp.tool_calls:
							func_name=tool_call.function.name
							func_args=loads(tool_call.function.arguments)
							try:
								result=self._exec_function(func_name, func_args, chat_uuid=message['chat_uuid'])
							except Exception as exception:
								self._log.exception(f'Exception occured while executing the {func_name} tool')
								result={"status": "Error", "status_description": f"Execution of the {func_name} tool failed: {exception}"}

							self._db.add_chat_message(
								chat_uuid=message['chat_uuid'],
								message_author='function',
								message_source=None,
								msg=result,
								func_name=func_name,
								call_id=tool_call.id,

								)
						prompt=self._build_prompt(chat_uuid=message['chat_uuid'])


				self._events.event(
					event_name="request_responded",
					event_data={
						"response_uuid": response_uuid,
						"chat_uuid": message['chat_uuid'],
						"message_author":message['message_author'],
						"message": message['message'],
						"speech": response,
						}
					)
				self._log.success('Response request responded successfully')
		except:
			self._log.exception('Exception occured')


	def start(self):
		self._events_listener.loop()


if __name__=="__main__":
	Llamacpp_Commands=LlamaCpp_LLM_Commands()
	Llamacpp_Commands.start()
