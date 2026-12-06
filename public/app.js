/* =====================================================================
   Servio frontend (plain JavaScript) · 3 pages:
     1) Sign in / Sign up   2) Home (Servio ke baare mein + services)   3) Assistant (chat)
   + My bookings. Jawab streaming mein aata hai (lafz ba lafz).
   Security: user/AI ka text hamesha textContent se lagta hai (innerHTML nahi).
   ===================================================================== */
const $ = (id) => document.getElementById(id);
const $$ = (sel) => [...document.querySelectorAll(sel)];
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  del(k) { try { localStorage.removeItem(k); } catch {} },
};

// Token sirf memory mein: page refresh par dobara Sign in zaroori (khud login nahi hota)
const state = {
  token: null, name: "", role: "user", page: "auth", sessionId: null, busy: false,
  localities: [], dashboard: null,
  location: (() => { try { return JSON.parse(store.get("servio_location") || "null"); } catch { return null; } })(),
};
store.del("servio_token"); store.del("servio_name");
const tab = {   // sessionStorage: refresh par login rehta hai, tab/browser band karne par khatam
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch {} },
  del(k) { try { sessionStorage.removeItem(k); } catch {} },
};

// Free photos (Unsplash)
const PHOTO_IDS = {
  ac: "1761330440311-16e160cad236", doctor: "1631217868264-e5b90bb7e133", plumber: "1749532125405-70950966b0e5",
  cleaning: "1758273238415-01ec03d9ef27", electrician: "1621905251189-08b45d6a269e", lab: "1576091160550-2173dba999ef",
  home: "1583847268964-b28dc8f51f92", dental: "1666214277730-e9c7e755e5a3",
  family: "1758691462126-2ee47c8bf9e7", carpenter: "1779031242515-205111711b23", tutor: "1758525860435-502240649c59",
  physio: "1649751361457-01d3a696c7e6", living2: "1758565811178-6341e9999f48", ac2: "1762341123870-d706f257a12e",
  kitchen: "1757387240036-d7eb9b096c40", cleaning2: "1686178827149-6d55c72d81df", plumber2: "1676210134188-4c05dd172f89",
  electrician2: "1758101755915-462eddc23f57", living3: "1600210491892-03d54c0aaf87", tutor2: "1758525861793-9258e09708e2",
};
const photoUrl = (key, w = 1400) => `https://images.unsplash.com/photo-${PHOTO_IDS[key] || PHOTO_IDS.home}?auto=format&fit=crop&w=${w}&q=72`;
const photo = (key, w = 1400) => `url("${photoUrl(key, w)}")`;
const SERVICE_PHOTO = { "AC Repair": "ac", "Plumber": "plumber", "Electrician": "electrician", "Deep Cleaning": "cleaning",
  "GP Consultation": "doctor", "Lab Test at Home": "lab", "Dental Check-up": "dental", "Physiotherapy Session": "doctor" };

// ---------------- Helpers ----------------
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(ns, "svg"); s.setAttribute("class", "ic");
  const u = document.createElementNS(ns, "use"); u.setAttribute("href", "#i-" + name); s.appendChild(u);
  return s;
}
function logo(cls = "logo") { const l = el("span", cls); l.appendChild(el("span")); return l; }
const pkr = (n) => "PKR " + Number(n || 0).toLocaleString("en-US");
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add("hidden"), 3000);
}
function timeAgo(ts) {
  if (!ts) return "";
  const d = new Date(ts.replace(" ", "T") + "+05:00"), s = (Date.now() - d) / 1000;
  if (s < 60) return "Just now";
  if (s < 3600) return Math.floor(s / 60) + " min ago";
  if (s < 86400) return Math.floor(s / 3600) + " h ago";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}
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

// ---------------- Photo slider ----------------
function slider(boxId, dotsId, keys, onChange, every = 5500) {
  const box = $(boxId), dots = $(dotsId);
  const slides = keys.map((k) => { const s = el("div", "slide"); s.style.backgroundImage = photo(k, 1800); box.appendChild(s); return s; });
  const btns = keys.map((_, i) => { const b = el("button"); b.setAttribute("aria-label", "Slide " + (i + 1)); b.onclick = () => show(i, true); dots.appendChild(b); return b; });
  const broken = new Set();
  // Koi photo load na ho to us slide ko chhor do (khaali slide na dikhe)
  keys.forEach((k, idx) => { const im = new Image(); im.onerror = () => { broken.add(idx); btns[idx].classList.add("hidden"); }; im.src = photoUrl(k, 1800); });
  let i = 0, timer;
  function show(n, manual) {
    slides[i].classList.remove("on"); btns[i].classList.remove("on");
    i = (n + keys.length) % keys.length;
    let guard = 0;
    while (broken.has(i) && guard++ < keys.length) i = (i + 1) % keys.length;
    slides[i].classList.add("on"); btns[i].classList.add("on");
    if (onChange) onChange(i);
    if (manual) { clearInterval(timer); timer = setInterval(() => show(i + 1), every); }
  }
  show(0); timer = setInterval(() => show(i + 1), every);
}
const AUTH_SLIDES = [
  ["ac", "AC repair · tomorrow evening · verified technician"],
  ["doctor", "GP consultation · Clifton · confirmed in seconds"],
  ["plumber", "Plumber · Gulshan-e-Iqbal · full refund if they don't show up"],
  ["cleaning", "Deep cleaning · this weekend · price shown upfront"],
  ["electrician", "Electrician · DHA · booked in Roman Urdu"],
  ["family", "Family doctor visit · North Nazimabad · no waiting room"],
  ["carpenter", "Carpenter · PECHS · verified and rated"],
  ["tutor", "Home tutor · evening slot · right at your table"],
  ["physio", "Physiotherapy session · at home · trusted professional"],
  ["lab", "Lab test at home · no clinic trip needed"],
];
slider("authSlides", "authDots", AUTH_SLIDES.map((s) => s[0]), (i) => { $("authCaption").textContent = AUTH_SLIDES[i][1]; });

// ---------------- Pages ----------------
function go(page) {
  if (!state.token && page !== "auth") page = "auth";
  state.page = page;
  if (page !== "auth") tab.set("servio_page", page);
  $("authView").classList.toggle("hidden", page !== "auth");
  $("topbar").classList.toggle("hidden", !(page === "home" || page === "bookings"));
  $("homeView").classList.toggle("hidden", page !== "home");
  $("assistantView").classList.toggle("hidden", page !== "assistant");
  $("bookingsView").classList.toggle("hidden", page !== "bookings");
  $$(".tlink").forEach((b) => b.classList.toggle("active", b.dataset.go === page));
  requestAnimationFrame(moveIndicator);
  $$(".snav").forEach((b) => b.classList.toggle("active", b.dataset.go === page));
  $("userMenu").classList.add("hidden"); $("locPop").classList.add("hidden"); $("sidebar").classList.remove("open");
  window.scrollTo(0, 0);
  if (page === "home") renderHome();
  if (page === "bookings") refreshDashboard().then(renderBookings);
  if (page === "assistant") { refreshSessions(); refreshDashboard(); if (!state.sessionId && !$("messages").children.length) renderWelcome(); }
}
document.addEventListener("click", (e) => {
  const g = e.target.closest("[data-go]");
  if (g) { go(g.dataset.go); return; }
  const a = e.target.closest("[data-ask]");
  if (a) { startChat(a.dataset.ask); }
});

// Top nav ke neeche chalti hui line (active page ke neeche)
function moveIndicator() {
  const a = document.querySelector(".tlink.active"), ind = document.querySelector(".nav-ind");
  if (!a || !ind || !a.offsetWidth) return;
  ind.style.left = a.offsetLeft + 14 + "px"; ind.style.width = a.offsetWidth - 28 + "px";
}
window.addEventListener("resize", moveIndicator);
if (document.fonts) document.fonts.ready.then(moveIndicator);

// ---------------- Page 1: Auth ----------------
let mode = "signin";
function setMode(m) {
  mode = m; const up = m === "signup";
  $("authTitle").textContent = up ? "Create your account" : "Welcome back";
  $("authSubtitle").textContent = up ? "Join Servio and book your first service in a minute." : "Sign in to book and manage your home services.";
  $("authSubmitText").textContent = up ? "Create account" : "Sign in";
  $("switchText").textContent = up ? "Already have an account?" : "New to Servio?";
  $("switchMode").textContent = up ? "Sign in" : "Create an account";
  $("authPassword").autocomplete = up ? "new-password" : "current-password";
  $$(".signup-only").forEach((x) => x.classList.toggle("hidden", !up));
  $("authError").textContent = "";
}
$("switchMode").onclick = () => setMode(mode === "signup" ? "signin" : "signup");
$("togglePw").onclick = () => { const p = $("authPassword"); p.type = p.type === "password" ? "text" : "password"; };
$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const up = mode === "signup", name = $("authName").value.trim(), email = $("authEmail").value.trim(), password = $("authPassword").value;
  if (up && name.length < 2) return ($("authError").textContent = "Please enter your full name.");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return ($("authError").textContent = "Please enter a valid email address.");
  if (password.length < 6) return ($("authError").textContent = "Password must be at least 6 characters.");
  $("authSubmit").disabled = true; $("authError").textContent = "";
  try {
    const d = await api("/api/auth/" + (up ? "signup" : "login"), { method: "POST", body: JSON.stringify(up ? { name, email, password } : { email, password }) });
    state.token = d.token; state.name = d.name; state.role = d.role || "user";
    tab.set("servio_token", d.token);
    $("authPassword").value = "";
    onSignedIn();
  } catch (err) { $("authError").textContent = err.message; }
  finally { $("authSubmit").disabled = false; }
});
function onSignedIn(startPage = "home") {
  const initials = state.name.trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  $$(".js-name").forEach((x) => (x.textContent = state.name));
  $$(".js-first").forEach((x) => (x.textContent = state.name.split(" ")[0]));
  $$(".js-avatar").forEach((x) => (x.textContent = initials));
  applyRole(); renderLocation(); loadLocalities();
  state.sessionId = null; $("messages").replaceChildren();
  go(startPage);
}
function signOut() {
  state.token = null; state.role = "user"; state.sessionId = null; state.dashboard = null;
  tab.del("servio_token"); tab.del("servio_page");
  $("logoutModal").classList.add("hidden"); setMode("signin"); go("auth");
}
$$(".js-logout").forEach((b) => (b.onclick = () => { $("userMenu").classList.add("hidden"); $("logoutModal").classList.remove("hidden"); }));
$("logoutCancel").onclick = () => $("logoutModal").classList.add("hidden");
$("logoutConfirm").onclick = () => { signOut(); toast("You've been signed out."); };
$("userBtn").onclick = (e) => { e.stopPropagation(); $("userMenu").classList.toggle("hidden"); };
document.addEventListener("click", (e) => { if (!e.target.closest(".user-wrap")) $("userMenu").classList.add("hidden"); });
$$(".modal").forEach((m) => m.addEventListener("click", (e) => { if (e.target === m) m.classList.add("hidden"); }));

// ---------------- Page 2: Home ----------------
let homeReady = false;
const SERVICES = [
  ["ac", "Home services", "AC Repair", 2500, "I need AC repair tomorrow evening"],
  ["plumber", "Home services", "Plumber", 700, "I need a plumber tomorrow morning"],
  ["electrician", "Home services", "Electrician", 800, "I need an electrician tomorrow"],
  ["cleaning", "Home services", "Deep Cleaning", 3000, "Book deep cleaning for my home this weekend"],
  ["doctor", "Health", "GP Consultation", 1000, "Book a GP consultation tomorrow"],
  ["lab", "Health", "Lab Test at Home", 1500, "I need a lab test at home tomorrow"],
];
function renderHome() {
  const h = new Date().getHours();
  $("greet").textContent = h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
  refreshDashboard().then((d) => {
    if (!d) return;
    $("tWallet").textContent = pkr(d.wallet.balance_pkr);
    $("tBookings").textContent = d.bookings.filter((b) => b.status === "Confirmed").length;
  });
  if (homeReady) return;
  homeReady = true;
  slider("heroSlides", "heroDots", ["home", "ac2", "living2", "doctor", "kitchen", "cleaning2", "plumber2", "electrician2", "living3", "tutor2"], null, 6000);
  $$(".d-img").forEach((d) => (d.style.backgroundImage = photo(d.dataset.photo, 600)));
  const grid = $("serviceGrid");
  SERVICES.forEach(([key, cat, name, from, prompt]) => {
    const c = el("button", "svc");
    const img = el("div", "s-img"); img.style.backgroundImage = photo(key, 900);
    const t = el("div", "s-txt"); t.append(el("span", "s-cat", cat), el("b", "", name), el("small", "", "From " + pkr(from) + " · verified pros"));
    const goBtn = el("span", "s-go"); goBtn.appendChild(icon("arrow"));
    c.append(img, t, goBtn);
    c.onclick = () => startChat(state.location ? prompt.replace(/ (tomorrow|this weekend)/, ` in ${state.location.area} $1`) : prompt);
    tilt(c, 8); grid.appendChild(c);
  });
  // 3D deck: har 3.5 second baad cards ki jagah badlo
  const order = ["d1", "d2", "d3"];
  setInterval(() => {
    const cards = $$("#deck .dcard");
    order.unshift(order.pop());
    cards.forEach((c, i) => { c.classList.remove("d1", "d2", "d3"); c.classList.add(order[i]); });
  }, 3500);
}
function tilt(node, max) {
  node.addEventListener("pointermove", (e) => {
    const r = node.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
    node.style.transform = `perspective(900px) rotateY(${x * max}deg) rotateX(${-y * max}deg) translateY(-4px)`;
  });
  node.addEventListener("pointerleave", () => (node.style.transform = ""));
}
$("askForm").addEventListener("submit", (e) => { e.preventDefault(); const v = $("askInput").value.trim(); if (v) { $("askInput").value = ""; startChat(v); } });

// ---------------- Page 3: Assistant ----------------
function startChat(text) {
  state.sessionId = null; $("messages").replaceChildren(); go("assistant"); renderInsights([]);
  $("chatTitle").textContent = "New conversation";
  sendMessage(text);
}
$("newChatBtn").onclick = () => { state.sessionId = null; $("chatTitle").textContent = "New conversation"; renderWelcome(); renderInsights([]); refreshSessions(); refreshDashboard(); $("sidebar").classList.remove("open"); $("chatInput").focus(); };
$("openSide").onclick = () => $("sidebar").classList.add("open");
$("closeSide").onclick = () => $("sidebar").classList.remove("open");

async function refreshSessions() {
  if (!state.token) return;
  const { sessions } = await api("/api/sessions");
  const list = $("sessionList"); list.replaceChildren();
  if (!sessions.length) { list.appendChild(el("li", "empty", "Your conversations will appear here")); return; }
  sessions.forEach((s) => {
    const li = el("li", s.id === state.sessionId ? "active" : "");
    const t = el("div", "st"); t.append(el("b", "", s.title || "New conversation"), el("small", "", timeAgo(s.updated_at)));
    const del = el("button", "s-del"); del.title = "Delete chat"; del.setAttribute("aria-label", "Delete chat"); del.appendChild(icon("trash"));
    del.onclick = (e) => { e.stopPropagation(); askDelete(s); };
    li.append(icon("chat"), t, del);
    li.onclick = () => openSession(s.id, s.title);
    list.appendChild(li);
  });
}
let pendingDelete = null;
function askDelete(s) {
  pendingDelete = s; $("delName").textContent = `"${s.title || "New conversation"}"`;
  $("deleteModal").classList.remove("hidden");
}
$("delCancel").onclick = () => $("deleteModal").classList.add("hidden");
$("delConfirm").onclick = async () => {
  const s = pendingDelete; $("deleteModal").classList.add("hidden"); if (!s) return;
  try {
    await api("/api/sessions/" + s.id, { method: "DELETE" });
    if (state.sessionId === s.id) { state.sessionId = null; $("chatTitle").textContent = "New conversation"; renderWelcome(); renderInsights([]); }
    refreshSessions(); toast("Chat deleted.");
  } catch (err) { toast(err.message); }
};
async function openSession(id, title) {
  state.sessionId = id; $("sidebar").classList.remove("open");
  $("chatTitle").textContent = title || "Conversation";
  const d = await api("/api/sessions/" + id);
  $("messages").replaceChildren();
  d.messages.forEach((m) => addMessage(m.role, m.content));
  if (d.pending) addConfirm(d.pending);
  const last = d.traces.length ? d.traces[0].request_id : null;
  renderInsights(d.traces.filter((t) => t.request_id === last).sort((a, b) => a.step - b.step));
  if (!d.messages.length) renderWelcome();
  refreshSessions(); refreshDashboard();
}
function renderWelcome() {
  const box = $("messages"); box.replaceChildren();
  const w = el("div", "welcome");
  const l = el("span", "w-logo"); l.appendChild(logo());
  w.append(l, el("h2", "", `How can I help, ${state.name.split(" ")[0]}?`),
           el("p", "", "Ask for a home service or doctor visit, a policy answer, or your wallet. English or Roman Urdu both work."));
  const grid = el("div", "w-grid");
  [["ac", "Book AC repair", "Tomorrow evening, verified technician", "I need AC repair in DHA tomorrow evening"],
   ["doctor", "See a doctor", "GP consultation, Clifton, 9 Dec at 1 PM", "Book a GP consultation in Clifton on 9 Dec at 1 PM"],
   ["plumber", "Refund policy", "What if the provider doesn't show up?", "Will I get a refund if the plumber doesn't show up?"],
   ["home", "My wallet", "Balance and this chat's spending", "What's my wallet balance?"]].forEach(([k, t, s, p]) => {
    const c = el("button", "w-card"); const im = el("span", "wc-img"); im.style.backgroundImage = photo(k, 300);
    const tx = el("span"); tx.append(el("b", "", t), el("small", "", s)); c.append(im, tx);
    c.onclick = () => sendMessage(p); grid.appendChild(c);
  });
  w.appendChild(grid); box.appendChild(w);
}
function addMessage(role, text, extra = {}) {
  const box = $("messages"); box.querySelector(".welcome")?.remove();
  const user = role === "user";
  const row = el("div", "row " + (user ? "user" : "bot"));
  if (!user) row.appendChild(logo("logo sm"));
  const b = el("div", "bubble", text);
  row.appendChild(b); box.appendChild(row); box.scrollTop = box.scrollHeight;
  if (extra.sources) addSources(b, extra.sources);
  return b;
}
function addSources(bubble, sources) {
  if (sources && sources.length) bubble.appendChild(el("div", "sources", "Source · Servio policy FAQ: " + sources.join("  |  ")));
}
function addConfirm(p) {
  const cancel = p.type === "cancel";
  const card = el("div", "confirm");
  const top = el("div", "cf-top"); top.append(icon("shield"), el("span", "", cancel ? "Confirm cancellation" : "Confirm your booking")); card.appendChild(top);
  const body = el("div", "cf-body"); const dl = el("dl", "cf-grid");
  (cancel
    ? [["Booking", p.booking_id], ["Service", p.service_name], ["Provider", p.provider_name], ["When", `${p.date} · ${p.slot}`], ["Late fee", pkr(p.fee)], ["Refund", pkr(p.refund)]]
    : [["Service", p.service_name], ["Provider", p.provider_name + (p.verified ? " · Verified" : " · Not verified")], ["Rating", `${p.rating} / 5`], ["Area", p.area], ["When", `${p.date} · ${p.slot}`], ["Charge", pkr(p.amount)]]
  ).forEach(([k, v]) => dl.append(el("dt", "", k), el("dd", "", String(v))));
  body.append(dl, el("div", "cf-note", cancel ? p.policy : p.price_note));
  const act = el("div", "cf-actions");
  const yes = el("button", "btn primary", cancel ? "Yes, cancel it" : "Confirm & pay");
  const no = el("button", "btn ghost", "Not now");
  const decide = async (decision) => {
    yes.disabled = no.disabled = true;
    try {
      const r = await api("/api/confirm", { method: "POST", body: JSON.stringify({ session_id: state.sessionId, action_id: p.action_id, decision }) });
      card.classList.add("done"); addMessage("assistant", r.reply);
      if (r.trace) renderInsights(r.trace);
      refreshDashboard();
    } catch (err) { addMessage("assistant", err.message); yes.disabled = no.disabled = false; }
  };
  yes.onclick = () => decide("yes"); no.onclick = () => decide("no");
  act.append(yes, no); body.appendChild(act); card.appendChild(body);
  $("messages").appendChild(card); $("messages").scrollTop = $("messages").scrollHeight;
}

// Streaming: server se status, phir jawab lafz ba lafz
async function sendMessage(text) {
  text = (text || "").trim();
  if (!text || state.busy) return;
  state.busy = true; $("sendBtn").disabled = true;
  addMessage("user", text); $("chatInput").value = ""; autosize();
  const row = el("div", "row bot"); row.appendChild(logo("logo sm"));
  const bubble = el("div", "bubble"); const status = el("span", "status"); status.append(el("span", "spin"), el("span", "", "Understanding your request..."));
  bubble.appendChild(status); row.appendChild(bubble); $("messages").appendChild(row); $("messages").scrollTop = $("messages").scrollHeight;
  const steps = [];
  try {
    const res = await fetch("/api/chat/stream", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + state.token },
      body: JSON.stringify({ message: text, session_id: state.sessionId, area: state.location ? state.location.area : null }) });
    if (res.status === 401) { signOut(); throw new Error("Please sign in again."); }
    if (!res.ok || !res.body) throw new Error("Something went wrong. Please try again.");
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = "", started = false, textNode = null, done = null;
    const queue = []; let typing = null;
    const typeNext = () => {   // har piece ko halka sa animate karo (smooth streaming)
      if (!queue.length) { typing = null; return; }
      textNode.textContent += queue.shift(); $("messages").scrollTop = $("messages").scrollHeight;
      typing = setTimeout(typeNext, 22);
    };
    while (true) {
      const { value, done: end } = await reader.read();
      if (end) break;
      buf += dec.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, idx); buf = buf.slice(idx + 2);
        const ev = (chunk.match(/^event: (.*)$/m) || [])[1], raw = (chunk.match(/^data: (.*)$/m) || [])[1];
        if (!ev || !raw) continue;
        const data = JSON.parse(raw);
        if (ev === "status") status.lastChild.textContent = data.text;
        else if (ev === "trace") { steps.push(data); renderInsights(steps, null, true); }
        else if (ev === "start") { if (state.sessionId !== data.session_id) { state.sessionId = data.session_id; refreshSessions(); } }
        else if (ev === "token") {
          if (!started) { started = true; bubble.replaceChildren(); textNode = el("span", "cursor"); bubble.appendChild(textNode); }
          queue.push(data.t); if (!typing) typeNext();
        }
        else if (ev === "done") done = data;
        else if (ev === "error") throw new Error(data.message);
      }
    }
    while (typing || queue.length) await new Promise((r) => setTimeout(r, 40));
    if (textNode) textNode.classList.remove("cursor");
    if (done) {
      addSources(bubble, done.sources);
      if (state.role === "developer") bubble.appendChild(el("span", "meta", `${(done.latency_ms / 1000).toFixed(1)}s · ${done.tokens} tokens`));
      if (done.pending) addConfirm(done.pending);
      if (state.role === "developer") renderInsights(steps, done);
      if ($("chatTitle").textContent === "New conversation") $("chatTitle").textContent = text.slice(0, 48);
      refreshDashboard();
    }
  } catch (err) {
    bubble.replaceChildren(); bubble.textContent = err.message;
  } finally {
    state.busy = false; $("sendBtn").disabled = false; $("chatInput").focus();
  }
}
function autosize() { const t = $("chatInput"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 150) + "px"; }
$("chatInput").addEventListener("input", autosize);
$("chatInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage($("chatInput").value); } });
$("chatForm").addEventListener("submit", (e) => { e.preventDefault(); sendMessage($("chatInput").value); });

// ---------------- Agent insights (sirf developer view) ----------------
function renderInsights(steps, meta, live) {
  const list = $("insList"); list.replaceChildren();
  $("insMeta").textContent = meta ? `${(meta.latency_ms / 1000).toFixed(1)}s · ${meta.tokens} tokens · ${steps.length} steps` : live ? "Working live..." : "How Servio handled your last message";
  if (!steps || !steps.length) { list.appendChild(el("li", "empty", "Send a message to see each agent step here.")); return; }
  steps.forEach((s) => {
    const li = el("li", "k-" + s.kind);
    const r = el("div", "t-row"); r.append(el("span", "t-agent", s.agent), el("span", "kind", s.kind)); li.appendChild(r);
    li.appendChild(el("div", "t-name", s.name + (s.ms ? ` · ${s.ms} ms` : "") + (s.tokens ? ` · ${s.tokens} tok` : "") + (s.model ? ` · ${s.model}` : "")));
    if (s.detail) li.appendChild(el("div", "t-detail", s.detail));
    list.appendChild(li);
  });
  list.scrollTop = list.scrollHeight;
}
function setInsights(open) {
  $("insights").classList.toggle("hidden", !open);
  document.querySelector(".chat-body").classList.toggle("with-ins", open);
  $("insightBtn").classList.toggle("on", open);
}
$("insightBtn").onclick = () => setInsights($("insights").classList.contains("hidden"));
$("insClose").onclick = () => setInsights(false);
function applyRole() {
  const dev = state.role === "developer";
  $("insightBtn").classList.toggle("hidden", !dev);
  if (!dev) setInsights(false); else if (window.innerWidth > 1200) setInsights(true);
  $$(".js-dev").forEach((b) => b.classList.toggle("on", dev));
  $$(".js-dev-label").forEach((x) => (x.textContent = dev ? "Developer view: on" : "Developer view"));
}
$$(".js-dev").forEach((b) => (b.onclick = () => {
  $("userMenu").classList.add("hidden");
  const dev = state.role === "developer";
  $("devTitle").textContent = dev ? "Turn off developer view?" : "Developer view";
  $("devText").textContent = dev ? "Agent insights will be hidden again." : "For developers and judges. Shows agent insights: handoffs, tool calls, timings and tokens. Enter your access code.";
  $("devCodeWrap").classList.toggle("hidden", dev);
  $("devConfirm").textContent = dev ? "Turn off" : "Turn on";
  $("devError").textContent = ""; $("devCode").value = "";
  $("devModal").classList.remove("hidden"); if (!dev) $("devCode").focus();
}));
$("devCancel").onclick = () => $("devModal").classList.add("hidden");
$("devConfirm").onclick = async () => {
  const enable = state.role !== "developer";
  try {
    const r = await api("/api/dev", { method: "POST", body: JSON.stringify({ code: $("devCode").value, enable }) });
    state.role = r.role; applyRole(); $("devModal").classList.add("hidden");
    toast(enable ? "Developer view is on." : "Developer view is off.");
  } catch (err) { $("devError").textContent = err.message; }
};

// ---------------- Wallet + bookings ----------------
async function refreshDashboard() {
  if (!state.token) return null;
  try {
    const d = await api("/api/dashboard"); state.dashboard = d;
    $$(".js-wallet-amt").forEach((x) => (x.textContent = pkr(d.wallet.balance_pkr)));
    const cur = d.sessions.find((s) => s.id === state.sessionId), spent = cur ? cur.spent : 0;
    $("limitFill").style.width = Math.min(100, (spent / d.spend_limit_pkr) * 100) + "%";
    $("limitText").textContent = `This chat: ${pkr(spent)} of ${pkr(d.spend_limit_pkr)}`;
    return d;
  } catch { return null; }
}
function renderBookings() {
  const d = state.dashboard; if (!d) return;
  $("bWallet").textContent = pkr(d.wallet.balance_pkr);
  $("bConfirmed").textContent = d.bookings.filter((b) => b.status === "Confirmed").length;
  $("bCancelled").textContent = d.bookings.filter((b) => b.status === "Cancelled").length;
  $("bTickets").textContent = d.tickets.length;
  const box = $("bookingCards"); box.replaceChildren();
  d.bookings.forEach((b) => {
    const c = el("div", "bk"); const im = el("div", "bk-img"); im.style.backgroundImage = photo(SERVICE_PHOTO[b.service_name] || "home", 300);
    const info = el("div", "bk-info");
    info.append(el("b", "", b.service_name), el("small", "", `${b.provider_name} · ${b.area}`), el("small", "", `${b.date} · ${b.slot} · ${b.id}`));
    const f = el("div", "bk-foot"); f.append(el("span", "", pkr(b.amount)), el("span", "st-badge " + b.status, b.status));
    info.appendChild(f); c.append(im, info); box.appendChild(c);
  });
  $("noBookings").classList.toggle("hidden", d.bookings.length > 0);
  const tl = $("ticketList"); tl.replaceChildren();
  d.tickets.forEach((t) => tl.appendChild(el("li", "", `${t.id} · ${t.subject} · ${t.status} · ${t.created_at}`)));
  if (!d.tickets.length) tl.appendChild(el("li", "muted", "No support tickets."));
}

// ---------------- Location (A-Z list + search + GPS) ----------------
async function loadLocalities() {
  if (state.localities.length) return;
  try { state.localities = (await api("/api/areas")).localities; } catch {}
}
function renderLocation() {
  $$(".js-loc-label").forEach((x) => (x.textContent = state.location ? state.location.label : "Set location"));
}
function setLocation(label, area) {
  state.location = { label, area }; store.set("servio_location", JSON.stringify(state.location));
  renderLocation(); $("locPop").classList.add("hidden"); toast("Location set: " + label);
}
function renderLocList(q) {
  const list = $("locList"); list.replaceChildren();
  const query = q.trim().toLowerCase();
  const hits = state.localities.filter((l) => !query || l.name.toLowerCase().includes(query) || l.area.toLowerCase().includes(query)).sort((a, b) => a.name.localeCompare(b.name));
  $("locCount").textContent = query ? `${hits.length} matching places` : `All ${hits.length} places in Karachi, A to Z`;
  if (!hits.length) { list.appendChild(el("li", "none", "No match. Try another spelling, or use your current location.")); return; }
  let letter = "";
  hits.forEach((l) => {
    const f = l.name[0].toUpperCase();
    if (f !== letter) { letter = f; list.appendChild(el("li", "letter", letter)); }
    const li = el("li", "item"); li.append(el("span", "", l.name), el("small", "", l.name === l.area ? "Service area" : l.area));
    li.onclick = () => setLocation(`${l.name}, Karachi`, l.area); list.appendChild(li);
  });
}
$$(".js-loc").forEach((b) => (b.onclick = (e) => {
  e.stopPropagation();
  const pop = $("locPop"), r = b.getBoundingClientRect();
  if (!pop.classList.contains("hidden")) { pop.classList.add("hidden"); return; }
  pop.classList.remove("hidden");
  pop.style.top = Math.min(r.bottom + 10, innerHeight - 200) + "px";
  pop.style.left = Math.max(12, Math.min(r.right - pop.offsetWidth, innerWidth - pop.offsetWidth - 12)) + "px";
  $("locSearch").value = ""; renderLocList(""); $("locSearch").focus();
}));
$("locPop").addEventListener("click", (e) => e.stopPropagation());
document.addEventListener("click", () => $("locPop").classList.add("hidden"));
$("locClose").onclick = () => $("locPop").classList.add("hidden");
$("locSearch").addEventListener("input", (e) => renderLocList(e.target.value));
$("useGps").onclick = () => {
  if (!navigator.geolocation) { $("gpsHint").textContent = "Location isn't supported in this browser."; return; }
  $("gpsHint").textContent = "Finding your exact location...";
  // Kuch seconds tak sab se accurate reading lo (laptop par pehli reading aksar kai km door hoti hai)
  let best = null, finished = false;
  const finish = () => { if (finished) return; finished = true; navigator.geolocation.clearWatch(watch); if (best) useFix(best); };
  const watch = navigator.geolocation.watchPosition((pos) => {
    if (!best || pos.coords.accuracy < best.coords.accuracy) best = pos;
    $("gpsHint").textContent = `Improving accuracy... (±${Math.round(best.coords.accuracy)} m)`;
    if (best.coords.accuracy <= 60) finish();
  }, () => { finished = true; navigator.geolocation.clearWatch(watch); $("gpsHint").textContent = "Location permission was denied. Search your area below."; },
  { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  setTimeout(finish, 9000);
};
async function useFix(pos) {
  const { latitude: lat, longitude: lng, accuracy } = pos.coords;
  let label = "";
  try {
    // Coordinates -> sab se qareebi sadak / mohalla (OpenStreetMap reverse geocoding, free)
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
      ? `Approximate location from your device (±${(accuracy / 1000).toFixed(1)} km). If it's wrong, search your area.`
      : `Located within ±${Math.round(accuracy)} m`;
    if (accuracy > 1000) toast("Your device gave an approximate location. Please check it or search your area.");
  } catch (err) { $("gpsHint").textContent = err.message; }
}

// ---------------- Start ----------------
setMode("signin");
go("auth");
// Refresh: agar isi tab mein login tha to seedha wapas (Sign in page nahi)
if (tab.get("servio_token")) {
  state.token = tab.get("servio_token");
  api("/api/auth/me").then((u) => { state.name = u.name; state.role = u.role || "user"; onSignedIn(tab.get("servio_page") || "home"); })
    .catch(() => { tab.del("servio_token"); state.token = null; go("auth"); });
}
