// 历史对话侧栏：列表、搜索、重命名、置顶、删除、切换。
// 会话元数据存服务端（/api/sessions），消息体仍在 LangGraph checkpoint。

const SESSIONS_API = {
  list: (q) => `/api/sessions${q ? `?q=${encodeURIComponent(q)}` : ''}`,
  create: '/api/sessions',
  item: (id) => `/api/sessions/${id}`,
  touch: '/api/sessions/touch',
  messages: (tid) => `/api/sessions/${tid}/messages`,
};

let sessionGroups = [];
let activeThreadId = '';
let sessionsOnce = null;   // 会话列表的短缓存，写入后要清
let searchTimer = null;

function sidebarEl() { return document.getElementById('convSidebar'); }

function isMobile() { return window.matchMedia('(max-width: 900px)').matches; }

function openSidebar() {
  const el = sidebarEl();
  const scrim = document.getElementById('convScrim');
  if (!el) return;
  el.classList.add('is-open');
  document.body.classList.add('sidebar-open');
  if (isMobile() && scrim) scrim.hidden = false;
}

function closeSidebar() {
  const el = sidebarEl();
  const scrim = document.getElementById('convScrim');
  if (!el) return;
  if (isMobile()) {
    el.classList.remove('is-open');
    document.body.classList.remove('sidebar-open');
    if (scrim) scrim.hidden = true;
  } else {
    el.classList.add('is-collapsed');
    document.body.classList.add('sidebar-collapsed');
  }
}

function toggleSidebarCollapsed() {
  const el = sidebarEl();
  if (!el) return;
  if (isMobile()) {
    el.classList.contains('is-open') ? closeSidebar() : openSidebar();
    return;
  }
  const collapsed = el.classList.toggle('is-collapsed');
  document.body.classList.toggle('sidebar-collapsed', collapsed);
}

function sessionRow(item) {
  const active = item.thread_id === activeThreadId ? ' is-active' : '';
  return `
  <div class="conv-item${active}${item.pinned ? ' is-pinned' : ''}" data-session="${item.id}" data-thread="${item.thread_id}"
       tabindex="0" role="button">
    <span class="conv-item-title" title="${escapeHtmlS(item.title)}">${escapeHtmlS(item.title)}</span>
    <span class="conv-item-actions">
      <button type="button" class="conv-icon-btn" data-session-pin="${item.id}"
              data-pinned="${item.pinned ? '1' : '0'}" aria-label="${item.pinned ? '取消置顶' : '置顶'}" title="${item.pinned ? '取消置顶' : '置顶'}">
        <svg viewBox="0 0 24 24" fill="${item.pinned ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 17v5"/><path d="M9 10.8V5a1 1 0 011-1h4a1 1 0 011 1v5.8l2 2.2H7z"/></svg>
      </button>
      <button type="button" class="conv-icon-btn" data-session-rename="${item.id}" aria-label="重命名" title="重命名">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4z"/></svg>
      </button>
      <button type="button" class="conv-icon-btn" data-session-delete="${item.id}" aria-label="删除" title="删除">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16"/><path d="M9 7V5a2 2 0 012-2h2a2 2 0 012 2v2"/><path d="M6 7l1 13h10l1-13"/></svg>
      </button>
    </span>
  </div>`;
}

function escapeHtmlS(text) {
  return String(text ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[ch]);
}

function renderSessions(data) {
  sessionGroups = data?.groups || [];
  const box = document.getElementById('convList');
  if (!box) return;
  if (!sessionGroups.length) {
    box.innerHTML = '<p class="conv-empty">还没有历史对话。开始聊点什么吧。</p>';
    return;
  }
  box.innerHTML = sessionGroups.map((group) => `
    <div class="conv-group">
      <p class="conv-group-label">${escapeHtmlS(group.label)}</p>
      ${group.sessions.map(sessionRow).join('')}
    </div>`).join('');
}

async function loadSessions(query = '') {
  try {
    if (!query) sessionsOnce = null;
    // 首屏时 app.js 的 ensureSession 可能还没建好 cookie，
    // 直接请求会拿到空列表。这里先确保会话就绪。
    if (window.paIdentityReady) {
      await window.paIdentityReady;
    } else {
      // app.js 可能还没执行完，短暂等它挂上 Promise
      await new Promise((resolve) => {
        let waited = 0;
        const tick = setInterval(() => {
          waited += 50;
          if (window.paIdentityReady || waited > 2000) {
            clearInterval(tick);
            Promise.resolve(window.paIdentityReady).then(resolve, resolve);
          }
        }, 50);
      });
    }
    const res = await fetch(SESSIONS_API.list(query), {
      credentials: 'same-origin', headers: { Accept: 'application/json' },
    });
    if (!res.ok) return;
    renderSessions(await res.json());
  } catch {
    /* 侧栏加载失败不该打断对话 */
  }
}

function markActive(threadId) {
  activeThreadId = threadId || '';
  document.querySelectorAll('.conv-item').forEach((el) => {
    el.classList.toggle('is-active', el.dataset.thread === activeThreadId);
  });
}

async function registerThread(threadId, firstMessage) {
  if (!threadId) return;
  markActive(threadId);
  try {
    await fetch(SESSIONS_API.create, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ thread_id: threadId, first_message: firstMessage || '' }),
    });
    sessionsOnce = null;   // 让 resumeLatest 也能看到新会话
    await loadSessions(document.getElementById('convSearchInput')?.value || '');
  } catch {
    /* 建索引失败不影响聊天本身 */
  }
}

async function touchThread(threadId) {
  if (!threadId) return;
  try {
    await fetch(SESSIONS_API.touch, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ thread_id: threadId }),
    });
  } catch { /* 忽略 */ }
}

// 点击与键盘
document.addEventListener('click', async (event) => {
  const pinBtn = event.target.closest('[data-session-pin]');
  if (pinBtn) {
    event.stopPropagation();
    const pinned = pinBtn.dataset.pinned !== '1';
    try {
      await fetch(SESSIONS_API.item(pinBtn.dataset.sessionPin), {
        method: 'PATCH', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pinned }),
      });
      await loadSessions(document.getElementById('convSearchInput')?.value || '');
    } catch { /* 忽略 */ }
    return;
  }

  const renameBtn = event.target.closest('[data-session-rename]');
  if (renameBtn) {
    event.stopPropagation();
    const row = renameBtn.closest('.conv-item');
    const current = row?.querySelector('.conv-item-title')?.textContent || '';
    const next = prompt('重命名对话', current);
    if (!next || next === current) return;
    try {
      await fetch(SESSIONS_API.item(renameBtn.dataset.sessionRename), {
        method: 'PATCH', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: next }),
      });
      await loadSessions(document.getElementById('convSearchInput')?.value || '');
    } catch { /* 忽略 */ }
    return;
  }

  const delBtn = event.target.closest('[data-session-delete]');
  if (delBtn) {
    event.stopPropagation();
    if (!confirm('删除这个对话？对话记录会从列表移除，已保存的记忆不受影响。')) return;
    try {
      await fetch(SESSIONS_API.item(delBtn.dataset.sessionDelete), {
        method: 'DELETE', credentials: 'same-origin',
      });
      const row = delBtn.closest('.conv-item');
      if (row && row.dataset.thread === activeThreadId) {
        document.getElementById('btnNewChat')?.click();
      }
      await loadSessions(document.getElementById('convSearchInput')?.value || '');
    } catch { /* 忽略 */ }
    return;
  }

  const item = event.target.closest('.conv-item');
  if (item) {
    if (item.dataset.thread === activeThreadId) return;
    window.dispatchEvent(new CustomEvent('pa:switch-session', {
      detail: { threadId: item.dataset.thread },
    }));
    if (isMobile()) closeSidebar();
  }
});

document.addEventListener('keydown', (event) => {
  const item = event.target.closest?.('.conv-item');
  if (item && (event.key === 'Enter' || event.key === ' ')) {
    event.preventDefault();
    item.click();
  }
});

// 初始化
document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('btnNewChat')?.addEventListener('click', () => {
    window.dispatchEvent(new CustomEvent('pa:new-session'));
    if (isMobile()) closeSidebar();
  });
  document.getElementById('btnCollapseSidebar')?.addEventListener('click', closeSidebar);
  document.getElementById('btnOpenSidebar')?.addEventListener('click', () => {
    const el = sidebarEl();
    if (!el) return;
    if (!isMobile() && el.classList.contains('is-collapsed')) {
      el.classList.remove('is-collapsed');
      document.body.classList.remove('sidebar-collapsed');
    } else {
      openSidebar();
    }
  });
  document.getElementById('convScrim')?.addEventListener('click', closeSidebar);

  const search = document.getElementById('convSearchInput');
  search?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadSessions(search.value.trim()), 220);
  });

  if (window.paIdentityReady) {
    window.paIdentityReady.then(() => loadSessions()).catch(() => loadSessions());
  } else {
    loadSessions();
  }
});


// ------------------------------------------------------- 会话切换与新建

// 让后续 api.chat 走指定 thread：api.js 有 chatThreads 缓存，
// 通过 localStorage 的同一 key 同步，避免新增导出接口。
function setActiveThread(threadId) {
  activeThreadId = threadId || '';
  // 统一走 api.js 的 setCurrentThread：内存 Map 和 localStorage 必须一起改，
  // 否则新建对话后下一轮仍会写进旧 thread，导致消息落到别的会话里。
  try {
    window.paApi?.setCurrentThread?.(activeThreadId);
  } catch { /* 会话未就绪时忽略，下一轮会重新绑定 */ }
  markActive(activeThreadId);
}

async function switchToSession(threadId) {
  const api = window.paFlows;
  if (!api) return;
  try {
    const res = await fetch(SESSIONS_API.messages(threadId), {
      credentials: 'same-origin', headers: { Accept: 'application/json' },
    });
    const data = await res.json().catch(() => ({}));
    const messages = data?.messages || [];
    setActiveThread(threadId);
    api.restoreSession(threadId, messages);
  } catch {
    /* 恢复失败就保持当前视图，不要清空用户正在看的东西 */
  }
}

function startNewSession() {
  const api = window.paFlows;
  if (!api) return;
  setActiveThread('');
  api.resetThread();
  api.showHero();
  document.getElementById('composerInput')?.focus();
}

window.addEventListener('pa:switch-session', (event) => {
  switchToSession(event.detail?.threadId || '');
});

window.addEventListener('pa:new-session', () => {
  startNewSession();
});

// ------------------------------------------------------- 刷新后自动恢复

// 记住上次打开的 thread，刷新时优先恢复它；没有就恢复最近活跃的一条。
const LAST_THREAD_KEY = 'ja.chat.lastThread.v1';

function rememberLastThread(threadId) {
  try {
    if (threadId) localStorage.setItem(LAST_THREAD_KEY, threadId);
    else localStorage.removeItem(LAST_THREAD_KEY);
  } catch { /* 隐私模式忽略 */ }
}

function lastThread() {
  try { return localStorage.getItem(LAST_THREAD_KEY) || ''; } catch { return ''; }
}

async function resumeLatest() {
  const api = window.paFlows;
  if (!api) return false;
  let target = lastThread();

  // 校验：这个 thread 必须属于当前用户且还有记录。
  try {
    const data = await getSessionsOnce();
    const all = (data.groups || []).flatMap((g) => g.sessions);
    if (!all.length) return false;
    if (!target || !all.some((s) => s.thread_id === target)) {
      target = all[0].thread_id;   // 最近活跃
    }
  } catch {
    return false;
  }

  try {
    const res = await fetch(SESSIONS_API.messages(target), {
      credentials: 'same-origin', headers: { Accept: 'application/json' },
    });
    if (!res.ok) return false;
    const payload = await res.json();
    const messages = payload?.messages || [];
    if (!messages.length) return false;
    setActiveThread(target);
    rememberLastThread(target);
    api.restoreSession(target, messages);
    return true;
  } catch {
    return false;
  }
}

async function getSessionsOnce(force = false) {
  if (sessionsOnce && !force) return sessionsOnce;
  sessionsOnce = (async () => {
    if (window.paIdentityReady) await window.paIdentityReady;
    const res = await fetch(SESSIONS_API.list(''), {
      credentials: 'same-origin', headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error('sessions unavailable');
    return res.json();
  })();
  return sessionsOnce;
}

// 切换/新建时同步"上次会话"标记
const _origSetActive = setActiveThread;
function setActiveThreadAndRemember(threadId) {
  _origSetActive(threadId);
  rememberLastThread(threadId);
}

window.paSessions = {
  registerThread, touchThread, markActive, loadSessions,
  setActiveThread: setActiveThreadAndRemember,
  resumeLatest,
};
