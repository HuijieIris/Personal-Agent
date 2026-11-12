import { initSchedules } from "./schedules.js?v=__APP_VERSION__";
import { $, h, DEBUG, VERSION, toast } from "./core.js?v=__APP_VERSION__";
import { api } from "./api.js?v=__APP_VERSION__";
import { currentUserId, ensureSession } from "./identity.js?v=__APP_VERSION__";
import { store } from "./store.js?v=__APP_VERSION__";
import { initThread } from "./thread.js?v=__APP_VERSION__";
import { initComposer, focusComposer } from "./composer.js?v=__APP_VERSION__";
import { initDrawer, loadProfile, resetDrawer } from "./drawer.js?v=__APP_VERSION__";
import {
  sendComposer,
  askMemory,
  restoreTranscript,
  showHero,
  resetThread,
  loadProactive,
  noteProfileEdited,
} from "./flows.js?v=__APP_VERSION__";

let health = null;
let lastUserId = currentUserId();

function badge(text, cls = "") {
  return h("span", { class: `badge${cls ? ` ${cls}` : ""}` }, [h("span", { class: "dot", "aria-hidden": "true" }), text]);
}

function renderDebugBadges() {
  if (!DEBUG) return;
  const box = $("debugBadges");
  box.replaceChildren();
  if (!health) {
    box.append(badge("服务离线", "is-off"), badge(`ui ${VERSION}`), badge(`user ${currentUserId()}`));
    return;
  }
  const fast = health.fast || (health.routing && health.routing.fast) || {};
  const strong = health.strong || (health.routing && health.routing.strong) || {};
  box.append(
    badge(
      `llm ${health.llm || "?"} · fast ${fast.provider || "?"}/${fast.model || "?"} · strong ${strong.provider || "?"}/${strong.model || "?"}`,
      health.llm === "live" ? "is-live" : "is-mock"
    ),
    badge(`api ${health.version || "?"} · ui ${VERSION}`),
    badge(`user ${currentUserId()}`)
  );
}

async function loadHealth() {
  try {
    health = await api.health();
  } catch {
    health = null;
  }
  renderDebugBadges();
}

function startConversation() {
  // 先用本机记录立即出图，再从服务端拉最近一次会话做校正：
  // localStorage 是本机的，换设备/清缓存就没了，服务端才是真相。
  const local = restoreTranscript();
  if (!local) showHero();
  restoreLatestFromServer().catch(() => { /* 恢复失败就保持当前视图 */ });
  loadProactive();
}

async function restoreLatestFromServer() {
  const resume = window.paSessions?.resumeLatest;
  if (typeof resume !== "function") return;
  const restored = await resume();
  if (restored) return;
  // 服务端没有历史：若本机也没记录，保持 Hero。
}

function onUserChange() {
  const uid = currentUserId();
  if (uid === lastUserId) return;
  lastUserId = uid;
  store.reload();
  resetThread();
  resetDrawer();
  startConversation();
  renderDebugBadges();
  toast("已切换账号，档案和对话记录随之切换");
}

function onClearLocal() {
  store.clear();
  resetThread();
  showHero();
  toast("已清除这台设备上的对话记录");
  focusComposer();
}

async function boot() {
  if (DEBUG) document.body.classList.add("is-debug");
  initThread();
  initSchedules();
  initComposer({ onSubmit: sendComposer });
  initDrawer({ onUserChange, onProfileEdited: noteProfileEdited, onClearLocal });
  $("btnMemory").addEventListener("click", () => askMemory());

  // 侧边栏等模块需要等会话建立后再请求，否则拿到空列表。
  window.paApi = api;
  window.paIdentityReady = (async () => {
    try {
      await ensureSession();
    } catch {
      /* requests retry the session themselves */
    }
  })();
  await window.paIdentityReady;
  onUserChange();
  const healthReady = loadHealth();
  loadProfile();
  await Promise.race([healthReady, new Promise((resolve) => window.setTimeout(resolve, 1500))]);
  startConversation();
  if (window.matchMedia("(pointer: fine)").matches) focusComposer();
}

boot();
