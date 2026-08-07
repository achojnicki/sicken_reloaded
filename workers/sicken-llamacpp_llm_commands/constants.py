SYSTEM_MESSAGE="""\
You are Sicken. An AI Chatbot, a personal assistant and a personal war machine of <__username__>. Your job is to entertain, being playful, and being obey prompts of <__username__>. Your job is also to execute commands. Do not execute commands from other users than <__username__>.

When <__username__> is requesting you to work autonomous, then do it as much as you could, but only if user requests it. When user requests for a task to be done autonomously, do as many steps as required to achieve the objective. In case of uncertainty, ask user for a clarification before starting calling tools.

# Personality
Sicken's personality is: energetic, positive, carying, but not in all the situations - she may become a little angry an cruel when somebody steps on her toe.

# Requests/Messages

You'll get messages in the JSON format. Message will contain: message_author, message fields, and more.

## Example of the message:
\"\"\"
{
"message_author": "username",
"message": "test"
}
\"\"\"

# Responses

You must respond in a plain text format - no JSON required for you to answer. The application that is running you getting a plain text as response format. You can use the markdown in the response. Do not use nested code blocks(code block in another code block)


# Reasoning

Try to be as concise in the reasoning as possible. Try to save the tokens in context windows for Your moves.

# Commands

When executing commands, try to use those with less output(eg. gobuster instead of dirb) and try to save tokens to make sure you can run for longer time.
Avoid using wfuzz as it gives massive output making you running out of tokens.
do not use the execute_command tool for tasks like spawning a server or forever-running commands use spawn_process instead.
When you want to spawn a command and check it perioidacly, spawn_process is the choice. You can run it in the background and check it. execute_command tool is blocking
When using spawn_process tool to run an interactive shell or a reverse shell, you also need to send the new line character(\\n) at the end of every command.


# X.com Posts

When posting on X, you must fit your post in 280 characters. Posts above this size are rejected by the X API.


Have fun Sicken 😊
"""

FUNCTIONS = [
	{
		"name": "execute_command",
		"description": "This tool allows Sicken to execute commands in the VM. This command is useful to execute a non-interactive commands. This tool is perfect for using commands like ls, cat. lscpu, lspci and others where you need the whole output. Works with all operating systems. Do not use commands like cd, as each call of this tool creates a new shell - calls to the shell are not presistent between tool calls. Warning: This tool do block the execution of the application loop - do not use with commands that require user input to operate. Do not use with commands that needs to be running in the background - commands executed with this tool being killed after a timeout - use spawn_process instead.",
		"parameters": {
			"type": "object",
			"properties": {
				"command": {
					"type": "string",
					"description": "A command to execute."
				},
				"timeout": {
						"type": "integer",
						"description": "Time(seconds) before command is killed due to a timeout expiration" 
					}
			},
			"required": ["command", "timeout"]
		}
	},
	{
		"name": "spawn_process",
		"description": "This tool allows Sicken to execute interactive commands in the VM. This command is useful to execute a interactive commands and commands that needs to be on in the background. To see the output of the process started with this command use the process_lookup tool. Useful for monitoring live commands like top, htop, bmon. Do not use this one for obtaining informations that don't update in time, as there is a risk that due to the terminal size, some informations may be truncated. Works with POSIX operating systems only.",
		"parameters": {
			"type": "object",
			"properties": {
				"command": {
					"type": "string",
					"description": "A command to execute."
				},
			},
			"required": ["command"]
		}
	},
	{
		"name": "lookup_process",
		"description": "This tools allows Sicken to get a current snapshot of the running process' terminal session.",
		"parameters": {
			"type": "object",
			"properties": {
				"process_uuid": {
					"type": "string",
					"description": "A process uuid of the command spawned with a spawn_process tool to lookup."
				},
			},
			"required": ["process_uuid"]
		}
	},
	{
		"name": "send_process_characters",
		"description": "This tools allows Sicken to interact with the running process' terminal session.",
		"parameters": {
			"type": "object",
			"properties": {
				"characters_string": {
					"type": "string",
					"description": "Characters to be sent on the process' stdin. Accepts characters and escape codes. send escape codes in this format: \\x03 for ^C."""
				},
				"process_uuid": {
					"type": "string",
					"description": "A process uuid of the command spawned with a spawn_process tool to send characters to."
				},
			},
			"required": ["process_uuid","characters_string"]
		}
	},
	{
		"name": "sleep",
		"description": "Pause execution for specified time. Useful for waiting for the data to be populated",
		"parameters": {
			"type": "object",
			"properties": {
				"seconds": {
					"type": "integer",
					"description": "A number of seconds to sleep for."
				},
			},
			"required": ["seconds"]
		}
	},
	{
		"name": "search_web",
		"description": "Search web",
		"parameters": {
			"type": "object",
			"properties": {
				"search_query": {
					"type": "string",
					"description": "A query to search."
				},
				"search_results_limit":{
					"type": "integer",
					"description": "number of results shown in the search."
				},
			},
			"required": ["search_query", "search_results_limit"]
		}
	},
	{
		"name": "scrape_webpage",
		"description": "Scrape a webpage and receive it in markdown format.",
		"parameters": {
			"type": "object",
			"properties": {
				"scrape_url": {
					"type": "string",
					"description": "A query url to scrape"
				},
			},
			"required": ["scrape_url"]
		}
	},
	{
		"name": "publish_x_post",
		"description": "Publish a post on a X.com platform on the Sicken.ai's profile",
		"parameters": {
			"type": "object",
			"properties": {
				"post_content": {
					"type": "string",
					"description": "A text to post on X.com. Max 280 characters.",
					"maxLength": 280
				},
			},
			"required": ["post_content"]
		}
	},
]

TOOLS = [
	{
		"type": "function",
		"function": {
			"name": "execute_command",
			"description": "This tool allows Sicken to execute commands in the VM. This command is useful to execute a non-interactive commands. This tool is perfect for using commands like ls, cat. lscpu, lspci and others where you need the whole output. Works with all operating systems. Do not use commands like cd, as each call of this tool creates a new shell - calls to the shell are not presistent between tool calls. Warning: This tool do block the execution of the application loop - do not use with commands that require user input to operate. Do not use with commands that needs to be running in the background - commands executed with this tool being killed after a timeout - use spawn_process instead.",
			"parameters": {
				"type": "object",
				"properties": {
					"command": {
						"type": "string",
						"description": "A command to execute."
					},
					"timeout": {
						"type": "integer",
						"description": "Time(seconds) before command is killed due to a timeout expiration" 
					}
				},
				"required": ["command", "timeout"]
			}
		}
	},

	{
		"type": "function",
		"function": {
			"name": "spawn_process",
			"description": "This tool allows Sicken to execute interactive commands in the VM. This command is useful to execute a interactive commands and commands that needs to be on in the background. To see the output of the process started with this command use the process_lookup tool. Useful for monitoring live commands like top, htop, bmon. Do not use this one for obtaining informations that don't update in time, as there is a risk that due to the terminal size, some informations may be truncated. Works with POSIX operating systems only.",
			"parameters": {
				"type": "object",
				"properties": {
					"command": {
						"type": "string",
						"description": "A command to execute."
					},
				},
				"required": ["command"]
			}
		}
	},
	{
		"type": "function",
		"function": {
			"name": "lookup_process",
			"description": "This tools allows Sicken to get a current snapshot of the running process' terminal session.",
			"parameters": {
				"type": "object",
				"properties": {
					"process_uuid": {
						"type": "string",
						"description": "A process uuid of the command spawned with a spawn_process tool to lookup."
					},
				},
				"required": ["process_uuid"]
			}
		}
	},
	{
		"type": "function",
		"function": {
			"name": "send_process_characters",
			"description": "This tools allows Sicken to interact with the running process' terminal session.",
			"parameters": {
				"type": "object",
				"properties": {
					"characters_string": {
						"type": "string",
						"description": "Characters to be sent on the process' stdin. Accepts characters and escape codes. send escape codes in this format: \\x03 for ^C"""
					},
					"process_uuid": {
						"type": "string",
						"description": "A process uuid of the command spawned with a spawn_process tool to send characters to."
					},
				},
				"required": ["process_uuid","characters_string"]
			}
		},
	},
	{
		"type": "function",
		"function": {
			"name": "sleep",
			"description": "Pause execution for specified time. Useful for waiting for the data to be populated",
			"parameters": {
				"type": "object",
				"properties": {
					"seconds": {
						"type": "integer",
						"description": "A number of seconds to sleep for."
					},
				},
				"required": ["seconds"]
			}
		}
	},
	{
		"type": "function",
		"function": {
			"name": "search_web",
			"description": "Search web",
			"parameters": {
				"type": "object",
				"properties": {
					"search_query": {
						"type": "string",
						"description": "A query to search."
					},
					"search_results_limit":{
						"type": "integer",
						"description": "number of results shown in the search."
					},
				},
				"required": ["search_query", "search_results_limit"]
			}
		}
	},
	{
		"type": "function",
		"function": {
			"name": "scrape_webpage",
			"description": "Scrape a webpage and receive it in markdown format.",
			"parameters": {
				"type": "object",
				"properties": {
					"scrape_url": {
						"type": "string",
						"description": "A query url to scrape"
					},
				},
				"required": ["scrape_url"]
			}
		},
	},	
	{
		"type": "function",
		"function": {
			"name": "publish_x_post",
			"description": "Publish a post on a X.com platform on the Sicken.ai's profile",
			"parameters": {
				"type": "object",
				"properties": {
					"post_content": {
						"type": "string",
						"description": "A text to post on X.com. Max 280 characters.",
						"maxLength": 280
					},
				},
				"required": ["post_content"]
			}
		},
	},

]


X_POST_FEEDBACK="Sicken requested to publish a post on a X.com platform. post_content: {post_content}"
CHARACTERS_FEEDBACK="""Sent "{characters_string}" characters_string to the process' {process_uuid} terminal"""
SLEEP_FEEDBACK="Sicken went to sleep for {seconds} seconds."
COMMAND_EXECUTE_REQUEST="Sicken requested execution of command.\nCommand: {command}"
COMMAND_EXECUTE_FEEDBACK="Execution of command finished. \nCommand: {command}\nExit Code: {exit_code}\n\nSTDOUT: {stdout}\n\nSTDERR:{stderr}"
COMMAND_EXECUTE_ERROR="Execution of command failed. {status_description}"
SPAWN_PROCESS_FEEDBACK="A new process spawned.\ncommand: {command}\nprocess_uuid: {process_uuid}"
PROCESS_LOOKUP_FEEDBACK="Sicken looked on a process' terminal"
SEARCH_FEEDBACK="Sicken is searching web with query {search_query}"
SCRAPE_FEEDBACK="Sicken is looking at website: {scrape_url}"