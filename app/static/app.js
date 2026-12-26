'use strict';

/* Harxora StudyAI frontend. All model/document text is rendered through
   textContent and DOM nodes — never innerHTML — so nothing in a document
   or an answer can inject markup into the page. */

const state = {
  token: localStorage.getItem('studyai-session') || '',
  demoMode: false,
  documents: [],
  selectedDocumentId: null,
  currentSources: [],
  busy: false,
};

const el = (id) => document.getElementById(id);
const messagesEl = el('messages');
const docListEl = el('doc-list');
const sourceListEl = el('source-list');

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (state.token) headers['X-Session-Token'] = state.token;
  const response = await fetch(path, Object.assign({}, options, { headers }));
  return response;
}

async function apiJson(path, options = {}) {
  const response = await api(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || ('Request failed (' + response.status + ')'));
  }
  return data;
}

/* ---------- safe markdown rendering ---------- */

function renderInline(parent, text, sources) {
  // Handles **bold**, `code`, and citation markers like [1] / [2][3].
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g;
  let lastIndex = 0;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
    }
    const token = match[0];
    if (token.startsWith('**')) {
      parent.appendChild(make('strong', '', token.slice(2, -2)));
    } else if (token.startsWith('`')) {
      parent.appendChild(make('code', '', token.slice(1, -1)));
    } else {
      const index = Number(token.slice(1, -1));
      const source = (sources || []).find((s) => s.index === index);
      if (source) {
        const chip = make('button', 'citation-chip', String(index));
        chip.type = 'button';
        chip.title = source.document_name + ', page ' + source.page_number;
        chip.setAttribute('aria-label',
          'Source ' + index + ': ' + source.document_name + ', page ' + source.page_number);
        chip.addEventListener('click', () => showSources(sources, index));
        parent.appendChild(chip);
      } else {
        parent.appendChild(document.createTextNode(token));
      }
    }
    lastIndex = match.index + token.length;
  }
  if (lastIndex < text.length) {
    parent.appendChild(document.createTextNode(text.slice(lastIndex)));
  }
}

function renderMarkdown(container, text, sources) {
  container.replaceChildren();
  const lines = String(text || '').split('\n');
  let list = null;
  let paragraph = null;

  const flushParagraph = () => { paragraph = null; };
  const flushList = () => { list = null; };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) { flushParagraph(); flushList(); continue; }

    if (line.startsWith('> ')) {
      flushParagraph(); flushList();
      const quote = make('blockquote');
      renderInline(quote, line.slice(2), sources);
      container.appendChild(quote);
      continue;
    }
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    if (bullet) {
      flushParagraph();
      if (!list) { list = make('ul'); container.appendChild(list); }
      const item = make('li');
      renderInline(item, bullet[1], sources);
      list.appendChild(item);
      continue;
    }
    const heading = line.match(/^#{1,3}\s+(.*)$/);
    if (heading) {
      flushParagraph(); flushList();
      const h = make('p');
      h.appendChild(make('strong', '', heading[1]));
      container.appendChild(h);
      continue;
    }
    flushList();
    if (!paragraph) { paragraph = make('p'); container.appendChild(paragraph); }
    else paragraph.appendChild(document.createTextNode(' '));
    renderInline(paragraph, line, sources);
  }
}

/* ---------- messages ---------- */

function scrollMessages() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function hideEmptyState() {
  const empty = el('empty-state');
  if (empty) empty.remove();
}

function addMessage(role, text, sources) {
  hideEmptyState();
  const bubble = make('div', 'msg ' + (role === 'user' ? 'msg-user' : 'msg-assistant'));
  if (role === 'user') bubble.appendChild(make('p', '', text));
  else renderMarkdown(bubble, text, sources || []);
  messagesEl.appendChild(bubble);
  scrollMessages();
  return bubble;
}

function addTyping() {
  hideEmptyState();
  const bubble = make('div', 'msg msg-assistant');
  const typing = make('div', 'typing');
  typing.append(make('span'), make('span'), make('span'));
  bubble.appendChild(typing);
  messagesEl.appendChild(bubble);
  scrollMessages();
  return bubble;
}

/* ---------- sources panel ---------- */

function showSources(sources, highlightIndex) {
  state.currentSources = sources || [];
  document.querySelector('.layout').classList.remove('no-sources');
  sourceListEl.replaceChildren();
  el('source-hint').hidden = state.currentSources.length > 0;
  for (const source of state.currentSources) {
    const card = make('article', 'source-card');
    card.id = 'source-' + source.index;
    const head = make('div', 'source-head');
    head.appendChild(make('span', 'source-num', String(source.index)));
    head.appendChild(make('span', 'source-title',
      source.document_name + ' · page ' + source.page_number));
    card.appendChild(head);
    card.appendChild(make('p', 'source-text', source.text));
    card.appendChild(make('p', 'source-score',
      'relevance ' + Math.round(source.score * 100) + '%'));
    sourceListEl.appendChild(card);
  }
  if (highlightIndex) {
    const card = el('source-' + highlightIndex);
    if (card) {
      card.classList.add('highlight');
      card.scrollIntoView({ behavior: 'smooth', block: 'center' });
      setTimeout(() => card.classList.remove('highlight'), 2400);
    }
  }
}

/* ---------- documents ---------- */

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function renderDocuments() {
  docListEl.replaceChildren();
  el('doc-count').textContent = state.documents.length
    ? state.documents.length + (state.documents.length === 1 ? ' document' : ' documents')
    : '';
  for (const doc of state.documents) {
    const item = make('li', 'doc-item' + (doc.id === state.selectedDocumentId ? ' selected' : ''));
    item.title = 'Click to select for quiz / focused answers';
    item.appendChild(make('div', 'doc-name', doc.name));
    item.appendChild(make('div', 'doc-meta',
      doc.page_count + ' pages · ' + doc.chunk_count + ' chunks · ' + formatSize(doc.size_bytes)));
    const actions = make('div', 'doc-actions');
    actions.appendChild(doc.is_sample ? make('span', 'sample-tag', 'Sample') : make('span'));
    const del = make('button', 'doc-delete', 'Delete');
    del.type = 'button';
    del.setAttribute('aria-label', 'Delete ' + doc.name);
    del.addEventListener('click', async (event) => {
      event.stopPropagation();
      if (!confirm('Delete "' + doc.name + '" and its indexed chunks?')) return;
      try {
        await apiJson('/api/documents/' + doc.id, { method: 'DELETE' });
        if (state.selectedDocumentId === doc.id) state.selectedDocumentId = null;
        await loadDocuments();
      } catch (error) {
        setUploadStatus([error.message], true);
      }
    });
    actions.appendChild(del);
    item.appendChild(actions);
    item.addEventListener('click', () => {
      state.selectedDocumentId = state.selectedDocumentId === doc.id ? null : doc.id;
      renderDocuments();
    });
    docListEl.appendChild(item);
  }
}

async function loadDocuments() {
  const data = await apiJson('/api/documents');
  state.documents = data.documents;
  renderDocuments();
}

function setUploadStatus(messages, isError) {
  const box = el('upload-status');
  box.replaceChildren();
  for (const message of messages) {
    box.appendChild(make('div', isError ? 'err' : 'ok', message));
  }
}

function uploadFiles(files) {
  const pdfs = Array.from(files).filter(
    (f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf'));
  if (!pdfs.length) {
    setUploadStatus(['Only PDF files can be uploaded.'], true);
    return;
  }
  const form = new FormData();
  pdfs.forEach((f) => form.append('files', f));

  const box = el('upload-status');
  box.replaceChildren();
  const track = make('div', 'progress-track');
  const bar = make('div', 'progress-bar');
  track.appendChild(bar);
  box.appendChild(make('div', '', 'Uploading and indexing ' + pdfs.length + ' file(s)…'));
  box.appendChild(track);

  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/documents');
  if (state.token) xhr.setRequestHeader('X-Session-Token', state.token);
  xhr.upload.addEventListener('progress', (event) => {
    if (event.lengthComputable) {
      bar.style.width = Math.round((event.loaded / event.total) * 100) + '%';
    }
  });
  xhr.addEventListener('load', async () => {
    let data = {};
    try { data = JSON.parse(xhr.responseText); } catch (e) { /* handled below */ }
    const messages = [];
    let hasError = false;
    (data.added || []).forEach((d) =>
      messages.push('✓ ' + d.name + ' — ' + d.page_count + ' pages, ' + d.chunk_count + ' chunks indexed'));
    (data.errors || []).forEach((e) => { hasError = true; messages.push('✗ ' + e.file + ': ' + e.error); });
    if (!messages.length) {
      hasError = true;
      messages.push(data.detail || 'Upload failed. Try again.');
    }
    setUploadStatus(messages, hasError && !(data.added || []).length);
    await loadDocuments().catch(() => {});
  });
  xhr.addEventListener('error', () => setUploadStatus(['Upload failed — network error.'], true));
  xhr.send(form);
}

/* ---------- chat (streaming over SSE) ---------- */

async function ask(question) {
  if (state.busy) return;
  state.busy = true;
  el('send-btn').disabled = true;
  addMessage('user', question);
  const bubble = addTyping();
  let sources = [];
  let answerText = '';
  let started = false;

  try {
    const payload = { question };
    if (state.selectedDocumentId) payload.document_ids = [state.selectedDocumentId];
    const response = await api('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || 'Request failed (' + response.status + ')');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let boundary;
      while ((boundary = buffer.indexOf('\n\n')) >= 0) {
        const rawEvent = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        let eventName = 'message';
        let dataLine = '';
        for (const line of rawEvent.split('\n')) {
          if (line.startsWith('event:')) eventName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataLine += line.slice(5).trim();
        }
        if (!dataLine) continue;
        const data = JSON.parse(dataLine);
        if (eventName === 'sources') {
          sources = data.sources || [];
          if (sources.length) showSources(sources);
        } else if (eventName === 'token') {
          if (!started) { bubble.replaceChildren(); started = true; }
          answerText += data.text;
          renderMarkdown(bubble, answerText, sources);
          scrollMessages();
        } else if (eventName === 'done') {
          answerText = data.answer || answerText;
          renderMarkdown(bubble, answerText, sources);
        } else if (eventName === 'error') {
          throw new Error(data.detail || 'The answer service failed.');
        }
      }
    }
    if (!started) renderMarkdown(bubble, answerText || 'No answer returned.', sources);
  } catch (error) {
    bubble.classList.add('msg-error');
    bubble.replaceChildren(make('p', '', error.message));
  } finally {
    state.busy = false;
    el('send-btn').disabled = false;
    scrollMessages();
  }
}

/* ---------- quiz ---------- */

async function openQuiz() {
  const docId = state.selectedDocumentId ||
    (state.documents[0] && state.documents[0].id);
  if (!docId) {
    setUploadStatus(['Upload a document first, then quiz yourself on it.'], true);
    return;
  }
  const modal = el('quiz-modal');
  const body = el('quiz-body');
  body.replaceChildren(make('p', 'muted', 'Building your quiz…'));
  el('quiz-score').textContent = '';
  modal.hidden = false;
  try {
    const data = await apiJson('/api/quiz', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_id: docId, count: 5 }),
    });
    el('quiz-meta').textContent = data.document_name +
      (data.demo_mode ? ' · demo mode (fill-in-the-blank from your notes)' : '');
    renderQuiz(data.questions);
  } catch (error) {
    body.replaceChildren(make('p', 'err', error.message));
  }
}

function renderQuiz(questions) {
  const body = el('quiz-body');
  body.replaceChildren();
  let answered = 0;
  let correct = 0;
  questions.forEach((q, qIndex) => {
    const block = make('div', 'quiz-q');
    block.appendChild(make('h3', '', (qIndex + 1) + '. ' + q.question));
    const options = make('div', 'quiz-options');
    const explanation = make('p', 'quiz-explanation');
    explanation.hidden = true;
    q.options.forEach((option, oIndex) => {
      const btn = make('button', 'quiz-option', option);
      btn.type = 'button';
      btn.addEventListener('click', () => {
        if (btn.disabled) return;
        options.querySelectorAll('button').forEach((b) => { b.disabled = true; });
        const isCorrect = oIndex === q.answer_index;
        btn.classList.add(isCorrect ? 'correct' : 'wrong');
        if (!isCorrect) {
          options.children[q.answer_index].classList.add('correct');
        }
        if (q.explanation) {
          explanation.textContent = q.explanation;
          explanation.hidden = false;
        }
        answered += 1;
        if (isCorrect) correct += 1;
        el('quiz-score').textContent =
          'Score: ' + correct + ' / ' + answered +
          (answered === questions.length ? ' — quiz complete. Nice work!' : '');
      });
      options.appendChild(btn);
    });
    block.appendChild(options);
    block.appendChild(explanation);
    body.appendChild(block);
  });
}

/* ---------- wiring ---------- */

function renderSuggestions(questions) {
  const box = el('suggestions');
  if (!box) return;
  box.replaceChildren();
  for (const question of questions || []) {
    const btn = make('button', 'suggestion', question);
    btn.type = 'button';
    btn.addEventListener('click', () => ask(question));
    box.appendChild(btn);
  }
}

async function loadHistory() {
  try {
    const data = await apiJson('/api/history');
    for (const message of data.messages) {
      addMessage(message.role, message.content, message.sources || []);
    }
    const lastAssistant = [...data.messages].reverse().find((m) => m.role === 'assistant');
    if (lastAssistant && lastAssistant.sources && lastAssistant.sources.length) {
      showSources(lastAssistant.sources);
    }
  } catch (error) { /* history is best-effort */ }
}

async function init() {
  document.querySelector('.layout').classList.add('no-sources');
  try {
    if (!state.token) {
      const data = await apiJson('/api/session', { method: 'POST' });
      state.token = data.session_token;
      localStorage.setItem('studyai-session', state.token);
      state.demoMode = data.demo_mode;
      renderSuggestions(data.suggested_questions);
    } else {
      const health = await apiJson('/api/health');
      state.demoMode = health.demo_mode;
      renderSuggestions(health.suggested_questions);
    }
  } catch (error) {
    setUploadStatus(['Could not reach the server. Refresh the page.'], true);
    return;
  }
  el('mode-badge').hidden = !state.demoMode;
  el('demo-banner').hidden = !state.demoMode;
  try {
    await loadDocuments();
  } catch (error) {
    // Stale token (e.g. server secret changed): start a fresh session.
    localStorage.removeItem('studyai-session');
    state.token = '';
    const data = await apiJson('/api/session', { method: 'POST' });
    state.token = data.session_token;
    localStorage.setItem('studyai-session', state.token);
    renderSuggestions(data.suggested_questions);
    await loadDocuments();
  }
  await loadHistory();
}

el('chat-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const input = el('question');
  const question = input.value.trim();
  if (!question) return;
  input.value = '';
  input.style.height = 'auto';
  ask(question);
});

el('question').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    el('chat-form').requestSubmit();
  }
});
el('question').addEventListener('input', (event) => {
  event.target.style.height = 'auto';
  event.target.style.height = Math.min(event.target.scrollHeight, 140) + 'px';
});

const dropzone = el('dropzone');
const fileInput = el('file-input');
dropzone.addEventListener('click', () => fileInput.click());
dropzone.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    fileInput.click();
  }
});
fileInput.addEventListener('change', () => {
  if (fileInput.files.length) uploadFiles(fileInput.files);
  fileInput.value = '';
});
['dragenter', 'dragover'].forEach((name) =>
  dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    dropzone.classList.add('dragging');
  }));
['dragleave', 'drop'].forEach((name) =>
  dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    dropzone.classList.remove('dragging');
  }));
dropzone.addEventListener('drop', (event) => {
  if (event.dataTransfer.files.length) uploadFiles(event.dataTransfer.files);
});

el('clear-chat').addEventListener('click', async () => {
  try {
    await apiJson('/api/history', { method: 'DELETE' });
    messagesEl.replaceChildren();
    showSources([]);
    document.querySelector('.layout').classList.add('no-sources');
    location.reload();
  } catch (error) {
    setUploadStatus([error.message], true);
  }
});

el('close-sources').addEventListener('click', () => {
  document.querySelector('.layout').classList.add('no-sources');
});
el('quiz-btn').addEventListener('click', openQuiz);
el('close-quiz').addEventListener('click', () => { el('quiz-modal').hidden = true; });
el('quiz-modal').addEventListener('click', (event) => {
  if (event.target === el('quiz-modal')) el('quiz-modal').hidden = true;
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') el('quiz-modal').hidden = true;
});

init();
