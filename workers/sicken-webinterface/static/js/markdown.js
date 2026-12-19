/* =========================================================
   Sicken.ai - tiny dependency-free Markdown renderer
   Supports: fenced code, inline code, bold, italic, strike,
   links, headings, lists, blockquotes, horizontal rules.
   Everything is HTML-escaped before rendering.
   ========================================================= */
(function (global) {
	'use strict';

	var ESCAPES = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};

	function escapeHtml(value) {
		return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
			return ESCAPES[ch];
		});
	}

	function inline(text) {
		var out = text;

		// inline code first, so that markdown inside it is not processed
		out = out.replace(/`([^`\n]+)`/g, function (match, code) {
			return '<code class="inline">' + code + '</code>';
		});

		// links [label](url)
		out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function (match, label, url) {
			return '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + '</a>';
		});

		// bare urls
		out = out.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, function (match, prefix, url) {
			return prefix + '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + url + '</a>';
		});

		out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
		out = out.replace(/__([^_]+)__/g, '<strong>$1</strong>');
		out = out.replace(/~~([^~]+)~~/g, '<del>$1</del>');
		out = out.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?:;]|$)/g, '$1<em>$2</em>');

		return out;
	}

	function renderCodeBlock(block) {
		return '<div class="code">'
			+ '<div class="code-head"><span>' + escapeHtml(block.lang || 'text') + '</span>'
			+ '<button class="copy-code" type="button">copy</button></div>'
			+ '<code>' + escapeHtml(block.code) + '</code>'
			+ '</div>';
	}

	function splitTableRow(line) {
		var trimmed = String(line).trim();

		if (trimmed.charAt(0) === '|') {
			trimmed = trimmed.substring(1);
		}

		if (trimmed.charAt(trimmed.length - 1) === '|') {
			trimmed = trimmed.substring(0, trimmed.length - 1);
		}

		var cells = [];
		var current = '';

		for (var i = 0; i < trimmed.length; i++) {
			var character = trimmed.charAt(i);

			if (character === '\\' && trimmed.charAt(i + 1) === '|') {
				current += '|';
				i++;
				continue;
			}

			if (character === '|') {
				cells.push(current.trim());
				current = '';
				continue;
			}

			current += character;
		}

		cells.push(current.trim());

		return cells;
	}

	function isTableDelimiter(line) {
		return /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(line);
	}

	function parseTableAlignments(line) {
		return splitTableRow(line).map(function (cell) {
			var left = cell.charAt(0) === ':';
			var right = cell.charAt(cell.length - 1) === ':';

			if (left && right) {
				return 'center';
			}

			if (right) {
				return 'right';
			}

			return left ? 'left' : '';
		});
	}

	function renderTable(headerCells, alignments, bodyRows) {
		function alignAttribute(index) {
			return alignments[index] ? ' style="text-align:' + alignments[index] + '"' : '';
		}

		var html = '<div class="table-wrap"><table><thead><tr>';

		headerCells.forEach(function (cell, index) {
			html += '<th' + alignAttribute(index) + '>' + inline(escapeHtml(cell)) + '</th>';
		});

		html += '</tr></thead>';

		if (bodyRows.length) {
			html += '<tbody>';

			bodyRows.forEach(function (row) {
				var columns = Math.max(headerCells.length, row.length);

				html += '<tr>';

				for (var i = 0; i < columns; i++) {
					html += '<td' + alignAttribute(i) + '>' + inline(escapeHtml(row[i] || '')) + '</td>';
				}

				html += '</tr>';
			});

			html += '</tbody>';
		}

		return html + '</table></div>';
	}

	function render(source) {
		var text = String(source == null ? '' : source).replace(/\r\n?/g, '\n');
		var codeBlocks = [];

		var working = text.replace(/```([\w+#.-]*)\n?([\s\S]*?)```/g, function (match, lang, code) {
			codeBlocks.push({lang: lang || '', code: code.replace(/\n$/, '')});
			return '\u0000CODE' + (codeBlocks.length - 1) + '\u0000';
		});

		var lines = working.split('\n');
		var html = [];
		var paragraph = [];
		var listType = null;
		var quoteLines = [];

		function flushParagraph() {
			if (!paragraph.length) {
				return;
			}

			var rendered = paragraph.map(function (line) {
				return inline(escapeHtml(line));
			}).join('<br>');

			html.push('<p>' + rendered + '</p>');
			paragraph = [];
		}

		function closeList() {
			if (listType) {
				html.push('</' + listType + '>');
				listType = null;
			}
		}

		function flushQuote() {
			if (!quoteLines.length) {
				return;
			}
			html.push('<blockquote>' + quoteLines.map(function (line) {
				return inline(escapeHtml(line));
			}).join('<br>') + '</blockquote>');
			quoteLines = [];
		}

		for (var lineIndex = 0; lineIndex < lines.length; lineIndex++) {
			var line = lines[lineIndex];
			var trimmed = line.trim();

			// whole-line code block placeholder
			if (/^\u0000CODE\d+\u0000$/.test(trimmed)) {
				flushParagraph();
				flushQuote();
				closeList();
				html.push(trimmed);
				continue;
			}

			if (!trimmed) {
				flushParagraph();
				flushQuote();
				closeList();
				continue;
			}

			// GFM table: header row + |---|---| delimiter row + body rows
			if (trimmed.indexOf('|') !== -1 && lineIndex + 1 < lines.length && isTableDelimiter(lines[lineIndex + 1])) {
				flushParagraph();
				flushQuote();
				closeList();

				var headerCells = splitTableRow(line);
				var alignments = parseTableAlignments(lines[lineIndex + 1]);
				var bodyRows = [];

				lineIndex += 2;

				while (lineIndex < lines.length) {
					var rowTrimmed = lines[lineIndex].trim();

					if (!rowTrimmed || rowTrimmed.indexOf('|') === -1 || /^\u0000CODE\d+\u0000$/.test(rowTrimmed)) {
						break;
					}

					bodyRows.push(splitTableRow(lines[lineIndex]));
					lineIndex++;
				}

				lineIndex--;

				html.push(renderTable(headerCells, alignments, bodyRows));
				continue;
			}

			// horizontal rule
			if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
				flushParagraph();
				flushQuote();
				closeList();
				html.push('<hr>');
				continue;
			}

			// heading
			var heading = trimmed.match(/^(#{1,6})\s+(.*)$/);
			if (heading) {
				flushParagraph();
				flushQuote();
				closeList();
				var level = Math.min(heading[1].length + 2, 6);
				html.push('<h' + level + '>' + inline(escapeHtml(heading[2])) + '</h' + level + '>');
				continue;
			}

			// blockquote
			var quote = trimmed.match(/^>\s?(.*)$/);
			if (quote) {
				flushParagraph();
				closeList();
				quoteLines.push(quote[1]);
				continue;
			}

			flushQuote();

			// ordered list
			var ordered = trimmed.match(/^(\d+)\.\s+(.*)$/);
			if (ordered) {
				flushParagraph();
				if (listType !== 'ol') {
					closeList();
					html.push('<ol>');
					listType = 'ol';
				}
				html.push('<li>' + inline(escapeHtml(ordered[2])) + '</li>');
				continue;
			}

			// unordered list
			var unordered = trimmed.match(/^[-*+]\s+(.*)$/);
			if (unordered) {
				flushParagraph();
				if (listType !== 'ul') {
					closeList();
					html.push('<ul>');
					listType = 'ul';
				}
				html.push('<li>' + inline(escapeHtml(unordered[1])) + '</li>');
				continue;
			}

			closeList();
			paragraph.push(line);
		}

		flushParagraph();
		flushQuote();
		closeList();

		return html.join('\n').replace(/\u0000CODE(\d+)\u0000/g, function (match, index) {
			var block = codeBlocks[Number(index)];
			return block ? renderCodeBlock(block) : '';
		});
	}

	global.SickenMarkdown = {render: render, escapeHtml: escapeHtml};

})(window);
