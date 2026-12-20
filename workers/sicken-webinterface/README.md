# sicken-webinterface

A browser interface for Sicken.ai: a **Flask** backend with a dependency-free
single page frontend, running as a regular Sicken.ai worker on the Redis event bus.

It is the web counterpart of `sicken-gui`: the very same events are used, so
both interfaces can run at the same time and see the same chats, memories and
answers.

## How it works

```
browser ──HTTP/SSE──► sicken-webinterface ──Redis Pub/Sub──► sicken-events_redis
                              │                                      │
                              │◄──────── sicken-gui_responses ───────┤
                              │◄──────── sicken-gui_logs ────────────┤
                              ▼
                          MongoDB (chats, chat_messages)
```

| Direction | Event | Description |
|-----------|-------|-------------|
| out | `message_entered` | Published for every message typed in the browser. Routed by `configs/events.yaml` to `sicken-response_requests` (the LLM worker) and `sicken-classification_requests` (memories). |
| in | `sicken-gui_responses` | Answers from the LLM worker, pushed to the browser over Server-Sent Events. |
| in | `sicken-gui_logs` | Log entries from `sicken-log_worker`, shown in the *Logs* drawer. |
| in | `sicken-gui_commands_feedback` | System notices from the LLM worker. |
| in | `sicken-agent_connected_feedback` | VM agent connection notices. |

## Files

| File | Purpose |
|------|---------|
| `__main__.py` | Worker entry point: config, logging, Redis/events, MongoDB, Flask start. |
| `webui.py` | Flask application factory, JSON API, SSE endpoint, fan-out `EventHub`. |
| `webui_store.py` | Chat message normalisation and the in-memory fallback store. |
| `templates/index.html` | The single page frontend shell. |
| `static/css/style.css` | Theme + responsive layout. Palette mirrors `sicken_website/assets/style.css` (`#07080b` bg, `#815a9c` / `#b78ed6` accents, `#dde4ee` text). |
| `static/js/app.js` | Frontend logic: API calls, EventSource stream, logs, chats. |
| `static/js/markdown.js` | Small HTML-escaping Markdown renderer (no dependencies). |
| `static/img/logo.svg` | Sicken.ai mark (hexagon + bolt, the same asset as `sicken_website/assets/logo.svg`) - used as favicon, sidebar brand and hero logo. |
| `static/img/logo-avatar.png` | 64x64 raster copy of the mark - used for the message avatars (an SVG `<img>` + CSS filter can split into tiles at fractional zoom/DPI and show a shifted seam). |
| `configs/sicken-webinterface.yaml` | Worker configuration. |

## Configuration

`configs/sicken-webinterface.yaml`:

```yaml
user:
  username: username          # message_author for messages from this interface

mongo:
  host: localhost
  port: 27017
  db: sicken

webinterface:
  host: 10.0.3.10             # 0.0.0.0 to expose it on every interface
  port: 8088
  secret_key: change_me_before_use
  title: Sicken.ai
  subtitle: Personal AI companion
  message_source: sicken-webinterface
  max_message_length: 8000
```

Enable the worker in `configs/sicken-concurrent_workers.yaml`:

```yaml
sicken-webinterface:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676
```

The `message_entered` routing lives in `configs/events.yaml` (section
`sicken-webinterface`).

## HTTP API

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | The web interface. |
| `GET` | `/api/config` | Public configuration (title, username, limits). |
| `GET` | `/api/health` | Worker status: Redis, events, Mongo, uptime, clients. |
| `GET` | `/api/chats` | Historic chats with a short preview. |
| `POST` | `/api/chats` | Create an empty chat. |
| `GET` | `/api/chats/<chat_uuid>/messages` | Normalised message history of a chat (a stored message expands into every bubble it renders as - the `reasoning_content` of Sicken and of the tool calls is its own Sicken bubble, exactly like it is when it arrives live). |
| `POST` | `/api/messages` | `{"chat_uuid": null, "message": "hi"}` - publish `message_entered`. |
| `GET` | `/api/logs?limit=200` | Recent log entries buffered in memory. |
| `GET` | `/api/stream` | Server-Sent Events stream (`response`, `system`, `log`). |

## Running standalone (development)

```bash
export PYTHONPATH=/opt/sicken_reloaded/workers/sicken-webinterface:/opt/sicken_reloaded/modules
export SICKEN_SESSION_UUID=<the session uuid of a running Sicken instance>
python3 /opt/sicken_reloaded/workers/sicken-webinterface/__main__.py
```

Then open <http://10.0.3.10:8088>.

## Degraded mode

The interface is written to stay usable when a dependency is missing:

* **Redis unreachable** - the UI still loads, the status pill turns yellow and
  sending a message reports a clear error (the event bus is required to talk to
  Sicken.ai).
* **MongoDB unreachable** - chats are kept in an in-memory store, so the
  interface remains usable for a demo or for development. The status endpoint
  reports `"store": "memory"`.

## Frontend features

* Markdown rendering (fenced code blocks with a copy button, lists, quotes,
  headings, links, inline code, **GFM tables** with column alignment and inline
  formatting inside cells) with full HTML escaping.
* Historic chat list with previews, new chat, auto-created chat on the first
  message. **Clicking a historic chat resumes it** - the history is restored,
  the composer placeholder switches to *Continue this chat...* and the next
  message is published with the same `chat_uuid`, so the LLM worker continues
  the same conversation.
* Live answers over Server-Sent Events, typing indicator. Every event carries
  the `chat_uuid` it belongs to: answers and command feedback of another chat
  are **never rendered** in the chat that is currently open (they only refresh
  the chat list) - the same rule the desktop `sicken-gui` follows.
* Chat isolation is also enforced against the async races: a history fetch or a
  message being sent while the user switches chats is discarded instead of being
  shown in the newly picked chat (`state.viewToken`).
* Cache busting: the page is rendered with `?v=<newest mtime of static/>` on
  every request and is itself sent with `Cache-Control: no-store`, so an edited
  `app.js` / `style.css` reaches the browser immediately - even though the
  worker keeps running (a version frozen at start-up kept browsers on a stale
  `app.js` and made already fixed frontend bugs reappear).
* Resizable side panel (Logs / About): drag the handle on its left edge, or
  focus it and use `←` / `→` (20 px steps). Double-click the handle resets it
  to the default 460 px. The width is clamped to 320 px … window-160 px and is
  remembered in `localStorage`.
* Logs drawer with level colouring, filtering and follow mode. Rendering is
  batched (incoming entries are appended, not re-rendered, and flushed every
  80 ms), rows are capped at 400 and long entries are truncated to a 1000
  character preview (click a line to expand) - a log flood or a 40 KB prompt
  dump can no longer freeze the page.
* Health/status pill (Redis, events, store) refreshed every 10 s.
* Local slash commands: `/help`, `/new`, `/status`.
* Responsive layout: the sidebar collapses on narrow screens.
* Keyboard: `Enter` sends, `Shift+Enter` adds a new line, `Ctrl/Cmd+K` focuses
  the composer, `Esc` closes the drawer.
