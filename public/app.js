/* =====================================================================
   Servio frontend (plain JavaScript)
   Misaal: dukaan ka counter. User yahan likhta hai, yeh /api ko bhejta hai,
   aur jawab, confirmation card aur agent activity screen par dikhata hai.
   Security: user/AI ka text hamesha textContent se lagta hai (innerHTML nahi).
   ===================================================================== */
const $ = (id) => document.getElementById(id);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  del(k) { try { localStorage.removeItem(k); } catch {} },
};

const state = {
  token: null, name: null, role: "user",   // token sirf memory mein: refresh par dobara Sign in zaroori
  sessionId: null, mode: "signin", busy: false, sessions: [], localities: [],
  location: JSON.parse(store.get("servio_location") || "null"),   // {label, area}
};

// ---------------- Theme ----------------
const urlTheme = new URLSearchParams(location.search).get("theme");
const THEMES = ["ocean", "plum", "sky"];
const theme = THEMES.includes(urlTheme) ? urlTheme : (store.get("servio_theme") || "ocean");
document.body.dataset.theme = theme;
if (urlTheme) store.set("servio_theme", theme);

// ---------------- Helpers ----------------
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}
function icon(name, cls = "ic") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", cls);
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#i-" + name);
  svg.appendChild(use);
  return svg;
}
function logo() { const l = el("span", "logo3d"); l.appendChild(el("span")); return l; }
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.classList.add("hidden"), 3200);
}
function timeAgo(ts) {
  if (!ts) return "";
  const d = new Date(ts.replace(" ", "T") + "+05:00");
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "Just now";
  if (s < 3600) return Math.floor(s / 60) + " min ago";
  if (s < 86400) return Math.floor(s / 3600) + " h ago";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}
const pkr = (n) => "PKR " + Number(n || 0).toLocaleString("en-US");

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = "Bearer " + state.token;
  let res;
  try { res = await fetch(path, { ...options, headers }); }
  catch { throw new Error("Can't reach the server. Check your internet connection."); }
  let data = {};
  try { data = await res.json(); } catch {}
  if (res.status === 401 && !path.startsWith("/api/auth")) { signOut(); throw new Error("Please sign in again."); }
  if (!res.ok) throw new Error(data.detail || "Something went wrong. Please try again.");
  return data;
}

// ---------------- Auth ----------------
function setMode(mode) {
  state.mode = mode;
  const up = mode === "signup";
  $("authTitle").textContent = up ? "Create your account" : "Welcome back";
  $("authSubtitle").textContent = up ? "Start booking services in under a minute" : "Sign in to continue to Servio";
  $("authSubmit").textContent = up ? "Create account" : "Sign in";
  $("switchText").textContent = up ? "Already have an account?" : "New to Servio?";
  $("switchMode").textContent = up ? "Sign in" : "Create an account";
  $("authPassword").autocomplete = up ? "new-password" : "current-password";
  document.querySelectorAll(".signup-only").forEach((x) => x.classList.toggle("hidden", !up));
  $("authError").textContent = "";
}
$("switchMode").addEventListener("click", () => setMode(state.mode === "signup" ? "signin" : "signup"));
$("togglePw").addEventListener("click", () => {
  const p = $("authPassword"); p.type = p.type === "password" ? "text" : "password";
});

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = $("authName").value.trim(), email = $("authEmail").value.trim(), password = $("authPassword").value;
  const up = state.mode === "signup";
  if (up && name.length < 2) return ($("authError").textContent = "Please enter your full name.");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return ($("authError").textContent = "Please enter a valid email address.");
  if (password.length < 6) return ($("authError").textContent = "Password must be at least 6 characters.");
  $("authSubmit").disabled = true; $("authError").textContent = "";
  try {
    const data = await api("/api/auth/" + (up ? "signup" : "login"), {
      method: "POST", body: JSON.stringify(up ? { name, email, password } : { email, password }),
    });
    state.token = data.token; state.name = data.name; state.role = data.role || "user";
    $("authPassword").value = "";
    showApp();
  } catch (err) { $("authError").textContent = err.message; }
  finally { $("authSubmit").disabled = false; }
});

function signOut() {
  state.token = null; state.sessionId = null; state.role = "user";
  $("logoutModal").classList.add("hidden");
  $("appView").classList.add("hidden");
  $("authView").classList.remove("hidden");
  setMode("signin");
}
// Sign out sirf confirmation ke baad
$("logoutBtn").addEventListener("click", () => $("logoutModal").classList.remove("hidden"));
$("logoutCancel").addEventListener("click", () => $("logoutModal").classList.add("hidden"));
$("logoutModal").addEventListener("click", (e) => { if (e.target.id === "logoutModal") $("logoutModal").classList.add("hidden"); });
$("logoutConfirm").addEventListener("click", () => { signOut(); toast("You've been signed out."); });

async function showApp() {
  $("authView").classList.add("hidden");
  $("appView").classList.remove("hidden");
  const name = state.name || "User";
  $("userName").textContent = name;
  $("avatar").textContent = name.trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  applyRole();
  renderLocation();
  loadLocalities();
  await refreshSessions();
  await refreshWallet();
  if (!state.sessionId) renderWelcome();
}

// ---------------- Sidebar / views ----------------
document.querySelectorAll(".nav-item").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
function showView(view) {
  document.querySelectorAll(".nav-item").forEach((x) => x.classList.toggle("active", x.dataset.view === view));
  const bookings = view === "bookings";
  $("chatView").classList.toggle("hidden", bookings);
  $("bookingsView").classList.toggle("hidden", !bookings);
  $("traceToggle").classList.toggle("hidden", bookings);
  $("viewTitle").textContent = bookings ? "My bookings" : "Assistant";
  $("viewSub").textContent = bookings ? "Your bookings, wallet and support tickets" : "Book services, ask about policies, manage payments";
  if (bookings) refreshWallet().then(renderBookings);
  $("sidebar").classList.remove("open");
}
$("openSidebar").addEventListener("click", () => $("sidebar").classList.add("open"));
$("closeSidebar").addEventListener("click", () => $("sidebar").classList.remove("open"));

async function refreshSessions() {
  const { sessions } = await api("/api/sessions");
  state.sessions = sessions;
  const list = $("sessionList");
  list.replaceChildren();
  if (!sessions.length) { list.appendChild(el("li", "empty", "Your chats will appear here")); return; }
  sessions.forEach((s) => {
    const li = el("li", s.id === state.sessionId ? "active" : "");
    li.appendChild(icon("chat"));
    const t = el("div", "s-text");
    t.append(el("span", "s-title", s.title || "New chat"), el("span", "s-time", timeAgo(s.updated_at)));
    li.appendChild(t);
    li.title = s.title || "";
    li.addEventListener("click", () => { showView("chat"); openSession(s.id); });
    list.appendChild(li);
  });
}

async function openSession(id) {
  state.sessionId = id;
  const data = await api("/api/sessions/" + id);
  $("messages").replaceChildren();
  data.messages.forEach((m) => addMessage(m.role, m.content));
  if (data.pending) addConfirmCard(data.pending);
  const last = data.traces.length ? data.traces[0].request_id : null;
  renderTrace(data.traces.filter((t) => t.request_id === last).sort((a, b) => a.step - b.step));
  if (!data.messages.length) renderWelcome();
  refreshSessions(); refreshWallet();
}

$("newChatBtn").addEventListener("click", () => {
  state.sessionId = null; showView("chat"); renderWelcome(); renderTrace([]); refreshSessions(); refreshWallet();
  $("chatInput").focus();
});

// ---------------- Wallet + bookings ----------------
let lastDashboard = null;
async function refreshWallet() {
  try {
    const d = await api("/api/dashboard");
    lastDashboard = d;
    $("walletBalance").textContent = pkr(d.wallet.balance_pkr);
    const current = d.sessions.find((s) => s.id === state.sessionId);
    const spent = current ? current.spent : 0;
    $("limitFill").style.width = Math.min(100, (spent / d.spend_limit_pkr) * 100) + "%";
    $("limitText").textContent = `This chat: ${pkr(spent)} of ${pkr(d.spend_limit_pkr)} limit`;
    return d;
  } catch { return null; }
}

function renderBookings() {
  const d = lastDashboard; if (!d) return;
  $("statWallet").textContent = pkr(d.wallet.balance_pkr);
  $("statBookings").textContent = d.bookings.filter((b) => b.status === "Confirmed").length;
  $("statLimit").textContent = pkr(d.spend_limit_pkr);
  $("statTickets").textContent = d.tickets.length;
  const body = $("bookingRows"); body.replaceChildren();
  d.bookings.forEach((b) => {
    const tr = el("tr");
    [b.id, b.service_name, b.provider_name, b.area, b.date, b.slot, pkr(b.amount)].forEach((v) => tr.appendChild(el("td", "", v)));
    const td = el("td"); td.appendChild(el("span", "status " + b.status, b.status)); tr.appendChild(td);
    body.appendChild(tr);
  });
  $("noBookings").classList.toggle("hidden", d.bookings.length > 0);
  const tl = $("ticketList"); tl.replaceChildren();
  d.tickets.forEach((t) => tl.appendChild(el("li", "", `${t.id} · ${t.subject} · ${t.status} · ${t.created_at}`)));
  if (!d.tickets.length) tl.appendChild(el("li", "muted", "No support tickets."));
}

// ---------------- Location (search + GPS) ----------------
async function loadLocalities() {
  if (state.localities.length) return;
  try { state.localities = (await api("/api/areas")).localities; } catch {}
  renderLocList("");
}
function renderLocation() {
  $("locLabel").textContent = state.location ? state.location.label : "Set your location";
  $("locBtn").title = state.location ? `${state.location.label} (service area: ${state.location.area})` : "Choose your location";
}
function setLocation(label, area) {
  state.location = { label, area };
  store.set("servio_location", JSON.stringify(state.location));
  renderLocation();
  $("locPop").classList.add("hidden");
  toast(`Location set: ${label}`);
}
function renderLocList(q) {
  // Saari jagahein A se Z tak, har harf ka heading; search likhne par filter
  const list = $("locList"); list.replaceChildren();
  const query = q.trim().toLowerCase();
  const hits = state.localities
    .filter((l) => !query || l.name.toLowerCase().includes(query) || l.area.toLowerCase().includes(query))
    .sort((a, b) => a.name.localeCompare(b.name));
  $("locCount").textContent = query ? `${hits.length} matching places` : `${hits.length} places in Karachi, A to Z`;
  if (!hits.length) { list.appendChild(el("li", "none", "No match. Try another spelling, or use your current location.")); return; }
  let letter = "";
  hits.forEach((l) => {
    const first = l.name[0].toUpperCase();
    if (first !== letter) { letter = first; list.appendChild(el("li", "letter", letter)); }
    const li = el("li", "item");
    li.append(el("span", "", l.name), el("small", "", l.name === l.area ? "Service area" : l.area));
    li.addEventListener("click", () => setLocation(`${l.name}, Karachi`, l.area));
    list.appendChild(li);
  });
}
$("locBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  $("locPop").classList.toggle("hidden");
  if (!$("locPop").classList.contains("hidden")) { $("locSearch").value = ""; renderLocList(""); $("locSearch").focus(); }
});
$("locPop").addEventListener("click", (e) => e.stopPropagation());
document.addEventListener("click", () => $("locPop").classList.add("hidden"));
$("locSearch").addEventListener("input", (e) => renderLocList(e.target.value));

$("useGps").addEventListener("click", () => {
  if (!navigator.geolocation) { $("gpsHint").textContent = "Location isn't supported in this browser."; return; }
  $("gpsHint").textContent = "Finding your exact location...";
  // Kuch seconds tak sab se accurate reading lo (laptop par pehli reading aksar kai km door hoti hai)
  let best = null, done = false;
  const finish = () => { if (done) return; done = true; navigator.geolocation.clearWatch(watch); if (best) useFix(best); };
  const watch = navigator.geolocation.watchPosition((pos) => {
    if (!best || pos.coords.accuracy < best.coords.accuracy) best = pos;
    $("gpsHint").textContent = `Improving accuracy... (±${Math.round(best.coords.accuracy)} m)`;
    if (best.coords.accuracy <= 60) finish();
  }, () => { done = true; navigator.geolocation.clearWatch(watch); $("gpsHint").textContent = "Location permission was denied. Search your area below."; },
  { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  setTimeout(finish, 9000);
});

async function useFix(pos) {
  const { latitude: lat, longitude: lng, accuracy } = pos.coords;
  let label = "";
  try {
    // Coordinates -> sab se qareeb sadak/mohalla (OpenStreetMap reverse geocoding)
    const r = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}&zoom=18&addressdetails=1&accept-language=en`);
    const a = (await r.json()).address || {};
    const place = a.road || a.neighbourhood || a.quarter || a.residential || a.amenity;
    const area = a.suburb || a.neighbourhood || a.quarter || a.city_district || a.town;
    label = [...new Set([place, area, "Karachi"].filter(Boolean))].join(", ");
  } catch {}
  try {
    const res = await api("/api/locate", { method: "POST", body: JSON.stringify({ lat, lng, label }) });
    if (!res.area) { $("gpsHint").textContent = res.message; return; }
    setLocation(label || `Near ${res.area}, Karachi`, res.area);
    $("gpsHint").textContent = accuracy > 1000
      ? `Your device only gave an approximate location (±${(accuracy / 1000).toFixed(1)} km). If it's wrong, search your area below.`
      : `Located within ±${Math.round(accuracy)} m`;
    if (accuracy > 1000) { $("locPop").classList.remove("hidden"); }
  } catch (err) { $("gpsHint").textContent = err.message; }
}

// ---------------- Chat ----------------
function renderWelcome() {
  const box = $("messages"); box.replaceChildren();
  const w = el("div", "welcome");
  const bl = el("div", "big-logo"); bl.appendChild(logo());
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  w.append(bl, el("h2", "", `${greet}, ${(state.name || "").split(" ")[0]}`),
           el("p", "", "How can Servio help today? Pick a suggestion or type in English or Roman Urdu."));
  const grid = el("div", "sugg-grid");
  [
    ["wrench", "Book a home service", "AC repair in DHA tomorrow", "I need AC repair in DHA tomorrow"],
    ["steth", "See a doctor", "GP consultation in Clifton, 9 Dec at 1 PM", "Book a GP consultation in Clifton on 9 Dec at 1 PM"],
    ["book", "Ask about a policy", "Refund if the provider doesn't show up?", "Will I get a refund if the plumber doesn't show up?"],
    ["wallet", "Check my wallet", "Balance and spending this chat", "What's my wallet balance?"],
  ].forEach(([ic, title, sub, prompt]) => {
    const b = el("button", "sugg");
    const i = el("span", "s-ic"); i.appendChild(icon(ic));
    const t = el("div"); t.append(el("b", "", title), el("span", "", sub));
    b.append(i, t);
    b.addEventListener("click", () => sendMessage(prompt));
    grid.appendChild(b);
  });
  w.appendChild(grid);
  box.appendChild(w);
}

function addMessage(role, text, extra = {}) {
  const box = $("messages");
  const w = box.querySelector(".welcome"); if (w) w.remove();
  const isUser = role === "user";
  const row = el("div", "row " + (isUser ? "user" : "bot"));
  if (!isUser) { const av = el("div", "bot-av"); av.appendChild(logo()); row.appendChild(av); }
  const b = el("div", "bubble", text);
  if (extra.sources && extra.sources.length) b.appendChild(el("div", "sources", "Source · Servio policy FAQ: " + extra.sources.join("  |  ")));
  if (extra.meta) b.appendChild(el("span", "meta", extra.meta));
  row.appendChild(b);
  box.appendChild(row);
  box.scrollTop = box.scrollHeight;
  return row;
}

function addConfirmCard(p) {
  const card = el("div", "confirm-card");
  const cancel = p.type === "cancel";
  const head = el("div", "cc-head"); head.append(icon("shield"), el("span", "", cancel ? "Confirm cancellation" : "Confirm your booking"));
  card.appendChild(head);
  const dl = el("dl", "cc-grid");
  const rows = cancel
    ? [["Booking", p.booking_id], ["Service", p.service_name], ["Provider", p.provider_name], ["When", `${p.date} · ${p.slot}`],
       ["Late fee", pkr(p.fee)], ["Refund", pkr(p.refund)]]
    : [["Service", p.service_name], ["Provider", p.provider_name + (p.verified ? " · Verified" : " · Not verified")],
       ["Rating", `${p.rating} / 5`], ["Area", p.area], ["When", `${p.date} · ${p.slot}`], ["Charge", pkr(p.amount)]];
  rows.forEach(([k, v]) => dl.append(el("dt", "", k), el("dd", "", String(v))));
  card.append(dl, el("div", "cc-note", cancel ? p.policy : p.price_note));
  const actions = el("div", "cc-actions");
  const yes = el("button", "btn-primary", cancel ? "Yes, cancel it" : "Confirm & pay");
  const no = el("button", "btn-ghost", "Not now");
  const decide = async (decision) => {
    yes.disabled = no.disabled = true;
    try {
      const r = await api("/api/confirm", { method: "POST", body: JSON.stringify({ session_id: state.sessionId, action_id: p.action_id, decision }) });
      card.classList.add("done");
      addMessage("assistant", r.reply);
      if (r.trace) renderTrace(r.trace);
      refreshWallet();
    } catch (err) { addMessage("assistant", err.message); yes.disabled = no.disabled = false; }
  };
  yes.addEventListener("click", () => decide("yes"));
  no.addEventListener("click", () => decide("no"));
  actions.append(yes, no);
  card.appendChild(actions);
  $("messages").appendChild(card);
  $("messages").scrollTop = $("messages").scrollHeight;
}

async function sendMessage(text) {
  text = (text || "").trim();
  if (!text || state.busy) return;
  state.busy = true; $("sendBtn").disabled = true;
  addMessage("user", text);
  $("chatInput").value = ""; autosize();
  const typing = el("div", "row bot");
  const av = el("div", "bot-av"); av.appendChild(logo());
  const dots = el("div", "bubble typing"); dots.append(el("i"), el("i"), el("i"));
  typing.append(av, dots);
  $("messages").appendChild(typing); $("messages").scrollTop = $("messages").scrollHeight;
  try {
    const r = await api("/api/chat", { method: "POST", body: JSON.stringify({
      message: text, session_id: state.sessionId, area: state.location ? state.location.area : null }) });
    const isNew = state.sessionId !== r.session_id;
    state.sessionId = r.session_id;
    typing.remove();
    addMessage("assistant", r.reply, { sources: r.sources, meta: `${(r.latency_ms / 1000).toFixed(1)}s · ${r.tokens} tokens` });
    if (r.pending) addConfirmCard(r.pending);
    if (r.trace) renderTrace(r.trace, r);
    if (isNew) refreshSessions();
    refreshWallet();
  } catch (err) {
    typing.remove(); addMessage("assistant", err.message);
  } finally {
    state.busy = false; $("sendBtn").disabled = false; $("chatInput").focus();
  }
}

function autosize() { const t = $("chatInput"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 140) + "px"; }
$("chatInput").addEventListener("input", autosize);
$("chatInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage($("chatInput").value); } });
$("chatForm").addEventListener("submit", (e) => { e.preventDefault(); sendMessage($("chatInput").value); });

// ---------------- Agent activity (trace) ----------------
function renderTrace(steps, r) {
  const list = $("traceList"); list.replaceChildren();
  $("traceMeta").textContent = r ? `Last reply: ${(r.latency_ms / 1000).toFixed(1)}s · ${r.tokens} tokens · ${steps.length} steps`
                                 : "Every agent step and tool call · personal data masked";
  if (!steps || !steps.length) { list.appendChild(el("li", "empty", "Send a message to watch the agents work.")); return; }
  steps.forEach((s) => {
    const li = el("li", "k-" + s.kind);
    const row = el("div", "t-row"); row.append(el("span", "t-agent", s.agent), el("span", "kind", s.kind));
    li.appendChild(row);
    li.appendChild(el("div", "t-name", s.name + (s.ms ? ` · ${s.ms} ms` : "") + (s.tokens ? ` · ${s.tokens} tok` : "") + (s.model ? ` · ${s.model}` : "")));
    if (s.detail) li.appendChild(el("div", "t-detail", s.detail));
    list.appendChild(li);
  });
}
function toggleTrace(force) {
  const cv = $("chatView");
  const wide = window.innerWidth > 1180;
  if (wide) {
    const hide = force !== undefined ? !force : !cv.classList.contains("no-trace");
    cv.classList.toggle("no-trace", hide);
    $("traceToggle").classList.toggle("on", !hide);
  } else {
    const open = force !== undefined ? force : !cv.classList.contains("trace-open");
    cv.classList.toggle("trace-open", open);
    $("traceToggle").classList.toggle("on", open);
  }
}
$("traceToggle").addEventListener("click", () => toggleTrace());
$("traceClose").addEventListener("click", () => toggleTrace(false));

// Agent activity sirf "developer view" walon ko (judges/developers); aam users ko nahi
function applyRole() {
  const dev = state.role === "developer";
  $("traceToggle").classList.toggle("hidden", !dev);
  $("devBtn").classList.toggle("on", dev);
  $("devBtn").title = dev ? "Developer view is on" : "Developer view";
  if (!dev) { $("chatView").classList.add("no-trace"); $("chatView").classList.remove("trace-open"); }
  else if (window.innerWidth > 1180) toggleTrace(true);
}
$("devBtn").addEventListener("click", () => {
  const dev = state.role === "developer";
  $("devTitle").textContent = dev ? "Turn off developer view?" : "Developer view";
  $("devText").textContent = dev ? "Agent activity will be hidden again." :
    "For developers and judges. Shows live agent activity: handoffs, tool calls, timings and tokens. Enter your access code.";
  $("devCodeWrap").classList.toggle("hidden", dev);
  $("devConfirm").textContent = dev ? "Turn off" : "Turn on";
  $("devError").textContent = ""; $("devCode").value = "";
  $("devModal").classList.remove("hidden");
  if (!dev) $("devCode").focus();
});
$("devCancel").addEventListener("click", () => $("devModal").classList.add("hidden"));
$("devModal").addEventListener("click", (e) => { if (e.target.id === "devModal") $("devModal").classList.add("hidden"); });
$("devConfirm").addEventListener("click", async () => {
  const enable = state.role !== "developer";
  try {
    const r = await api("/api/dev", { method: "POST", body: JSON.stringify({ code: $("devCode").value, enable }) });
    state.role = r.role; applyRole(); $("devModal").classList.add("hidden");
    toast(enable ? "Developer view is on." : "Developer view is off.");
  } catch (err) { $("devError").textContent = err.message; }
});

// ---------------- 3D background (Three.js) ----------------
function start3D() {
  if (!window.THREE) return;   // CDN na chale to bhi app chalti rahe
  const canvas = $("bg3d");
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 100);
  camera.position.z = 16;
  const css = getComputedStyle(document.body);
  const c1 = new THREE.Color(css.getPropertyValue("--shape-1").trim());
  const c2 = new THREE.Color(css.getPropertyValue("--shape-2").trim());
  const geos = [new THREE.IcosahedronGeometry(1.3, 0), new THREE.TorusGeometry(1, 0.38, 24, 60), new THREE.SphereGeometry(1, 40, 40), new THREE.TorusKnotGeometry(0.8, 0.26, 120, 16)];
  const shapes = [];
  for (let i = 0; i < 8; i++) {
    const mat = new THREE.MeshPhysicalMaterial({ color: i % 2 ? c1 : c2, metalness: 0.25, roughness: 0.2, clearcoat: 1, transparent: true, opacity: 0.55 });
    const m = new THREE.Mesh(geos[i % geos.length], mat);
    m.position.set((Math.random() - 0.5) * 26, (Math.random() - 0.5) * 14, -4 - Math.random() * 6);
    const s = 0.6 + Math.random() * 1.1; m.scale.set(s, s, s);
    m.userData = { spin: 0.001 + Math.random() * 0.004, phase: Math.random() * 6.28 };
    scene.add(m); shapes.push(m);
  }
  scene.add(new THREE.AmbientLight(0xffffff, 0.6));
  const key = new THREE.DirectionalLight(0xffffff, 0.9); key.position.set(5, 8, 10); scene.add(key);
  let mx = 0, my = 0;
  window.addEventListener("pointermove", (e) => { mx = e.clientX / innerWidth - 0.5; my = e.clientY / innerHeight - 0.5; });
  const resize = () => { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); };
  window.addEventListener("resize", resize); resize();
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  (function loop(t) {
    shapes.forEach((m) => { m.rotation.x += m.userData.spin; m.rotation.y += m.userData.spin * 1.4; m.position.y += Math.sin(t / 1600 + m.userData.phase) * 0.004; });
    camera.position.x += (mx * 1.6 - camera.position.x) * 0.03;
    camera.position.y += (-my * 1.6 - camera.position.y) * 0.03;
    camera.lookAt(0, 0, 0);
    renderer.render(scene, camera);
    if (!reduce) requestAnimationFrame(loop);
  })(0);
}

// Auth card par mouse se halka 3D jhukaao
document.addEventListener("pointermove", (e) => {
  const card = document.querySelector(".auth-card");
  if (!card || $("authView").classList.contains("hidden")) return;
  const r = card.getBoundingClientRect();
  const inside = e.clientX > r.left - 40 && e.clientX < r.right + 40 && e.clientY > r.top - 40 && e.clientY < r.bottom + 40;
  if (!inside) { card.style.transform = ""; return; }
  const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
  card.style.transform = `perspective(1000px) rotateY(${x * 5}deg) rotateX(${-y * 5}deg)`;
});

// ---------------- Start ----------------
start3D();
setMode("signin");
store.del("servio_token"); store.del("servio_name");   // purane versions ka saved login saaf
