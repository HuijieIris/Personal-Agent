// 有点长进：五大中心。数据只读展示；「加入计划 / 不感兴趣」只记录偏好，
// 不会替你报名任何考试或赛事。

const API = {
  today: (tz) => `/api/workbench/today?tz_offset_minutes=${tz}`,
  courses: () => '/api/workbench/courses',
  goals: () => '/api/workbench/goals',
  recs: (kind, limit = 0) => `/api/workbench/recommendations?kind=${kind}&limit=${limit}`,
  feedback: '/api/workbench/feedback',
};

const VIEWS = {
  course: { title: '课程学习' },
  cert: { title: '考证规划' },
  contest: { title: '竞赛科研' },
  career: { title: '职业发展' },
  growth: { title: '个人成长' },
};

const $ = (sel) => document.querySelector(sel);

let activeView = 'course';
let todayBoard = null;

// ---------------------------------------------------------------- helpers

function tzOffset() {
  return -new Date().getTimezoneOffset();
}

function escapeHtml(text) {
  return String(text ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[ch]);
}

function localDate(iso) {
  if (!iso) return null;
  const date = new Date(String(iso).length === 10 ? `${iso}T00:00:00` : iso);
  return Number.isNaN(date.getTime()) ? null : date;
}

function formatClock(iso) {
  const d = localDate(iso);
  return d ? d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }) : '—';
}

function formatDayTime(iso) {
  const d = localDate(iso);
  if (!d) return '—';
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return `今天 ${formatClock(iso)}`;
  const tmr = new Date(now);
  tmr.setDate(now.getDate() + 1);
  if (d.toDateString() === tmr.toDateString()) return `明天 ${formatClock(iso)}`;
  return d.toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  });
}

function humanizeDue(iso) {
  const d = localDate(iso);
  if (!d) return { text: '—', urgent: false, overdue: false };
  const diff = d.getTime() - Date.now();
  const hours = diff / 36e5;
  if (diff < 0) {
    const late = Math.floor(-hours / 24);
    return { text: late >= 1 ? `逾期 ${late} 天` : '已逾期', urgent: false, overdue: true };
  }
  if (hours < 1) return { text: '不到 1 小时', urgent: true, overdue: false };
  if (hours < 24) return { text: `${Math.floor(hours)} 小时后`, urgent: true, overdue: false };
  return { text: `${Math.floor(hours / 24)} 天后`, urgent: false, overdue: false };
}

const STATUS_LABEL = { todo: '待办', doing: '进行中', done: '已完成', missed: '逾期' };

function statusTag(status) {
  const cls = status === 'done' ? 'is-done' : status === 'missed' ? 'is-missed' : '';
  return `<span class="wb-tag ${cls}">${escapeHtml(STATUS_LABEL[status] || status)}</span>`;
}

function emptyRow(text) {
  return `<li class="wb-empty">${escapeHtml(text)}</li>`;
}

// ---------------------------------------------------------------- 课程学习

function renderCourseToday(board) {
  const items = board?.classes?.sessions || [];
  $('#courseTodayCount').textContent = items.length ? `${items.length} 节` : '无';
  $('#courseToday').innerHTML = items.length
    ? items.map((s) => `
      <li class="wb-row">
        <span class="wb-row-time">${escapeHtml(s.start_time)}–${escapeHtml(s.end_time)}</span>
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(s.course_name)}</span>
          <span class="wb-row-meta">${escapeHtml(s.classroom || s.location || '地点未填')}</span>
        </span>
      </li>`).join('')
    : emptyRow('今天没有课。');
}

function renderCourseDue(board) {
  const items = board?.due_soon || [];
  $('#courseDueCount').textContent = items.length ? `${items.length} 项` : '无';
  $('#courseDue').innerHTML = items.length
    ? items.map((item) => {
      const due = humanizeDue(item.due_at);
      const cls = due.urgent || due.overdue ? ' is-urgent' : '';
      return `
      <li class="wb-row${cls}">
        <span class="wb-row-time">${escapeHtml(due.text)}</span>
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(item.title)}</span>
          <span class="wb-row-meta">${escapeHtml(formatDayTime(item.due_at))}</span>
        </span>
        ${statusTag(item.status)}
      </li>`;
    }).join('')
    : emptyRow('三天内没有要交的东西。');
}

// ---------------------------------------------------------------- 推荐卡片

const KIND_LABEL = { cert: '证书', contest: '赛事' };

function timingText(item) {
  // Convention precision must never read as a fixed date.
  const exact = item.next_exam_date || item.next_date;
  if (item.date_precision === 'confirmed' && exact) {
    return { text: `${exact} 举行`, exact: true };
  }
  const pattern = item.exam_pattern || item.schedule || '';
  return { text: pattern ? `${pattern}，具体日期以官网为准` : '具体日期以官网为准', exact: false };
}

function recCard(item, kind) {
  const timing = timingText(item);
  const level = item.level ? `<span class="wb-tag">${escapeHtml(item.level === 'national' ? '国家级' : item.level)}</span>` : '';
  const note = item.note ? `<p class="wb-rec-note">${escapeHtml(item.note)}</p>` : '';
  const link = item.official_url
    ? `<a class="wb-rec-link" href="${escapeHtml(item.official_url)}" target="_blank" rel="noopener noreferrer">官网</a>`
    : '';
  return `
  <li class="wb-rec" data-code="${escapeHtml(item.code)}" data-kind="${escapeHtml(kind)}">
    <div class="wb-rec-head">
      <span class="wb-rec-name">${escapeHtml(item.name)}</span>
      ${level}
    </div>
    <p class="wb-rec-time ${timing.exact ? 'is-exact' : ''}">${escapeHtml(timing.text)}</p>
    ${note}
    <div class="wb-rec-foot">
      ${link}
      <span class="wb-rec-verified">核实于 ${escapeHtml(item.verified_at || '')}</span>
      <span class="wb-rec-actions">
        <button type="button" class="btn btn-ghost btn-sm" data-act="joined">加入计划</button>
        <button type="button" class="btn btn-quiet btn-sm" data-act="dismissed">不感兴趣</button>
      </span>
    </div>
  </li>`;
}

function renderRecs(listEl, items, kind, emptyText) {
  listEl.innerHTML = items.length
    ? items.map((item) => recCard(item, kind)).join('')
    : `<li class="wb-empty">${escapeHtml(emptyText)}</li>`;
}

function majorHint(el, data) {
  if (data?.unresolved_major) {
    el.textContent = '专业未识别';
    el.title = '在小UP里说出你的专业，或从对话里选择专业大类';
    return;
  }
  if (data?.major_group_label) {
    el.textContent = `${data.major || ''} · ${data.major_group_label}`.replace(/^ · /, '');
  } else {
    el.textContent = '告诉我你的专业，推荐会更准';
  }
}

// ---------------------------------------------------------------- 考证规划

const CP_API = {
  plans: '/api/workbench/cert-plans',
  plan: (id) => `/api/workbench/cert-plans/${id}`,
  task: (id) => `/api/workbench/cert-tasks/${id}/check`,
  result: (id) => `/api/workbench/cert-plans/${id}/result`,
};

// 当前在对话框中要加入的证书
let certCandidate = null;
let certPlans = [];
let currentPlanId = null;

const LEVEL_TEXT = { 0: '零基础', 1: '了解一点', 2: '有基础', 3: '比较熟悉', 4: '接近通过' };

const HONOR_API = {
  list: (limit = 0) => `/api/workbench/cert-honors${limit ? `?limit=${limit}` : ''}`,
  item: (id) => `/api/workbench/cert-honors/${id}`,
};

let honorIndex = [];
let certBucketData = null;

// 勋章：用纯 CSS 做轻质感，不引图片资源。
function honorCard(h) {
  const when = h.earned_on ? h.earned_on.replace(/-/g, '/') : '时间未填';
  return `
  <article class="wb-honor" data-honor="${h.id}">
    <div class="wb-honor-medal" aria-hidden="true">
      <span class="wb-honor-mark">${escapeHtml((h.name || '证').slice(0, 1))}</span>
    </div>
    <div class="wb-honor-body">
      <h3>${escapeHtml(h.name)}</h3>
      <p class="wb-honor-meta">${escapeHtml(when)}${h.score ? ` · ${escapeHtml(h.score)}` : ''}</p>
      <p class="wb-honor-note">${h.verified ? '已核验' : '本人填写，未核验'}</p>
    </div>
    <div class="wb-honor-actions">
      <button type="button" class="btn btn-quiet btn-sm" data-honor-edit="${h.id}">编辑</button>
      <button type="button" class="btn btn-quiet btn-sm" data-honor-delete="${h.id}">删除</button>
    </div>
  </article>`;
}

function categoryLabel(category) {
  return ({ language: '语言', professional: '职业资格', academic: '学业', teaching: '教师' })[category] || '证书';
}

function certCard(item) {
  const timing = timingText(item);
  const gradeHint = item.eligible_hint || (item.min_grade > 1 ? `建议大${'一二三四五'[Math.min(item.min_grade, 5) - 1]}及以后` : '在校可考');
  const difficulty = item.min_grade >= 4 ? '较高' : item.min_grade >= 2 ? '中等' : '入门';
  return `
  <article class="wb-cert-card" data-code="${escapeHtml(item.code)}">
    <div class="wb-cert-top">
      <span class="wb-cert-cat">${escapeHtml(categoryLabel(item.category))}</span>
      <span class="wb-cert-diff">难度 ${escapeHtml(difficulty)}</span>
    </div>
    <h3 class="wb-cert-name">${escapeHtml(item.name)}</h3>
    ${item.reason ? `<p class="wb-cert-reason" data-kind="${escapeHtml(item.reason_kind || '')}">${escapeHtml(item.reason)}</p>` : ''}
    <p class="wb-cert-time ${timing.exact ? 'is-exact' : ''}">${escapeHtml(timing.text)}</p>
    <dl class="wb-cert-facts">
      <div><dt>报考资格</dt><dd>${escapeHtml(item.eligibility || '以官网为准')}</dd></div>
      <div><dt>适合阶段</dt><dd>${escapeHtml(gradeHint)}</dd></div>
    </dl>
    ${item.note ? `<p class="wb-cert-note">${escapeHtml(item.note)}</p>` : ''}
    <div class="wb-cert-foot">
      <a class="wb-cert-link" href="${escapeHtml(item.official_url)}" target="_blank" rel="noopener noreferrer">查看详情</a>
      <button type="button" class="btn btn-primary btn-sm" data-cert-join="${escapeHtml(item.code)}">加入考证目标</button>
    </div>
  </article>`;
}

function planCard(plan) {
  const countdown = plan.days_left === null
    ? '考试日期待公布'
    : plan.days_left > 0 ? `剩 ${plan.days_left} 天` : plan.days_left === 0 ? '今天考试' : '已过期';
  const urgent = plan.days_left !== null && plan.days_left <= 14 && plan.days_left >= 0;
  const pct = Math.round((plan.progress || 0) * 100);
  const todayTasks = plan.today_tasks || [];
  return `
  <article class="wb-plan-card" data-plan="${plan.id}">
    <header class="wb-plan-head">
      <h3>${escapeHtml(plan.cert_name)}</h3>
      <span class="wb-plan-countdown${urgent ? ' is-urgent' : ''}">${escapeHtml(countdown)}</span>
    </header>
    <div class="wb-plan-progress">
      <span class="wb-progress"><span class="wb-progress-fill" style="width:${pct}%"></span></span>
      <span class="wb-progress-text">${plan.task_done}/${plan.task_total}</span>
    </div>
    <p class="wb-plan-today">
      ${todayTasks.length
        ? `今日任务：${escapeHtml(todayTasks[0].title)}${todayTasks.length > 1 ? ` 等 ${todayTasks.length} 项` : ''}`
        : '今天没有安排任务'}
    </p>
    <button type="button" class="wb-block-link" data-open-plan="${plan.id}">进入备考工作台 →</button>
  </article>`;
}

function renderCertPlans(plans) {
  certPlans = plans;
  const box = $('#certGoals');
  if (!box) return;
  $('#certGoalCount').textContent = plans.length ? `${plans.length} 个` : '无';
  box.innerHTML = plans.length
    ? plans.map(planCard).join('')
    : '<p class="wb-empty">还没有考证目标。从上面的推荐里选一个「加入考证目标」，小UP会帮你排每日计划。</p>';
}

function emptyHonorCard() {
  return `<article class="wb-honor wb-honor-empty">
    <div class="wb-honor-medal is-empty" aria-hidden="true"><span class="wb-honor-mark">＋</span></div>
    <div class="wb-honor-body">
      <h3>还没有证书</h3>
      <p class="wb-honor-meta">点右上角「+ 添加证书」记录你已经拿到的证</p>
    </div>
  </article>`;
}

async function loadHonors() {
  const data = await getJson(HONOR_API.list(0));
  honorIndex = data?.honors || [];
  const box = $('#honorRow');
  if (!box) return;
  $('#honorCount').textContent = honorIndex.length ? `${honorIndex.length} 张` : '无';
  // 默认只展示最近 4 张，其余折叠
  const shown = honorIndex.slice(0, 4);
  box.innerHTML = shown.length ? shown.map(honorCard).join('') : emptyHonorCard();
  if (honorIndex.length > 4) {
    box.insertAdjacentHTML('afterend',
      `<button type="button" class="wb-block-link" data-honor-all>查看全部 ${honorIndex.length} 张 →</button>`);
  }
}

// 每个分类默认只露出前 2 张，其余折叠。展开状态按分类记忆，
// 避免刷新后全部合上。
const BUCKET_VISIBLE = 2;
const bucketExpanded = new Set();

function renderBuckets(data) {
  certBucketData = data;
  const box = $('#certBuckets');
  if (!box) return;
  majorHint($('#certMajorHint'), {
    unresolved_major: data.unresolved_major,
    major: data.major_used,
    major_group_label: data.major_group_label,
  });
  const order = ['direct', 'related', 'universal', 'career'];
  const parts = [];
  for (const key of order) {
    const items = data.buckets?.[key] || [];
    if (!items.length) continue;
    const label = data.labels?.[key] || key;
    const expanded = bucketExpanded.has(key);
    const head = items.slice(0, BUCKET_VISIBLE);
    const rest = items.slice(BUCKET_VISIBLE);
    const hiddenClass = expanded ? ' is-expanded' : ' is-collapsed';
    parts.push(`
      <div class="wb-bucket" data-bucket="${key}">
        <div class="wb-bucket-head">
          <h3>${escapeHtml(label)}</h3>
          <span class="wb-count">${items.length} 个</span>
        </div>
        <div class="wb-cert-grid">${head.map(certCard).join('')}</div>
        ${rest.length ? `
          <div class="wb-bucket-more${hiddenClass}" id="bucketMore-${key}">
            <div class="wb-cert-grid">${rest.map(certCard).join('')}</div>
          </div>
          <button type="button" class="wb-block-link wb-bucket-toggle"
                  data-bucket-toggle="${key}"
                  aria-expanded="${expanded}"
                  aria-controls="bucketMore-${key}">
            ${expanded ? '收起' : `查看更多（${rest.length}）`}
          </button>` : ''}
      </div>`);
  }
  box.innerHTML = parts.length ? parts.join('')
    : '<p class="wb-empty">还没有推荐。可以在档案里填写专业，或者用下面的搜索找证书。</p>';
}

async function searchCerts(query) {
  const grid = $('#certSearchResults');
  const empty = $('#certSearchEmpty');
  if (!grid) return;
  if (!query.trim()) { grid.innerHTML = ''; empty.hidden = true; return; }
  const data = await getJson(`/api/workbench/cert-catalog?q=${encodeURIComponent(query)}`);
  const results = data?.results || [];
  grid.innerHTML = results.map(certCard).join('');
  empty.hidden = results.length > 0;
}

async function loadCert() {
  const [catalogData, plans] = await Promise.all([
    getJson('/api/workbench/cert-catalog'),
    getJson(CP_API.plans),
  ]);
  renderBuckets(catalogData);
  renderCertPlans(plans?.plans || []);
  await loadHonors();
}

// ------------------------------------------------------------ 荣誉榜对话框

let editingHonorId = null;

function openHonorDialog(honor) {
  editingHonorId = honor ? honor.id : null;
  $('#honorDialogTitle').textContent = honor ? '编辑证书' : '添加证书';
  $('#honorError').hidden = true;
  $('#honorForm').reset();
  if (honor) {
    $('#hfName').value = honor.name || '';
    $('#hfIssuer').value = honor.issuer || '';
    $('#hfDate').value = honor.earned_on || '';
    $('#hfScore').value = honor.score || '';
  }
  $('#honorDialog').showModal();
  $('#hfName').focus();
}

function closeHonorDialog() {
  const dlg = $('#honorDialog');
  if (dlg.open) dlg.close();
  editingHonorId = null;
}

$('#honorDialogClose').addEventListener('click', closeHonorDialog);
$('#honorCancel').addEventListener('click', closeHonorDialog);

$('#honorForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const err = $('#honorError');
  err.hidden = true;
  const name = $('#hfName').value.trim();
  if (!name) { err.textContent = '证书名称不能为空。'; err.hidden = false; return; }
  const btn = $('#honorSave');
  btn.disabled = true;
  btn.textContent = '保存中…';
  try {
    const payload = {
      name,
      issuer: $('#hfIssuer').value.trim(),
      earned_on: $('#hfDate').value || null,
      score: $('#hfScore').value.trim(),
    };
    if (editingHonorId) {
      await sendJson(HONOR_API.item(editingHonorId), 'PATCH', payload);
    } else {
      await sendJson(HONOR_API.list(0), 'POST', payload);
    }
    closeHonorDialog();
    await loadCert();
  } catch (e2) {
    err.textContent = e2.message || '保存失败，请重试。';
    err.hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = '保存';
  }
});

document.addEventListener('click', async (event) => {
  if (event.target.closest('#btnAddHonor')) { openHonorDialog(null); return; }

  const editBtn = event.target.closest('[data-honor-edit]');
  if (editBtn) {
    const honor = honorIndex.find((h) => String(h.id) === editBtn.dataset.honorEdit);
    if (honor) openHonorDialog(honor);
    return;
  }

  const delBtn = event.target.closest('[data-honor-delete]');
  if (delBtn) {
    const honor = honorIndex.find((h) => String(h.id) === delBtn.dataset.honorDelete);
    if (!honor) return;
    if (!confirm(`删除「${honor.name}」这张证书？`)) return;
    try {
      await sendJson(HONOR_API.item(honor.id), 'DELETE');
      await loadCert();
    } catch (err) { showError(err.message); }
    return;
  }

  const toggle = event.target.closest('[data-bucket-toggle]');
  if (toggle) {
    const key = toggle.dataset.bucketToggle;
    const more = document.getElementById(`bucketMore-${key}`);
    if (!more) return;
    const willExpand = !bucketExpanded.has(key);
    if (willExpand) bucketExpanded.add(key); else bucketExpanded.delete(key);
    toggle.setAttribute('aria-expanded', String(willExpand));
    // 用 max-height 做高度过渡：先量出目标高度再切换。
    if (willExpand) {
      more.classList.remove('is-collapsed');
      more.classList.add('is-expanded');
      toggle.textContent = '收起';
    } else {
      more.classList.remove('is-expanded');
      more.classList.add('is-collapsed');
      const restCount = more.querySelectorAll('.wb-cert-card').length;
      toggle.textContent = `查看更多（${restCount}）`;
    }
    return;
  }

  const allBtn = event.target.closest('[data-honor-all]');
  if (allBtn) {
    $('#honorRow').innerHTML = honorIndex.map(honorCard).join('');
    allBtn.remove();
  }
});

let searchTimer = null;
document.addEventListener('input', (event) => {
  if (event.target.id !== 'certSearchInput') return;
  const value = event.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { searchCerts(value).catch((e) => showError(e.message)); }, 260);
});

// ------------------------------------------------------------ 加入目标

let certSubjectsCache = null;

async function openCertDialog(item) {
  certCandidate = item;
  $('#cpError').hidden = true;
  $('#cpForm').reset();
  $('#cpTargetName').textContent = item.name;

  // 科目来自官方结构，不可自由填写。
  const listEl = $('#cpSubjectList');
  const ruleEl = $('#cpSubjectRule');
  listEl.innerHTML = '<span class="wb-hint">正在读取官方科目…</span>';
  ruleEl.textContent = '';
  certSubjectsCache = null;
  try {
    certSubjectsCache = await getJson(`/api/workbench/cert-subjects/${encodeURIComponent(item.code)}`);
    renderSubjectChoices(certSubjectsCache);
  } catch {
    listEl.innerHTML = '<span class="wb-hint">科目信息读取失败，请到官网确认后在备考计划里补充。</span>';
  }
  const hint = $('#cpDateHint');
  if (item.date_precision === 'confirmed' && (item.next_exam_date || item.next_date)) {
    $('#cpExamDate').value = (item.next_exam_date || item.next_date).slice(0, 10);
    hint.textContent = '官网已公布具体日期。';
  } else {
    $('#cpExamDate').value = '';
    hint.textContent = `官网目前只公布了大致的考试节奏（${item.exam_pattern || '以官网为准'}）。`
      + '日期留空也能生成 4 周滚动计划，公布后再填准确日期。';
  }
  $('#cpDialog').showModal();
}

function renderSubjectChoices(data) {
  const listEl = $('#cpSubjectList');
  const ruleEl = $('#cpSubjectRule');
  ruleEl.textContent = data.rule_text || '';
  if (!data.subjects || !data.subjects.length) {
    listEl.innerHTML = '<span class="wb-hint">官方科目暂未收录，可直接生成备考计划。</span>';
    return;
  }
  const mode = data.mode;
  // single / all：自动确定，不需要用户勾选
  if (mode === 'single' || mode === 'all') {
    listEl.innerHTML = data.subjects.map((s) =>
      `<span class="wb-subject-chip is-fixed">${escapeHtml(s.name)}${mode === 'all' ? '（必考）' : ''}</span>`).join('');
    return;
  }
  if (mode === 'levels') {
    const levelOptions = (data.levels || []).map((lv) =>
      `<label class="wb-subject-opt"><input type="checkbox" data-subject="${escapeHtml(lv)}" data-level="1" />${escapeHtml(lv)}</label>`).join('');
    const paperOptions = data.subjects.map((s) =>
      `<label class="wb-subject-opt"><input type="checkbox" data-subject="${escapeHtml(s.code)}" ${s.required ? 'checked disabled' : ''} />${escapeHtml(s.name)}${s.required ? '（必考）' : ''}</label>`).join('');
    listEl.innerHTML = `<div class="wb-subject-group"><span class="wb-subject-label">级别</span>${levelOptions}</div>
      <div class="wb-subject-group"><span class="wb-subject-label">科目</span>${paperOptions}</div>`;
    return;
  }
  // any：多选
  listEl.innerHTML = data.subjects.map((s) =>
    `<label class="wb-subject-opt"><input type="checkbox" data-subject="${escapeHtml(s.code)}" />${escapeHtml(s.name)}</label>`).join('');
}

function chosenSubjects() {
  return [...document.querySelectorAll('#cpSubjectList input[type=checkbox]:checked')]
    .map((el) => el.dataset.subject).filter(Boolean);
}

function closeCertDialog() {
  const dlg = $('#cpDialog');
  if (dlg.open) dlg.close();
  certCandidate = null;
}

$('#cpDialogClose').addEventListener('click', closeCertDialog);
$('#cpCancel').addEventListener('click', closeCertDialog);

$('#cpForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!certCandidate) return;
  const err = $('#cpError');
  err.hidden = true;
  const btn = $('#cpSave');
  btn.disabled = true;
  btn.textContent = '生成中…';
  try {
    const payload = {
      cert_code: certCandidate.code,
      exam_date: $('#cpExamDate').value || null,
      level: Number($('#cpLevel').value),
      daily_minutes: Number($('#cpMinutes').value),
      subjects: chosenSubjects(),
    };
    const created = await sendJson(CP_API.plans, 'POST', payload);
    closeCertDialog();
    await loadCert();
    if (created?.plan_id) openCertPlan(created.plan_id);
  } catch (e2) {
    err.textContent = e2.message || '生成失败，请重试。';
    err.hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = '生成备考计划';
  }
});

// ------------------------------------------------------------ 备考工作台

async function openCertPlan(planId) {
  currentPlanId = planId;
  $('#wbMainHead').hidden = true;
  document.querySelectorAll('.wb-view').forEach((v) => { v.hidden = true; });
  const sub = $('#wbAssignmentsPage');
  if (sub) sub.hidden = true;
  const certSub = $('#wbCertPlanPage');
  if (certSub) certSub.hidden = true;
  const projSub = $('#wbProjectPage');
  if (projSub) projSub.hidden = true;
  $('#wbCertPlanPage').hidden = false;
  document.querySelectorAll('.wb-nav-item').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.view === 'cert');
  });
  await renderCertPlanPage(planId);
}

async function renderCertPlanPage(planId) {
  const body = $('#cpBody');
  body.innerHTML = '<p class="wb-empty">读取备考计划…</p>';
  let plan;
  try {
    plan = await getJson(CP_API.plan(planId));
  } catch (err) {
    body.innerHTML = `<p class="wb-empty">${escapeHtml(err.message)}</p>`;
    return;
  }
  $('#cpTitle').textContent = plan.cert_name;
  const countdown = plan.exam_date
    ? `考试日 ${plan.exam_date}${plan.date_precision === 'confirmed' ? '' : '（官网未公布确定日期）'}`
    : '考试日期待公布，当前为 4 周滚动计划';
  $('#cpSubtitle').textContent = countdown;

  const today = new Date().toISOString().slice(0, 10);
  const tasks = plan.tasks || [];
  const todayTasks = tasks.filter((t) => t.date === today);
  const stages = groupByStage(tasks);
  const pct = Math.round((plan.progress?.progress || 0) * 100);

  body.innerHTML = `
    <section class="wb-block">
      <div class="wb-block-head">
        <h2>备考进度</h2>
        <span class="wb-count">${plan.progress?.done || 0}/${plan.progress?.total || 0} 项</span>
      </div>
      <div class="wb-plan-progress">
        <span class="wb-progress"><span class="wb-progress-fill" style="width:${pct}%"></span></span>
        <span class="wb-progress-text">${pct}%</span>
      </div>
      <p class="wb-plan-today">当前基础：${escapeHtml(LEVEL_TEXT[plan.level] || '')} · 每日 ${plan.daily_minutes} 分钟</p>
      ${plan.subject ? `<p class="wb-plan-today">考试科目：${escapeHtml(plan.subject)}</p>` : ''}
    </section>

    <section class="wb-block">
      <div class="wb-block-head"><h2>今日任务</h2>
        <span class="wb-count">${todayTasks.length ? `${todayTasks.length} 项` : '无'}</span></div>
      <ul class="wb-list">
        ${todayTasks.length ? todayTasks.map(taskRow).join('')
          : '<li class="wb-empty">今天没有安排任务。</li>'}
      </ul>
    </section>

    <section class="wb-block">
      <div class="wb-block-head"><h2>阶段安排</h2></div>
      <ul class="wb-list">
        ${stages.map((s) => `
          <li class="wb-row">
            <span class="wb-row-time">${escapeHtml(s.start.slice(5))}–${escapeHtml(s.end.slice(5))}</span>
            <span class="wb-row-body">
              <span class="wb-row-title">${escapeHtml(s.name)}阶段</span>
              <span class="wb-row-meta">${s.total} 项任务 · 已完成 ${s.done}</span>
            </span>
          </li>`).join('')}
      </ul>
      <div class="wb-detail-actions" style="margin-top:12px">
        <button type="button" class="btn btn-ghost btn-sm" data-plan-result="${plan.id}">记录考试结果</button>
        <button type="button" class="btn btn-quiet btn-sm" data-plan-adjust="${plan.id}">调整计划</button>
        <button type="button" class="btn btn-quiet btn-sm" data-plan-delete="${plan.id}">删除目标</button>
      </div>
    </section>`;
}

function groupByStage(tasks) {
  const map = new Map();
  for (const t of tasks) {
    const key = t.stage || '其他';
    if (!map.has(key)) map.set(key, { name: key, start: t.date, end: t.date, total: 0, done: 0 });
    const entry = map.get(key);
    entry.end = t.date;
    entry.total += 1;
    if (t.done) entry.done += 1;
  }
  return [...map.values()];
}

function taskRow(task) {
  return `
    <li class="wb-row${task.done ? ' is-done' : ''}">
      <label class="wb-check">
        <input type="checkbox" ${task.done ? 'checked' : ''} data-plan-task="${task.id}" />
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(task.title)}</span>
          <span class="wb-row-meta">${escapeHtml(task.detail || '')} · ${task.minutes} 分钟</span>
        </span>
      </label>
    </li>`;
}

// ------------------------------------------------------------ 考证事件

document.addEventListener('click', async (event) => {
  const joinBtn = event.target.closest('[data-cert-join]');
  if (joinBtn) {
    const code = joinBtn.dataset.certJoin;
    const data = await getJson(API.recs('cert'));
    const all = [...(data.now || []), ...(data.later || [])];
    const item = all.find((c) => c.code === code);
    if (item) await openCertDialog(item);
    return;
  }

  const openPlanBtn = event.target.closest('[data-open-plan]');
  if (openPlanBtn) { openCertPlan(openPlanBtn.dataset.openPlan); return; }

  if (event.target.closest('#cpBack')) {
    $('#wbCertPlanPage').hidden = true;
    switchView('cert');
    return;
  }

  const delBtn = event.target.closest('[data-plan-delete]');
  if (delBtn) {
    if (!confirm('删除这个考证目标？已打卡的记录会一起删除。')) return;
    try {
      await sendJson(CP_API.plan(delBtn.dataset.planDelete), 'DELETE');
      $('#wbCertPlanPage').hidden = true;
      switchView('cert');
    } catch (err) { showError(err.message); }
    return;
  }

  const adjBtn = event.target.closest('[data-plan-adjust]');
  if (adjBtn) {
    const raw = prompt('每天能学多少分钟？（15-480）', '60');
    if (!raw) return;
    try {
      await sendJson(CP_API.plan(adjBtn.dataset.planAdjust), 'PATCH',
        { daily_minutes: Number(raw) });
      await renderCertPlanPage(currentPlanId);
    } catch (err) { showError(err.message); }
    return;
  }

  const resBtn = event.target.closest('[data-plan-result]');
  if (resBtn) {
    const passed = confirm('考试通过了吗？\n\n点「确定」记录为通过，点「取消」记录为未通过。');
    const score = prompt('分数（可留空）', '') || '';
    try {
      await sendJson(CP_API.result(resBtn.dataset.planResult), 'POST', { passed, score });
      await renderCertPlanPage(currentPlanId);
      alert('已记录到证书档案。');
    } catch (err) { showError(err.message); }
  }
});

document.addEventListener('change', async (event) => {
  const box = event.target.closest('[data-plan-task]');
  if (!box) return;
  box.disabled = true;
  try {
    await sendJson(CP_API.task(box.dataset.planTask), 'POST', { done: box.checked });
    await renderCertPlanPage(currentPlanId);
  } catch (err) {
    box.checked = !box.checked;
    box.disabled = false;
    showError(err.message);
  }
});

// ---------------------------------------------------------------- 竞赛科研

const CT_API = {
  catalog: (q) => `/api/workbench/contest-catalog${q ? `?q=${encodeURIComponent(q)}` : ''}`,
  projects: '/api/workbench/contest-projects',
  project: (id) => `/api/workbench/contest-projects/${id}`,
  task: (id) => `/api/workbench/contest-tasks/${id}/check`,
  tasks: '/api/workbench/contest-tasks',
  outcomes: '/api/workbench/contest-outcomes',
  upcoming: '/api/workbench/contest-upcoming',
};

let contestIndex = [];
let projectIndex = [];
let outcomeIndex = [];
let joinCandidate = null;
let currentProjectId = null;
const contestExpanded = new Set();

function contestCard(item) {
  const timing = timingText(item);
  return `
  <article class="wb-cert-card" data-contest="${escapeHtml(item.code)}">
    <div class="wb-cert-top">
      <span class="wb-cert-cat">${escapeHtml(item.level === 'national' ? '国家级' : item.level || '赛事')}</span>
      <span class="wb-cert-diff">${escapeHtml(item.tags || '')}</span>
    </div>
    <h3 class="wb-cert-name">${escapeHtml(item.name)}</h3>
    ${item.reason ? `<p class="wb-cert-reason">${escapeHtml(item.reason)}</p>` : ''}
    <p class="wb-cert-time ${timing.exact ? 'is-exact' : ''}">${escapeHtml(timing.text)}</p>
    ${item.note ? `<p class="wb-cert-note">${escapeHtml(item.note)}</p>` : ''}
    <div class="wb-cert-foot">
      <a class="wb-cert-link" href="${escapeHtml(item.official_url)}" target="_blank" rel="noopener noreferrer">查看详情</a>
      <button type="button" class="btn btn-primary btn-sm" data-contest-join="${escapeHtml(item.code)}">加入竞赛</button>
    </div>
  </article>`;
}

function renderContestBuckets(data) {
  const box = $('#contestBuckets');
  if (!box) return;
  majorHint($('#contestMajorHint'), {
    unresolved_major: false,
    major: data.major_used,
    major_group_label: data.major_group_label,
  });
  const order = ['subject', 'innovation', 'tech', 'general'];
  const parts = [];
  for (const key of order) {
    const items = data.buckets?.[key] || [];
    if (!items.length) continue;
    contestIndex.push(...items);
    const label = data.labels?.[key] || key;
    const expanded = contestExpanded.has(key);
    const head = items.slice(0, 2);
    const rest = items.slice(2);
    parts.push(`
      <div class="wb-bucket" data-contest-bucket="${key}">
        <div class="wb-bucket-head">
          <h3>${escapeHtml(label)}</h3><span class="wb-count">${items.length} 个</span>
        </div>
        <div class="wb-cert-grid">${head.map(contestCard).join('')}</div>
        ${rest.length ? `
          <div class="wb-bucket-more ${expanded ? 'is-expanded' : 'is-collapsed'}" id="ctMore-${key}">
            <div class="wb-cert-grid">${rest.map(contestCard).join('')}</div>
          </div>
          <button type="button" class="wb-block-link wb-bucket-toggle" data-contest-toggle="${key}"
                  aria-expanded="${expanded}" aria-controls="ctMore-${key}">
            ${expanded ? '收起' : `查看更多（${rest.length}）`}
          </button>` : ''}
      </div>`);
  }
  box.innerHTML = parts.length ? parts.join('')
    : '<p class="wb-empty">还没有推荐。先在档案里填写专业，或者用下面的广场搜索赛事。</p>';
}

function outcomeCard(o) {
  const when = o.awarded_on ? o.awarded_on.replace(/-/g, '/') : '时间未填';
  return `
  <article class="wb-honor" data-outcome="${o.id}">
    <div class="wb-honor-medal" aria-hidden="true"><span class="wb-honor-mark">奖</span></div>
    <div class="wb-honor-body">
      <h3>${escapeHtml(o.title)}</h3>
      <p class="wb-honor-meta">${escapeHtml(when)}${o.award_level ? ` · ${escapeHtml(o.award_level)}` : ''}</p>
      <p class="wb-honor-note">${o.kind === 'paper' ? '论文/学术' : '竞赛成果'}</p>
    </div>
    <div class="wb-honor-actions">
      <button type="button" class="btn btn-quiet btn-sm" data-outcome-delete="${o.id}">删除</button>
    </div>
  </article>`;
}

function renderOutcomes(list) {
  outcomeIndex = list;
  const box = $('#outcomeRow');
  if (!box) return;
  $('#outcomeCount').textContent = list.length ? `${list.length} 项` : '无';
  const shown = list.slice(0, 2);
  box.innerHTML = shown.length ? shown.map(outcomeCard).join('')
    : `<article class="wb-honor wb-honor-empty">
        <div class="wb-honor-medal is-empty" aria-hidden="true"><span class="wb-honor-mark">＋</span></div>
        <div class="wb-honor-body"><h3>还没有成果</h3>
        <p class="wb-honor-meta">比赛拿奖、论文录用后可以记在这里</p></div>
      </article>`;
  const old = document.querySelector('[data-outcome-all]');
  if (old) old.remove();
  if (list.length > 2) {
    box.insertAdjacentHTML('afterend',
      `<button type="button" class="wb-block-link" data-outcome-all>查看全部 ${list.length} 项 →</button>`);
  }
}

function projectCard(p) {
  const countdown = p.days_left === null ? '截止日期未公布'
    : p.days_left > 0 ? `剩 ${p.days_left} 天` : p.days_left === 0 ? '今天是截止日' : '已过截止';
  const urgent = p.days_left !== null && p.days_left <= 7 && p.days_left >= 0;
  const pct = Math.round((p.progress || 0) * 100);
  return `
  <article class="wb-plan-card" data-project="${p.id}">
    <header class="wb-plan-head">
      <h3>${escapeHtml(p.title)}</h3>
      <span class="wb-plan-countdown${urgent ? ' is-urgent' : ''}">${escapeHtml(countdown)}</span>
    </header>
    <div class="wb-plan-progress">
      <span class="wb-progress"><span class="wb-progress-fill" style="width:${pct}%"></span></span>
      <span class="wb-progress-text">${p.task_done}/${p.task_total}</span>
    </div>
    <p class="wb-plan-today">${p.today_tasks.length
      ? `今日待办：${escapeHtml(p.today_tasks[0].title)}`
      : (p.status === 'submitted' ? '已提交，等待结果' : '今天没有待办')}</p>
    <button type="button" class="wb-block-link" data-open-project="${p.id}">进入项目空间 →</button>
  </article>`;
}

function renderProjects(list) {
  projectIndex = list;
  const box = $('#projectList');
  if (!box) return;
  $('#projectCount').textContent = list.length ? `${list.length} 个` : '无';
  box.innerHTML = list.length ? list.map(projectCard).join('')
    : '<p class="wb-empty">还没有参与的项目。从上面的推荐里选一个「加入竞赛」，小UP会生成备赛计划。</p>';
}

async function loadUpcoming() {
  const data = await getJson(CT_API.upcoming);
  const items = data?.tasks || [];
  const box = $('#upcomingTasks');
  if (!box) return;
  $('#upcomingCount').textContent = items.length ? `${items.length} 项` : '无';
  if (!items.length) {
    box.innerHTML = '<li class="wb-empty">近 30 天没有待办任务。</li>';
    return;
  }
  box.innerHTML = items.slice(0, 8).map((t) => {
    const due = humanizeDue(t.due_on);
    return `
      <li class="wb-row${due.urgent ? ' is-urgent' : ''}">
        <span class="wb-row-time">${escapeHtml(due.text)}</span>
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(t.title)}</span>
          <span class="wb-row-meta">${escapeHtml(t.project_title || '')}${t.stage ? ` · ${escapeHtml(t.stage)}` : ''}</span>
        </span>
      </li>`;
  }).join('');
}

async function loadContest() {
  contestIndex = [];
  const [catalogData, projects, outcomes] = await Promise.all([
    getJson(CT_API.catalog()),
    getJson(CT_API.projects),
    getJson(CT_API.outcomes),
  ]);
  renderContestBuckets(catalogData);
  renderProjects(projects?.projects || []);
  renderOutcomes(outcomes?.outcomes || []);
  await loadUpcoming();
}

async function searchContests(query) {
  const grid = $('#contestSearchResults');
  const empty = $('#contestSearchEmpty');
  if (!grid) return;
  if (!query.trim()) { grid.innerHTML = ''; empty.hidden = true; return; }
  const data = await getJson(CT_API.catalog(query));
  const results = data?.results || [];
  contestIndex.push(...results);
  grid.innerHTML = results.map(contestCard).join('');
  empty.hidden = results.length > 0;
}

// ------------------------------------------------------------ 竞赛事件

function openJoinDialog(item) {
  joinCandidate = item;
  $('#joinError').hidden = true;
  $('#joinForm').reset();
  $('#joinTargetName').textContent = item.name;
  const hint = $('#jfDeadlineHint');
  if (item.date_precision === 'confirmed' && item.next_date) {
    $('#jfDeadline').value = item.next_date.slice(0, 10);
    hint.textContent = '官网已公布具体日期。';
  } else {
    $('#jfDeadline').value = '';
    hint.textContent = '官网目前未公布确定日期。留空会生成 3 周默认备赛计划，公布后再调整。';
  }
  $('#joinDialog').showModal();
}

function closeJoinDialog() {
  const d = $('#joinDialog');
  if (d.open) d.close();
  joinCandidate = null;
}

$('#joinDialogClose').addEventListener('click', closeJoinDialog);
$('#joinCancel').addEventListener('click', closeJoinDialog);

$('#joinForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!joinCandidate) return;
  const err = $('#joinError');
  err.hidden = true;
  const btn = $('#joinSave');
  btn.disabled = true;
  btn.textContent = '生成中…';
  try {
    const created = await sendJson(CT_API.projects, 'POST', {
      contest_code: joinCandidate.code,
      role: $('#jfRole').value.trim(),
      level: Number($('#jfLevel').value),
      goal: $('#jfGoal').value.trim(),
      deadline: $('#jfDeadline').value || null,
    });
    closeJoinDialog();
    await loadContest();
    if (created?.project_id) openProject(created.project_id);
  } catch (e2) {
    err.textContent = e2.message || '生成失败，请重试。';
    err.hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = '生成备赛计划';
  }
});

// ------------------------------------------------------------ 成果对话框

function openOutcomeDialog() {
  $('#outcomeError').hidden = true;
  $('#outcomeForm').reset();
  const sel = $('#ofProject');
  sel.innerHTML = '<option value="">不关联</option>'
    + projectIndex.map((p) => `<option value="${p.id}">${escapeHtml(p.title)}</option>`).join('');
  $('#outcomeDialog').showModal();
}

function closeOutcomeDialog() {
  const d = $('#outcomeDialog');
  if (d.open) d.close();
}

$('#outcomeDialogClose').addEventListener('click', closeOutcomeDialog);
$('#outcomeCancel').addEventListener('click', closeOutcomeDialog);

$('#outcomeForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  const err = $('#outcomeError');
  err.hidden = true;
  const title = $('#ofTitle').value.trim();
  if (!title) { err.textContent = '成果名称不能为空。'; err.hidden = false; return; }
  const btn = $('#outcomeSave');
  btn.disabled = true;
  btn.textContent = '保存中…';
  try {
    const projectId = $('#ofProject').value;
    await sendJson(CT_API.outcomes, 'POST', {
      title,
      award_level: $('#ofLevel').value,
      awarded_on: $('#ofDate').value || null,
      project_id: projectId ? Number(projectId) : null,
    });
    closeOutcomeDialog();
    await loadContest();
  } catch (e2) {
    err.textContent = e2.message || '保存失败，请重试。';
    err.hidden = false;
  } finally {
    btn.disabled = false;
    btn.textContent = '保存';
  }
});

// ------------------------------------------------------------ 项目工作台

async function openProject(projectId) {
  currentProjectId = projectId;
  $('#wbMainHead').hidden = true;
  document.querySelectorAll('.wb-view').forEach((v) => { v.hidden = true; });
  ['wbAssignmentsPage', 'wbCertPlanPage'].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.hidden = true;
  });
  $('#wbProjectPage').hidden = false;
  document.querySelectorAll('.wb-nav-item').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.view === 'contest');
  });
  await renderProjectPage(projectId);
}

async function renderProjectPage(projectId) {
  const body = $('#pjBody');
  body.innerHTML = '<p class="wb-empty">读取项目…</p>';
  let project;
  try {
    project = await getJson(CT_API.project(projectId));
  } catch (err) {
    body.innerHTML = `<p class="wb-empty">${escapeHtml(err.message)}</p>`;
    return;
  }
  $('#pjTitle').textContent = project.title;
  const deadlineText = project.deadline
    ? `截止 ${project.deadline}${project.deadline_source === 'confirmed' ? '' : '（未核实为官方日期）'}`
    : '截止日期未公布，当前为默认 3 周计划';
  $('#pjSubtitle').textContent = deadlineText;

  const tasks = project.tasks || [];
  const done = tasks.filter((t) => t.done).length;
  const pct = tasks.length ? Math.round((done / tasks.length) * 100) : 0;
  const stages = project.plan || [];

  body.innerHTML = `
    <section class="wb-block">
      <div class="wb-block-head"><h2>项目进度</h2>
        <span class="wb-count">${done}/${tasks.length} 项</span></div>
      <div class="wb-plan-progress">
        <span class="wb-progress"><span class="wb-progress-fill" style="width:${pct}%"></span></span>
        <span class="wb-progress-text">${pct}%</span>
      </div>
      ${project.role ? `<p class="wb-plan-today">参赛方式：${escapeHtml(project.role)}</p>` : ''}
      ${project.goal ? `<p class="wb-plan-today">目标：${escapeHtml(project.goal)}</p>` : ''}
      ${project.official_url ? `<p class="wb-plan-today"><a class="wb-cert-link" href="${escapeHtml(project.official_url)}" target="_blank" rel="noopener noreferrer">赛事官网</a></p>` : ''}
    </section>

    <section class="wb-block">
      <div class="wb-block-head"><h2>备赛任务</h2>
        <span class="wb-count">${tasks.filter((t) => !t.done).length} 项待办</span></div>
      <ul class="wb-list">
        ${tasks.length ? tasks.map(projectTaskRow).join('') : '<li class="wb-empty">还没有任务。</li>'}
      </ul>
      <button type="button" class="btn btn-quiet btn-sm" data-project-add-task style="margin-top:10px">+ 添加任务</button>
    </section>

    <section class="wb-block">
      <div class="wb-block-head"><h2>阶段安排</h2></div>
      <ul class="wb-list">
        ${stages.length ? stages.map((s) => `
          <li class="wb-row">
            <span class="wb-row-time">${escapeHtml(String(s.start || '').slice(5))}–${escapeHtml(String(s.end || '').slice(5))}</span>
            <span class="wb-row-body">
              <span class="wb-row-title">${escapeHtml(s.name || '')}</span>
              <span class="wb-row-meta">${(s.items || []).slice(0, 2).map(escapeHtml).join(' · ')}</span>
            </span>
          </li>`).join('') : '<li class="wb-empty">暂无阶段信息。</li>'}
      </ul>
    </section>

    <section class="wb-block">
      <div class="wb-block-head"><h2>资料</h2>
        <span class="wb-count">${(project.materials || []).length} 份</span></div>
      <ul class="wb-list">
        ${(project.materials || []).length
          ? project.materials.map((m) => `
            <li class="wb-row">
              <span class="wb-row-body">
                <span class="wb-row-title">${escapeHtml(m.title)}</span>
                <span class="wb-row-meta">${escapeHtml(m.kind)}${m.url ? ` · ${escapeHtml(m.url)}` : ''}</span>
              </span>
              <span class="wb-row-actions">
                <button type="button" class="btn btn-quiet btn-sm" data-material-delete="${m.id}">删除</button>
              </span>
            </li>`).join('')
          : '<li class="wb-empty">还没有资料。可以把选题文档、参考链接记在这里。</li>'}
      </ul>
      <div class="wb-detail-actions" style="margin-top:12px">
        <button type="button" class="btn btn-ghost btn-sm" data-project-submit>提交成果并归档</button>
        <button type="button" class="btn btn-quiet btn-sm" data-project-delete>删除项目</button>
      </div>
    </section>`;
}

function projectTaskRow(task) {
  return `
    <li class="wb-row${task.done ? ' is-done' : ''}">
      <label class="wb-check">
        <input type="checkbox" ${task.done ? 'checked' : ''} data-ptask="${task.id}" />
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(task.title)}</span>
          <span class="wb-row-meta">${escapeHtml(task.stage || '')}${task.due_on ? ` · ${escapeHtml(task.due_on)}` : ''}${task.owner_name ? ` · ${escapeHtml(task.owner_name)}` : ''}</span>
        </span>
      </label>
    </li>`;
}

// 竞赛相关的点击与勾选
document.addEventListener('click', async (event) => {
  const joinBtn = event.target.closest('[data-contest-join]');
  if (joinBtn) {
    const item = contestIndex.find((c) => c.code === joinBtn.dataset.contestJoin);
    if (item) openJoinDialog(item);
    return;
  }

  const toggle = event.target.closest('[data-contest-toggle]');
  if (toggle) {
    const key = toggle.dataset.contestToggle;
    const more = document.getElementById(`ctMore-${key}`);
    if (!more) return;
    const willExpand = !contestExpanded.has(key);
    if (willExpand) contestExpanded.add(key); else contestExpanded.delete(key);
    more.classList.toggle('is-expanded', willExpand);
    more.classList.toggle('is-collapsed', !willExpand);
    toggle.setAttribute('aria-expanded', String(willExpand));
    toggle.textContent = willExpand
      ? '收起'
      : `查看更多（${more.querySelectorAll('.wb-cert-card').length}）`;
    return;
  }

  if (event.target.closest('#btnAddOutcome')) { openOutcomeDialog(); return; }

  const openPj = event.target.closest('[data-open-project]');
  if (openPj) { openProject(openPj.dataset.openProject); return; }

  if (event.target.closest('#pjBack')) {
    $('#wbProjectPage').hidden = true;
    switchView('contest');
    return;
  }

  const delOutcome = event.target.closest('[data-outcome-delete]');
  if (delOutcome) {
    if (!confirm('删除这条成果记录？')) return;
    try {
      await sendJson(`${CT_API.outcomes}/${delOutcome.dataset.outcomeDelete}`, 'DELETE');
      await loadContest();
    } catch (err) { showError(err.message); }
    return;
  }

  const allOutcomes = event.target.closest('[data-outcome-all]');
  if (allOutcomes) {
    $('#outcomeRow').innerHTML = outcomeIndex.map(outcomeCard).join('');
    allOutcomes.remove();
    return;
  }

  if (event.target.closest('[data-project-delete]')) {
    if (!confirm('删除这个项目？任务和资料会一起删除，已归档的成果会保留。')) return;
    try {
      await sendJson(CT_API.project(currentProjectId), 'DELETE');
      $('#wbProjectPage').hidden = true;
      switchView('contest');
    } catch (err) { showError(err.message); }
    return;
  }

  if (event.target.closest('[data-project-submit]')) {
    const title = prompt('成果名称（比如：蓝桥杯省赛三等奖）', '');
    if (!title) return;
    try {
      await sendJson(CT_API.outcomes, 'POST', { title, project_id: currentProjectId });
      await renderProjectPage(currentProjectId);
      alert('已归档到成果荣誉榜。');
    } catch (err) { showError(err.message); }
    return;
  }

  if (event.target.closest('[data-project-add-task]')) {
    const title = prompt('任务名称', '');
    if (!title) return;
    try {
      await sendJson(CT_API.tasks, 'POST', { project_id: currentProjectId, title });
      await renderProjectPage(currentProjectId);
    } catch (err) { showError(err.message); }
    return;
  }

  const delMat = event.target.closest('[data-material-delete]');
  if (delMat) {
    try {
      await sendJson(`/api/workbench/contest-materials/${delMat.dataset.materialDelete}`, 'DELETE');
      await renderProjectPage(currentProjectId);
    } catch (err) { showError(err.message); }
  }
});

document.addEventListener('change', async (event) => {
  const box = event.target.closest('[data-ptask]');
  if (!box) return;
  box.disabled = true;
  try {
    await sendJson(CT_API.task(box.dataset.ptask), 'POST', { done: box.checked });
    await renderProjectPage(currentProjectId);
  } catch (err) {
    box.checked = !box.checked;
    box.disabled = false;
    showError(err.message);
  }
});

let contestSearchTimer = null;
document.addEventListener('input', (event) => {
  if (event.target.id !== 'contestSearchInput') return;
  const value = event.target.value;
  clearTimeout(contestSearchTimer);
  contestSearchTimer = setTimeout(() => {
    searchContests(value).catch((e) => showError(e.message));
  }, 260);
});

// ---------------------------------------------------------------- 职业发展

const CAREER_API = {
  roles: (all) => `/api/workbench/career-roles${all ? '?all=1' : ''}`,
  gap: (code) => `/api/workbench/career-gap/${code}`,
  skills: '/api/workbench/career-skills',
};

let careerRest = [];
let careerExpanded = false;
let currentGapRole = '';

function roleCard(role) {
  return `
  <article class="wb-cert-card" data-role="${escapeHtml(role.code)}">
    <div class="wb-cert-top">
      <span class="wb-cert-cat">${escapeHtml(role.family)}</span>
      <span class="wb-cert-diff">匹配 ${role.score}</span>
    </div>
    <h3 class="wb-cert-name">${escapeHtml(role.title)}</h3>
    <p class="wb-cert-reason">${escapeHtml(role.reason)}</p>
    <p class="wb-cert-time">${escapeHtml(role.summary)}</p>
    <dl class="wb-cert-facts">
      <div><dt>核心能力</dt><dd>${(role.skills || []).slice(0, 4).map((s) => escapeHtml(s.name)).join('、')}</dd></div>
    </dl>
    <div class="wb-cert-foot">
      <button type="button" class="wb-cert-link" data-role-gap="${escapeHtml(role.code)}">查看能力差距</button>
      <button type="button" class="btn btn-primary btn-sm" data-role-plan="${escapeHtml(role.code)}">提升计划</button>
    </div>
  </article>`;
}

function renderCareerBoard(data) {
  const box = $('#careerBoard');
  if (!box) return;
  const skills = (data.skills || []);
  const board = [
    { label: '推荐方向', value: (data.now || []).length + (data.rest || []).length, hint: data.major_group_label || '填写专业后更准' },
    { label: '技能自评', value: skills.length, hint: skills.length ? `${skills.filter((s) => s.level >= 3).length} 项达熟练` : '还没填写' },
    { label: '招聘入口', value: (data.boards || []).length, hint: '官方与正规渠道' },
  ];
  box.innerHTML = board.map((b) => `
    <div class="wb-metric">
      <span class="wb-metric-value">${b.value}</span>
      <span class="wb-metric-label">${escapeHtml(b.label)}</span>
      <span class="wb-metric-hint">${escapeHtml(b.hint)}</span>
    </div>`).join('');
}

function renderJobBoards(boards, keyword) {
  const box = $('#jobBoards');
  if (!box) return;
  const kw = (keyword || '').trim();
  const shown = kw ? boards.filter((b) => (b.covers + b.name + b.note).includes(kw)) : boards;
  box.innerHTML = shown.length ? shown.map((b) => `
    <div class="wb-job">
      <div class="wb-job-main">
        <h3>${escapeHtml(b.name)}</h3>
        <p>${escapeHtml(b.covers)}${b.note ? ` · ${escapeHtml(b.note)}` : ''}</p>
        <p class="wb-job-meta">核实于 ${escapeHtml(b.verified_at || '')}</p>
      </div>
      <a class="btn btn-ghost btn-sm" href="${escapeHtml(b.url)}" target="_blank" rel="noopener noreferrer">前往</a>
    </div>`).join('')
    : '<p class="wb-empty">没有匹配的渠道，换个关键词试试。</p>';
}

async function loadCareer() {
  const [data, skillData] = await Promise.all([
    getJson(CAREER_API.roles(false)),
    getJson(CAREER_API.skills),
  ]);
  data.skills = skillData?.skills || [];
  careerRest = data.rest || [];
  const hint = $('#careerHint');
  if (hint) hint.textContent = data.major_group_label || '填写专业后更准确';
  const now = $('#careerRoles');
  if (now) now.innerHTML = (data.now || []).length ? (data.now || []).map(roleCard).join('')
    : '<p class="wb-empty">还没有推荐。先在档案里填写专业和职业目标。</p>';
  const restBox = $('#careerRolesRest');
  if (restBox) restBox.innerHTML = careerRest.map(roleCard).join('');
  const toggle = $('#careerToggle');
  if (toggle) {
    toggle.hidden = careerRest.length === 0;
    toggle.textContent = careerExpanded ? '收起' : `查看更多（${careerRest.length}）`;
  }
  renderCareerBoard(data);
  renderJobBoards(data.boards || [], '');
}

async function showSkillGap(roleCode) {
  currentGapRole = roleCode;
  const body = $('#gapBody');
  body.innerHTML = '<p class="wb-empty">分析中…</p>';
  let data;
  try {
    data = await getJson(CAREER_API.gap(roleCode));
  } catch (err) {
    body.innerHTML = `<p class="wb-empty">${escapeHtml(err.message)}</p>`;
    return;
  }
  $('#gapHint').textContent = data.role.title;
  body.innerHTML = `
    <ul class="wb-list">
      ${data.rows.map((r) => `
        <li class="wb-row${r.gap > 1 ? ' is-urgent' : ''}">
          <span class="wb-row-time">${escapeHtml(r.level)}</span>
          <span class="wb-row-body">
            <span class="wb-row-title">${escapeHtml(r.name)}</span>
            <span class="wb-row-meta">当前 ${r.current} / 目标 ${r.target}</span>
          </span>
          <span class="wb-progress" role="img" aria-label="达成 ${Math.round((r.current / Math.max(1, r.target)) * 100)}%">
            <span class="wb-progress-fill" style="width:${Math.min(100, Math.round((r.current / Math.max(1, r.target)) * 100))}%"></span>
          </span>
        </li>`).join('')}
    </ul>
    <p class="wb-plan-today" style="margin-top:12px">
      ${data.focus.length ? `最该补的三项：${data.focus.map(escapeHtml).join('、')}` : '核心能力已基本达标。'}
    </p>`;
}

// 技能自评（简单循环输入，避免新增一个复杂表单）
async function editSkills() {
  const name = prompt('技能名称（比如：SQL / 沟通协调 / 会计准则）', '');
  if (!name) return;
  const levelRaw = prompt(`「${name}」当前水平（0-5，0=完全不会，5=熟练）`, '2');
  if (levelRaw === null) return;
  const level = Number(levelRaw);
  if (Number.isNaN(level) || level < 0 || level > 5) { alert('等级需要是 0-5 的数字'); return; }
  try {
    await sendJson(CAREER_API.skills, 'POST', { name, level });
    await loadCareer();
    if (currentGapRole) await showSkillGap(currentGapRole);
  } catch (err) { showError(err.message); }
}

document.addEventListener('click', async (event) => {
  const gapBtn = event.target.closest('[data-role-gap]');
  if (gapBtn) { showSkillGap(gapBtn.dataset.roleGap); return; }

  const planBtn = event.target.closest('[data-role-plan]');
  if (planBtn) {
    const code = planBtn.dataset.rolePlan;
    const all = [...document.querySelectorAll('[data-role]')]
      .map((el) => el.dataset.role);
    const title = document.querySelector(`[data-role="${code}"] .wb-cert-name`)?.textContent || code;
    const goal = prompt(`为「${title}」设一个目标（会出现在个人成长的目标里）`, '补齐核心能力');
    if (goal === null) return;
    try {
      await sendJson('/api/workbench/goals', 'POST', { title: `${title}：${goal}`, scope: 'growth' });
      await showSkillGap(code);
      alert('目标已创建，可在「个人成长」里查看。');
    } catch (err) { showError(err.message); }
    return;
  }

  if (event.target.closest('#careerToggle')) {
    careerExpanded = !careerExpanded;
    const more = $('#careerMore');
    more.classList.toggle('is-expanded', careerExpanded);
    more.classList.toggle('is-collapsed', !careerExpanded);
    $('#careerToggle').textContent = careerExpanded
      ? '收起' : `查看更多（${careerRest.length}）`;
    return;
  }

  if (event.target.closest('#btnEditSkills')) { editSkills(); return; }
});

let careerSearchTimer = null;
document.addEventListener('input', (event) => {
  if (event.target.id !== 'jobSearchInput') return;
  const kw = event.target.value;
  clearTimeout(careerSearchTimer);
  careerSearchTimer = setTimeout(async () => {
    try {
      const data = await getJson(CAREER_API.roles(false));
      renderJobBoards(data.boards || [], kw);
    } catch (err) { showError(err.message); }
  }, 200);
});

// ---------------------------------------------------------------- 个人成长

const GROWTH_API = {
  board: '/api/workbench/growth',
  review: '/api/workbench/growth/review',
  habits: '/api/workbench/habits',
  habit: (id) => `/api/workbench/habits/${id}`,
  diaries: '/api/workbench/diaries',
  diary: (id) => `/api/workbench/diaries/${id}`,
};

function renderGrowthMetrics(data) {
  const box = $('#growthMetrics');
  if (!box) return;
  $('#growthWeek').textContent = `本周（${data.week_start} 起）`;
  const habits = data.habits || {};
  const metrics = [
    { label: '学习时长', value: `${data.study_minutes_week || 0} 分钟`, hint: '来自已完成的考证任务' },
    { label: '目标完成率', value: `${Math.round((data.goals?.avg_ratio || 0) * 100)}%`, hint: `${data.goals?.done || 0}/${data.goals?.total || 0} 个已达成` },
    { label: '习惯打卡', value: `${habits.checked_week || 0}/${habits.target_week || 0}`, hint: `最长连续 ${habits.best_streak || 0} 天` },
    { label: '本周日记', value: `${data.diaries_week || 0} 篇`, hint: '仅自己可见' },
  ];
  box.innerHTML = metrics.map((m) => `
    <div class="wb-metric">
      <span class="wb-metric-value">${escapeHtml(m.value)}</span>
      <span class="wb-metric-label">${escapeHtml(m.label)}</span>
      <span class="wb-metric-hint">${escapeHtml(m.hint)}</span>
    </div>`).join('');
}

function renderHabits(items) {
  const box = $('#habitList');
  if (!box) return;
  $('#habitCount').textContent = items.length ? `${items.length} 个` : '无';
  box.innerHTML = items.length ? items.map((h) => `
    <li class="wb-row">
      <label class="wb-check">
        <input type="checkbox" ${h.checked_today ? 'checked' : ''} data-habit="${h.id}" />
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(h.name)}</span>
          <span class="wb-row-meta">本周 ${h.week_count}/${h.target_per_week} · 连续 ${h.streak} 天</span>
        </span>
      </label>
      <span class="wb-row-actions">
        <button type="button" class="btn btn-quiet btn-sm" data-habit-delete="${h.id}">删除</button>
      </span>
    </li>`).join('')
    : '<li class="wb-empty">还没有习惯。点「+ 新习惯」开始，比如「每天背 20 个单词」。</li>';
}

function renderDiaries(items) {
  const box = $('#diaryList');
  if (!box) return;
  const clearBtn = $('#btnClearDiaries');
  if (clearBtn) clearBtn.hidden = items.length === 0;
  box.innerHTML = items.length ? items.slice(0, 6).map((d) => `
    <li class="wb-row">
      <span class="wb-row-time">${escapeHtml(d.date.slice(5))}</span>
      <span class="wb-row-body">
        <span class="wb-row-title">${escapeHtml(d.learned || '（没写收获）')}</span>
        <span class="wb-row-meta">${d.mood ? escapeHtml(d.mood) : ''}${d.problem ? `${d.mood ? ' · ' : ''}卡点：${escapeHtml(d.problem)}` : ''}</span>
      </span>
      <span class="wb-row-actions">
        <button type="button" class="btn btn-quiet btn-sm" data-diary-delete="${d.id}">删除</button>
      </span>
    </li>`).join('')
    : '<li class="wb-empty">还没有日记。写下今天的一点收获，下周复盘时很有用。</li>';
}

function renderGrowthReview(review) {
  const box = $('#growthReview');
  if (!box) return;
  if (!review) {
    box.innerHTML = '<p class="wb-empty">还没有生成过复盘。点右上角「生成本周复盘」。</p>';
    return;
  }
  const c = review.content || {};
  const list = (title, arr) => (arr && arr.length
    ? `<div class="wb-review-part"><h4>${title}</h4><ul>${arr.map((x) => `<li>${escapeHtml(x)}</li>`).join('')}</ul></div>`
    : '');
  box.innerHTML = `
    <p class="wb-plan-today">${escapeHtml(c.summary || '')}</p>
    ${list('做得好的', c.wins)}
    ${list('需要留意', c.issues)}
    ${list('下周可以先做', c.next_steps)}
    <p class="wb-hint">${c.generated_by === 'fallback' ? '本次由规则生成（模型暂不可用）' : '由 AI 依据真实数据生成'}</p>`;
}

function renderTimeline(items) {
  const box = $('#growthTimeline');
  if (!box) return;
  box.innerHTML = items.length ? items.map((i) => `
    <li class="wb-row">
      <span class="wb-row-time">${escapeHtml(String(i.on || '').slice(0, 7))}</span>
      <span class="wb-row-body">
        <span class="wb-row-title">${escapeHtml(i.title)}</span>
        <span class="wb-row-meta">${escapeHtml(i.kind)}${i.detail ? ` · ${escapeHtml(i.detail)}` : ''}</span>
      </span>
    </li>`).join('')
    : '<li class="wb-empty">还没有记录。拿到证书、比赛获奖、项目结题后会自动出现在这里。</li>';
}

// ---------------------------------------------------------------- 数据加载

// The workbench is a different document from the chat page, so it must mint its
// own session cookie before the first read. Without this every request 401s.
let sessionPromise = null;

function ensureSession(force = false) {
  if (sessionPromise && !force) return sessionPromise;
  sessionPromise = fetch('/api/session', { method: 'POST', credentials: 'same-origin' })
    .then((res) => {
      if (!res.ok) throw new Error('无法建立会话，请确认服务已启动。');
      return res.json();
    })
    .catch((err) => {
      sessionPromise = null;
      throw err;
    });
  return sessionPromise;
}


async function sendJson(url, method, body) {
  await ensureSession();
  const res = await fetch(url, {
    method,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401) throw new Error('会话已失效，请刷新页面。');
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error((detail && detail.message) || `请求失败（${res.status}）`);
  }
  return data;
}

async function getJson(url, retry = true) {
  await ensureSession();
  const res = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } });
  if (res.status === 401) {
    // The cookie can expire while the tab stays open; re-mint once, then give up.
    if (retry) {
      sessionPromise = null;
      await ensureSession(true);
      return getJson(url, false);
    }
    throw new Error('会话已失效，请刷新页面。');
  }
  if (!res.ok) throw new Error(`请求失败（${res.status}）`);
  return res.json();
}

function showError(message) {
  const box = $('#wbError');
  box.textContent = message;
  box.hidden = !message;
}

function progressRow(goal) {
  const ratio = Math.max(0, Math.min(1, Number(goal.ratio) || 0));
  const pct = Math.round(ratio * 100);
  const value = `${goal.current_value ?? 0} / ${goal.target_value ?? 0}${goal.unit ? escapeHtml(goal.unit) : ''}`;
  return `
    <li class="wb-row">
      <span class="wb-row-body">
        <span class="wb-row-title">${escapeHtml(goal.title)}</span>
        <span class="wb-row-meta">${escapeHtml(goal.metric || '')}</span>
      </span>
      <span class="wb-progress" role="img" aria-label="完成 ${pct}%">
        <span class="wb-progress-fill" style="width:${pct}%"></span>
      </span>
      <span class="wb-progress-text">${escapeHtml(value)}</span>
    </li>`;
}

function renderGoals(listEl, items, emptyText) {
  if (!listEl) return;
  listEl.innerHTML = items.length ? items.map(progressRow).join('') : emptyRow(emptyText);
}

async function loadGrowth() {
  const data = await getJson(GROWTH_API.board);
  renderGrowthMetrics(data);
  renderHabits(data.habits?.items || []);
  renderDiaries(data.diaries || []);
  renderGrowthReview(data.review);
  renderTimeline(data.recent || []);
  const goals = await getJson(API.goals());
  const items = goals?.goals || [];
  const counter = $('#goalCount2');
  if (counter) counter.textContent = items.length ? `${items.length} 个` : '无';
  renderGoals($('#goalList2'), items, '还没有目标。可以在职业发展里生成能力提升目标。');
}

// ---------------------------------------------------------------- 课表与课程

const TT_API = {
  week: (weekNo) => `/api/workbench/timetable${weekNo ? `?week_no=${weekNo}` : ''}`,
  next: (tz) => `/api/workbench/timetable/next?tz_offset_minutes=${tz}`,
  courses: '/api/workbench/courses',
  sessions: '/api/workbench/sessions',
};

let courseIndex = [];

function minutesOf(hhmm) {
  const [h, m] = String(hhmm || '00:00').split(':').map(Number);
  return (h || 0) * 60 + (m || 0);
}

function shiftLabel(daysAhead) {
  if (daysAhead === 0) return '今天';
  if (daysAhead === 1) return '明天';
  return `${daysAhead} 天后`;
}

async function loadNextClass() {
  const box = $('#courseNext');
  if (!box) return;
  try {
    const data = await getJson(TT_API.next(tzOffset()));
    const next = data?.next;
    if (!next || !next.course_name) { box.hidden = true; return; }
    $('#courseNextName').textContent = next.course_name || '';
    const bits = [shiftLabel(next.days_ahead), `${next.start_time}–${next.end_time}`];
    if (next.location || next.classroom) bits.push(next.location || next.classroom);
    $('#courseNextMeta').textContent = bits.join(' · ');
    box.hidden = false;
  } catch { box.hidden = true; }
}

function renderTimetable(view) {
  const grid = $('#timetableGrid');
  if (!grid) return;
  const days = view?.days || [];
  const conflicts = new Set((view?.conflicts || []).flat());
  if (!days.length || !view.total_sessions) {
    grid.innerHTML = '<p class="wb-empty">还没有课程安排。点右上角「+ 添加课程」，或者在对话里说「帮我加一门高等数学，周二上午十点」。</p>';
    const hint = $('#ttConflictHint');
    if (hint) hint.textContent = '';
    return;
  }
  const starts = [...new Set(days.flatMap((d) => d.sessions.map((s) => s.start_time)))].sort();
  const rows = starts.slice(0, 12);
  const head = days.map((d) => `<div class="wb-tt-head">${escapeHtml(d.label)}</div>`).join('');
  const body = rows.map((time) => {
    const cells = days.map((day) => {
      const hit = day.sessions.filter((s) => s.start_time === time);
      if (!hit.length) return '<div class="wb-tt-cell"></div>';
      return hit.map((s) => {
        const clash = conflicts.has(s.id) ? ' is-conflict' : '';
        const tip = `${s.course_name} ${s.start_time}–${s.end_time}${s.location ? ' · ' + s.location : ''}`;
        return `<button type="button" class="wb-tt-slot${clash}" data-course="${s.course_id}"
                  data-session="${s.id}" title="${escapeHtml(tip)}">
                  <span class="wb-tt-name">${escapeHtml(s.course_name)}</span>
                  <span class="wb-tt-meta">${escapeHtml(s.start_time)}–${escapeHtml(s.end_time)}</span>
                  ${s.location ? `<span class="wb-tt-meta">${escapeHtml(s.location)}</span>` : ''}
                </button>`;
      }).join('');
    }).join('');
    return `<div class="wb-tt-time">${escapeHtml(time)}</div>${cells}`;
  }).join('');
  grid.innerHTML = `<div class="wb-tt-grid"><div class="wb-tt-corner"></div>${head}${body}</div>`;
  const count = (view.conflicts || []).length;
  const hint = $('#ttConflictHint');
  if (hint) hint.textContent = count ? `⚠️ ${count} 处时间冲突` : '';
}

function renderCourseCards(data) {
  const items = data?.courses || [];
  courseIndex = items;
  const counter = $('#courseCount');
  if (counter) counter.textContent = items.length ? `${items.length} 门` : '无';
  const box = $('#courseCards');
  if (!box) return;
  if (!items.length) {
    box.innerHTML = '<p class="wb-empty">还没有课程。添加课程后，每门课会有独立空间，放资料、笔记和答疑。</p>';
    return;
  }
  box.innerHTML = items.map((c) => `
    <article class="wb-course-card" data-course="${c.id}">
      <header class="wb-course-head">
        <h3>${escapeHtml(c.name)}</h3>
        <div class="wb-course-actions">
          <button type="button" class="btn btn-quiet btn-sm" data-course-edit="${c.id}">编辑</button>
          <button type="button" class="btn btn-quiet btn-sm" data-course-delete="${c.id}">删除</button>
        </div>
      </header>
      <p class="wb-course-meta">${escapeHtml(
        [c.teacher, c.classroom, c.semester, c.archived ? '已归档' : ''].filter(Boolean).join(' · ')
        || '暂无更多信息')}</p>
      <p class="wb-course-note">课程资料、笔记和答疑在下一步接入。</p>
    </article>`).join('');
}

function normalizeWeeks(raw) {
  const text = String(raw || '').trim();
  if (!text) return '';
  const out = new Set();
  for (const part of text.split(',')) {
    const chunk = part.trim();
    const range = chunk.match(/^(\d+)\s*[-–]\s*(\d+)$/);
    if (range) {
      const [from, to] = [Number(range[1]), Number(range[2])];
      for (let w = Math.min(from, to); w <= Math.max(from, to); w += 1) out.add(w);
    } else if (/^\d+$/.test(chunk)) {
      out.add(Number(chunk));
    }
  }
  return [...out].sort((a, b) => a - b).join(',');
}

const courseDialog = $('#courseDialog');
let editingCourseId = null;

function openCourseDialog(course) {
  editingCourseId = course ? course.id : null;
  $('#courseDialogTitle').textContent = course ? '编辑课程' : '添加课程';
  $('#courseForm').reset();
  $('#courseError').hidden = true;
  if (course) {
    $('#cfName').value = course.name || '';
    $('#cfTeacher').value = course.teacher || '';
    $('#cfRoom').value = course.classroom || '';
  }
  courseDialog.showModal();
  $('#cfName').focus();
}

function closeCourseDialog() {
  if (courseDialog && courseDialog.open) courseDialog.close();
  editingCourseId = null;
}

function showDialogError(message) {
  const box = $('#courseError');
  if (!box) return;
  box.textContent = message;
  box.hidden = !message;
}

if (courseDialog) {
  $('#courseDialogClose').addEventListener('click', closeCourseDialog);
  $('#courseCancel').addEventListener('click', closeCourseDialog);

  $('#courseForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    showDialogError('');
    const name = $('#cfName').value.trim();
    if (!name) { showDialogError('课程名称不能为空。'); return; }
    const payload = {
      name,
      teacher: $('#cfTeacher').value.trim(),
      classroom: $('#cfRoom').value.trim(),
      semester: '',
      credits: 0,
    };
    const saveBtn = $('#courseSave');
    saveBtn.disabled = true;
    saveBtn.textContent = '保存中…';
    try {
      let courseId = editingCourseId;
      if (editingCourseId) {
        await sendJson(`${TT_API.courses}/${editingCourseId}`, 'PATCH', payload);
      } else {
        const created = await sendJson(TT_API.courses, 'POST', payload);
        courseId = created?.course?.id;
      }
      const slot = {
        course_id: courseId,
        weekday: Number($('#cfWeekday').value),
        start_time: $('#cfStart').value,
        end_time: $('#cfEnd').value,
        location: $('#cfRoom').value.trim(),
        weeks_mask: normalizeWeeks($('#cfWeeks').value),
      };
      if (!editingCourseId && slot.start_time && slot.end_time) {
        if (minutesOf(slot.end_time) <= minutesOf(slot.start_time)) {
          showDialogError('下课时间需要晚于上课时间。');
          saveBtn.disabled = false;
          saveBtn.textContent = '保存';
          return;
        }
        const result = await sendJson(TT_API.sessions, 'POST', slot);
        if (result && result.ok === false && result.code === 'conflict') {
          const names = (result.conflicts || []).map((c) => `${c.course_name} ${c.start_time}–${c.end_time}`);
          if (!confirm(`这个时段和已有的课冲突：\n${names.join('\n')}\n\n仍然要添加吗？`)) {
            saveBtn.disabled = false;
            saveBtn.textContent = '保存';
            return;
          }
          await sendJson(TT_API.sessions, 'POST', { ...slot, force: true });
        }
      }
      closeCourseDialog();
      await loadCourseView();
    } catch (err) {
      showDialogError(err.message || '保存失败，请重试。');
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = '保存';
    }
  });
}

document.addEventListener('click', async (event) => {
  const addBtn = event.target.closest('#btnAddCourse');
  if (addBtn) { openCourseDialog(null); return; }

  const editBtn = event.target.closest('[data-course-edit]');
  if (editBtn) {
    const course = courseIndex.find((c) => String(c.id) === editBtn.dataset.courseEdit);
    if (course) openCourseDialog(course);
    return;
  }

  const delBtn = event.target.closest('[data-course-delete]');
  if (delBtn) {
    const course = courseIndex.find((c) => String(c.id) === delBtn.dataset.courseDelete);
    if (!course) return;
    if (!confirm(`删除「${course.name}」？相关的上课时段会一起删除，作业会保留但不再关联课程。`)) return;
    delBtn.disabled = true;
    try {
      await sendJson(`${TT_API.courses}/${course.id}`, 'DELETE');
      await loadCourseView();
    } catch (err) {
      showError(err.message);
      delBtn.disabled = false;
    }
  }
});

// ---------------------------------------------------------------- 课表导入

let importPreviewRows = [];

const importDialog = $('#importDialog');

async function openImportDialog() {
  if (!importDialog) return;
  $('#importError').hidden = true;
  $('#importPreview').hidden = true;
  $('#importApply').disabled = true;
  importPreviewRows = [];
  importDialog.showModal();
  // 首次打开时把 JSON 模板拉下来，方便用户照着改
  const help = $('#importJsonHelp');
  if (help && help.dataset.loaded !== '1') {
    try {
      const tpl = await getJson('/api/workbench/timetable/template');
      help.textContent = JSON.stringify(tpl.example, null, 2);
      help.dataset.loaded = '1';
    } catch {
      help.textContent = '格式说明读取失败，可以直接上传 Excel。';
    }
  }
}

function closeImportDialog() {
  if (importDialog && importDialog.open) importDialog.close();
  importPreviewRows = [];
}

function switchImportTab(tab) {
  document.querySelectorAll('[data-import-tab]').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.importTab === tab);
  });
  ['file', 'shot', 'jw'].forEach((key) => {
    const panel = document.getElementById(`import${key.charAt(0).toUpperCase()}${key.slice(1)}Panel`);
    if (panel) panel.hidden = key !== tab;
  });
}

function importStatusLabel(row) {
  if (row.status === 'duplicate') return '重复';
  if (row.status === 'conflict') return '冲突';
  if (row.status === 'incomplete') return '缺信息';
  return '正常';
}

function renderImportPreview(data) {
  const rows = data.rows || [];
  importPreviewRows = rows;
  const s = data.summary || {};
  $('#importSummary').innerHTML = `
    共识别 <strong>${s.total || 0}</strong> 条
    · 正常 ${(s.total || 0) - (s.duplicate || 0) - (s.conflict || 0) - (s.incomplete || 0)}
    · 重复 ${s.duplicate || 0} · 冲突 ${s.conflict || 0} · 缺信息 ${s.incomplete || 0}`;

  const head = `<thead><tr>
    <th>课程</th><th>星期</th><th>时间</th><th>教室</th><th>周次</th><th>状态</th>
  </tr></thead>`;
  const body = rows.map((r) => `
    <tr data-import-row>
      <td><input class="wb-import-input" data-field="name" value="${escapeHtml(r.name || '')}" /></td>
      <td>
        <select class="wb-import-input" data-field="weekday">
          ${[1,2,3,4,5,6,7].map((d) =>
            `<option value="${d}"${r.weekday === d ? ' selected' : ''}>周${'一二三四五六日'[d-1]}</option>`).join('')}
        </select>
      </td>
      <td><input class="wb-import-input" type="time" data-field="start_time" value="${escapeHtml(r.start_time || '')}" />
          <input class="wb-import-input" type="time" data-field="end_time" value="${escapeHtml(r.end_time || '')}" /></td>
      <td><input class="wb-import-input" data-field="classroom" value="${escapeHtml(r.classroom || '')}" /></td>
      <td><input class="wb-import-input" data-field="weeks" value="${escapeHtml(r.week_spec || (r.weeks || []).join(',') || '')}" placeholder="留空=每周" /></td>
      <td class="wb-import-status is-${r.status}">
        ${escapeHtml(importStatusLabel(r))}
        ${(r.issues || []).length ? `<span class="wb-import-issue">${escapeHtml(r.issues[0])}</span>` : ''}
      </td>
    </tr>`).join('');

  $('#importTable').innerHTML = head + `<tbody>${body}</tbody>`;
  $('#importPreview').hidden = rows.length === 0;
  $('#importApply').disabled = rows.length === 0;
  if (data.warnings && data.warnings.length) {
    const err = $('#importError');
    err.textContent = data.warnings.join('；');
    err.hidden = false;
  }
}

async function uploadForPreview(file, endpoint) {
  const err = $('#importError');
  err.hidden = true;
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(endpoint, { method: 'POST', credentials: 'same-origin', body: form });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error((detail.detail && detail.detail.message) || `上传失败（${res.status}）`);
  }
  return res.json();
}

function collectImportRows() {
  // 用户在预览里改过输入框，提交时以页面上的值为准。
  return importPreviewRows.map((row, index) => {
    const tr = document.querySelectorAll('[data-import-row]')[index];
    if (!tr) return row;
    const get = (field) => {
      const el = tr.querySelector(`[data-field="${field}"]`);
      return el ? el.value.trim() : '';
    };
    const weeks = get('weeks');
    return {
      ...row,
      name: get('name'),
      weekday: Number(get('weekday')) || 0,
      start_time: get('start_time'),
      end_time: get('end_time'),
      classroom: get('classroom'),
      week_spec: weeks,
      weeks: weeks ? weeks : [],
    };
  });
}

document.addEventListener('click', async (event) => {
  if (event.target.closest('#btnImportTimetable')) { openImportDialog(); return; }
  if (event.target.closest('#importClose') || event.target.closest('#importCancel')) {
    closeImportDialog();
    return;
  }

  const tab = event.target.closest('[data-import-tab]');
  if (tab) { switchImportTab(tab.dataset.importTab); return; }

  if (event.target.closest('#importApply')) {
    const btn = $('#importApply');
    const mode = document.querySelector('input[name="importMode"]:checked')?.value || 'merge';
    const rows = collectImportRows();
    const err = $('#importError');
    err.hidden = true;
    btn.disabled = true;
    btn.textContent = '导入中…';
    try {
      const result = await sendJson('/api/workbench/timetable/import/apply', 'POST', { mode, rows });
      closeImportDialog();
      await loadCourseView();
      const bits = [`导入 ${result.created} 条`];
      if (result.skipped) bits.push(`跳过重复 ${result.skipped} 条`);
      if (result.errors && result.errors.length) bits.push(`${result.errors.length} 条失败`);
      alert(bits.join('，') + '。');
    } catch (e2) {
      err.textContent = e2.message || '导入失败，请重试。';
      err.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = '确认导入';
    }
  }
});

document.addEventListener('change', async (event) => {
  if (event.target.id === 'importFileInput') {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const data = await uploadForPreview(file, '/api/workbench/timetable/import/preview');
      renderImportPreview(data);
    } catch (err) {
      const box = $('#importError');
      box.textContent = err.message;
      box.hidden = false;
    }
  }
  if (event.target.id === 'importShotInput') {
    const file = event.target.files?.[0];
    if (!file) return;
    const box = $('#importError');
    box.textContent = '截图识别还在接入中。现在可以先用教务系统导出的 Excel，或手动添加课程。';
    box.hidden = false;
  }
});

async function loadCourseView() {
  const [board, courses, timetable] = await Promise.all([
    getJson(API.today(tzOffset())),
    getJson(API.courses()),
    getJson(TT_API.week(null)),
  ]);
  todayBoard = board;
  renderCourseToday(board);
  renderTimetable(timetable);
  renderCourseCards(courses);
  updateSubtitle(board);
  if (typeof loadAssignments === 'function') await loadAssignments();
  loadNextClass();
}

// ---------------------------------------------------------------- 作业管理

const ASG_API = {
  list: (status) => `/api/workbench/assignments${status ? `?status=${status}` : ''}`,
  create: '/api/workbench/assignments',
  item: (id) => `/api/workbench/assignments/${id}`,
};

let assignmentFilter = 'open';
let assignmentIndex = [];

function localDateValue(date) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function assignmentMeta(item) {
  const due = humanizeDue(item.due_at);
  const late = due.overdue && item.status !== 'done';
  const course = courseIndex.find((c) => c.id === item.course_id);
  return { due, late, urgent: due.urgent || late,
           courseName: course ? course.name : '',
           dueText: item.due_at ? formatDayTime(item.due_at) : '无截止时间' };
}

function filterAssignments(items, filter) {
  if (filter === 'open') return items.filter((a) => a.status === 'todo' || a.status === 'doing');
  if (filter === 'overdue') return items.filter((a) => a.status === 'missed'
    || ((a.status === 'todo' || a.status === 'doing') && a.due_at && new Date(a.due_at) < new Date()));
  if (filter === 'done') return items.filter((a) => a.status === 'done');
  return items;
}

function sortByDue(items) {
  return items.slice().sort((a, b) => {
    const at = a.due_at ? new Date(a.due_at).getTime() : Infinity;
    const bt = b.due_at ? new Date(b.due_at).getTime() : Infinity;
    return at - bt;
  });
}

function renderAssignmentOverview(items) {
  const open = sortByDue(filterAssignments(items, 'open'));
  const box = $('#asgOverview');
  if (!box) return;
  const counter = $('#asgOverviewCount');
  if (counter) counter.textContent = open.length ? `${open.length} 项` : '无';
  if (!open.length) {
    box.innerHTML = '<li class="wb-empty">没有待完成的作业。</li>';
    return;
  }
  box.innerHTML = open.slice(0, 3).map((item) => {
    const meta = assignmentMeta(item);
    return `
      <li class="wb-row${meta.urgent ? ' is-urgent' : ''}">
        <span class="wb-row-time">${escapeHtml(meta.due.text)}</span>
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(item.title)}</span>
          <span class="wb-row-meta">${escapeHtml([meta.courseName, meta.dueText].filter(Boolean).join(' · '))}</span>
        </span>
      </li>`;
  }).join('');
}

function renderAssignments(items) {
  assignmentIndex = items;
  renderAssignmentOverview(items);
  const list = $('#assignmentList');
  if (!list) return;
  const shown = sortByDue(filterAssignments(items, assignmentFilter));
  const subtitle = $('#asgSubtitle');
  if (subtitle) subtitle.textContent = `${shown.length} 项 · 按截止时间排序`;
  if (!shown.length) {
    const label = { open: '没有未完成的作业。', overdue: '没有逾期作业，保持住。',
      done: '还没有完成的作业。', all: '还没有作业记录。' }[assignmentFilter];
    list.innerHTML = `<li class="wb-empty">${escapeHtml(label)} 点「+ 添加作业」，或者直接和小UP说「今天审计学留了作业，截止到后天下午四点」。</li>`;
    return;
  }
  list.innerHTML = shown.map((item) => {
    const meta = assignmentMeta(item);
    return `
      <li class="wb-row wb-row-clickable${meta.urgent ? ' is-urgent' : ''}"
          data-asg-open="${item.id}" tabindex="0" role="button">
        <span class="wb-row-time">${escapeHtml(meta.due.text)}</span>
        <span class="wb-row-body">
          <span class="wb-row-title">${escapeHtml(item.title)}</span>
          <span class="wb-row-meta">${escapeHtml([meta.courseName, meta.dueText].filter(Boolean).join(' · '))}</span>
        </span>
        ${statusTag(item.status)}
      </li>`;
  }).join('');
}

async function loadAssignments() {
  const data = await getJson(ASG_API.list(''));
  renderAssignments(data?.assignments || []);
}

// ------------------------------------------------------------ 作业详情侧栏

let detailAssignmentId = null;

function openAssignmentDetail(id) {
  const item = assignmentIndex.find((a) => String(a.id) === String(id));
  if (!item) return;
  detailAssignmentId = item.id;
  const meta = assignmentMeta(item);
  $('#asgDrawerTitle').textContent = item.title;
  $('#asgDrawerBody').innerHTML = `
    <dl class="wb-detail-list">
      <div><dt>所属课程</dt><dd>${
        meta.courseName
          ? escapeHtml(meta.courseName)
          : '<span class="wb-unlinked">未关联</span>'
      }</dd></div>
      <div><dt>截止时间</dt><dd>${escapeHtml(meta.dueText)}</dd></div>
      <div><dt>状态</dt><dd>${statusTag(item.status)}</dd></div>
      ${item.description ? `<div><dt>备注</dt><dd>${escapeHtml(item.description)}</dd></div>` : ''}
    </dl>
    <div class="wb-detail-actions">
      <button type="button" class="btn btn-primary btn-sm" data-asg-status="${item.id}"
              data-status="${item.status === 'done' ? 'todo' : 'done'}">
        ${item.status === 'done' ? '撤销完成' : '标记完成'}
      </button>
      <button type="button" class="btn btn-ghost btn-sm" data-asg-edit="${item.id}">编辑</button>
      ${meta.courseName ? '' : `<button type="button" class="btn btn-gray btn-sm" data-asg-edit="${item.id}">补关联课程</button>`}
      <button type="button" class="btn btn-quiet btn-sm" data-asg-ask="${item.id}">问小UP</button>
      <button type="button" class="btn btn-quiet btn-sm" data-asg-delete="${item.id}">删除</button>
    </div>`;
  const drawer = $('#asgDrawer');
  const scrim = $('#asgScrim');
  drawer.hidden = false;
  scrim.hidden = false;
  requestAnimationFrame(() => {
    drawer.classList.add('is-open');
    scrim.classList.add('is-open');
  });
  drawer.setAttribute('aria-hidden', 'false');
}

function closeAssignmentDetail() {
  const drawer = $('#asgDrawer');
  const scrim = $('#asgScrim');
  if (!drawer) return;
  drawer.classList.remove('is-open');
  scrim.classList.remove('is-open');
  drawer.setAttribute('aria-hidden', 'true');
  setTimeout(() => { drawer.hidden = true; scrim.hidden = true; }, 200);
  detailAssignmentId = null;
}

// ------------------------------------------------------------ 作业对话框

const asgDialog = $('#asgDialog');
let editingAssignmentId = null;

function fillCourseOptions(selected) {
  const select = $('#afCourse');
  if (!select) return;
  select.innerHTML = '<option value="">不关联课程</option>'
    + courseIndex.map((c) => `<option value="${c.id}"${String(selected) === String(c.id) ? ' selected' : ''}>${escapeHtml(c.name)}</option>`).join('');
}

function openAssignmentDialog(item) {
  editingAssignmentId = item ? item.id : null;
  $('#asgDialogTitle').textContent = item ? '编辑作业' : '添加作业';
  $('#asgError').hidden = true;
  $('#asgForm').reset();
  fillCourseOptions(item ? item.course_id : '');
  if (item) {
    $('#afTitle').value = item.title || '';
    if (item.due_at) {
      const d = new Date(item.due_at);
      $('#afDue').value = localDateValue(d);
      $('#afTime').value = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
    }
    $('#afStatus').value = item.status || 'todo';
    $('#afStatusField').hidden = false;
  } else {
    const soon = new Date();
    soon.setDate(soon.getDate() + 1);
    $('#afDue').value = localDateValue(soon);
    $('#afTime').value = '23:59';
    $('#afStatusField').hidden = true;
  }
  asgDialog.showModal();
  $('#afTitle').focus();
}

function closeAssignmentDialog() {
  if (asgDialog.open) asgDialog.close();
  editingAssignmentId = null;
}

function showAsgError(message) {
  const box = $('#asgError');
  box.textContent = message;
  box.hidden = !message;
}

if (asgDialog) {
  $('#asgDialogClose').addEventListener('click', closeAssignmentDialog);
  $('#asgCancel').addEventListener('click', closeAssignmentDialog);

  $('#asgForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    showAsgError('');
    const title = $('#afTitle').value.trim();
    if (!title) { showAsgError('作业内容不能为空。'); return; }
    const dateValue = $('#afDue').value;
    const timeValue = $('#afTime').value || '23:59';
    let dueAt = null;
    if (dateValue) {
      const local = new Date(`${dateValue}T${timeValue}:00`);
      if (Number.isNaN(local.getTime())) { showAsgError('截止时间格式不对。'); return; }
      dueAt = local.toISOString();
    }
    const payload = { title, due_at: dueAt };
    const courseId = $('#afCourse').value;
    payload.course_id = courseId ? Number(courseId) : null;
    if (editingAssignmentId) payload.status = $('#afStatus').value;

    const btn = $('#asgSave');
    btn.disabled = true;
    btn.textContent = '保存中…';
    try {
      if (editingAssignmentId) {
        await sendJson(ASG_API.item(editingAssignmentId), 'PATCH', payload);
      } else {
        await sendJson(ASG_API.create, 'POST', payload);
      }
      closeAssignmentDialog();
      await Promise.all([loadAssignments(), loadCourseView()]);
    } catch (err) {
      showAsgError(err.message || '保存失败，请重试。');
    } finally {
      btn.disabled = false;
      btn.textContent = '保存';
    }
  });
}

// 作业相关点击
document.addEventListener('click', async (event) => {
  if (event.target.closest('#btnAddAssignment')) { openAssignmentDialog(null); return; }

  const openRow = event.target.closest('[data-asg-open]');
  if (openRow) { openAssignmentDetail(openRow.dataset.asgOpen); return; }

  const gotoAll = event.target.closest('[data-goto-assignments]');
  if (gotoAll) { showAssignmentsPage(); return; }

  if (event.target.closest('#asgDrawerClose') || event.target.closest('#asgScrim')) {
    closeAssignmentDetail();
    return;
  }

  const askBtn = event.target.closest('[data-asg-ask]');
  if (askBtn) {
    const item = assignmentIndex.find((a) => String(a.id) === String(askBtn.dataset.asgAsk));
    if (item) {
      location.href = `/?ask=${encodeURIComponent(`帮我看看这个作业怎么安排：${item.title}`)}`;
    }
    return;
  }

  const filterBtn = event.target.closest('[data-afilter]');
  if (filterBtn) {
    assignmentFilter = filterBtn.dataset.afilter;
    document.querySelectorAll('[data-afilter]').forEach((b) => {
      b.classList.toggle('is-active', b.dataset.afilter === assignmentFilter);
    });
    renderAssignments(assignmentIndex);
    return;
  }

  const editBtn = event.target.closest('[data-asg-edit]');
  if (editBtn) {
    const item = assignmentIndex.find((a) => String(a.id) === editBtn.dataset.asgEdit);
    if (item) openAssignmentDialog(item);
    return;
  }

  const delBtn = event.target.closest('[data-asg-delete]');
  if (delBtn) {
    const item = assignmentIndex.find((a) => String(a.id) === delBtn.dataset.asgDelete);
    if (!item) return;
    if (!confirm(`删除作业「${item.title}」？`)) return;
    delBtn.disabled = true;
    try {
      await sendJson(ASG_API.item(item.id), 'DELETE');
      closeAssignmentDetail();
      await Promise.all([loadAssignments(), loadCourseView()]);
    } catch (err) {
      showError(err.message);
      delBtn.disabled = false;
    }
    return;
  }

  const statusBtn = event.target.closest('[data-asg-status]');
  if (statusBtn) {
    statusBtn.disabled = true;
    try {
      await sendJson(ASG_API.item(statusBtn.dataset.asgStatus), 'PATCH',
        { status: statusBtn.dataset.status });
      await Promise.all([loadAssignments(), loadCourseView()]);
    } catch (err) {
      showError(err.message);
      statusBtn.disabled = false;
    }
  }
});

async function loadView(view) {
  showError('');
  try {
    if (view === 'course') {
      await loadCourseView();
    } else if (view === 'cert') {
      await loadCert();
    } else if (view === 'contest') {
      await loadContest();
    } else if (view === 'career') {
      await loadCareer();
    } else if (view === 'growth') {
      await loadGrowth();
    }
    updateSubtitle(todayBoard);
  } catch (err) {
    showError(err.message || '加载失败');
  }
}

const WEEKDAYS = ['', '周一', '周二', '周三', '周四', '周五', '周六', '周日'];

function updateSubtitle(board) {
  // Fall back to the browser's own clock when the board has not loaded, so the
  // header never shows a stale date from the initial HTML.
  const now = new Date();
  const date = board?.classes?.date;
  const target = date ? localDate(date) : now;
  const label = target.toLocaleDateString('zh-CN', {
    year: 'numeric', month: 'long', day: 'numeric',
  });
  const weekday = WEEKDAYS[board?.classes?.weekday] || WEEKDAYS[now.getDay() === 0 ? 7 : now.getDay()];
  $('#wbSubtitle').textContent = `${label} · ${weekday}`;
}

// ---------------------------------------------------------------- 反馈

async function sendFeedback(kind, code, action) {
  await ensureSession();
  const res = await fetch(API.feedback, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ kind, code, action }),
  });
  if (!res.ok) throw new Error('反馈没有保存，请稍后再试。');
  return res.json();
}

document.addEventListener('click', async (event) => {
  const btn = event.target.closest('[data-act]');
  if (!btn) return;
  const card = btn.closest('.wb-rec');
  if (!card) return;
  const { code, kind } = card.dataset;
  const action = btn.dataset.act;
  btn.disabled = true;
  try {
    await sendFeedback(kind, code, action);
    // Both actions remove the card: joined items leave the pool, dismissed hide.
    card.classList.add('is-removed');
    setTimeout(() => card.remove(), 160);
  } catch (err) {
    showError(err.message);
    btn.disabled = false;
  }
});

// ---------------------------------------------------------------- 导航

function switchView(view) {
  if (!VIEWS[view]) return;
  activeView = view;
  $('#wbMainHead').hidden = false;
  const sub = $('#wbAssignmentsPage');
  if (sub) sub.hidden = true;
  const certSub = $('#wbCertPlanPage');
  if (certSub) certSub.hidden = true;
  const projSub = $('#wbProjectPage');
  if (projSub) projSub.hidden = true;
  document.querySelectorAll('.wb-nav-item').forEach((btn) => {
    const on = btn.dataset.view === view;
    btn.classList.toggle('is-active', on);
    btn.setAttribute('aria-selected', String(on));
  });
  document.querySelectorAll('.wb-view').forEach((panel) => {
    panel.hidden = panel.id !== `view${view.charAt(0).toUpperCase()}${view.slice(1)}`;
  });
  $('#wbTitle').textContent = VIEWS[view].title;
  loadView(view);
}

document.querySelectorAll('.wb-nav-item').forEach((btn) => {
  btn.addEventListener('click', () => switchView(btn.dataset.view));
});

$('#wbRefresh').addEventListener('click', () => loadView(activeView));

// ------------------------------------------------------------ 独立作业页

function showAssignmentsPage() {
  // The subpage carries its own header, so the shell header is hidden to avoid
  // two titles and two sets of actions.
  $('#wbMainHead').hidden = true;
  document.querySelectorAll('.wb-view').forEach((v) => { v.hidden = true; });
  $('#wbAssignmentsPage').hidden = false;
  document.querySelectorAll('.wb-nav-item').forEach((b) => {
    b.classList.toggle('is-active', b.dataset.view === 'course');
  });
  loadAssignments();
}

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !$('#asgDrawer').hidden) closeAssignmentDetail();
});

// /workbench/assignments 直接落到独立作业页
if (location.pathname === '/workbench/assignments') {
  ensureSession().then(() => {
    loadCourseView().then(showAssignmentsPage);
  }).catch((err) => showError(err.message));
} else {
  const requested = new URLSearchParams(location.search).get('view');
  switchView(VIEWS[requested] ? requested : 'course');
}
