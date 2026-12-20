from flask import Flask, Response, jsonify, render_template, request

from webui_store import normalise_message, chat_preview

from json import dumps
from pathlib import Path
from queue import Queue, Empty, Full
from threading import Lock
from time import time
from uuid import uuid4


PACKAGE_DIR=Path(__file__).resolve().parent

SSE_KEEPALIVE_SECONDS=15


class EventHub:
	"""Fan-out queue used to push worker events to every connected browser."""
	def __init__(self):
		self._lock=Lock()
		self._subscribers=[]

	def subscribe(self):
		queue=Queue(maxsize=512)
		with self._lock:
			self._subscribers.append(queue)
		return queue

	def unsubscribe(self, queue):
		with self._lock:
			if queue in self._subscribers:
				self._subscribers.remove(queue)

	def publish(self, event:str, data:dict):
		payload=encode_event(event, data)

		with self._lock:
			subscribers=list(self._subscribers)

		for queue in subscribers:
			try:
				queue.put_nowait(payload)
			except Full:
				# A slow browser must not make us lose the newest events - when
				# a log flood fills the queue, drop the oldest entry and enqueue
				# the fresh one (answers matter more than a log line).
				try:
					queue.get_nowait()
					queue.put_nowait(payload)
				except Exception:
					pass

	@property
	def subscribers_count(self)->int:
		with self._lock:
			return len(self._subscribers)


def asset_version()->str:
	"""Changes whenever a static file changes, so an edit busts the browser cache.

	Called on every page render - see inject_asset_version below.
	"""
	try:
		files=[path for path in (PACKAGE_DIR / 'static').rglob('*') if path.is_file()]
		return str(int(max(path.stat().st_mtime for path in files)))
	except Exception:
		return '1'


def encode_event(event:str, data:dict)->str:
	payload=dumps({'event': event, 'data': data}, ensure_ascii=False, default=str)
	return f'data: {payload}\n\n'


def create_app(root)->Flask:
	app=Flask(
		root.project_name,
		template_folder=str(PACKAGE_DIR / 'templates'),
		static_folder=str(PACKAGE_DIR / 'static')
		)

	web_config=root._config.webinterface
	app.secret_key=web_config.secret_key
	app.json.sort_keys=False

	@app.context_processor
	def inject_asset_version():
		# Computed on every render, NOT once when the worker starts.  The worker
		# keeps running while the static files are edited or redeployed: a value
		# frozen at start-up kept giving the browsers the same ?v=... URL, so
		# they happily served the old (cached) app.js - and a fixed frontend bug
		# kept showing up until the browser cache was cleared by hand.
		return {'asset_version': asset_version()}

	def api_error(message:str, status:int=500):
		return jsonify({'status': 'error', 'error': message}), status


	@app.after_request
	def disable_stale_cache(response):
		# /api/ carries live data and the page itself carries the asset version
		# used to bust the JS/CSS cache - neither may come from the browser
		# cache.  The files under /static/ are requested with ?v=<mtime>, so
		# they are safe to cache.
		if not request.path.startswith('/static/'):
			response.headers['Cache-Control']='no-store, no-cache, must-revalidate'
		return response


	@app.route('/')
	def index():
		return render_template(
			'index.html',
			title=web_config.title,
			subtitle=web_config.subtitle
			)


	@app.route('/api/config')
	def api_config():
		return jsonify({
			'worker': root.project_name,
			'username': root._config.user.username,
			'title': web_config.title,
			'subtitle': web_config.subtitle,
			'message_source': web_config.message_source,
			'max_message_length': web_config.max_message_length
			})


	@app.route('/api/health')
	def api_health():
		redis_ok=root.redis_healthy()
		events_ok=bool(root._events_available and redis_ok)

		return jsonify({
			'status': 'ok' if events_ok else 'degraded',
			'worker': root.project_name,
			'uptime': round(time() - root._started_at, 1),
			'session_uuid': root._sicken_session_uuid,
			'redis': redis_ok,
			'events': events_ok,
			'mongo': bool(root._mongo_available),
			'store': 'mongodb' if root._mongo_available else 'memory',
			'clients': root._hub.subscribers_count
			})


	@app.route('/api/chats', methods=['GET'])
	def api_chats():
		try:
			chats=root._store.get_chats()
		except Exception as exception:
			return api_error(f'Could not read the chats: {exception}')

		items=[]
		for chat_uuid, chat in chats.items():
			try:
				messages=root._store.get_chat_messages(chat_uuid)
			except Exception:
				messages=[]

			items.append({
				'chat_uuid': chat_uuid,
				'chat_created': chat.get('chat_created'),
				'messages_count': len(messages),
				'preview': chat_preview(messages)
				})

		items.sort(key=lambda item: item['chat_created'] or 0, reverse=True)

		return jsonify({'chats': items})


	@app.route('/api/chats', methods=['POST'])
	def api_create_chat():
		chat_uuid=str(uuid4())
		chat_created=time()

		try:
			root._store.create_chat(chat_uuid=chat_uuid, chat_created=chat_created)
		except Exception as exception:
			return api_error(f'Could not create the chat: {exception}')

		return jsonify({'chat_uuid': chat_uuid, 'chat_created': chat_created}), 201


	@app.route('/api/chats/<chat_uuid>/messages', methods=['GET'])
	def api_chat_messages(chat_uuid):
		try:
			if not root._store.get_chat(chat_uuid):
				return api_error('Chat not found.', 404)

			# a stored message can expand into several bubbles (reasoning + answer)
			messages=[]

			for message in root._store.get_chat_messages(chat_uuid):
				messages.extend(normalise_message(message))
		except Exception as exception:
			return api_error(f'Could not read the chat: {exception}')

		return jsonify({'chat_uuid': chat_uuid, 'messages': messages})


	@app.route('/api/messages', methods=['POST'])
	def api_send_message():
		payload=request.get_json(silent=True) or {}
		text=(payload.get('message') or '').strip()

		if not text:
			return api_error('The message is empty.', 400)

		if len(text)>int(web_config.max_message_length):
			return api_error(f'The message is too long (the limit is {web_config.max_message_length} characters).', 413)

		if not root._events_available or root._events is None or not root.redis_healthy():
			return api_error('The event bus (Redis) is not available. Sicken cannot receive the message right now.', 503)

		try:
			if root._events.event_bus_consumers()<1:
				return api_error('The event router (sicken-events_redis) is not online. Sicken cannot receive the message right now.', 503)

			if root._events.destination_consumers('sicken-response_requests')<1:
				return api_error('No LLM worker is online. Sicken cannot answer the message right now.', 503)
		except Exception:
			root._log.exception('Could not check the availability of the workers')

		chat_uuid=payload.get('chat_uuid')
		chat_created=time()

		try:
			if not chat_uuid:
				chat_uuid=str(uuid4())
				root._store.create_chat(chat_uuid=chat_uuid, chat_created=chat_created)
			elif not root._store.get_chat(chat_uuid):
				root._store.create_chat(chat_uuid=chat_uuid, chat_created=chat_created)
		except Exception as exception:
			return api_error(f'Could not prepare the chat: {exception}')

		try:
			root._events.event(
				event_name='message_entered',
				event_data={
					'chat_uuid': chat_uuid,
					'message_author': root._config.user.username,
					'message_source': web_config.message_source,
					'message': text
					}
				)
		except Exception as exception:
			root._log.exception('Could not emit the message_entered event')
			return api_error(f'Could not send the message: {exception}', 503)

		return jsonify({
			'status': 'queued',
			'chat_uuid': chat_uuid,
			'timestamp': time()
			}), 202


	@app.route('/api/logs', methods=['GET'])
	def api_logs():
		try:
			limit=int(request.args.get('limit', 200))
		except ValueError:
			limit=200

		limit=max(1, min(limit, 1000))

		return jsonify({'logs': list(root._log_buffer)[-limit:]})


	@app.route('/api/stream', methods=['GET'])
	def api_stream():
		queue=root._hub.subscribe()

		def generator():
			try:
				yield ': connected\n\n'
				yield encode_event('hello', {'timestamp': time(), 'worker': root.project_name})

				while root._active:
					try:
						yield queue.get(timeout=SSE_KEEPALIVE_SECONDS)
					except Empty:
						yield ': keep-alive\n\n'
			finally:
				root._hub.unsubscribe(queue)

		return Response(
			generator(),
			mimetype='text/event-stream',
			headers={
				'Cache-Control': 'no-cache',
				'Connection': 'keep-alive',
				'X-Accel-Buffering': 'no'
				}
			)


	@app.errorhandler(404)
	def not_found(error):
		if request.path.startswith('/api/'):
			return api_error('Not found.', 404)
		return render_template('index.html', title=web_config.title, subtitle=web_config.subtitle), 404


	@app.errorhandler(500)
	def internal_error(error):
		if request.path.startswith('/api/'):
			return api_error('Internal server error.', 500)
		return 'Internal server error.', 500


	return app
