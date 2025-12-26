const metaApiBase = document.querySelector('meta[name="api-base"]')?.getAttribute("content")?.trim();
const queryApiBase = new URLSearchParams(window.location.search).get("api")?.trim();
const storedApiBase = localStorage.getItem("apiBase")?.trim();
// On some environments (notably WSL), `localhost` may resolve to IPv6 first (::1)
// while the backend binds IPv4, causing "connection refused". Use 127.0.0.1 in
// that case for a smooth out-of-the-box experience.
const defaultApiHost = window.location.hostname === "localhost" ? "127.0.0.1" : window.location.hostname;
const defaultApiBase = `${window.location.protocol}//${defaultApiHost}:8000`;
const API_BASE = (queryApiBase || metaApiBase || storedApiBase || defaultApiBase).replace(/\/$/, "");
let userId = null;
let editingProfileId = null;
let editingProfileHasPin = false;
let profilesCache = [];

const chatPane = document.getElementById("chatPane");
const inputEl = document.getElementById("input");
const sendBtn = document.getElementById("sendBtn");
const articlesEl = document.getElementById("articles");
const todaySnapshot = document.getElementById("todaySnapshot");
const historySpark = document.getElementById("historySpark");
const profileGate = document.getElementById("profileGate");
const profileListEl = document.getElementById("profileList");
const profileForm = document.getElementById("profileForm");
const profileNameEl = document.getElementById("profileName");
const setPinBtn = document.getElementById("openSetPin");
const activeProfile = document.getElementById("activeProfile");
const checkinForm = document.getElementById("checkinForm");
const checkinResetBtn = document.getElementById("checkinReset");
const checkinOrb = document.getElementById("checkinOrb");
const timeAvailableLabel = document.getElementById("timeAvailableLabel");
const timeDialFace = document.querySelector(".dial-face");
const readinessFill = document.getElementById("readinessFill");
const readinessText = document.getElementById("readinessText");
const checkinDateEl = document.getElementById("checkinDate");
const checkinTimeEl = document.getElementById("checkinTime");
const checkinClockRange = document.getElementById("checkinClockRange");
const checkinTimeLabelEl = document.getElementById("checkinTimeLabel");
const checkinPrevDayBtn = document.getElementById("checkinPrevDay");
const checkinNextDayBtn = document.getElementById("checkinNextDay");
const checkinDashboard = document.getElementById("checkinDashboard");
const newChatBtn = document.getElementById("newChatBtn");

function clearEl(el) {
  if (!el) return;
  if (el.replaceChildren) {
    el.replaceChildren();
    return;
  }
  while (el.firstChild) el.removeChild(el.firstChild);
}

// Ensure the Siri-style orb has its internal layers even if older HTML is cached.
function ensureOrbMarkup(orbEl) {
  if (!orbEl) return;
  let goo = orbEl.querySelector(".orb-goo");
  if (!goo) {
    goo = document.createElement("div");
    goo.className = "orb-goo";
    goo.setAttribute("aria-hidden", "true");
    orbEl.appendChild(goo);
  }
  // If blobs are missing, (re)insert them.
  if (!goo.querySelector(".orb-blob")) {
    clearEl(goo);
    ["b1", "b2", "b3", "b4", "b5"].forEach((cls) => {
      const s = document.createElement("span");
      s.className = `orb-blob ${cls}`;
      goo.appendChild(s);
    });
  }
  let gloss = orbEl.querySelector(".orb-gloss");
  if (!gloss) {
    gloss = document.createElement("div");
    gloss.className = "orb-gloss";
    gloss.setAttribute("aria-hidden", "true");
    orbEl.appendChild(gloss);
  }
}
const checkinCustomizeBtn = document.getElementById("checkinCustomizeBtn");
const checkinResetLayoutBtn = document.getElementById("checkinResetLayoutBtn");
const periodOnBtn = document.getElementById("periodOnBtn");
const periodOffBtn = document.getElementById("periodOffBtn");
const topicSelect = document.getElementById("articleTopic");
const refreshArticlesBtn = document.getElementById("refreshArticles");
const manageProfilesBtn = document.getElementById("manageProfiles");
const profileModal = document.getElementById("profileModal");
const closeModalBtn = document.getElementById("closeModal");
const avatarPreview = document.getElementById("avatarPreview");
const manageModal = document.getElementById("manageModal");
const closeManageModalBtn = document.getElementById("closeManageModal");
const manageList = document.getElementById("manageList");
const avatarModal = document.getElementById("avatarModal");
const avatarGrid = document.getElementById("avatarGrid");
const closeAvatarModalBtn = document.getElementById("closeAvatarModal");
const pinModal = document.getElementById("pinModal");
const pinPromptGrid = document.getElementById("pinPromptGrid");
const pinSetupModal = document.getElementById("pinSetupModal");
const pinSetupPrimaryGrid = document.getElementById("pinSetupPrimaryGrid");
const pinSetupConfirmGrid = document.getElementById("pinSetupConfirmGrid");
const pinSetupError = document.getElementById("pinSetupError");
const closePinModalBtn = document.getElementById("closePinModal");
const closePinSetupModalBtn = document.getElementById("closePinSetupModal");
const pinBoxes = pinPromptGrid ? [...pinPromptGrid.querySelectorAll(".pin-prompt-box")] : [];
const pinSetupPrimaryBoxes = pinSetupPrimaryGrid ? [...pinSetupPrimaryGrid.querySelectorAll(".pin-setup-box")] : [];
const pinSetupConfirmBoxes = pinSetupConfirmGrid ? [...pinSetupConfirmGrid.querySelectorAll(".pin-setup-box")] : [];
const profileModalTitle = profileModal?.querySelector(".modal-title");
const profileModalSub = profileModal?.querySelector(".modal-sub");
const profileMenuBtn = document.getElementById("profileMenuBtn");
const profileMenu = document.getElementById("profileMenu");
const menuSwitch = document.getElementById("menuSwitch");
const menuEdit = document.getElementById("menuEdit");
const menuSignOut = document.getElementById("menuSignOut");
const tabButtons = document.querySelectorAll(".tab-btn");
const tabPanels = document.querySelectorAll("[data-tab-panel]");
const API_KEY = localStorage.getItem("apiKey") || "";
const AVATAR_STORE_KEY = "profileAvatars";
const CSRF_COOKIE_NAME = "sakhi_csrf";
const CSRF_HEADER_NAME = "X-CSRF-Token";
const CSRF_STORE_KEY = "csrfToken";
let avatarMap = {};
try {
  avatarMap = JSON.parse(localStorage.getItem(AVATAR_STORE_KEY) || "{}");
} catch {
  avatarMap = {};
}
let avatarSeed = "profile";
let currentAvatarSeed = null;
let pendingPin = "";
let pinPromptResolver = null;
let pinHandlersBound = false;
let pinSetupHandlersBound = false;
let uiHandlersBound = false;

const avatarGradients = [
  "linear-gradient(135deg,#6366f1,#8b5cf6)",
  "linear-gradient(135deg,#2563eb,#0ea5e9)",
  "linear-gradient(135deg,#ec4899,#f97316)",
  "linear-gradient(135deg,#10b981,#22c55e)",
  "linear-gradient(135deg,#f59e0b,#f97316)",
  "linear-gradient(135deg,#9333ea,#6366f1)",
];
const avatarEmojis = ["😊", "🌿", "🎧", "🌙", "💫", "🔥", "🧘", "🌸"];
const avatarSeeds = Array.from({ length: 50 }, (_, i) => `seed-${i + 1}`);
const CACHE_KEYS = {
  uiDraft: "ui:draft",
  articles: "cache:articles",
  history: "cache:history",
  snapshot: "cache:snapshot",
};
const CHECKIN_FIELDS = [
  "energy",
  "sleep",
  "stress",
  "cramps",
  "bleeding",
  "soreness",
  "motivation",
  "timeAvailable",
  "checkinDate",
  "cycle_phase",
  "cycle_day",
  "location",
  "goal_hint",
  "preference",
  "injury_flags",
];
const ARTICLES_PAGE_SIZE = 10;
let articleObserver = null;
let articleSentinel = null;
const articlesState = {
  items: [],
  offset: 0,
  hasMore: true,
  loading: false,
  topic: "",
};
let assistantContextShownKey = null;

const METER_DEFAULTS = {
  energy: "ok",
  sleep: "ok",
  stress: "med",
  cramps: "none",
  bleeding: "none",
  soreness: "none",
  motivation: "ok",
};

function formatMeterValue(targetId, value) {
  const v = (value || "").toLowerCase();
  const maps = {
    energy: { low: "LOW", ok: "OK", high: "HIGH" },
    sleep: { poor: "POOR", ok: "OK", great: "GREAT" },
    stress: { low: "LOW", med: "MED", high: "HIGH" },
    cramps: { none: "NONE", mild: "MILD", moderate: "MOD", high: "HIGH" },
    bleeding: { none: "NONE", light: "LIGHT", medium: "MED", heavy: "HEAVY" },
    soreness: { none: "NONE", mild: "MILD", moderate: "MOD", high: "HIGH" },
    motivation: { low: "LOW", ok: "OK", high: "HIGH" },
  };
  return (maps[targetId] && maps[targetId][v]) || (v ? v.toUpperCase() : "");
}

function safeSet(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (e) {
    console.warn("cache set failed", e);
  }
}

function safeGet(key, fallback = null) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw);
  } catch (e) {
    console.warn("cache get failed", e);
    return fallback;
  }
}

articlesState.items = safeGet(CACHE_KEYS.articles, []) || [];
articlesState.offset = articlesState.items.length;

function cacheArticles(items) {
  safeSet(CACHE_KEYS.articles, items || []);
}

function cacheHistory(items) {
  safeSet(CACHE_KEYS.history, items || []);
}

function cacheSnapshot(state) {
  if (!state) return;
  safeSet(CACHE_KEYS.snapshot, state);
}

let autosaveTimer = null;
const AUTOSAVE_DELAY_MS = 1500; // Debounce: save 1.5s after last change

async function autosaveCheckin() {
  if (!userId || !checkinForm) return;
  try {
    const checkin_date = checkinDateEl?.value || todayDateString();
    const checkin_time =
      checkinTimeEl?.value ||
      minutesToTimeString(Number(checkinClockRange?.value || 0)) ||
      nowTimeStringRounded(5);
    const checkin_at = `${checkin_date}T${checkin_time}:00`;

    const payload = {};
    CHECKIN_FIELDS.forEach((id) => {
      const field = document.getElementById(id);
      if (field && field.value) {
        const key = id === "timeAvailable" ? "time_available_min" : id;
        if (key === "injury_flags") {
          // Stored as JSON in a hidden input; send as a real list for the backend schema.
          try {
            const arr = JSON.parse(field.value);
            if (Array.isArray(arr)) payload[key] = arr.map((x) => String(x)).filter(Boolean);
          } catch {
            const arr = String(field.value)
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean);
            if (arr.length) payload[key] = arr;
          }
        } else {
          payload[key] = field.value;
        }
      }
    });

    const res = await apiFetch("/checkin/autosave", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id: userId,
        checkin_date,
        checkin_at,
        payload,
      }),
    });
    // If the server says we're not authenticated, stop spamming autosaves and
    // let the user sign in again.
    if (res && res.status === 401) {
      console.debug("autosave: session missing; showing gate");
      showGate();
    }
  } catch (err) {
    // Silent fail for auto-save (network issues are expected)
    console.debug("autosave failed (non-critical):", err);
  }
}

function persistDraftState() {
  const draft = {
    topic: topicSelect?.value || "",
    message: inputEl?.value || "",
    checkin: {},
  };
  CHECKIN_FIELDS.forEach((id) => {
    const field = document.getElementById(id);
    if (field) draft.checkin[id] = field.value;
  });
  safeSet(CACHE_KEYS.uiDraft, draft);

  // Debounced backend auto-save (handles disconnects gracefully).
  if (autosaveTimer) clearTimeout(autosaveTimer);
  autosaveTimer = setTimeout(() => {
    autosaveCheckin().catch(() => {});
  }, AUTOSAVE_DELAY_MS);
}

function todayDateString() {
  // Local date (YYYY-MM-DD)
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function shiftDateString(dateStr, deltaDays) {
  if (!dateStr) return todayDateString();
  const d = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(d.getTime())) return todayDateString();
  d.setDate(d.getDate() + (deltaDays || 0));
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function minutesToTimeString(totalMinutes) {
  const mins = Math.max(0, Math.min(1439, Number(totalMinutes || 0)));
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

function timeStringToMinutes(timeStr) {
  if (!timeStr) return null;
  const parts = String(timeStr).split(":");
  if (parts.length < 2) return null;
  const h = Number(parts[0]);
  const m = Number(parts[1]);
  if (!Number.isFinite(h) || !Number.isFinite(m)) return null;
  if (h < 0 || h > 23 || m < 0 || m > 59) return null;
  return h * 60 + m;
}

function nowTimeStringRounded(stepMinutes = 5) {
  const d = new Date();
  const mins = d.getHours() * 60 + d.getMinutes();
  const step = Math.max(1, Number(stepMinutes || 5));
  const snapped = Math.round(mins / step) * step;
  const clamped = Math.max(0, Math.min(1435, snapped));
  return minutesToTimeString(clamped);
}

function checkinAtIso(dateStr, timeStr) {
  const d = dateStr || todayDateString();
  const t = timeStr || "00:00";
  return `${d}T${t}`;
}

function rehydrateUIState() {
  const draft = safeGet(CACHE_KEYS.uiDraft, null);
  if (draft) {
    if (topicSelect && draft.topic !== undefined) topicSelect.value = draft.topic;
    if (inputEl && draft.message !== undefined) inputEl.value = draft.message;
    CHECKIN_FIELDS.forEach((id) => {
      const field = document.getElementById(id);
      if (field && draft.checkin && draft.checkin[id] !== undefined) {
        field.value = draft.checkin[id];
      }
    });
  }
  if (articlesState.items.length) updateArticles(articlesState.items);
  const cachedHistory = safeGet(CACHE_KEYS.history, null);
  if (cachedHistory && cachedHistory.length) renderHistory(cachedHistory);
  const cachedSnapshot = safeGet(CACHE_KEYS.snapshot, null);
  if (cachedSnapshot && Object.keys(cachedSnapshot).length) updateSnapshot(cachedSnapshot);
}

function hashId(id) {
  let hash = 0;
  for (let i = 0; i < id.length; i++) {
    hash = (hash << 5) - hash + id.charCodeAt(i);
    hash |= 0;
  }
  return Math.abs(hash);
}

function withAuth(headers = {}) {
  return API_KEY ? { ...headers, "X-API-Key": API_KEY } : headers;
}

function getCookie(name) {
  if (!name) return "";
  const parts = `; ${document.cookie}`.split(`; ${name}=`);
  if (parts.length < 2) return "";
  return parts.pop().split(";").shift() || "";
}

function apiFetch(path, options = {}) {
  const url = path.startsWith("http") ? path : `${API_BASE}${path}`;
  const mergedHeaders = withAuth(options.headers || {});
  const csrfToken = getCookie(CSRF_COOKIE_NAME) || localStorage.getItem(CSRF_STORE_KEY) || "";
  if (csrfToken) mergedHeaders[CSRF_HEADER_NAME] = csrfToken;
  return fetch(url, { ...options, headers: mergedHeaders, credentials: "include" });
}

async function getProfileUiPrefs(profileId) {
  if (!profileId) return null;
  const res = await apiFetch(`/profiles/${encodeURIComponent(profileId)}/ui`);
  if (!res.ok) return null;
  return await res.json();
}

async function putProfileUiPrefs(profileId, prefs) {
  if (!profileId) throw new Error("missing profileId");
  const payload = {};
  if (prefs && Object.prototype.hasOwnProperty.call(prefs, "avatar_seed")) {
    payload.avatar_seed = prefs.avatar_seed;
  }
  if (prefs && Object.prototype.hasOwnProperty.call(prefs, "checkin_layout")) {
    payload.checkin_layout = prefs.checkin_layout;
  }
  const res = await apiFetch(`/profiles/${encodeURIComponent(profileId)}/ui`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(msg || "ui prefs update failed");
  }
  return await res.json();
}

// -----------------------------
// Micro-interactions (ripple)
// -----------------------------
function bindRipples() {
  document.addEventListener("pointerdown", (e) => {
    const target = e.target?.closest?.(".ripple");
    if (!target) return;
    const rect = target.getBoundingClientRect();
    const ink = document.createElement("span");
    ink.className = "ripple-ink";
    const size = Math.max(rect.width, rect.height) * 2;
    ink.style.width = `${size}px`;
    ink.style.height = `${size}px`;
    ink.style.left = `${e.clientX - rect.left - size / 2}px`;
    ink.style.top = `${e.clientY - rect.top - size / 2}px`;
    target.appendChild(ink);
    ink.addEventListener("animationend", () => ink.remove(), { once: true });
  });
}

// -----------------------------
// Fancy check-in widgets
// -----------------------------
function dispatchInput(el) {
  if (!el) return;
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

function setOrbSpeedFromStress(stressValue) {
  if (!checkinOrb) return;
  const v = (stressValue || "").toLowerCase();
  const speed =
    v === "high" ? 3.9 :
    v === "med" ? 4.9 :
    v === "low" ? 6.2 :
    5.6;
  checkinOrb.style.setProperty("--orb-speed", `${speed}s`);
}

function updateReadiness() {
  if (!readinessFill || !readinessText) return;
  const pick = (id) => (document.getElementById(id)?.value || "").toLowerCase();
  const energy = pick("energy");
  const sleep = pick("sleep");
  const stress = pick("stress");
  const cramps = pick("cramps");
  const bleeding = pick("bleeding");
  const soreness = pick("soreness");
  const motivation = pick("motivation");

  const scores = [];
  const map = (v, table) => (v in table ? table[v] : null);

  const energyScore = map(energy, { low: 0.2, ok: 0.6, high: 1.0 });
  if (energyScore !== null) scores.push(energyScore);
  const sleepScore = map(sleep, { poor: 0.2, ok: 0.6, great: 1.0 });
  if (sleepScore !== null) scores.push(sleepScore);
  const stressScore = map(stress, { low: 1.0, med: 0.6, high: 0.2 });
  if (stressScore !== null) scores.push(stressScore);
  const crampsScore = map(cramps, { none: 1.0, mild: 0.7, moderate: 0.45, high: 0.2 });
  if (crampsScore !== null) scores.push(crampsScore);
  const bleedScore = map(bleeding, { none: 1.0, light: 0.75, medium: 0.5, heavy: 0.2 });
  if (bleedScore !== null) scores.push(bleedScore);
  const soreScore = map(soreness, { none: 1.0, mild: 0.8, moderate: 0.55, high: 0.25 });
  if (soreScore !== null) scores.push(soreScore);
  const motScore = map(motivation, { low: 0.55, ok: 0.8, high: 1.0 });
  if (motScore !== null) scores.push(motScore);

  if (!scores.length) {
    readinessFill.style.setProperty("--readiness", "0%");
    readinessText.textContent = "—";
    return;
  }
  const avg = scores.reduce((a, b) => a + b, 0) / scores.length;
  const pct = Math.round(avg * 100);
  readinessFill.style.setProperty("--readiness", `${pct}%`);
  const label = pct < 35 ? "Gentle" : pct < 70 ? "Steady" : "Go for it";
  readinessText.textContent = `${label} · ${pct}%`;
}

function updateTimeDial() {
  const range = document.getElementById("timeAvailable");
  if (!range) return;
  const value = Number(range.value || 0);
  if (timeAvailableLabel) timeAvailableLabel.textContent = String(value || 0);
  if (timeDialFace) {
    const min = Number(range.min || 5);
    const max = Number(range.max || 90);
    const t = max === min ? 0 : (value - min) / (max - min);
    const angle = -135 + t * 270; // -135deg .. +135deg
    timeDialFace.style.setProperty("--dial-angle", `${angle}deg`);
  }
}

function updateCheckinClock() {
  const face = document.querySelector(".clock-face");
  if (!face) return;
  const mins = Number(checkinClockRange?.value || 0);
  const clamped = Math.max(0, Math.min(1435, mins));
  const timeStr = minutesToTimeString(clamped);
  if (checkinTimeLabelEl) checkinTimeLabelEl.textContent = timeStr;
  if (checkinTimeEl && checkinTimeEl.value !== timeStr) checkinTimeEl.value = timeStr;
  const angle = (clamped / 1440) * 360;
  face.style.setProperty("--clock-angle", `${angle}deg`);
}

// Time card: auto-updating "now" mode until the user manually adjusts the time.
let checkinTimeAuto = true;
let checkinTimeAutoTimer = null;

function disableAutoCheckinTime() {
  if (!checkinTimeAuto) return;
  checkinTimeAuto = false;
  if (checkinTimeAutoTimer) clearTimeout(checkinTimeAutoTimer);
  checkinTimeAutoTimer = null;
}

function applyNowToCheckinTime({ snapMinutes = 5 } = {}) {
  const nowStr = nowTimeStringRounded(snapMinutes);
  const mins = timeStringToMinutes(nowStr);
  if (mins === null) return;
  const snapped = Math.max(0, Math.min(1435, Math.round(mins / 5) * 5));
  if (checkinClockRange) checkinClockRange.value = String(snapped);
  updateCheckinClock();
}

function startAutoCheckinTime() {
  if (!checkinTimeAuto) return;
  if (checkinTimeAutoTimer) clearTimeout(checkinTimeAutoTimer);

  const schedule = () => {
    // Update close to minute boundaries, but avoid drift.
    const d = new Date();
    const ms = 60_000 - (d.getSeconds() * 1000 + d.getMilliseconds()) + 40;
    checkinTimeAutoTimer = setTimeout(tick, Math.max(250, ms));
  };

  const tick = () => {
    if (!checkinTimeAuto) return;
    applyNowToCheckinTime({ snapMinutes: 5 });
    schedule();
  };

  // Apply immediately, then schedule next tick.
  applyNowToCheckinTime({ snapMinutes: 5 });
  schedule();
}

function setCheckinTime(timeStr, { triggerLoad = true, setManual = true } = {}) {
  const mins = timeStringToMinutes(timeStr);
  if (mins === null) return;
  if (setManual) disableAutoCheckinTime();
  const snapped = Math.max(0, Math.min(1435, Math.round(mins / 5) * 5));
  if (checkinClockRange) checkinClockRange.value = String(snapped);
  if (checkinTimeEl) checkinTimeEl.value = minutesToTimeString(snapped);
  updateCheckinClock();
  if (triggerLoad) scheduleLoadCheckinForSelectedDateTime();
}

function pickWheelItem(wheelEl, itemEl, { smooth = true } = {}) {
  if (!wheelEl || !itemEl) return;
  const targetId = wheelEl.dataset.target;
  const hidden = targetId ? document.getElementById(targetId) : null;
  const value = itemEl.dataset.value ?? "";
  const itemCenter = itemEl.offsetTop + itemEl.offsetHeight / 2;
  const top = itemCenter - wheelEl.clientHeight / 2;
  wheelEl.scrollTo({ top, behavior: smooth ? "smooth" : "auto" });
  wheelEl.querySelectorAll(".wheel-item").forEach((el) => el.classList.toggle("selected", el === itemEl));
  if (hidden && hidden.value !== value) {
    hidden.value = value;
    dispatchInput(hidden);
    if (targetId === "stress") setOrbSpeedFromStress(value);
  }
}

function nearestWheelItem(wheelEl) {
  const rect = wheelEl.getBoundingClientRect();
  const centerY = rect.top + rect.height / 2;
  let best = null;
  let bestDist = Infinity;
  wheelEl.querySelectorAll(".wheel-item").forEach((item) => {
    const r = item.getBoundingClientRect();
    const d = Math.abs((r.top + r.height / 2) - centerY);
    if (d < bestDist) {
      bestDist = d;
      best = item;
    }
  });
  return best;
}

function initWheel(wheelEl) {
  if (!wheelEl) return;
  const onScrollDone = () => {
    const item = nearestWheelItem(wheelEl);
    if (item) pickWheelItem(wheelEl, item, { smooth: true });
  };
  let scrollTimer = null;
  wheelEl.addEventListener("scroll", () => {
    if (scrollTimer) clearTimeout(scrollTimer);
    scrollTimer = setTimeout(onScrollDone, 90);
  });

  // Desktop-friendly mouse drag (scroll wheel already works, but dragging feels more "wheel-like").
  let dragging = false;
  let dragStartY = 0;
  let dragStartScrollTop = 0;
  let moved = false;
  wheelEl.addEventListener("pointerdown", (e) => {
    if (e.button !== undefined && e.button !== 0) return; // left click only
    dragging = true;
    moved = false;
    dragStartY = e.clientY;
    dragStartScrollTop = wheelEl.scrollTop;
    wheelEl.classList.add("dragging");
    try {
      wheelEl.setPointerCapture(e.pointerId);
    } catch {}
  });
  wheelEl.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const dy = e.clientY - dragStartY;
    if (Math.abs(dy) > 2) moved = true;
    wheelEl.scrollTop = dragStartScrollTop - dy;
  });
  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    wheelEl.classList.remove("dragging");
    onScrollDone();
  };
  wheelEl.addEventListener("pointerup", endDrag);
  wheelEl.addEventListener("pointercancel", endDrag);

  wheelEl.addEventListener("click", (e) => {
    if (moved) return; // avoid treating a drag as a click
    const item = e.target?.closest?.(".wheel-item");
    if (item) pickWheelItem(wheelEl, item, { smooth: true });
  });

  wheelEl.addEventListener("keydown", (e) => {
    const items = [...wheelEl.querySelectorAll(".wheel-item")];
    if (!items.length) return;
    const selected = items.find((i) => i.classList.contains("selected")) || items[0];
    let idx = items.indexOf(selected);
    if (e.key === "ArrowDown") idx = Math.min(idx + 1, items.length - 1);
    else if (e.key === "ArrowUp") idx = Math.max(idx - 1, 0);
    else if (e.key === "Home") idx = 0;
    else if (e.key === "End") idx = items.length - 1;
    else return;
    e.preventDefault();
    pickWheelItem(wheelEl, items[idx], { smooth: true });
  });

  // Set initial position based on hidden input (or default to the first item)
  const targetId = wheelEl.dataset.target;
  const hidden = targetId ? document.getElementById(targetId) : null;
  const value = hidden?.value ?? "";
  const initial = [...wheelEl.querySelectorAll(".wheel-item")].find((i) => (i.dataset.value ?? "") === value)
    || wheelEl.querySelector(".wheel-item");
  if (initial) pickWheelItem(wheelEl, initial, { smooth: false });
}

function initFancyCheckin() {
  // Make sure the orb has its internal layers (avoids “static orb” if HTML is stale).
  ensureOrbMarkup(checkinOrb);
  ensureOrbMarkup(document.querySelector(".boot-orb"));

  // Dot meters
  document.querySelectorAll(".meter[data-target]").forEach((meter) => initMeter(meter));
  initDashboard();
  initCycleCard();
  bindChoiceGroups();

  // Time dial
  const range = document.getElementById("timeAvailable");
  const dialFace = document.querySelector(".dial-face");
  if (range) {
    updateTimeDial();
    range.addEventListener("input", () => {
      updateTimeDial();
    });
  }

  // Dial interaction (click/drag anywhere on the face sets the value)
  if (dialFace && range) {
    const MIN_ANGLE = -135;
    const MAX_ANGLE = 135;

    const angleFromPointer = (e) => {
      const r = dialFace.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const cy = r.top + r.height / 2;
      return (Math.atan2(e.clientY - cy, e.clientX - cx) * 180) / Math.PI; // [-180, 180]
    };

    const clamp = (v, min, max) => Math.max(min, Math.min(max, v));

    const normalizeDelta = (delta) => {
      let d = delta;
      while (d > 180) d -= 360;
      while (d < -180) d += 360;
      return d;
    };

    const valueToAngle = (value) => {
      const min = Number(range.min || 5);
      const max = Number(range.max || 180);
      const t = max === min ? 0 : (value - min) / (max - min);
      return MIN_ANGLE + clamp(t, 0, 1) * (MAX_ANGLE - MIN_ANGLE);
    };

    const angleToValue = (angle) => {
      const min = Number(range.min || 5);
      const max = Number(range.max || 180);
      const step = Number(range.step || 5);
      const t = (angle - MIN_ANGLE) / (MAX_ANGLE - MIN_ANGLE);
      let v = min + clamp(t, 0, 1) * (max - min);
      v = Math.round((v - min) / step) * step + min;
      return clamp(v, min, max);
    };

    const setFromAngle = (angle) => {
      const clamped = clamp(angle, MIN_ANGLE, MAX_ANGLE);
      const v = angleToValue(clamped);
      range.value = String(v);
      range.dispatchEvent(new Event("input", { bubbles: true }));
    };

    let dialDragging = false;
    let lastPointerAngle = 0;
    let knobAngle = 0;
    dialFace.addEventListener("pointerdown", (e) => {
      if (e.button !== undefined && e.button !== 0) return;
      dialDragging = true;
      dialFace.classList.add("dragging");
      try {
        dialFace.setPointerCapture(e.pointerId);
      } catch {}
      lastPointerAngle = angleFromPointer(e);
      knobAngle = valueToAngle(Number(range.value || range.min || 5));
    });
    dialFace.addEventListener("pointermove", (e) => {
      if (!dialDragging) return;
      const a = angleFromPointer(e);
      const delta = normalizeDelta(a - lastPointerAngle);
      lastPointerAngle = a;
      knobAngle = clamp(knobAngle + delta, MIN_ANGLE, MAX_ANGLE);
      setFromAngle(knobAngle);
    });
    const endDial = () => {
      dialDragging = false;
      dialFace.classList.remove("dragging");
    };
    dialFace.addEventListener("pointerup", endDial);
    dialFace.addEventListener("pointercancel", endDial);
    // Click-to-set (absolute mapping) is fine for non-drag interactions.
    dialFace.addEventListener("click", (e) => {
      const a = angleFromPointer(e);
      // Project onto our sweep instead of wrapping, to avoid min/max flips.
      setFromAngle(a);
    });
  }

  // Reset
  if (checkinResetBtn) {
    checkinResetBtn.addEventListener("click", () => {
      const resetMeter = (id) => {
        const el = document.getElementById(id);
        const next = (METER_DEFAULTS[id] || "").toLowerCase();
        if (el) {
          el.value = next;
          dispatchInput(el);
        }
        const meter = document.querySelector(`.meter[data-target="${id}"]`);
        if (!meter) return;
        const dots = [...meter.querySelectorAll(".meter-dot")];
        const fill = meter.querySelector(".meter-fill");
        // Pill lives in the card header (outside the `.meter` element).
        const pill = meter.closest(".dash-card")?.querySelector?.("[data-meter-pill]") || null;
        let idx = dots.findIndex((d) => (d.dataset.value ?? "") === next);
        if (idx < 0) idx = 0;
        if (fill) updateMeterFillToSelectedDot(meter, dots, fill, idx);
        if (pill) pill.textContent = formatMeterValue(id, next);
        dots.forEach((dot, i) =>
          dot.setAttribute("aria-checked", i === idx ? "true" : "false")
        );
      };

      // Core check-in defaults
      ["energy", "sleep", "stress", "cramps", "bleeding", "soreness", "motivation"].forEach(resetMeter);

      // Cycle defaults: not on period + clear stored cycle day (keep the visible input at 1)
      const phaseEl = document.getElementById("cycle_phase");
      if (phaseEl) {
        phaseEl.value = "unknown";
        dispatchInput(phaseEl);
      }
      const dayEl = document.getElementById("cycle_day");
      if (dayEl) {
        dayEl.value = "";
        dispatchInput(dayEl);
      }
      // Re-sync the cycle card UI (also hides cramps/bleeding cards when off period)
      initCycleCard();

      // Workout time available dial default
      if (range) {
        range.value = "20";
        dispatchInput(range); // updates dial + persists draft/autosave
      }

      // Context defaults (used by workout engine)
      const setHidden = (id, v) => {
        const el = document.getElementById(id);
        if (!el) return;
        el.value = v;
        dispatchInput(el);
      };
      setHidden("location", "home");
      setHidden("goal_hint", "feel better");
      setHidden("preference", "gentle");
      setHidden("injury_flags", "[]");
      bindChoiceGroups(); // re-sync chips

      // Keep visuals in sync
      setOrbSpeedFromStress(document.getElementById("stress")?.value || "");
      updateReadiness();
      persistDraftState();
    });
  }

  setOrbSpeedFromStress(document.getElementById("stress")?.value || "");
  updateReadiness();

  if (checkinForm) {
    checkinForm.addEventListener("input", () => updateReadiness());
  }

  // Date display update function
  function updateDateDisplay(dateStr) {
    if (!dateStr) dateStr = checkinDateEl?.value || todayDateString();
    const d = new Date(`${dateStr}T00:00:00`);
    if (Number.isNaN(d.getTime())) return;
    
    const dayNames = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    
    const dayNameEl = document.getElementById("dateDayName");
    const dayNumberEl = document.getElementById("dateDayNumber");
    const monthYearEl = document.getElementById("dateMonthYear");
    
    if (dayNameEl) {
      dayNameEl.textContent = dayNames[d.getDay()];
      dayNameEl.style.animation = "none";
      setTimeout(() => {
        dayNameEl.style.animation = "fadeInScale 300ms ease";
      }, 10);
    }
    if (dayNumberEl) {
      dayNumberEl.textContent = String(d.getDate());
      dayNumberEl.style.animation = "none";
      setTimeout(() => {
        dayNumberEl.style.animation = "fadeInScale 400ms cubic-bezier(0.34, 1.56, 0.64, 1)";
      }, 10);
    }
    if (monthYearEl) {
      monthYearEl.textContent = `${monthNames[d.getMonth()]} ${d.getFullYear()}`;
      monthYearEl.style.animation = "none";
      setTimeout(() => {
        monthYearEl.style.animation = "fadeInScale 300ms ease";
      }, 10);
    }
  }

  // Date selector defaults
  if (checkinDateEl) {
    if (!checkinDateEl.value) checkinDateEl.value = todayDateString();
    updateDateDisplay(checkinDateEl.value);
    checkinDateEl.addEventListener("change", () => {
      updateDateDisplay(checkinDateEl.value);
      persistDraftState();
      scheduleLoadCheckinForSelectedDateTime();
    });
    // Make the date display card clickable
    const dateDisplayCard = document.querySelector(".date-display-card");
    if (dateDisplayCard) {
      dateDisplayCard.addEventListener("click", () => {
        checkinDateEl.showPicker?.() || checkinDateEl.focus();
      });
    }
  }
  if (checkinTimeEl) {
    if (!checkinTimeEl.value) checkinTimeEl.value = nowTimeStringRounded(5);
    checkinTimeEl.addEventListener("change", () => {
      disableAutoCheckinTime();
      persistDraftState();
      setCheckinTime(checkinTimeEl.value, { triggerLoad: true });
    });
  }
  if (checkinClockRange) {
    // Sync the clock dial from the time input.
    const base = checkinTimeEl?.value || nowTimeStringRounded(5);
    const mins = timeStringToMinutes(base);
    if (mins !== null) checkinClockRange.value = String(Math.max(0, Math.min(1435, Math.round(mins / 5) * 5)));
    updateCheckinClock();
    checkinClockRange.addEventListener("input", () => {
      disableAutoCheckinTime();
      updateCheckinClock();
      persistDraftState();
      scheduleLoadCheckinForSelectedDateTime();
    });

    // Drag/wheel interactions on the clock face (desktop-friendly).
    const clockFace = document.querySelector(".clock-face");
    if (clockFace) {
      const angleFromPointer = (e) => {
        const r = clockFace.getBoundingClientRect();
        const cx = r.left + r.width / 2;
        const cy = r.top + r.height / 2;
        let ang = (Math.atan2(e.clientY - cy, e.clientX - cx) * 180) / Math.PI; // 0 at right
        ang = ang + 90; // 0 at top
        if (ang < 0) ang += 360;
        return ang;
      };
      const minutesFromAngle = (ang) => {
        const raw = (ang / 360) * 1440;
        const snapped = Math.round(raw / 5) * 5;
        const wrapped = ((snapped % 1440) + 1440) % 1440;
        return Math.max(0, Math.min(1435, wrapped));
      };
      const setFromPointer = (e) => {
        const mins2 = minutesFromAngle(angleFromPointer(e));
        checkinClockRange.value = String(mins2);
        updateCheckinClock();
      };

      let dragging = false;
      clockFace.addEventListener("pointerdown", (e) => {
        if (e.button !== undefined && e.button !== 0) return;
        disableAutoCheckinTime();
        dragging = true;
        clockFace.classList.add("dragging");
        setFromPointer(e);
        scheduleLoadCheckinForSelectedDateTime();
        try {
          clockFace.setPointerCapture(e.pointerId);
        } catch {}
      });
      clockFace.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        setFromPointer(e);
      });
      const end = () => {
        if (!dragging) return;
        dragging = false;
        clockFace.classList.remove("dragging");
        scheduleLoadCheckinForSelectedDateTime();
      };
      clockFace.addEventListener("pointerup", end);
      clockFace.addEventListener("pointercancel", end);

      clockFace.addEventListener(
        "wheel",
        (e) => {
          e.preventDefault();
          disableAutoCheckinTime();
          const delta = e.deltaY > 0 ? 5 : -5;
          const cur = Number(checkinClockRange.value || 0);
          const next = ((cur + delta) % 1440 + 1440) % 1440;
          checkinClockRange.value = String(Math.max(0, Math.min(1435, next)));
          updateCheckinClock();
          scheduleLoadCheckinForSelectedDateTime();
        },
        { passive: false }
      );
    }
  }

  // Start "live now" time updates unless/until the user manually changes the time.
  startAutoCheckinTime();
  // Date display update function
  function updateDateDisplay(dateStr) {
    if (!dateStr) dateStr = checkinDateEl?.value || todayDateString();
    const d = new Date(`${dateStr}T00:00:00`);
    if (Number.isNaN(d.getTime())) return;
    
    const dayNames = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    
    const dayNameEl = document.getElementById("dateDayName");
    const dayNumberEl = document.getElementById("dateDayNumber");
    const monthYearEl = document.getElementById("dateMonthYear");
    
    if (dayNameEl) {
      dayNameEl.textContent = dayNames[d.getDay()];
      dayNameEl.style.animation = "none";
      setTimeout(() => {
        dayNameEl.style.animation = "fadeInScale 300ms ease";
      }, 10);
    }
    if (dayNumberEl) {
      dayNumberEl.textContent = String(d.getDate());
      dayNumberEl.style.animation = "none";
      setTimeout(() => {
        dayNumberEl.style.animation = "fadeInScale 400ms cubic-bezier(0.34, 1.56, 0.64, 1)";
      }, 10);
    }
    if (monthYearEl) {
      monthYearEl.textContent = `${monthNames[d.getMonth()]} ${d.getFullYear()}`;
      monthYearEl.style.animation = "none";
      setTimeout(() => {
        monthYearEl.style.animation = "fadeInScale 300ms ease";
      }, 10);
    }
  }

  if (checkinPrevDayBtn && checkinDateEl) {
    checkinPrevDayBtn.addEventListener("click", () => {
      const newDate = shiftDateString(checkinDateEl.value, -1);
      checkinDateEl.value = newDate;
      updateDateDisplay(newDate);
      checkinDateEl.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }
  if (checkinNextDayBtn && checkinDateEl) {
    checkinNextDayBtn.addEventListener("click", () => {
      const newDate = shiftDateString(checkinDateEl.value, 1);
      checkinDateEl.value = newDate;
      updateDateDisplay(newDate);
      checkinDateEl.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }
  
  // Initialize date display
  if (checkinDateEl) {
    updateDateDisplay(checkinDateEl.value || todayDateString());
    // Make the date display card clickable
    const dateDisplayCard = document.querySelector(".date-display-card");
    if (dateDisplayCard) {
      dateDisplayCard.addEventListener("click", () => {
        checkinDateEl.showPicker?.() || checkinDateEl.focus();
      });
    }
  }
}

let cycleCardBound = false;

function initCycleCard() {
  const phaseEl = document.getElementById("cycle_phase");
  const dayEl = document.getElementById("cycle_day");
  if (!phaseEl || !dayEl) return;

  const syncFromHidden = () => {
    const isOn = (phaseEl.value || "").toLowerCase() === "menstrual";
    if (periodOnBtn && periodOffBtn) {
      periodOnBtn.setAttribute("aria-pressed", isOn ? "true" : "false");
      periodOffBtn.setAttribute("aria-pressed", isOn ? "false" : "true");
    }
    if (!isOn) {
      // hide symptom cards and reset values
      const cramps = document.getElementById("cramps");
      const bleeding = document.getElementById("bleeding");
      if (cramps && cramps.value !== "none") {
        cramps.value = "none";
        dispatchInput(cramps);
      }
      if (bleeding && bleeding.value !== "none") {
        bleeding.value = "none";
        dispatchInput(bleeding);
      }
      if (dayEl.value) {
        dayEl.value = "";
        dispatchInput(dayEl);
      }
      ["cramps", "bleeding"].forEach((id) => {
        const card = document.querySelector(`.meter[data-target="${id}"]`)?.closest(".dash-card");
        if (card) card.style.display = "none";
      });
    } else {
      ["cramps", "bleeding"].forEach((id) => {
        const card = document.querySelector(`.meter[data-target="${id}"]`)?.closest(".dash-card");
        if (card) card.style.display = "";
      });
      // Cycle day selector was removed; ensure we don't carry a stale hidden value.
      if (dayEl.value) {
        dayEl.value = "";
        dispatchInput(dayEl);
      }
    }
    updateReadiness();
  };

  const setOnPeriod = (isOn) => {
    phaseEl.value = isOn ? "menstrual" : "unknown";
    dispatchInput(phaseEl);
    syncFromHidden();
  };

  // Bind handlers once; always sync on init (e.g., after loading a different date)
  if (!cycleCardBound) {
    periodOnBtn?.addEventListener("click", () => setOnPeriod(true));
    periodOffBtn?.addEventListener("click", () => setOnPeriod(false));
    cycleCardBound = true;
  }

  syncFromHidden();
}

let dashboardController = null;

function initDashboard() {
  if (!checkinDashboard) return;
  if (dashboardController) {
    dashboardController.recomputeCols?.();
    return;
  }

  const LOCAL_LAYOUT_VERSION = 2;
  const allowedSizes = ["50", "75", "100"];
  let currentCols = 2;
  let defaultLayout = null;
  let saveTimer = null;
  let pendingLayout = null;

  const getLayoutKey = () => (userId ? `checkinLayout:${userId}` : null);

  // Fixed cards are pinned (not user-customizable). Example: the Save/Reset actions row.
  const isFixedCard = (card) => !!card?.dataset?.fixed;
  const pinFixedCards = () => {
    const fixed = [...checkinDashboard.querySelectorAll(".dash-card")].filter((c) => isFixedCard(c));
    fixed.forEach((c) => checkinDashboard.appendChild(c));
  };

  const colsForWidth = (w) => {
    // Keep the mental model simple: 4/3/2/1 columns depending on available width.
    // This matches the “2x2, 3x3, 4x4” feel the UI is going for (cards still span via 50/75/100%).
    if (w >= 980) return 4;
    if (w >= 720) return 3;
    if (w >= 520) return 2;
    return 1;
  };

  const pctToSpan = (pct) => {
    const p = Math.max(50, Math.min(100, Number(pct || 50)));
    // Use ceil so 75% doesn't get rounded down on 3-column layouts.
    return Math.max(1, Math.min(currentCols, Math.ceil((currentCols * p) / 100)));
  };

  const applySpans = () => {
    checkinDashboard.querySelectorAll(".dash-card").forEach((card) => {
      const size = card.dataset.size || "50";
      card.style.setProperty("--w", String(pctToSpan(size)));
    });
  };

  const recomputeCols = () => {
    const w = checkinDashboard.clientWidth;
    currentCols = colsForWidth(w);
    checkinDashboard.style.setProperty("--dash-cols", String(currentCols));
    applySpans();
    // After layout changes, keep meter fill lines aligned to the selected dots.
    requestAnimationFrame(() => syncAllMeterFills());
  };

  const serializeLayout = () => {
    const items = [...checkinDashboard.querySelectorAll(".dash-card")]
      .map((card) => {
        const id = card?.dataset?.cardId;
        if (!id) return null;
        if (isFixedCard(card)) return null;
        return { id, size: card.dataset.size || "50" };
      })
      .filter((it) => !!it && !!it.id);
    return { v: LOCAL_LAYOUT_VERSION, items };
  };

  const applyLayout = (layout) => {
    if (!layout?.items?.length) return;
    const map = new Map();
    [...checkinDashboard.querySelectorAll(".dash-card")].forEach((c) => map.set(c.dataset.cardId, c));
    const seen = new Set();
    layout.items.forEach((it) => {
      const card = map.get(it.id);
      if (!card) return;
      if (isFixedCard(card)) return;
      if (it.size) card.dataset.size = String(it.size);
      seen.add(it.id);
      checkinDashboard.appendChild(card);
    });
    // Any cards not present in the saved layout get appended at the end.
    map.forEach((card, id) => {
      if (!seen.has(id)) checkinDashboard.appendChild(card);
    });
    pinFixedCards();
    applySpans();
    requestAnimationFrame(() => syncAllMeterFills());
  };

  const captureDefaultLayout = () => {
    if (defaultLayout) return;
    defaultLayout = serializeLayout();
  };

  const saveLocal = (layout) => {
    const key = getLayoutKey();
    if (!key || !layout) return;
    safeSet(key, layout);
  };

  const queueSave = () => {
    const layout = serializeLayout();
    saveLocal(layout);
    if (!userId) return;
    pendingLayout = layout;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      const toSave = pendingLayout;
      pendingLayout = null;
      if (!toSave) return;
      try {
        await putProfileUiPrefs(userId, { checkin_layout: toSave });
      } catch (e) {
        console.error(e);
      }
    }, 450);
  };

  const flushSave = async () => {
    if (!userId || !pendingLayout) return;
    const toSave = pendingLayout;
    pendingLayout = null;
    clearTimeout(saveTimer);
    try {
      await putProfileUiPrefs(userId, { checkin_layout: toSave });
    } catch (e) {
      console.error(e);
    }
  };

  captureDefaultLayout();
  recomputeCols();
  window.addEventListener("resize", recomputeCols);

  // Customize mode toggle (pencil -> green check)
  if (checkinCustomizeBtn) {
    checkinCustomizeBtn.addEventListener("click", async () => {
      const editing = checkinDashboard.classList.toggle("editing");
      checkinCustomizeBtn.setAttribute("aria-pressed", editing ? "true" : "false");
      if (checkinResetLayoutBtn) checkinResetLayoutBtn.hidden = !editing;
      if (!editing) await flushSave();
    });
  }
  if (checkinResetLayoutBtn) {
    checkinResetLayoutBtn.addEventListener("click", () => {
      if (!checkinDashboard.classList.contains("editing")) return;
      if (!defaultLayout) captureDefaultLayout();
      applyLayout(defaultLayout);
      queueSave();
    });
  }

  // Drag
  let active = null;
  let placeholder = null;
  const isDragHandle = (e) => e.target?.closest?.(".dash-head");
  const cardFromEvent = (e) => e.target?.closest?.(".dash-card");

  // Resize by dragging the corner handle (snaps to 50/75/100)
  const snapToAllowedSize = (pct) => {
    const p = Number(pct || 0);
    let best = Number(allowedSizes[0] || 50);
    let bestDist = Infinity;
    allowedSizes.forEach((s) => {
      const v = Number(s);
      const d = Math.abs(p - v);
      if (d < bestDist) {
        bestDist = d;
        best = v;
      }
    });
    return String(best);
  };

  const beginResize = (card, e) => {
    const dashRect = checkinDashboard.getBoundingClientRect();
    const cardRect = card.getBoundingClientRect();
    card.classList.add("resizing");
    active = {
      type: "resize",
      card,
      startX: e.clientX,
      startCardW: cardRect.width,
      dashW: Math.max(1, dashRect.width),
      lastSize: String(card.dataset.size || "50"),
    };
  };

  const moveResize = (e) => {
    const card = active.card;
    const dx = e.clientX - Number(active.startX || 0);
    const targetW = Number(active.startCardW || 0) + dx;
    const pct = Math.max(35, Math.min(100, (targetW / Number(active.dashW || 1)) * 100));
    const next = snapToAllowedSize(pct);
    if (next !== active.lastSize) {
      active.lastSize = next;
      card.dataset.size = next;
      applySpans();
      requestAnimationFrame(() => syncAllMeterFills());
    }
  };

  const endResize = () => {
    const card = active.card;
    card.classList.remove("resizing");
    active = null;
    queueSave();
  };

  const beginDrag = (card, e) => {
    placeholder = document.createElement("div");
    placeholder.className = "dash-placeholder";
    placeholder.style.setProperty("--w", getComputedStyle(card).getPropertyValue("--w"));
    placeholder.style.setProperty("--h", getComputedStyle(card).getPropertyValue("--h"));
    checkinDashboard.insertBefore(placeholder, card.nextSibling);
    card.classList.add("dragging");
    const r = card.getBoundingClientRect();
    card.style.width = `${r.width}px`;
    card.style.height = `${r.height}px`;
    card.style.position = "fixed";
    card.style.left = `${r.left}px`;
    card.style.top = `${r.top}px`;
    card.style.zIndex = "1000";
    card.dataset._ox = `${e.clientX - r.left}`;
    card.dataset._oy = `${e.clientY - r.top}`;
    active = { type: "drag", card };
  };

  const moveDrag = (e) => {
    const card = active.card;
    const ox = Number(card.dataset._ox || 0);
    const oy = Number(card.dataset._oy || 0);
    card.style.left = `${e.clientX - ox}px`;
    card.style.top = `${e.clientY - oy}px`;

    const cards = [...checkinDashboard.querySelectorAll(".dash-card")].filter((c) => c !== card);
    let best = null;
    let bestDist = Infinity;
    cards.forEach((c) => {
      const r = c.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const cy = r.top + r.height / 2;
      const d = (e.clientX - cx) ** 2 + (e.clientY - cy) ** 2;
      if (d < bestDist) {
        bestDist = d;
        best = c;
      }
    });
    if (best) {
      const br = best.getBoundingClientRect();
      const before = e.clientY < br.top + br.height / 2;
      checkinDashboard.insertBefore(placeholder, before ? best : best.nextSibling);
    }
  };

  const endDrag = () => {
    const card = active.card;
    card.classList.remove("dragging");
    card.style.position = "";
    card.style.left = "";
    card.style.top = "";
    card.style.width = "";
    card.style.height = "";
    card.style.zIndex = "";
    checkinDashboard.insertBefore(card, placeholder);
    placeholder.remove();
    placeholder = null;
    active = null;
    pinFixedCards();
    queueSave();
  };

  checkinDashboard.addEventListener("pointerdown", (e) => {
    if (!checkinDashboard.classList.contains("editing")) return;

    // Resize: user drags the corner handle
    const resizeHandle = e.target?.closest?.(".dash-resize");
    if (resizeHandle) {
      const card = resizeHandle.closest?.(".dash-card");
      if (!card) return;
      if (isFixedCard(card)) return;
      beginResize(card, e);
      try {
        resizeHandle.setPointerCapture?.(e.pointerId);
      } catch (_) {}
      e.preventDefault();
      return;
    }

    // Drag: don't start dragging when interacting with controls inside cards
    if (e.target.closest("button, input, .meter-dot, .date-nav-btn")) return;
    if (!isDragHandle(e)) return;
    const card = cardFromEvent(e);
    if (!card) return;
    if (isFixedCard(card)) return;
    beginDrag(card, e);
    e.preventDefault();
  });

  window.addEventListener("pointermove", (e) => {
    if (!active) return;
    if (active.type === "drag") moveDrag(e);
    if (active.type === "resize") moveResize(e);
  });

  window.addEventListener("pointerup", () => {
    if (!active) return;
    if (active.type === "drag") endDrag();
    if (active.type === "resize") endResize();
  });

  dashboardController = {
    applyLayout,
    captureDefaultLayout,
    getDefaultLayout: () => defaultLayout,
    recomputeCols,
    queueSave,
    flushSave,
  };
}
function initMeter(meterEl) {
  if (!meterEl) return;
  const targetId = meterEl.dataset.target;
  const hidden = targetId ? document.getElementById(targetId) : null;
  if (!hidden) return;

  const dots = [...meterEl.querySelectorAll(".meter-dot")];
  const fill = meterEl.querySelector(".meter-fill");
  // Pill lives in the card header (outside the `.meter` element).
  const pill = meterEl.closest(".dash-card")?.querySelector?.("[data-meter-pill]") || null;

  const setValue = (value, { focusDot = false } = {}) => {
    const v = value ?? "";
    hidden.value = v;
    dispatchInput(hidden);
    let idx = dots.findIndex((d) => (d.dataset.value ?? "") === v);
    if (idx < 0) {
      const fallback = METER_DEFAULTS[targetId] || (dots[0]?.dataset.value ?? "");
      idx = Math.max(0, dots.findIndex((d) => (d.dataset.value ?? "") === fallback));
      hidden.value = dots[idx]?.dataset.value ?? fallback;
      dispatchInput(hidden);
    }
    if (fill) updateMeterFillToSelectedDot(meterEl, dots, fill, idx);
    if (pill) pill.textContent = formatMeterValue(targetId, hidden.value);
    dots.forEach((dot, i) => {
      const is = i === idx;
      dot.setAttribute("aria-checked", is ? "true" : "false");
      if (focusDot && is) dot.focus?.();
    });
    if (targetId === "stress") setOrbSpeedFromStress(v);
  };

  meterEl.addEventListener("click", (e) => {
    const dot = e.target?.closest?.(".meter-dot");
    if (!dot) return;
    setValue(dot.dataset.value ?? "");
  });

  meterEl.addEventListener("keydown", (e) => {
    const keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];
    if (!keys.includes(e.key)) return;
    e.preventDefault();
    const selectedIdx = Math.max(0, dots.findIndex((d) => d.getAttribute("aria-checked") === "true"));
    let idx = selectedIdx;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") idx = Math.min(selectedIdx + 1, dots.length - 1);
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") idx = Math.max(selectedIdx - 1, 0);
    if (e.key === "Home") idx = 0;
    if (e.key === "End") idx = dots.length - 1;
    setValue(dots[idx]?.dataset.value ?? "", { focusDot: true });
  });

  // Init from hidden value (or default)
  const initial = (hidden.value || "").toLowerCase() || METER_DEFAULTS[targetId] || "";
  setValue(initial, { focusDot: false });
}

function titleFromChoice(targetId, value) {
  const v = (value || "").toString();
  if (targetId === "location") {
    const m = {
      home: "HOME",
      outside: "OUTDOORS",
      park: "PARK",
      trail: "TRAIL",
      gym: "GYM",
      studio: "STUDIO",
      pool: "POOL",
    };
    return m[v] || (v ? v.toUpperCase() : "—");
  }
  if (targetId === "preference") {
    const m = {
      gentle: "GENTLE",
      yoga: "YOGA",
      pilates: "PILATES",
      dance: "DANCE",
      strength: "STRENGTH",
      cardio: "CARDIO",
      boxing: "BOXING",
      swim: "SWIM",
      mobility: "MOBILITY",
      recovery: "RECOVERY",
    };
    return m[v] || (v ? v.toUpperCase() : "—");
  }
  if (targetId === "goal_hint") {
    const m = {
      "feel better": "FEEL BETTER",
      "reduce stress": "REDUCE STRESS",
      "build endurance": "ENDURANCE",
      "build strength": "STRENGTH",
      "improve mobility": "MOBILITY",
    };
    return m[v] || (v ? v.toUpperCase() : "—");
  }
  return v ? v.toUpperCase() : "—";
}

function parseJsonArraySafe(raw) {
  try {
    const v = JSON.parse(String(raw || "[]"));
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

function syncChoiceGroup(groupEl) {
  if (!groupEl) return;
  const targetId = groupEl.dataset.target;
  const hidden = targetId ? document.getElementById(targetId) : null;
  if (!hidden) return;

  const multi = groupEl.dataset.multi === "true";
  const buttons = [...groupEl.querySelectorAll(".choice-pill")];
  if (!buttons.length) return;

  let selected = new Set();
  if (multi) {
    selected = new Set(parseJsonArraySafe(hidden.value).map((x) => String(x).toLowerCase()).filter(Boolean));
  } else {
    selected = new Set([(hidden.value || "").toLowerCase()].filter(Boolean));
  }

  buttons.forEach((btn) => {
    const v = String(btn.dataset.value || "").toLowerCase();
    const on = selected.has(v);
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  });

  const pill = groupEl.closest(".dash-card")?.querySelector?.(`[data-choice-pill="${targetId}"]`);
  if (pill) {
    if (multi) {
      const n = selected.size;
      pill.textContent = n ? `${n} SELECTED` : "NONE";
    } else {
      pill.textContent = titleFromChoice(targetId, hidden.value);
    }
  }
}

function bindChoiceGroups() {
  document.querySelectorAll("[data-choice-group]").forEach((groupEl) => {
    if (groupEl.dataset.bound === "true") return;
    groupEl.dataset.bound = "true";

    const targetId = groupEl.dataset.target;
    const hidden = targetId ? document.getElementById(targetId) : null;
    if (!hidden) return;

    const multi = groupEl.dataset.multi === "true";

    groupEl.addEventListener("click", (e) => {
      const btn = e.target?.closest?.(".choice-pill");
      if (!btn) return;
      const v = String(btn.dataset.value || "").trim();
      if (!v) return;

      if (!multi) {
        hidden.value = v;
        dispatchInput(hidden);
        syncChoiceGroup(groupEl);
        return;
      }

      const cur = new Set(parseJsonArraySafe(hidden.value).map((x) => String(x)).filter(Boolean));
      if (cur.has(v)) cur.delete(v);
      else cur.add(v);
      hidden.value = JSON.stringify([...cur]);
      dispatchInput(hidden);
      syncChoiceGroup(groupEl);
    });
  });

  // Initial sync
  document.querySelectorAll("[data-choice-group]").forEach((groupEl) => syncChoiceGroup(groupEl));
}

function updateMeterFillToSelectedDot(meterEl, dots, fillEl, idx) {
  if (!meterEl || !fillEl || !Array.isArray(dots) || !dots.length) return;
  const trackEl = meterEl.querySelector?.(".meter-track");
  if (!trackEl) return;

  const safeIdx = Math.max(0, Math.min(dots.length - 1, Number(idx || 0)));
  const dot = dots[safeIdx];
  if (!dot) return;

  const trackRect = trackEl.getBoundingClientRect();
  const dotRect = dot.getBoundingClientRect();
  // Fill starts at the `left` inset defined in CSS so it aligns to the track.
  const fillLeft = parseFloat(getComputedStyle(fillEl).left || "0") || 0;
  const startX = trackRect.left + fillLeft;
  const endX = dotRect.left + dotRect.width / 2;

  const widthPx = Math.max(0, endX - startX);
  const maxWidth = Math.max(0, trackRect.width - fillLeft);
  fillEl.style.width = `${Math.min(widthPx, maxWidth)}px`;
}

function syncAllMeterFills() {
  document.querySelectorAll(".meter[data-target]").forEach((meterEl) => {
    const dots = [...meterEl.querySelectorAll(".meter-dot")];
    const fill = meterEl.querySelector(".meter-fill");
    if (!fill || !dots.length) return;
    const selectedIdx = Math.max(0, dots.findIndex((d) => d.getAttribute("aria-checked") === "true"));
    updateMeterFillToSelectedDot(meterEl, dots, fill, selectedIdx);
  });
}

let checkinLoadTimer = null;

function scheduleLoadCheckinForSelectedDateTime() {
  if (checkinLoadTimer) clearTimeout(checkinLoadTimer);
  checkinLoadTimer = setTimeout(() => {
    loadCheckinForSelectedDateTime().catch((e) => console.warn("checkin load failed", e));
  }, 160);
}

async function loadCheckinForSelectedDateTime() {
  if (!userId || !checkinDateEl) return;
  const selectedDate = checkinDateEl.value || todayDateString();
  const selectedTime = checkinTimeEl?.value || minutesToTimeString(Number(checkinClockRange?.value || 0)) || "08:00";
  try {
    const res = await apiFetch(
      `/checkin/day?user_id=${encodeURIComponent(userId)}&date=${encodeURIComponent(selectedDate)}&checkin_time=${encodeURIComponent(selectedTime)}`
    );
    if (res.status === 404) {
      // No check-in at that time; reset the form fields (but keep the selected date/time).
      if (checkinResetBtn) checkinResetBtn.click();
      return;
    }
    if (!res.ok) throw new Error("checkin load failed");
    const data = await res.json();
    applyStateToCheckinUI(data?.user_state || {});
    updateReadiness();
    initCycleCard();
  } catch (e) {
    console.error(e);
  }
}

function avatarFor(id) {
  const seed = avatarMap[id] || id || "profile";
  const h = hashId(seed);
  const bg = avatarGradients[h % avatarGradients.length];
  const emoji = avatarEmojis[h % avatarEmojis.length];
  return { bg, emoji };
}

function setAvatar(seed) {
  avatarSeed = seed;
  currentAvatarSeed = seed;
  const { bg, emoji } = avatarFor(seed);
  avatarPreview.style.background = bg;
  avatarPreview.textContent = emoji;
}

function cacheAvatarSeed(profileId, seed) {
  if (!profileId || !seed) return;
  avatarMap[profileId] = seed;
  localStorage.setItem(AVATAR_STORE_KEY, JSON.stringify(avatarMap));
}

async function persistAvatarSeed(profileId, seed) {
  if (!profileId || !seed) return;
  cacheAvatarSeed(profileId, seed);
  try {
    await putProfileUiPrefs(profileId, { avatar_seed: seed });
  } catch (e) {
    console.error(e);
  }
}

function setProfileModalCopy(isEdit) {
  if (!profileModalTitle || !profileModalSub) return;
  if (isEdit) {
    profileModalTitle.textContent = "Edit profile";
    profileModalSub.textContent = "Update details for this profile.";
  } else {
    profileModalTitle.textContent = "Add a profile";
    profileModalSub.textContent = "Create a space for someone new.";
  }
}

function clearPinInputs(boxes = []) {
  boxes.forEach((b) => {
    b.value = "";
    b.dataset.digit = "";
    b.classList.remove("filled");
  });
}

function readPinFromBoxes(boxes = []) {
  return boxes.map((b) => (b.dataset.digit || "").trim()).join("");
}

function resetPinButton() {
  if (!setPinBtn) return;
  setPinBtn.textContent = "Set PIN";
  setPinBtn.classList.remove("success");
}

function setPinButtonState(hasExistingPin = false) {
  resetPinButton();
  if (hasExistingPin && setPinBtn) {
    setPinBtn.textContent = "Change PIN";
    setPinBtn.classList.add("success");
  }
}

function markPinSet() {
  if (!setPinBtn) return;
  setPinBtn.textContent = "PIN set ✓";
  setPinBtn.classList.add("success");
  editingProfileHasPin = true;
}

function showPinSetupError(message = "") {
  if (!pinSetupError) return;
  pinSetupError.textContent = message;
  pinSetupError.classList.add("show");
}

function hidePinSetupError() {
  if (!pinSetupError) return;
  pinSetupError.textContent = "";
  pinSetupError.classList.remove("show");
}

function handlePinSetupMaybeSubmit() {
  if (!pinSetupPrimaryBoxes.length || !pinSetupConfirmBoxes.length) return;
  const primary = readPinFromBoxes(pinSetupPrimaryBoxes);
  const confirm = readPinFromBoxes(pinSetupConfirmBoxes);
  if (primary.length === 4 && confirm.length === 4) {
    if (primary === confirm) {
      pendingPin = primary;
      hidePinSetupError();
      markPinSet();
      closePinSetupModal();
      setTimeout(() => setPinBtn?.focus(), 0);
    } else {
      showPinSetupError("PINs do not match. Try again.");
      clearPinInputs(pinSetupConfirmBoxes);
      pinSetupConfirmBoxes[0]?.focus();
    }
  }
}

function bindPinSetupHandlers() {
  if (pinSetupHandlersBound || !pinSetupPrimaryBoxes.length || !pinSetupConfirmBoxes.length) return;
  const wire = (boxes) => {
    boxes.forEach((box, idx) => {
      box.type = "text";
      box.autocomplete = "one-time-code";
      box.inputMode = "numeric";
      box.maxLength = 1;
      box.pattern = "[0-9]*";
      box.addEventListener("input", (e) => {
        const val = e.target.value.replace(/[^0-9]/g, "").slice(0, 1);
        e.target.dataset.digit = val;
        e.target.value = val ? "✱" : "";
        e.target.classList.toggle("filled", !!val);
        if (val && idx < boxes.length - 1) boxes[idx + 1].focus();
        hidePinSetupError();
        handlePinSetupMaybeSubmit();
      });
      box.addEventListener("keydown", (e) => {
        if (e.key === "Backspace" && !e.target.value && idx > 0) {
          boxes[idx - 1].focus();
        }
        hidePinSetupError();
      });
    });
  };

  wire(pinSetupPrimaryBoxes);
  wire(pinSetupConfirmBoxes);
  pinSetupHandlersBound = true;
}

function openPinSetupModal() {
  if (!pinSetupModal) return;
  bindPinSetupHandlers();
  hidePinSetupError();
  clearPinInputs(pinSetupPrimaryBoxes);
  clearPinInputs(pinSetupConfirmBoxes);
  pinSetupModal.classList.add("show");
  pinSetupModal.setAttribute("aria-hidden", "false");
  pinSetupPrimaryBoxes[0]?.focus();
}

function closePinSetupModal() {
  if (!pinSetupModal) return;
  pinSetupModal.classList.remove("show");
  pinSetupModal.setAttribute("aria-hidden", "true");
}

async function verifyExistingPinBeforeReset() {
  if (!editingProfileId || !editingProfileHasPin) return true;

  const previousPending = pendingPin;
  const pin = await promptPin();
  if (pin === null) {
    pendingPin = previousPending;
    clearPinInputs(pinBoxes);
    return false;
  }

  try {
    const res = await apiFetch("/profiles/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: editingProfileId, pin }),
    });
    if (!res.ok) throw new Error("invalid pin");
    return true;
  } catch (err) {
    console.error(err);
    alert("Current PIN is incorrect.");
    return false;
  } finally {
    pendingPin = previousPending;
    clearPinInputs(pinBoxes);
  }
}

async function handleSetPinClick() {
  const verified = await verifyExistingPinBeforeReset();
  if (!verified) return;
  openPinSetupModal();
}

function bindPinPromptHandlers() {
  if (pinHandlersBound || !pinBoxes.length) return;
  pinBoxes.forEach((box, idx) => {
    // Ensure masking uses our custom star instead of the default password dot
    box.type = "text";
    box.autocomplete = "one-time-code";
    box.inputMode = "numeric";
    box.maxLength = 1;
    box.pattern = "[0-9]*";
    box.addEventListener("input", (e) => {
      const val = e.target.value.replace(/[^0-9]/g, "").slice(0, 1);
      e.target.dataset.digit = val;
      e.target.value = val ? "✱" : "";
      e.target.classList.toggle("filled", !!val);
      if (val && idx < pinBoxes.length - 1) pinBoxes[idx + 1].focus();
      maybeSubmitPin();
    });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Backspace" && !e.target.value && idx > 0) {
        pinBoxes[idx - 1].focus();
      }
    });
  });
  pinHandlersBound = true;
}

function settlePinPrompt(value) {
  closePinPrompt();
  if (!pinPromptResolver) return;
  pendingPin = value || "";
  const resolver = pinPromptResolver;
  pinPromptResolver = null;
  resolver(value);
}

function cancelPinPrompt() {
  settlePinPrompt(null);
}

function maybeSubmitPin() {
  if (!pinPromptResolver) return;
  const val = pinBoxes.map((b) => (b.dataset.digit || "").trim()).join("");
  if (val.length === 4) {
    settlePinPrompt(val);
  }
}

function promptPin() {
  return new Promise((resolve) => {
    if (!pinModal || !pinPromptGrid || !pinBoxes.length) return resolve(null);

    pinPromptResolver = resolve;
    pendingPin = "";
    bindPinPromptHandlers();

    pinBoxes.forEach((b) => {
      b.value = "";
      b.dataset.digit = "";
      b.classList.remove("filled");
    });
    pinModal.classList.add("show");
    pinModal.setAttribute("aria-hidden", "false");
    pinBoxes[0]?.focus();

    if (closePinModalBtn) closePinModalBtn.onclick = () => cancelPinPrompt();
    pinModal.addEventListener(
      "click",
      (e) => {
        if (e.target === pinModal) cancelPinPrompt();
      },
      { once: true }
    );
  });
}

function closePinPrompt() {
  if (!pinModal) return;
  pinModal.classList.remove("show");
  pinModal.setAttribute("aria-hidden", "true");
}

function showGate() {
  if (!profileGate) return;
  profileGate.classList.add("show");
  profileGate.style.display = "flex";
  document.body.classList.add("gate-open");
}

function hideGate() {
  if (!profileGate) return;
  profileGate.classList.remove("show");
  profileGate.style.display = "none";
  document.body.classList.remove("gate-open");
}

function clearPinGrid() {
  pendingPin = "";
  clearPinInputs(pinBoxes);
  clearPinInputs(pinSetupPrimaryBoxes);
  clearPinInputs(pinSetupConfirmBoxes);
  hidePinSetupError();
  resetPinButton();
  closePinSetupModal();
}

function getPinValue() {
  return pendingPin;
}

function isGateOpen() {
  return document.body.classList.contains("gate-open") || profileGate?.classList.contains("show");
}

async function verifyProfileSession(profile) {
  if (!profile) return false;
  let pin = null;
  if (profile.pin_required) {
    pin = await promptPin();
    if (pin === null) return false;
  }
  try {
    const res = await apiFetch("/profiles/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: profile.user_id, pin }),
    });
    if (!res.ok) {
      alert("PIN invalid");
      return false;
    }
    // Cache CSRF token for cases where the frontend is served from a different host
    // than the backend (document.cookie can't read backend cookies across hosts).
    try {
      const data = await res.json();
      if (data?.csrf_token) localStorage.setItem(CSRF_STORE_KEY, String(data.csrf_token));
    } catch {
      // ignore
    }
    return true;
  } catch (e) {
    console.error(e);
    alert("Unable to verify profile");
    return false;
  }
}

function renderManageList(profiles) {
  clearEl(manageList);
  if (!profiles.length) {
    const add = document.createElement("div");
    add.className = "manage-row";
    const msg = document.createElement("div");
    msg.className = "text-dim";
    msg.textContent = "Add your first profile.";
    add.appendChild(msg);
    manageList.appendChild(add);
    return;
  }
  profiles.forEach((p) => {
    const isActiveProfile = !!userId && p.user_id === userId;
    const row = document.createElement("div");
    row.className = "manage-row";
    const avatar = document.createElement("div");
    avatar.className = "manage-avatar";
    const { bg, emoji } = avatarFor(p.user_id);
    avatar.style.background = bg;
    avatar.textContent = emoji;
    const info = document.createElement("div");
    info.className = "manage-info";
    const nameEl = document.createElement("div");
    nameEl.className = "manage-name";
    nameEl.textContent = p.name;
    info.appendChild(nameEl);
    const actions = document.createElement("div");
    actions.className = "manage-actions";
    const editBtn = document.createElement("button");
    editBtn.className = "ghost small";
    editBtn.textContent = "Edit";
    if (!isActiveProfile) {
      editBtn.title = "Sign in to this profile to edit";
    }
    editBtn.addEventListener("click", async () => {
      const gateOpen = isGateOpen();
      if (!isActiveProfile) {
        if (userId && userId !== p.user_id) {
          const ok = confirm(
            "To edit this profile, you must switch sessions to it. This will sign you out of your current profile. Continue?"
          );
          if (!ok) return;
          await selectProfile(p);
        } else if (gateOpen) {
          const ok = await verifyProfileSession(p);
          if (!ok) return;
          // Stay on the gate; do not activate/load the full app UI.
        } else {
          await selectProfile(p);
        }
      }
      // If we switched via selectProfile, ensure we are actually signed in.
      if (!gateOpen && (!userId || userId !== p.user_id)) return;
      closeManageModal();
      editingProfileId = p.user_id;
      editingProfileHasPin = !!p.pin_required;
      profileNameEl.value = p.name;
      clearPinGrid();
      setPinButtonState(editingProfileHasPin);
      profileForm.querySelector("button[type='submit']").textContent = "Save";
      const seed = avatarMap[p.user_id] || p.user_id;
      setAvatar(seed);
      setProfileModalCopy(true);
      profileModal.classList.add("show");
      profileModal.setAttribute("aria-hidden", "false");
      profileNameEl.focus();
    });
    const delBtn = document.createElement("button");
    delBtn.className = "ghost small danger";
    delBtn.textContent = "Delete";
    if (!isActiveProfile) delBtn.title = "Sign in to this profile to delete";
    delBtn.addEventListener("click", async () => {
      const gateOpen = isGateOpen();
      if (!isActiveProfile) {
        if (userId && userId !== p.user_id) {
          const ok = confirm(
            "To delete this profile, you must switch sessions to it. This will sign you out of your current profile. Continue?"
          );
          if (!ok) return;
          await selectProfile(p);
        } else if (gateOpen) {
          const ok = await verifyProfileSession(p);
          if (!ok) return;
          // Stay on the gate; do not activate/load the full app UI.
        } else {
          await selectProfile(p);
        }
      }
      // If we switched via selectProfile, ensure we are actually signed in.
      if (!gateOpen && (!userId || userId !== p.user_id)) return;
      if (!confirm("Delete this profile?")) return;
      try {
        const res = await apiFetch(`/profiles/${encodeURIComponent(p.user_id)}`, {
          method: "DELETE",
        });
        if (!res.ok) {
          const msg = await res.text();
          throw new Error(msg || "delete failed");
        }
        const list = await fetchProfiles();
        renderManageList(list);
        // If you deleted the active profile, sign out and return to gate.
        if (!gateOpen && userId === p.user_id) {
          closeManageModal();
          signOut();
        }
      } catch (err) {
        console.error(err);
        alert("Could not delete profile");
      }
    });
    actions.appendChild(editBtn);
    actions.appendChild(delBtn);
    row.appendChild(avatar);
    row.appendChild(info);
    row.appendChild(actions);
    manageList.appendChild(row);
  });
}

function openProfileModal() {
  if (profilesCache.length >= 5) {
    alert("You can have up to 5 profiles.");
    return;
  }
  setProfileModalCopy(false);
  avatarSeed = crypto.randomUUID ? crypto.randomUUID() : String(Date.now());
  setAvatar(avatarSeed);
  editingProfileId = null;
  editingProfileHasPin = false;
  profileForm.querySelector("button[type='submit']").textContent = "Create";
  profileForm.reset();
  clearPinGrid();
  setPinButtonState(false);
  profileModal.classList.add("show");
  profileModal.setAttribute("aria-hidden", "false");
  profileNameEl.focus();
}

function closeProfileModal() {
  profileModal.classList.remove("show");
  profileModal.setAttribute("aria-hidden", "true");
}

function signOut() {
  userId = null;
  editingProfileId = null;
  editingProfileHasPin = false;
  localStorage.removeItem("profileId");
  localStorage.removeItem("profileName");
  localStorage.removeItem(CSRF_STORE_KEY);
  activeProfile.textContent = "";
  updateProfileMenuButton();
  showGate();

  // Best-effort server logout (don't block UI)
  apiFetch("/auth/logout", { method: "POST" }).catch((e) => console.warn("logout failed", e));
}

function updateProfileMenuButton() {
  if (!profileMenuBtn) return;
  clearEl(profileMenuBtn);
  const chip = document.createElement("span");
  chip.className = "profile-chip";
  const chevron = document.createElement("span");
  chevron.className = "chevron";
  chevron.textContent = "▾";

  if (!userId) {
    chip.textContent = "🙂";
    profileMenuBtn.appendChild(chip);
    profileMenuBtn.appendChild(chevron);
    return;
  }

  const { bg, emoji } = avatarFor(userId);
  chip.style.background = bg;
  chip.textContent = emoji;
  profileMenuBtn.appendChild(chip);
  profileMenuBtn.appendChild(chevron);
}

function setActiveTab(tab) {
  const target = tab || "home";
  tabButtons.forEach((btn) => {
    const isActive = btn.dataset.tab === target;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-selected", isActive ? "true" : "false");
    if (isActive) {
      btn.removeAttribute("tabindex");
    } else {
      btn.setAttribute("tabindex", "-1");
    }
  });
  tabPanels.forEach((panel) => {
    const isMatch = panel.dataset.tabPanel === target;
    panel.classList.toggle("active", isMatch);
    panel.setAttribute("aria-hidden", isMatch ? "false" : "true");
  });
  if (target === "assistant") {
    maybeAddAssistantCheckinContext();
  }
  if (target === "home") {
    // When the home panel becomes visible, recompute spans + re-align meter fills.
    dashboardController?.recomputeCols?.();
    requestAnimationFrame(() => syncAllMeterFills());
  }
  if (target === "trends") {
    // Trends is our “showcase” dashboard — load a bigger window so multi-year demo data shows up.
    // (Backend cap is 2000, so this remains safe.)
    fetchHistory(1200);
  }
}

function bindUiInteractions() {
  if (uiHandlersBound) return;

  if (manageProfilesBtn) {
    manageProfilesBtn.addEventListener("click", async () => {
      const list = await fetchProfiles();
      openManageModal(list);
    });
  }
  if (profileMenuBtn) {
    profileMenuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!profileMenu) return;
      const isOpen = profileMenu.classList.contains("show");
      profileMenu.classList.toggle("show", !isOpen);
      profileMenu.setAttribute("aria-hidden", isOpen ? "true" : "false");
    });
  }
  if (menuSwitch) {
    menuSwitch.addEventListener("click", () => {
      if (profileMenu) {
        profileMenu.classList.remove("show");
        profileMenu.setAttribute("aria-hidden", "true");
      }
      showGate();
    });
  }
  if (menuSignOut) {
    menuSignOut.addEventListener("click", () => {
      if (profileMenu) {
        profileMenu.classList.remove("show");
        profileMenu.setAttribute("aria-hidden", "true");
      }
      signOut();
    });
  }
  if (menuEdit) {
    menuEdit.addEventListener("click", () => {
      if (profileMenu) {
        profileMenu.classList.remove("show");
        profileMenu.setAttribute("aria-hidden", "true");
      }
      if (!userId) {
        alert("Select a profile first");
        return;
      }
      const found = profilesCache.find((p) => p.user_id === userId);
      if (!found) return;
      editingProfileId = found.user_id;
      editingProfileHasPin = !!found.pin_required;
      profileNameEl.value = found.name;
      const seed = avatarMap[found.user_id] || found.user_id;
      setAvatar(seed);
      clearPinGrid();
      setPinButtonState(editingProfileHasPin);
      profileForm.querySelector("button[type='submit']").textContent = "Save";
      setProfileModalCopy(true);
      profileModal.classList.add("show");
      profileModal.setAttribute("aria-hidden", "false");
      profileNameEl.focus();
    });
  }
  if (closeModalBtn) closeModalBtn.addEventListener("click", closeProfileModal);
  if (profileModal) {
    profileModal.addEventListener("click", (e) => {
      if (e.target === profileModal) closeProfileModal();
    });
  }
  if (closeManageModalBtn) closeManageModalBtn.addEventListener("click", closeManageModal);
  if (manageModal) {
    manageModal.addEventListener("click", (e) => {
      if (e.target === manageModal) closeManageModal();
    });
  }
  if (setPinBtn) setPinBtn.addEventListener("click", handleSetPinClick);
  if (closePinSetupModalBtn) closePinSetupModalBtn.addEventListener("click", closePinSetupModal);
  if (pinSetupModal) {
    pinSetupModal.addEventListener("click", (e) => {
      if (e.target === pinSetupModal) closePinSetupModal();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeProfileModal();
      closeManageModal();
      if (avatarModal) {
        avatarModal.classList.remove("show");
        avatarModal.setAttribute("aria-hidden", "true");
      }
      if (profileMenu) {
        profileMenu.classList.remove("show");
        profileMenu.setAttribute("aria-hidden", "true");
      }
      closePinSetupModal();
      cancelPinPrompt();
    }
  });
  document.addEventListener("click", (e) => {
    if (profileMenu && profileMenu.classList.contains("show")) {
      const within = profileMenu.contains(e.target) || profileMenuBtn.contains(e.target);
      if (!within) {
        profileMenu.classList.remove("show");
        profileMenu.setAttribute("aria-hidden", "true");
      }
    }
  });

  if (tabButtons.length) {
    tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => setActiveTab(btn.dataset.tab || "home"));
    });
    const initialTab =
      document.querySelector(".tab-btn.active")?.dataset.tab ||
      tabButtons[0]?.dataset.tab ||
      "home";
    setActiveTab(initialTab);
  }

  if (avatarPreview && avatarModal) {
    avatarPreview.addEventListener("click", () => {
      avatarModal.classList.add("show");
      avatarModal.setAttribute("aria-hidden", "false");
    });
  }
  if (closeAvatarModalBtn) {
    closeAvatarModalBtn.addEventListener("click", () => {
      avatarModal.classList.remove("show");
      avatarModal.setAttribute("aria-hidden", "true");
    });
  }
  if (avatarModal) {
    avatarModal.addEventListener("click", (e) => {
      if (e.target === avatarModal) {
        avatarModal.classList.remove("show");
        avatarModal.setAttribute("aria-hidden", "true");
      }
    });
    if (avatarGrid) {
      clearEl(avatarGrid);
      avatarSeeds.forEach((seed, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "avatar-option";
        const { bg, emoji } = avatarFor(seed);
        btn.style.background = bg;
        btn.textContent = emoji;
        btn.addEventListener("click", () => {
          setAvatar(seed + idx);
          avatarModal.classList.remove("show");
          avatarModal.setAttribute("aria-hidden", "true");
        });
        avatarGrid.appendChild(btn);
      });
    }
  }

  uiHandlersBound = true;
}

function openManageModal(profiles) {
  renderManageList(profiles);
  manageModal.classList.add("show");
  manageModal.setAttribute("aria-hidden", "false");
}

function closeManageModal() {
  manageModal.classList.remove("show");
  manageModal.setAttribute("aria-hidden", "true");
}

function addMessage(text, role = "assistant", extraNode = null) {
  const msg = document.createElement("div");
  msg.className = `message ${role} enter`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  msg.appendChild(bubble);
  if (extraNode) bubble.appendChild(extraNode);
  chatPane.appendChild(msg);
  chatPane.scrollTop = chatPane.scrollHeight;
  setTimeout(() => msg.classList.remove("enter"), 280);
}

function assistantGreeting() {
  const h = new Date().getHours();
  const greet = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  return `${greet} 🌱 How are you feeling right now?`;
}

function clearAssistantChat({ confirmFirst = true } = {}) {
  if (!chatPane) return;

  const msgCount = chatPane.querySelectorAll(".message").length;
  if (confirmFirst && msgCount > 1) {
    const ok = window.confirm("Start a new chat? This will clear messages in the Assistant tab.");
    if (!ok) return;
  }

  clearEl(chatPane);
  assistantContextShownKey = null;

  if (inputEl) inputEl.value = "";
  // Clear only the draft message (avoid triggering check-in autosave).
  const draft = safeGet(CACHE_KEYS.uiDraft, null) || { topic: topicSelect?.value || "", message: "", checkin: {} };
  if (!draft.checkin) draft.checkin = {};
  draft.message = "";
  safeSet(CACHE_KEYS.uiDraft, draft);

  addMessage(assistantGreeting(), "assistant");
  maybeAddAssistantCheckinContext();
  inputEl?.focus?.();
}

function addTypingIndicator() {
  const msg = document.createElement("div");
  msg.className = "message assistant enter typing";
  const bubble = document.createElement("div");
  bubble.className = "bubble typing-bubble";
  const d1 = document.createElement("span");
  d1.className = "typing-dot";
  const d2 = document.createElement("span");
  d2.className = "typing-dot";
  const d3 = document.createElement("span");
  d3.className = "typing-dot";
  bubble.appendChild(d1);
  bubble.appendChild(d2);
  bubble.appendChild(d3);
  msg.appendChild(bubble);
  chatPane.appendChild(msg);
  chatPane.scrollTop = chatPane.scrollHeight;
  setTimeout(() => msg.classList.remove("enter"), 280);
  return msg;
}

function maybeAddAssistantCheckinContext() {
  if (!userId || !chatPane) return;
  const dateStr = checkinDateEl?.value || todayDateString();
  const key = `${userId}|${dateStr}`;
  if (assistantContextShownKey === key) return;
  assistantContextShownKey = key;

  const energy = document.getElementById("energy")?.value || "";
  const sleep = document.getElementById("sleep")?.value || "";
  const stress = document.getElementById("stress")?.value || "";
  const cramps = document.getElementById("cramps")?.value || "";
  const bleeding = document.getElementById("bleeding")?.value || "";
  const time = document.getElementById("timeAvailable")?.value || "";

  const any =
    energy ||
    sleep ||
    stress ||
    (cramps && cramps !== "none") ||
    (bleeding && bleeding !== "none") ||
    time;

  if (!any) {
    addMessage(`No check-in saved for ${dateStr} yet. Want to do one in the Check-in tab?`, "assistant");
    return;
  }

  const bits = [];
  if (energy) bits.push(`energy: ${energy}`);
  if (sleep) bits.push(`sleep: ${sleep}`);
  if (stress) bits.push(`stress: ${stress}`);
  if (cramps && cramps !== "none") bits.push(`cramps: ${cramps}`);
  if (bleeding && bleeding !== "none") bits.push(`bleeding: ${bleeding}`);
  if (time) bits.push(`time: ${time}m`);
  addMessage(
    `I can use your ${dateStr} check-in (${bits.join(" · ")}) for suggestions. What do you feel like today?`,
    "assistant"
  );
}

function renderSuggestion(suggestion) {
  const card = document.createElement("div");
  card.className = "suggestion-card";

  const primary = suggestion?.primary || {};
  const backup = suggestion?.backup || {};
  const minimum = suggestion?.minimum || {};

  const header = document.createElement("div");
  const strong = document.createElement("strong");
  strong.textContent = primary.activity || "Suggestion";
  header.appendChild(strong);
  const meta = document.createElement("span");
  const dur = primary.duration_min != null ? String(primary.duration_min) : "?";
  const intensity = primary.intensity ? String(primary.intensity) : "?";
  meta.textContent = ` · ${dur} min · ${intensity}`;
  header.appendChild(meta);
  card.appendChild(header);

  const why = document.createElement("div");
  why.className = "text-dim";
  why.textContent = `Why: ${suggestion?.why || ""}`;
  card.appendChild(why);

  const pillsWrap = document.createElement("div");
  pillsWrap.className = "pill-row";
  const pill1 = document.createElement("span");
  pill1.className = "pill";
  pill1.textContent = `Backup: ${backup.activity || "—"}`;
  const pill2 = document.createElement("span");
  pill2.className = "pill";
  pill2.textContent = `Minimum: ${minimum.activity || "—"}`;
  pillsWrap.appendChild(pill1);
  pillsWrap.appendChild(pill2);
  card.appendChild(pillsWrap);

  const blocks = suggestion?.session?.blocks || [];
  if (Array.isArray(blocks) && blocks.length) {
    const plan = document.createElement("div");
    plan.className = "suggestion-plan";
    const planLabel = document.createElement("div");
    planLabel.className = "text-dim";
    planLabel.textContent = "Session plan";
    plan.appendChild(planLabel);

    blocks.forEach((b) => {
      const block = document.createElement("div");
      block.className = "plan-block";
      const head = document.createElement("div");
      head.className = "plan-head";
      const headStrong = document.createElement("strong");
      headStrong.textContent = String(b?.name || "MAIN").toUpperCase();
      head.appendChild(headStrong);
      const headMeta = document.createElement("span");
      headMeta.textContent = ` · ${b?.duration_min ?? "?"} min`;
      head.appendChild(headMeta);
      block.appendChild(head);

      const steps = Array.isArray(b?.steps) ? b.steps : [];
      if (steps.length) {
        const ul = document.createElement("ul");
        ul.className = "plan-steps";
        steps.forEach((s) => {
          const li = document.createElement("li");
          li.textContent = String(s || "");
          ul.appendChild(li);
        });
        block.appendChild(ul);
      }
      plan.appendChild(block);
    });
    card.appendChild(plan);
  }

  const actions = document.createElement("div");
  actions.className = "suggestion-actions";
  const logPrimary = document.createElement("button");
  logPrimary.type = "button";
  logPrimary.className = "primary small";
  logPrimary.dataset.logWorkout = "primary";
  logPrimary.textContent = "✓ Log workout";
  const logBackup = document.createElement("button");
  logBackup.type = "button";
  logBackup.className = "ghost small";
  logBackup.dataset.logWorkout = "backup";
  logBackup.textContent = "Log backup";
  actions.appendChild(logPrimary);
  actions.appendChild(logBackup);
  card.appendChild(actions);

  const feedback = document.createElement("div");
  feedback.className = "suggestion-feedback";
  const feedbackLabel = document.createElement("div");
  feedbackLabel.className = "text-dim";
  feedbackLabel.textContent = "Quick feedback (helps me personalize)";
  feedback.appendChild(feedbackLabel);

  const row = document.createElement("div");
  row.className = "feedback-row";
  const b1 = document.createElement("button");
  b1.type = "button";
  b1.className = "ghost small";
  b1.dataset.effort = "low";
  b1.textContent = "Too easy";
  const b2 = document.createElement("button");
  b2.type = "button";
  b2.className = "ghost small";
  b2.dataset.effort = "ok";
  b2.textContent = "Just right";
  const b3 = document.createElement("button");
  b3.type = "button";
  b3.className = "ghost small";
  b3.dataset.effort = "high";
  b3.textContent = "Too hard";
  row.appendChild(b1);
  row.appendChild(b2);
  row.appendChild(b3);
  feedback.appendChild(row);

  const status = document.createElement("div");
  status.className = "text-dim feedback-status";
  status.setAttribute("aria-live", "polite");
  status.style.display = "none";
  feedback.appendChild(status);
  card.appendChild(feedback);

  // Log workout buttons
  const logButtons = [...card.querySelectorAll("button[data-log-workout]")];
  logButtons.forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!userId) return;
      const variant = btn.dataset.logWorkout || "primary";
      const activity = variant === "backup" ? suggestion.backup : suggestion.primary;
      const checkin_date = checkinDateEl?.value || todayDateString();
      const checkin_time =
        checkinTimeEl?.value ||
        minutesToTimeString(Number(checkinClockRange?.value || 0)) ||
        nowTimeStringRounded(5);
      const performed_at = `${checkin_date}T${checkin_time}:00`;

      logButtons.forEach((b) => (b.disabled = true));
      btn.textContent = "Logging…";
      try {
        const res = await apiFetch("/workouts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: userId,
            performed_at,
            activity_id: activity.id,
            activity: activity.activity,
            category: activity.category,
            intensity: activity.intensity,
            duration_min: activity.duration_min,
            source: "suggestion",
          }),
        });
        if (!res.ok) throw new Error("workout log failed");
        btn.textContent = "✓ Logged!";
        btn.classList.add("success");
        setTimeout(() => {
          btn.textContent = variant === "backup" ? "Log backup" : "✓ Log workout";
          btn.classList.remove("success");
          logButtons.forEach((b) => (b.disabled = false));
        }, 2000);
      } catch (e) {
        console.error(e);
        btn.textContent = "Failed";
        setTimeout(() => {
          btn.textContent = variant === "backup" ? "Log backup" : "✓ Log workout";
          logButtons.forEach((b) => (b.disabled = false));
        }, 2000);
      }
    });
  });

  const statusEl = card.querySelector(".feedback-status");
  const buttons = [...card.querySelectorAll("button[data-effort]")];
  buttons.forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!userId) return;
      const effort = (btn.dataset.effort || "ok").toLowerCase();
      const checkin_date = checkinDateEl?.value || todayDateString();
      buttons.forEach((b) => (b.disabled = true));
      if (statusEl) {
        statusEl.style.display = "";
        statusEl.textContent = "Saving…";
      }
      try {
        const res = await apiFetch("/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            user_id: userId,
            checkin_date,
            feedback: { perceived_effort: effort, enjoyment: "ok", pain_after: "none", completed: true },
          }),
        });
        if (!res.ok) throw new Error("feedback failed");
        if (statusEl) statusEl.textContent = "Saved. Thank you!";
      } catch (e) {
        console.error(e);
        if (statusEl) statusEl.textContent = "Could not save feedback.";
        buttons.forEach((b) => (b.disabled = false));
      }
    });
  });
  return card;
}

function updateSnapshot(state) {
  if (!state) return;
  const bits = [];
  if (state.energy) bits.push(`Energy: ${state.energy}`);
  if (state.cramps && state.cramps !== "none") bits.push(`Cramps: ${state.cramps}`);
  if (state.bleeding && state.bleeding !== "none") bits.push(`Bleeding: ${state.bleeding}`);
  if (state.time_available_min) bits.push(`Time: ~${state.time_available_min}m`);
  if (todaySnapshot) todaySnapshot.textContent = bits.join(" · ");
  cacheSnapshot(state);
}

async function fetchHistory(limit = 30) {
  if (!userId) return;
  const n = Math.max(1, Math.min(2000, Number(limit) || 30));
  try {
    const res = await apiFetch(`/history?user_id=${encodeURIComponent(userId)}&limit=${n}`);
    if (!res.ok) throw new Error("history failed");
    const data = await res.json();
    renderHistory(data.items || []);
  } catch (e) {
    console.error(e);
    const cached = safeGet(CACHE_KEYS.history, []);
    if (cached.length) {
      renderHistory(cached);
    } else {
      historySpark.textContent = "Unable to load history.";
    }
  }
}

async function fetchProfiles() {
  try {
    const res = await apiFetch("/profiles");
    const data = await res.json();
    profilesCache = data;
    // Server is the source of truth for cross-browser avatar consistency.
    data.forEach((p) => {
      if (p?.user_id && p?.avatar_seed) {
        avatarMap[p.user_id] = p.avatar_seed;
      }
    });
    localStorage.setItem(AVATAR_STORE_KEY, JSON.stringify(avatarMap));
    clearEl(profileListEl);
    data.forEach((p) => {
      const pill = document.createElement("div");
      pill.className = "profile-pill";
      const avatar = document.createElement("div");
      avatar.className = "profile-avatar";
      const { bg, emoji } = avatarFor(p.user_id);
      avatar.style.background = bg;
      avatar.textContent = emoji;
      const meta = document.createElement("div");
      meta.className = "profile-meta";
      const nameEl = document.createElement("strong");
      nameEl.textContent = p.name;
      meta.appendChild(nameEl);
      pill.appendChild(avatar);
      pill.appendChild(meta);
      pill.addEventListener("click", () => selectProfile(p));
      profileListEl.appendChild(pill);
    });
    if (data.length < 5) {
      const add = document.createElement("div");
      add.className = "profile-pill add";
      const plus = document.createElement("span");
      plus.className = "plus";
      plus.textContent = "+";
      const label = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = "Add profile";
      label.appendChild(strong);
      add.appendChild(plus);
      add.appendChild(label);
      add.addEventListener("click", () => openProfileModal());
      profileListEl.appendChild(add);
    }

    // Layout polish for the login gate:
    // If there are 5 tiles total, arrange as 3 on the first row and 2 centered on the second row.
    // (This creates an “inverted triangle” layout.)
    const tileCount = profileListEl.children.length;
    profileListEl.classList.toggle("tri-5", tileCount === 5);
    return data;
  } catch (e) {
    console.error(e);
    clearEl(profileListEl);
    const err = document.createElement("div");
    err.className = "text-dim";
    err.textContent = "Unable to load profiles.";
    profileListEl.appendChild(err);
    return [];
  }
}

async function applyActiveProfileUiPrefs() {
  if (!userId) return;

  const normalizeLayout = (layout) => {
    if (!layout || !Array.isArray(layout.items)) return null;
    const items = layout.items
      .filter((it) => it && typeof it.id === "string" && it.id)
      .map((it) => ({ id: it.id, size: it.size ? String(it.size) : null }));
    if (!items.length) return null;
    // Ignore legacy v1 layouts (no size).
    if (!items.some((it) => !!it.size)) return null;
    return { v: 2, items: items.map((it) => ({ id: it.id, size: it.size || "50" })) };
  };

  // 1) Load from server for cross-browser consistency
  let prefs = null;
  try {
    prefs = await getProfileUiPrefs(userId);
  } catch (e) {
    console.error(e);
    prefs = null;
  }

  if (prefs?.avatar_seed) {
    cacheAvatarSeed(userId, prefs.avatar_seed);
  }

  // 2) Apply dashboard layout (server -> local fallback -> default)
  const localKey = `checkinLayout:${userId}`;
  const layout =
    normalizeLayout(prefs?.checkin_layout)
    || normalizeLayout(safeGet(localKey, null))
    || dashboardController?.getDefaultLayout?.();
  if (layout && dashboardController?.applyLayout) {
    dashboardController.applyLayout(layout);
  }

  // 3) If the server is missing prefs but we have local defaults, seed the backend once.
  const seed = avatarMap[userId] || null;
  const toPersist = {};
  if (!prefs?.checkin_layout && layout) toPersist.checkin_layout = layout;
  if (!prefs?.avatar_seed && seed && seed !== userId) toPersist.avatar_seed = seed;
  if (Object.keys(toPersist).length) {
    try {
      await putProfileUiPrefs(userId, toPersist);
    } catch (e) {
      console.error(e);
    }
  }

  updateProfileMenuButton();
}

async function activateProfile(profile) {
  userId = profile.user_id;
  localStorage.setItem("profileId", userId);
  localStorage.setItem("profileName", profile.name);
  activeProfile.textContent = profile.name;
  hideGate();
  updateProfileMenuButton();
  await Promise.all([
    fetchArticles(topicSelect.value, { reset: true }),
    fetchHistory(),
    tryFetchSuggestion(),
    fetchProfiles(),
    applyActiveProfileUiPrefs(),
  ]);
  // Load the currently selected day (defaults to today)
  await loadCheckinForSelectedDateTime();
}

async function selectProfile(profile) {
  let pin = null;
  if (profile.pin_required) {
    pin = await promptPin();
    if (pin === null) return;
  }
  try {
    const res = await apiFetch("/profiles/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: profile.user_id, pin }),
    });
    if (!res.ok) {
      alert("PIN invalid");
      return;
    }
    try {
      const data = await res.json();
      if (data?.csrf_token) localStorage.setItem(CSRF_STORE_KEY, String(data.csrf_token));
    } catch {
      // ignore
    }
  } catch (e) {
    console.error(e);
    alert("Unable to verify profile");
    return;
  }
  // Sanity check: some browser setups treat localhost <-> 127.0.0.1 as cross-site and
  // won't persist/send SameSite=Lax cookies. Confirm session is actually active.
  try {
    const who = await apiFetch("/auth/whoami");
    if (!who.ok) {
      if (window.location.hostname === "localhost") {
        // Auto-fix: redirect to 127.0.0.1 (same site as backend) so cookies work.
        const url = new URL(window.location.href);
        url.hostname = "127.0.0.1";
        window.location.replace(url.toString());
        return;
      }
      showGate();
      alert("Session didn't stick. Please refresh and sign in again.");
      return;
    }
  } catch {
    // ignore; activateProfile will still try to load data and may show errors
  }
  await activateProfile(profile);
}

async function createProfile(event) {
  event.preventDefault();
  const name = profileNameEl.value.trim();
  const id = editingProfileId || makeId(name);
  const pin = getPinValue();
  if (pin && pin.length !== 4) {
    alert("PIN must be 4 digits.");
    return;
  }
  if (!name || !id) return;
  // Prevent duplicate names client-side
  const nameExists = profilesCache.some((p) => p.name.toLowerCase() === name.toLowerCase() && p.user_id !== editingProfileId);
  if (nameExists && !editingProfileId) {
    alert("A profile with this name already exists. Please choose another name.");
    return;
  }
  try {
    if (editingProfileId) {
      // IMPORTANT: don't clear an existing PIN unless the user explicitly sets a new one.
      // (sending pin:null would remove the PIN on the backend)
      const payload = { name };
      if (pin && pin.length === 4) payload.pin = pin;
      const res = await apiFetch(`/profiles/${encodeURIComponent(editingProfileId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const msg = await res.text();
        throw new Error(msg || "update failed");
      }
      const originalSeed = avatarMap[editingProfileId] || editingProfileId;
      if (currentAvatarSeed && currentAvatarSeed !== originalSeed) {
        await persistAvatarSeed(editingProfileId, currentAvatarSeed);
      }
      // If the active profile was renamed, update local UI/session copy.
      if (userId && userId === editingProfileId) {
        localStorage.setItem("profileName", name);
        activeProfile.textContent = name;
      }
      await fetchProfiles();
    } else {
      const avatar_seed = currentAvatarSeed || id;
      const res = await apiFetch("/profiles", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: id, name, pin: pin || null, avatar_seed }),
      });
      if (!res.ok) {
        const msg = await res.text();
        throw new Error(msg || "create failed");
      }
      const data = await res.json();
      cacheAvatarSeed(data.user_id, data.avatar_seed || avatar_seed || data.user_id);
      await fetchProfiles();
      signOut(); // return to gate so user logs in manually
    }
    closeProfileModal();
  } catch (e) {
    console.error(e);
    alert(e?.message || "Could not create profile");
  }
}

async function sendMessage() {
  if (!userId) {
    alert("Select a profile first");
    return;
  }
  const text = inputEl.value.trim();
  if (!text) return;
  addMessage(text, "user");
  inputEl.value = "";
  persistDraftState();
  const typing = addTypingIndicator();

  try {
    const res = await apiFetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // Default: chat uses the latest saved check-in for suggestions.
      // Only send check-in anchors when explicitly applying chat to a specific check-in slot.
      body: JSON.stringify({ user_id: userId, message: text, apply_to_checkin: false }),
    });
    if (!res.ok) throw new Error("request failed");
    const data = await res.json();
    const suggestionCard = renderSuggestion(data.suggestion);
    addMessage(data.assistant_message, "assistant", suggestionCard);
    replaceArticles(data.articles);
    updateSnapshot(data.user_state);
    // Mirror assistant-updated state into the check-in UI so both tabs stay consistent.
    applyStateToCheckinUI(data.user_state);
    fetchHistory();
  } catch (err) {
    addMessage("Sorry, something went wrong. Please try again.", "assistant");
    console.error(err);
  } finally {
    typing?.remove?.();
  }
}

function applyStateToCheckinUI(st) {
  if (!st) return;
  // Apply to hidden fields (fall back to defaults)
  ["energy", "sleep", "stress", "cramps", "bleeding", "soreness", "motivation"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.value = st[id] || METER_DEFAULTS[id] || "";
  });
  const phaseEl = document.getElementById("cycle_phase");
  const dayEl = document.getElementById("cycle_day");
  if (phaseEl) phaseEl.value = st.cycle_phase || phaseEl.value || "unknown";
  if (dayEl) dayEl.value = st.cycle_day ? String(st.cycle_day) : "";
  const range = document.getElementById("timeAvailable");
  if (range) range.value = String(st.time_available_min || 20);
  updateTimeDial();

  // Context fields (chips)
  const locEl = document.getElementById("location");
  if (locEl) locEl.value = st.location || locEl.value || "home";
  const goalEl = document.getElementById("goal_hint");
  if (goalEl) goalEl.value = st.goal_hint || goalEl.value || "feel better";
  const prefEl = document.getElementById("preference");
  if (prefEl) prefEl.value = st.preference || prefEl.value || "gentle";
  const injEl = document.getElementById("injury_flags");
  if (injEl) injEl.value = JSON.stringify(Array.isArray(st.injury_flags) ? st.injury_flags : []);
  bindChoiceGroups();

  // Sync meters to current hidden values
  document.querySelectorAll(".meter[data-target]").forEach((meter) => {
    const targetId = meter.dataset.target;
    const hidden = targetId ? document.getElementById(targetId) : null;
    if (!hidden) return;
    const value = hidden.value ?? "";
    const dots = [...meter.querySelectorAll(".meter-dot")];
    const fill = meter.querySelector(".meter-fill");
    // Pill lives in the card header (outside the `.meter` element).
    const pill = meter.closest(".dash-card")?.querySelector?.("[data-meter-pill]") || null;
    let idx = dots.findIndex((d) => (d.dataset.value ?? "") === value);
    if (idx < 0) {
      const fallback = METER_DEFAULTS[targetId] || (dots[0]?.dataset.value ?? "");
      idx = Math.max(0, dots.findIndex((d) => (d.dataset.value ?? "") === fallback));
    }
    if (fill) updateMeterFillToSelectedDot(meter, dots, fill, idx);
    if (pill) pill.textContent = formatMeterValue(targetId, value);
    dots.forEach((dot, i) => dot.setAttribute("aria-checked", i === idx ? "true" : "false"));
  });
  setOrbSpeedFromStress(document.getElementById("stress")?.value || "");
  updateReadiness();
  initCycleCard();
}

async function submitCheckin(event) {
  event.preventDefault();
  if (!userId) {
    alert("Select a profile first");
    return;
  }
  const checkin_date = checkinDateEl?.value || todayDateString();
  const checkin_time =
    checkinTimeEl?.value ||
    minutesToTimeString(Number(checkinClockRange?.value || 0)) ||
    nowTimeStringRounded(5);
  const checkin_at = `${checkin_date}T${checkin_time}:00`;
  const payload = {
    energy: document.getElementById("energy").value || null,
    sleep: document.getElementById("sleep").value || null,
    stress: document.getElementById("stress").value || null,
    cramps: document.getElementById("cramps").value || null,
    bleeding: document.getElementById("bleeding").value || null,
    cycle_phase: document.getElementById("cycle_phase")?.value || null,
    cycle_day: Number(document.getElementById("cycle_day")?.value || "") || null,
    time_available_min: Number(document.getElementById("timeAvailable").value) || null,
    soreness: document.getElementById("soreness")?.value || null,
    motivation: document.getElementById("motivation")?.value || null,
    location: document.getElementById("location")?.value || null,
    preference: document.getElementById("preference")?.value || null,
    goal_hint: document.getElementById("goal_hint")?.value || null,
    injury_flags: (() => {
      const raw = document.getElementById("injury_flags")?.value || "[]";
      try {
        const arr = JSON.parse(raw);
        return Array.isArray(arr) ? arr.map((x) => String(x)).filter(Boolean) : null;
      } catch {
        const arr = String(raw)
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        return arr.length ? arr : null;
      }
    })(),
  };
  try {
    const res = await apiFetch("/checkin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id: userId,
        checkin_date,
        checkin_at,
        payload,
        topics: topicSelect.value ? [topicSelect.value] : [],
      }),
    });
    if (!res.ok) {
      let detail = "";
      try {
        const data = await res.json();
        detail = data?.detail ? String(data.detail) : JSON.stringify(data);
      } catch {
        try {
          detail = await res.text();
        } catch {
          detail = "";
        }
      }
      if (res.status === 401) {
        showGate();
        alert("You're not signed in. Please sign in again to save a check-in.");
        return;
      }
      if (res.status === 403 && window.location.hostname === "localhost") {
        alert("Security blocked this request. Please use http://127.0.0.1:3000 (not localhost).");
        return;
      }
      alert(detail ? `Check-in failed: ${detail}` : "Check-in failed");
      return;
    }
    const data = await res.json();
    const suggestionCard = renderSuggestion(data.suggestion);
    addMessage(data.assistant_message, "assistant", suggestionCard);
    replaceArticles(data.articles);
    updateSnapshot(data.user_state);
    renderHistory(data.history.items || []);
    if (checkinOrb) {
      checkinOrb.classList.add("success");
      setTimeout(() => checkinOrb.classList.remove("success"), 900);
    }
  } catch (e) {
    console.error(e);
    alert("Check-in failed");
  }
}

async function tryFetchSuggestion() {
  if (!userId) return;
  try {
    const fetchSuggestion = () =>
      apiFetch(`/suggestion?user_id=${encodeURIComponent(userId)}`);

    let res = await fetchSuggestion();

    // For brand-new profiles, seed an empty check-in then retry once
    if (res.status === 404) {
      await apiFetch("/checkin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: userId, payload: {} }),
      });
      res = await fetchSuggestion();
    }

    if (!res.ok) return;
    const data = await res.json();
    const suggestionCard = renderSuggestion(data.suggestion);
    addMessage("Welcome back! Here's your current suggestion.", "assistant", suggestionCard);
    updateSnapshot(data.user_state);
  } catch (e) {
    console.error(e);
  }
}

sendBtn.addEventListener("click", sendMessage);
if (newChatBtn) newChatBtn.addEventListener("click", () => clearAssistantChat({ confirmFirst: true }));
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});
if (inputEl) inputEl.addEventListener("input", persistDraftState);
if (topicSelect)
  topicSelect.addEventListener("change", () => {
    persistDraftState();
    articlesState.topic = topicSelect.value || "";
    fetchArticles(topicSelect.value, { reset: true });
  });
if (checkinForm) checkinForm.addEventListener("input", persistDraftState);
window.addEventListener("beforeunload", persistDraftState);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    persistDraftState();
  }
});

profileForm.addEventListener("submit", createProfile);
checkinForm.addEventListener("submit", submitCheckin);
refreshArticlesBtn.addEventListener("click", () => fetchArticles(topicSelect.value, { reset: true }));

(async function init() {
  // Keep the boot splash up while we determine session state.
  // (index.html sets <html class="booting"> so this is flicker-free even on fast refreshes)
  try {
    rehydrateUIState();
    bindRipples();
    initFancyCheckin();

    // Wire UI interactions immediately so the gate/menu UI is usable while data loads
    bindUiInteractions();
    articlesState.topic = topicSelect?.value || "";
    setupArticleInfiniteScroll();
    updateProfileMenuButton();

    const savedId = localStorage.getItem("profileId");
    const savedName = localStorage.getItem("profileName") || "Profile";

    // Fetch profiles (for the gate) and whoami (for session) in parallel for speed.
    const whoamiPromise = (async () => {
      try {
        const res = await apiFetch("/auth/whoami");
        if (!res.ok) return null;
        const data = await res.json();
        return data?.user_id || null;
      } catch {
        return null;
      }
    })();
    const profilesPromise = fetchProfiles();

    const [sessionUserId, profiles] = await Promise.all([whoamiPromise, profilesPromise]);

    // If a server session exists, go straight into the app without showing the gate.
    if (sessionUserId) {
      const authedProfile =
        profiles?.find?.((p) => p.user_id === sessionUserId)
        || { user_id: sessionUserId, name: sessionUserId === savedId ? savedName : savedName };
      await activateProfile(authedProfile);
    } else {
      // No active session: optionally auto-select last profile (will prompt for PIN if required).
      const found = savedId && profiles ? profiles.find((p) => p.user_id === savedId) : null;
      if (found) {
        await selectProfile(found);
      }
    }

    // If no profile is active after loading, show the gate
    if (!userId) showGate();
    else hideGate();
  } finally {
    // Always end booting state so the UI never gets “stuck” behind the splash.
    document.documentElement.classList.remove("booting");
  }
})();

function makeId(name) {
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 20) || "user";
  const suffix = Math.random().toString(36).slice(2, 6);
  return `${slug}-${suffix}`;
}
