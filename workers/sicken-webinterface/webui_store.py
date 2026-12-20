from json import dumps
from threading import Lock


SICKEN_AUTHOR="Sicken.ai"
SYSTEM_AUTHORS=("function", "tool_calls")


def normalise_message(message:dict)->list:
	"""Converts a stored chat message into the bubbles consumed by the web UI.

	One stored message can render as more than one bubble.  The LLM workers keep
	the chain of thought in the "reasoning_content" field, next to the answer (or
	next to the tool payload) - and live it arrives as its own response event, so
	it shows up as a separate Sicken message in the chat window.  It has to be
	emitted here too, otherwise the reasoning the user just watched appears to
	vanish as soon as the chat is reloaded from the database.
	"""
	author=message.get('message_author') or 'unknown'
	message_source=message.get('message_source')
	gesture=message.get('gesture')

	entries=[]

	reasoning=message.get('reasoning_content')

	if reasoning:
		# the live event stream carries the reasoning as a plain Sicken reply -
		# mirror that (same role, same author) so a reload looks the same
		entries.append({
			'role': 'sicken',
			'author': SICKEN_AUTHOR,
			'message_source': message_source,
			'text': reasoning,
			'gesture': None
			})

	if author==SICKEN_AUTHOR:
		text=message.get('speech') or message.get('message') or ''

		# a message holding only reasoning_content has already been rendered above
		if text or not entries:
			entries.append({
				'role': 'sicken',
				'author': author,
				'message_source': message_source,
				'text': text,
				'gesture': gesture
				})
	elif author in SYSTEM_AUTHORS:
		payload=message.get('tool_calls') if author=='tool_calls' else message.get('message')
		text=payload if isinstance(payload, str) else dumps(payload, indent=2, ensure_ascii=False, default=str)

		entries.append({
			'role': 'system',
			'author': author,
			'message_source': message_source,
			'text': text or '',
			'gesture': gesture
			})
	else:
		entries.append({
			'role': 'user',
			'author': author,
			'message_source': message_source,
			'text': message.get('message') or message.get('speech') or '',
			'gesture': gesture
			})

	return entries


def chat_preview(messages:list)->str:
	for message in messages:
		if (message.get('message_author') or '') in (SICKEN_AUTHOR, *SYSTEM_AUTHORS):
			continue

		text=message.get('message') or ''

		if text:
			return text if len(text)<=80 else text[:77]+'...'

	return ''


class MemoryStore:
	"""In-memory replacement of the MongoDB chat store.

	It implements the subset of the sicken DB API used by the web interface and
	is only used when MongoDB is not reachable, so that the interface stays
	usable (e.g. during development or a demo).
	"""
	def __init__(self):
		self._lock=Lock()
		self._chats={}
		self._messages=[]

	def get_chats(self):
		with self._lock:
			return {chat_uuid: dict(chat) for chat_uuid, chat in self._chats.items()}

	def create_chat(self, chat_uuid, chat_created):
		with self._lock:
			self._chats[str(chat_uuid)]={
				'chat_uuid': str(chat_uuid),
				'chat_created': chat_created
				}

	def get_chat(self, chat_uuid):
		with self._lock:
			chat=self._chats.get(str(chat_uuid))
			return dict(chat) if chat else None

	def get_chat_messages(self, chat_uuid, del_id=True):
		with self._lock:
			return [dict(message) for message in self._messages if message['chat_uuid']==str(chat_uuid)]

	def add_chat_message(self, chat_uuid, message_author, message_source, speech=None, gesture=None, func_name=None, call_id=None, tool_calls=None, reasoning_content=None, msg=None):
		message={
			'chat_uuid': str(chat_uuid),
			'message_author': message_author,
			'message_source': message_source
			}

		if speech:
			message['speech']=speech

		if gesture:
			message['gesture']=gesture

		if msg:
			message['message']=msg

		if func_name:
			message['func_name']=func_name

		if call_id:
			message['call_id']=call_id

		if tool_calls:
			message['tool_calls']=tool_calls

		if reasoning_content:
			message['reasoning_content']=reasoning_content

		with self._lock:
			self._messages.append(message)
