/* =========================================================
   Sicken.ai - web interface frontend
   ========================================================= */
(function () {
	'use strict';

	var MD = window.SickenMarkdown;

	/* Log drawer limits - a busy Sicken instance logs a lot, and some log
	   entries (full prompts, tool payloads) are dozens of kilobytes each. */
	var MAX_LOG_ENTRIES = 500;     // entries kept in memory
	var MAX_LOG_MESSAGE = 4000;    // characters kept per entry
	var LOG_LINE_PREVIEW = 1000;   // characters rendered per line (click to expand)
	var MAX_LOG_LINES = 400;       // rows kept in the DOM
	var LOG_FLUSH_DELAY = 80;      // ms - incoming logs are batched before rendering

	var pendingLogs = [];
	var logFlushTimer = null;

	var logoMeta = document.querySelector('meta[name="sicken-logo"]');
	var LOGO_URL = (logoMeta && logoMeta.content) || '/static/img/logo.svg';

	/* Avatars use a 64x64 raster copy of the logo: an SVG <img> combined with a
	   CSS filter can render in tiles at fractional zoom/DPI and show a shifted
	   seam (the "right half moved down" glitch). */
	var avatarMeta = document.querySelector('meta[name="sicken-avatar"]');
	var AVATAR_URL = (avatarMeta && avatarMeta.content) || '/static/img/logo-avatar.png';

	var state = {
		config: null,
		health: null,
		chatUuid: null,
		/* Incremented whenever the displayed chat changes.  Async callbacks
		   (history fetch, sending a message) capture it and drop their result
		   when it no longer matches - a slow answer from the chat the user has
		   just left must never land in the chat that is open now. */
		viewToken: 0,
		chats: [],
		logs: [],
		stream: null,
		streamConnected: false,
		thinking: false,
		thinkingChatUuid: null,
		lastForeignToast: 0,
		drawer: null
	};

	var dom = {};

	function $(id) {
		return document.getElementById(id);
	}

	function cacheDom() {
		[
			'app', 'sidebar', 'chat-list', 'new-chat', 'status', 'status-text', 'status-dot',
			'drawer-resizer',
			'toggle-sidebar', 'chat-title', 'chat-subtitle', 'open-logs', 'open-about',
			'messages', 'hero', 'hero-chips', 'composer', 'input', 'send',
			'drawer', 'close-drawer', 'tab-logs', 'tab-about', 'panel-logs', 'panel-about',
			'logs', 'logs-filter', 'logs-autoscroll', 'toasts', 'about-status', 'version'
		].forEach(function (id) {
			dom[id.replace(/-([a-z])/g, function (m, ch) { return ch.toUpperCase(); })] = $(id);
		});
	}

	/* ----------------------------- utils ----------------------------- */

	function api(path, options) {
		options = options || {};

		var request = {
			method: options.method || 'GET',
			headers: {'Accept': 'application/json'}
		};

		if (options.body !== undefined) {
			request.headers['Content-Type'] = 'application/json';
			request.body = JSON.stringify(options.body);
		}

		return fetch(path, request).then(function (response) {
			return response.json().catch(function () { return {}; }).then(function (payload) {
				if (!response.ok) {
					var message = payload && payload.error ? payload.error : ('HTTP ' + response.status);
					var error = new Error(message);
					error.status = response.status;
					throw error;
				}
				return payload;
			});
		});
	}

	function toast(message, kind) {
		var element = document.createElement('div');
		element.className = 'toast' + (kind ? ' ' + kind : '');
		element.textContent = message;

		dom.toasts.appendChild(element);

		setTimeout(function () {
			element.style.opacity = '0';
			element.style.transform = 'translateY(6px)';
			element.style.transition = 'opacity .2s ease, transform .2s ease';
			setTimeout(function () {
				if (element.parentNode) {
					element.parentNode.removeChild(element);
				}
			}, 220);
		}, 4200);
	}

	function formatTime(seconds) {
		if (!seconds) {
			return '';
		}

		var date = new Date(seconds * 1000);
		var hours = String(date.getHours()).padStart(2, '0');
		var minutes = String(date.getMinutes()).padStart(2, '0');

		return hours + ':' + minutes;
	}

	function formatDateTime(seconds) {
		if (!seconds) {
			return '';
		}

		var date = new Date(seconds * 1000);

		return date.toLocaleDateString(undefined, {day: '2-digit', month: 'short'}) + ' ' + formatTime(seconds);
	}

	function createAvatar(author) {
		var avatar = document.createElement('div');
		avatar.className = 'avatar';
		avatar.title = author || '';

		var image = document.createElement('img');
		image.src = AVATAR_URL;
		image.alt = '';
		image.draggable = false;

		avatar.appendChild(image);

		return avatar;
	}

	/* ------------------------- rendering: chats ---------------------- */

	function renderChatList() {
		dom.chatList.innerHTML = '';

		if (!state.chats.length) {
			var empty = document.createElement('div');
			empty.className = 'chat-list-empty';
			empty.textContent = 'No chats yet.';
			dom.chatList.appendChild(empty);
			return;
		}

		state.chats.forEach(function (chat) {
			var button = document.createElement('button');
			button.type = 'button';
			button.className = 'chat-item' + (chat.chat_uuid === state.chatUuid ? ' active' : '');
			button.dataset.chatUuid = chat.chat_uuid;
			button.title = 'Open and continue chat ' + chat.chat_uuid;

			var title = document.createElement('span');
			title.className = 'chat-item-title';
			title.textContent = chat.preview || 'New chat';

			var meta = document.createElement('span');
			meta.className = 'chat-item-meta';
			meta.textContent = formatDateTime(chat.chat_created)
				+ (chat.messages_count ? ' - ' + chat.messages_count + ' msg' : '');

			button.appendChild(title);
			button.appendChild(meta);

			button.addEventListener('click', function () {
				openChat(chat.chat_uuid);
			});

			dom.chatList.appendChild(button);
		});
	}

	function setChatTitle(text, subtitle) {
		dom.chatTitle.textContent = text || 'New chat';
		dom.chatSubtitle.textContent = subtitle || '';
	}

	/* ----------------------- rendering: messages --------------------- */

	function scrollToBottom(force) {
		if (!force && dom.messages.scrollHeight - dom.messages.scrollTop - dom.messages.clientHeight > 400) {
			return;
		}

		// jump instantly - the CSS smooth scrolling is nice for single messages
		// but would animate through a whole restored chat
		var previous = dom.messages.style.scrollBehavior;
		dom.messages.style.scrollBehavior = 'auto';
		dom.messages.scrollTop = dom.messages.scrollHeight;
		dom.messages.style.scrollBehavior = previous;
	}

	function hideHero() {
		if (dom.hero && dom.hero.parentNode) {
			dom.hero.style.display = 'none';
		}
	}

	function showHero() {
		if (dom.hero) {
			dom.hero.style.display = '';
		}
	}

	function createMessageElement(entry) {
		var wrapper = document.createElement('div');
		wrapper.className = 'msg ' + (entry.role || 'user');

		if (entry.role === 'system') {
			var systemBubble = document.createElement('div');
			systemBubble.className = 'bubble';
			systemBubble.textContent = entry.text || '';
			wrapper.appendChild(systemBubble);
			return wrapper;
		}

		var avatar = createAvatar(entry.author);

		var bubble = document.createElement('div');
		bubble.className = 'bubble';

		if (entry.role === 'sicken') {
			var meta = document.createElement('div');
			meta.className = 'bubble-meta';
			var name = document.createElement('span');
			name.textContent = entry.author || 'Sicken.ai';
			meta.appendChild(name);

			if (entry.timestamp) {
				var time = document.createElement('span');
				time.textContent = formatTime(entry.timestamp);
				meta.appendChild(time);
			}

			bubble.appendChild(meta);
		}

		var text = document.createElement('div');
		text.className = 'bubble-text';

		if (entry.role === 'sicken') {
			text.innerHTML = MD.render(entry.text || '');
		} else {
			text.textContent = entry.text || '';
			text.style.whiteSpace = 'pre-wrap';
		}

		bubble.appendChild(text);
		wrapper.appendChild(avatar);
		wrapper.appendChild(bubble);

		return wrapper;
	}

	function appendMessage(entry) {
		hideHero();
		dom.messages.appendChild(createMessageElement(entry));
		scrollToBottom(true);
	}

	function createTypingElement() {
		var wrapper = document.createElement('div');
		wrapper.className = 'msg sicken';
		wrapper.id = 'typing-indicator';

		var avatar = createAvatar('Sicken.ai');

		var bubble = document.createElement('div');
		bubble.className = 'bubble';

		var typing = document.createElement('div');
		typing.className = 'typing';
		typing.innerHTML = '<span></span><span></span><span></span>';

		bubble.appendChild(typing);
		wrapper.appendChild(avatar);
		wrapper.appendChild(bubble);

		return wrapper;
	}

	function showTyping() {
		if (document.getElementById('typing-indicator')) {
			return;
		}
		hideHero();
		dom.messages.appendChild(createTypingElement());
		scrollToBottom(true);
	}

	function hideTyping() {
		var indicator = document.getElementById('typing-indicator');

		if (indicator && indicator.parentNode) {
			indicator.parentNode.removeChild(indicator);
		}
	}

	/* ------------------------ rendering: logs ------------------------ */

	var LOG_LEVELS = {
		DEBUG: {cls: 0, label: 'DEBUG'},
		INFO: {cls: 1, label: 'INFO'},
		SUCCESS: {cls: 2, label: 'SUCCESS'},
		WARNING: {cls: 3, label: 'WARNING'},
		ERROR: {cls: 4, label: 'ERROR'},
		FATAL: {cls: 4, label: 'FATAL'}
	};

	var LOG_LEVEL_NAMES = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'FATAL', 'SUCCESS'];

	function describeLevel(level) {
		var key = String(level == null ? '' : level).toUpperCase();

		if (LOG_LEVELS[key]) {
			return LOG_LEVELS[key];
		}

		var numeric = Number(level);

		if (!isNaN(numeric)) {
			var index = Math.max(0, Math.min(Math.trunc(numeric), LOG_LEVEL_NAMES.length - 1));

			return {cls: Math.min(index, 4), label: LOG_LEVEL_NAMES[index]};
		}

		return {cls: 0, label: 'LOG'};
	}

	function logEntryFromEvent(data) {
		var message = String((data && data.message) || '');

		if (message.length > MAX_LOG_MESSAGE) {
			message = message.substring(0, MAX_LOG_MESSAGE);
		}

		return {
			project_name: data && data.project_name,
			log_level: data && data.log_level,
			message: message,
			timestamp: (data && data.timestamp) || null,
			strtime: data && data.strtime
		};
	}

	function createLogLine(entry) {
		var line = document.createElement('div');
		line.className = 'log-line';

		var time = document.createElement('span');
		time.className = 'log-time';
		time.textContent = (entry.strtime || formatTime(entry.timestamp) || '').substring(0, 19);

		var source = document.createElement('span');
		source.className = 'log-source';
		source.textContent = entry.project_name || 'worker';

		var level = document.createElement('span');
		var described = describeLevel(entry.log_level);
		level.className = 'log-level lvl-' + described.cls;
		level.textContent = described.label;

		var message = document.createElement('span');
		message.className = 'log-msg';

		var text = entry.message || '';

		if (text.length > LOG_LINE_PREVIEW) {
			message.textContent = text.substring(0, LOG_LINE_PREVIEW)
				+ ' \u2026 [+' + (text.length - LOG_LINE_PREVIEW) + ' chars, click to expand]';
			line.classList.add('log-truncated');
			line._fullMessage = text;
			line.title = 'click to expand';
		} else {
			message.textContent = text;
		}

		line.appendChild(time);
		line.appendChild(source);
		line.appendChild(level);
		line.appendChild(message);

		return line;
	}

	function logMatchesFilter(entry, filter) {
		if (!filter) {
			return true;
		}

		var haystack = ((entry.project_name || '') + ' ' + (entry.message || '')).toLowerCase();

		return haystack.indexOf(filter) !== -1;
	}

	/* Full rebuild - used when the drawer opens and when the filter changes. */
	function renderLogs() {
		if (state.drawer !== 'logs') {
			return;
		}

		var filter = (dom.logsFilter.value || '').toLowerCase();
		var lines = state.logs.filter(function (entry) {
			return logMatchesFilter(entry, filter);
		}).slice(-MAX_LOG_LINES);

		var fragment = document.createDocumentFragment();
		lines.forEach(function (entry) {
			fragment.appendChild(createLogLine(entry));
		});

		dom.logs.innerHTML = '';
		dom.logs.appendChild(fragment);

		if (dom.logsAutoscroll.checked) {
			dom.logs.scrollTop = dom.logs.scrollHeight;
		}
	}

	/* Incremental append - a log flood must not rebuild the whole list. */
	function appendLogLines(entries) {
		if (state.drawer !== 'logs' || !entries.length) {
			return;
		}

		var fragment = document.createDocumentFragment();
		entries.forEach(function (entry) {
			fragment.appendChild(createLogLine(entry));
		});

		dom.logs.appendChild(fragment);

		while (dom.logs.childElementCount > MAX_LOG_LINES) {
			dom.logs.removeChild(dom.logs.firstElementChild);
		}

		if (dom.logsAutoscroll.checked) {
			dom.logs.scrollTop = dom.logs.scrollHeight;
		}
	}

	function flushPendingLogs() {
		logFlushTimer = null;

		if (!pendingLogs.length) {
			return;
		}

		var entries = pendingLogs;
		pendingLogs = [];

		if (state.drawer !== 'logs') {
			return;
		}

		if (dom.logsFilter.value) {
			// filtered view - one rebuild per flush instead of one per event
			renderLogs();
			return;
		}

		appendLogLines(entries);
	}

	function scheduleLogFlush() {
		if (logFlushTimer) {
			return;
		}

		logFlushTimer = setTimeout(flushPendingLogs, LOG_FLUSH_DELAY);
	}

	/* -------------------------- health / status ---------------------- */

	function applyHealth(health) {
		state.health = health;

		var statusClass = 'status offline';
		var statusText = 'Offline';

		if (health && health.status === 'ok' && state.streamConnected) {
			statusClass = 'status online';
			statusText = 'Connected';
		} else if (health && health.status === 'ok') {
			statusClass = 'status degraded';
			statusText = 'Reconnecting...';
		} else if (health) {
			statusClass = 'status degraded';
			statusText = 'Degraded';
		}

		dom.status.className = statusClass;
		dom.statusText.textContent = statusText;
		dom.status.title = 'Redis: ' + (health && health.redis ? 'ok' : 'down')
			+ ' | Events: ' + (health && health.events ? 'ok' : 'down')
			+ ' | Store: ' + (health && health.store ? health.store : 'unknown');

		if (dom.aboutStatus) {
			dom.aboutStatus.textContent = health
				? [
					'worker:     ' + health.worker,
					'status:     ' + health.status,
					'uptime:     ' + health.uptime + 's',
					'session:    ' + (health.session_uuid || '-'),
					'redis:      ' + (health.redis ? 'ok' : 'unavailable'),
					'events:     ' + (health.events ? 'ok' : 'unavailable'),
					'store:      ' + health.store,
					'clients:    ' + health.clients
				].join('\n')
				: 'service status unavailable';
		}
	}

	function refreshHealth() {
		return api('/api/health')
			.then(applyHealth)
			.catch(function () {
				state.streamConnected = false;
				applyHealth(null);
			});
	}

	/* ----------------------------- chats ----------------------------- */

	function loadChats() {
		return api('/api/chats').then(function (payload) {
			state.chats = payload.chats || [];
			renderChatList();
		}).catch(function (error) {
			toast('Could not load the chats: ' + error.message, 'error');
		});
	}

	var chatsRefreshTimer = null;

	/* A long task of another chat produces a stream of feedback/answer events.
	   Reloading the chat list for each of them would hammer the API and redraw
	   the sidebar dozens of times per second - coalesce them instead. */
	function scheduleChatsRefresh() {
		if (chatsRefreshTimer) {
			return;
		}

		chatsRefreshTimer = setTimeout(function () {
			chatsRefreshTimer = null;
			loadChats();
		}, 400);
	}

	function openChat(chatUuid) {
		state.chatUuid = chatUuid;
		state.viewToken += 1;

		var token = state.viewToken;

		window.localStorage.setItem('sicken.chat_uuid', chatUuid || '');

		renderChatList();
		hideTyping();
		dom.messages.innerHTML = '';
		dom.messages.appendChild(dom.hero);

		var chat = state.chats.find(function (item) {
			return item.chat_uuid === chatUuid;
		});

		setChatTitle(chat && chat.preview ? chat.preview : 'Chat', 'chat ' + String(chatUuid).substring(0, 8));
		dom.input.placeholder = 'Continue this chat...  (Enter to send, Shift+Enter for a new line)';

		return api('/api/chats/' + encodeURIComponent(chatUuid) + '/messages')
			.then(function (payload) {
				/* The user clicked another chat while this history was loading -
				   these messages belong to the chat that is no longer shown. */
				if (token !== state.viewToken) {
					return;
				}

				var messages = payload.messages || [];

				if (messages.length) {
					hideHero();

					messages.forEach(function (message) {
						dom.messages.appendChild(createMessageElement(message));
					});

					scrollToBottom(true);
				} else {
					showHero();
				}

				/* Sicken may still be answering in this chat - restore the typing
				   indicator when coming back to it. */
				if (state.thinkingChatUuid === chatUuid) {
					showTyping();
				}
			})
			.catch(function (error) {
				if (token !== state.viewToken) {
					return;
				}

				toast('Could not load the messages: ' + error.message, 'error');
			})
			.then(function () {
				if (token !== state.viewToken) {
					return;
				}

				// on narrow screens the sidebar covers the chat - close it after picking one
				if (window.matchMedia('(max-width: 900px)').matches) {
					dom.app.classList.remove('sidebar-open');
				}

				dom.input.focus();
			});
	}

	function startNewChat() {
		state.chatUuid = null;
		state.viewToken += 1;
		window.localStorage.removeItem('sicken.chat_uuid');

		dom.messages.innerHTML = '';
		dom.messages.appendChild(dom.hero);
		showHero();
		hideTyping();
		setChatTitle('New chat', '');
		dom.input.placeholder = 'Message Sicken...  (Enter to send, Shift+Enter for a new line)';
		renderChatList();
		dom.input.focus();

		if (window.matchMedia('(max-width: 900px)').matches) {
			dom.app.classList.remove('sidebar-open');
		}
	}

	/* ---------------------- local slash commands --------------------- */

	var LOCAL_COMMANDS = {
		help: function () {
			appendMessage({
				role: 'system',
				text: [
					'Local commands handled by this interface:',
					'  /new     start a new chat',
					'  /status  show the worker status',
					'  /help    show this help',
					'',
					'Everything else is sent to Sicken.',
					'Enter - send   |   Shift+Enter - new line   |   Ctrl/Cmd+K - focus input'
				].join('\n')
			});
		},
		status: function () {
			refreshHealth().then(function () {
				appendMessage({
					role: 'system',
					text: dom.aboutStatus.textContent
				});
			});
		},
		'new': function () {
			startNewChat();
		}
	};

	function handleLocalCommand(text) {
		var match = text.match(/^\/([a-z]+)\s*$/i);

		if (!match) {
			return false;
		}

		var handler = LOCAL_COMMANDS[match[1].toLowerCase()];

		if (!handler) {
			return false;
		}

		handler();
		return true;
	}

	/* --------------------------- sending ----------------------------- */

	function sendMessage(text) {
		text = (text || '').trim();

		if (!text) {
			return;
		}

		if (handleLocalCommand(text)) {
			dom.input.value = '';
			autoResize();
			return;
		}

		if (state.config && text.length > state.config.max_message_length) {
			toast('The message is too long (max ' + state.config.max_message_length + ' characters).', 'error');
			return;
		}

		var token = state.viewToken;

		appendMessage({
			role: 'user',
			author: (state.config && state.config.username) || 'you',
			text: text
		});

		dom.input.value = '';
		autoResize();
		dom.send.disabled = true;

		api('/api/messages', {
			method: 'POST',
			body: {message: text, chat_uuid: state.chatUuid}
		}).then(function (payload) {
			/* The user switched chats while the message was being queued.  The
			   chat_uuid returned by the worker belongs to the chat the message
			   was sent from: adopting it here would hijack the chat that is
			   open now and render every answer of the other chat into it. */
			if (token !== state.viewToken) {
				scheduleChatsRefresh();
				return;
			}

			if (payload.chat_uuid && payload.chat_uuid !== state.chatUuid) {
				state.chatUuid = payload.chat_uuid;
				window.localStorage.setItem('sicken.chat_uuid', state.chatUuid);
				setChatTitle(text.length > 60 ? text.substring(0, 57) + '...' : text, state.chatUuid);
			}

			state.thinking = true;
			state.thinkingChatUuid = state.chatUuid;
			showTyping();
			scheduleChatsRefresh();
		}).catch(function (error) {
			if (token !== state.viewToken) {
				return;
			}

			toast('Could not send the message: ' + error.message, 'error');
			hideTyping();
			state.thinking = false;
			state.thinkingChatUuid = null;
		}).then(function () {
			dom.send.disabled = false;
			dom.input.focus();
		});
	}

	/* ------------------------- event stream -------------------------- */

	function handleStreamEvent(payload) {
		if (!payload || !payload.event) {
			return;
		}

		if (payload.event === 'hello') {
			state.streamConnected = true;
			refreshHealth();
			return;
		}

		if (payload.event === 'response') {
			var data = payload.data || {};

			/* An answer belongs to the chat it was produced in.  state.chatUuid is
			   null for a new chat that has not been sent to yet, so any answer that
			   carries another chat_uuid must not be rendered here. */
			if (data.chat_uuid && data.chat_uuid !== state.chatUuid) {
				if (state.thinkingChatUuid === data.chat_uuid) {
					state.thinkingChatUuid = null;
				}

				/* a long task streams reasoning/answer events - do not toast,
				   nor reload the chat list, for every single one of them */
				var now = Date.now();

				if (now - state.lastForeignToast > 5000) {
					state.lastForeignToast = now;
					toast('Sicken responded in another chat.', 'ok');
				}

				scheduleChatsRefresh();
				return;
			}

			state.thinking = false;
			state.thinkingChatUuid = null;
			hideTyping();

			appendMessage({
				role: 'sicken',
				author: data.message_author || 'Sicken.ai',
				text: data.speech || '',
				timestamp: data.timestamp
			});

			scheduleChatsRefresh();
			return;
		}

		if (payload.event === 'system') {
			var system = payload.data || {};

			/* Command feedback of the LLM workers carries the chat it belongs to.
			   Broadcast messages (agent connected, ...) have no chat_uuid. */
			if (system.chat_uuid && system.chat_uuid !== state.chatUuid) {
				return;
			}

			appendMessage({
				role: 'system',
				text: system.message || ''
			});
			return;
		}

		if (payload.event === 'log') {
			var logEntry = logEntryFromEvent(payload.data || {});

			state.logs.push(logEntry);

			if (state.logs.length > MAX_LOG_ENTRIES) {
				state.logs.splice(0, state.logs.length - MAX_LOG_ENTRIES);
			}

			pendingLogs.push(logEntry);
			scheduleLogFlush();
		}
	}

	function connectStream() {
		if (state.stream) {
			state.stream.close();
		}

		var stream = new EventSource('/api/stream');
		state.stream = stream;

		stream.onopen = function () {
			state.streamConnected = true;
		};

		stream.onmessage = function (event) {
			try {
				handleStreamEvent(JSON.parse(event.data));
			} catch (error) {
				console.error('Stream event could not be parsed', error);
			}
		};

		stream.onerror = function () {
			state.streamConnected = false;
			applyHealth(state.health);
		};
	}

	/* ------------------------ drawer resizing ------------------------ */

	var DRAWER_MIN_WIDTH = 320;
	var DRAWER_DEFAULT_WIDTH = 460;
	var DRAWER_STORAGE_KEY = 'sicken.drawer_width';
	var drawerResize = null;

	function drawerMaxWidth() {
		return Math.max(DRAWER_MIN_WIDTH, window.innerWidth - 160);
	}

	function applyDrawerWidth(width) {
		var clamped = Math.max(DRAWER_MIN_WIDTH, Math.min(width, drawerMaxWidth()));

		document.documentElement.style.setProperty('--drawer-width', Math.round(clamped) + 'px');

		return clamped;
	}

	function rememberDrawerWidth(width) {
		try {
			window.localStorage.setItem(DRAWER_STORAGE_KEY, String(Math.round(width)));
		} catch (error) {
			/* storage unavailable - the width just won't survive a reload */
		}
	}

	function restoreDrawerWidth() {
		var stored = Number(window.localStorage.getItem(DRAWER_STORAGE_KEY));

		if (stored && !isNaN(stored)) {
			applyDrawerWidth(stored);
		}
	}

	function onDrawerResizeMove(event) {
		if (!drawerResize) {
			return;
		}

		// the panel is anchored to the right edge - dragging left widens it
		drawerResize.width = applyDrawerWidth(drawerResize.startWidth + (drawerResize.startX - event.clientX));
	}

	function stopDrawerResize() {
		if (!drawerResize) {
			return;
		}

		window.removeEventListener('pointermove', onDrawerResizeMove);
		window.removeEventListener('pointerup', stopDrawerResize);
		window.removeEventListener('pointercancel', stopDrawerResize);

		document.body.classList.remove('drawer-resizing');

		var width = drawerResize.width || dom.drawer.getBoundingClientRect().width;

		drawerResize = null;

		rememberDrawerWidth(width);
	}

	function startDrawerResize(event) {
		if (event.button !== undefined && event.button !== 0) {
			return;
		}

		event.preventDefault();

		drawerResize = {
			startX: event.clientX,
			startWidth: dom.drawer.getBoundingClientRect().width,
			width: null
		};

		document.body.classList.add('drawer-resizing');

		window.addEventListener('pointermove', onDrawerResizeMove);
		window.addEventListener('pointerup', stopDrawerResize);
		window.addEventListener('pointercancel', stopDrawerResize);
	}

	function nudgeDrawerWidth(delta) {
		var next = applyDrawerWidth(dom.drawer.getBoundingClientRect().width + delta);

		rememberDrawerWidth(next);
	}

	/* ---------------------------- drawer ----------------------------- */

	function openDrawer(panel) {
		state.drawer = panel;
		dom.drawer.classList.add('open');
		dom.drawer.setAttribute('aria-hidden', 'false');

		dom.tabLogs.classList.toggle('active', panel === 'logs');
		dom.tabAbout.classList.toggle('active', panel === 'about');
		dom.panelLogs.hidden = panel !== 'logs';
		dom.panelAbout.hidden = panel !== 'about';

		if (panel === 'logs') {
			pendingLogs = [];
			renderLogs();
		} else {
			refreshHealth();
		}
	}

	function closeDrawer() {
		state.drawer = null;
		dom.drawer.classList.remove('open');
		dom.drawer.setAttribute('aria-hidden', 'true');
	}

	/* --------------------------- composer ---------------------------- */

	function autoResize() {
		dom.input.style.height = 'auto';
		dom.input.style.height = Math.min(dom.input.scrollHeight, 190) + 'px';
	}

	/* ----------------------------- boot ------------------------------ */

	function bindEvents() {
		dom.composer.addEventListener('submit', function (event) {
			event.preventDefault();
			sendMessage(dom.input.value);
		});

		dom.input.addEventListener('input', autoResize);

		dom.input.addEventListener('keydown', function (event) {
			if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
				event.preventDefault();
				sendMessage(dom.input.value);
			}
		});

		document.addEventListener('keydown', function (event) {
			if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
				event.preventDefault();
				dom.input.focus();
			}

			if (event.key === 'Escape') {
				closeDrawer();
			}
		});

		dom.newChat.addEventListener('click', startNewChat);

		dom.toggleSidebar.addEventListener('click', function () {
			if (window.matchMedia('(max-width: 900px)').matches) {
				dom.app.classList.toggle('sidebar-open');
			} else {
				dom.app.classList.toggle('sidebar-collapsed');
			}
		});

		dom.openLogs.addEventListener('click', function () { openDrawer('logs'); });
		dom.openAbout.addEventListener('click', function () { openDrawer('about'); });
		dom.closeDrawer.addEventListener('click', closeDrawer);

		dom.tabLogs.addEventListener('click', function () { openDrawer('logs'); });
		dom.tabAbout.addEventListener('click', function () { openDrawer('about'); });

		dom.logsFilter.addEventListener('input', renderLogs);

		dom.drawerResizer.addEventListener('pointerdown', startDrawerResize);

		dom.drawerResizer.addEventListener('dblclick', function () {
			rememberDrawerWidth(applyDrawerWidth(DRAWER_DEFAULT_WIDTH));
		});

		dom.drawerResizer.addEventListener('keydown', function (event) {
			if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') {
				return;
			}

			event.preventDefault();
			nudgeDrawerWidth(event.key === 'ArrowLeft' ? 20 : -20);
		});

		dom.logs.addEventListener('click', function (event) {
			var line = event.target.closest('.log-line');

			if (!line || !line._fullMessage) {
				return;
			}

			var message = line.querySelector('.log-msg');

			if (message) {
				message.textContent = line._fullMessage;
			}

			line._fullMessage = null;
			line.classList.remove('log-truncated');
			line.removeAttribute('title');
		});

		dom.heroChips.addEventListener('click', function (event) {
			var chip = event.target.closest('.chip');

			if (!chip) {
				return;
			}

			var text = chip.dataset.text || '';

			if (text) {
				sendMessage(text);
			}
		});

		dom.messages.addEventListener('click', function (event) {
			var button = event.target.closest('.copy-code');

			if (!button) {
				return;
			}

			var block = button.closest('.code');
			var code = block ? block.querySelector('code') : null;

			if (!code) {
				return;
			}

			var value = code.textContent || '';

			var copy = navigator.clipboard && navigator.clipboard.writeText
				? navigator.clipboard.writeText(value)
				: Promise.reject(new Error('clipboard unavailable'));

			copy.then(function () {
				button.textContent = 'copied';
				setTimeout(function () { button.textContent = 'copy'; }, 1500);
			}).catch(function () {
				toast('Could not copy - select the text manually.', 'error');
			});
		});
	}

	function loadLogs() {
		return api('/api/logs?limit=300').then(function (payload) {
			var loaded = (payload.logs || []).map(logEntryFromEvent);
			state.logs = loaded.concat(state.logs).slice(-MAX_LOG_ENTRIES);
			renderLogs();
		}).catch(function () {
			/* logs are optional - the stream will fill them in */
		});
	}

	function bootstrap() {
		cacheDom();
		bindEvents();

		api('/api/config').then(function (config) {
			state.config = config;
			dom.version.textContent = config.worker + ' v1.0';
		}).catch(function () {
			toast('Could not read the interface configuration.', 'error');
		});

		loadLogs();
		refreshHealth();

		setInterval(refreshHealth, 10000);

		connectStream();

		restoreDrawerWidth();

		loadChats().then(function () {
			var stored = window.localStorage.getItem('sicken.chat_uuid');

			if (stored && state.chats.some(function (chat) { return chat.chat_uuid === stored; })) {
				openChat(stored);
			} else {
				startNewChat();
			}
		});

		dom.input.focus();
	}

	if (document.readyState === 'loading') {
		document.addEventListener('DOMContentLoaded', bootstrap);
	} else {
		bootstrap();
	}

})();
