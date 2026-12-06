/* =====================================================================
   Servio frontend (plain JavaScript)
   Misaal: dukaan ka counter. User yahan likhta hai, yeh /api ko bhejta hai,
   aur jawab, confirmation card aur trace screen par dikhata hai.
   Security: user/AI ka text hamesha textContent se lagta hai (innerHTML nahi),
   taake koi script inject na ho sake.
   ===================================================================== */
const $ = (id) => document.getElementById(id);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  del(k) { try { localStorage.removeItem(k); } catch {} },
};

const state = { token: store.get("servio_token"), name: store.get("servio_name"), sessionId: null, authMode: "login", busy: false };

// ---------------- API helper ----------------
async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = "Bearer " + state.token;
  let res;
  try {
    res = await fetch(path, { ...options, headers });
  } catch {
    throw new Error("Internet ya server se rabta nahi ho saka.");
  }
  let data = {};
  try { data = await res.json(); } catch {}
  if (res.status === 401 && !path.startsWith("/api/auth")) { logout(); throw new Error("Login dobara karein."); }
  if (!res.ok) throw new Error(data.detail || "Kuch ghalat ho gaya.");
  return data;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

// ---------------- Auth ----------------
document.querySelectorAll("[data-auth]").forEach((b) =>
  b.addEventListener("click", () => {
    state.authMode = b.dataset.auth;
    document.querySelectorAll("[data-auth]").forEach((x) => x.classList.toggle("active", x === b));
    document.querySelectorAll(".signup-only").forEach((x) => x.classList.toggle("hidden", state.authMode !== "signup"));
    $("authSubmit").textContent = state.authMode === "signup" ? "Account banayein" : "Login";
    $("authPassword").autocomplete = state.authMode === "signup" ? "new-password" : "current-password";
    $("authError").textContent = "";
  })
);

$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = $("authEmail").value.trim();
  const password = $("authPassword").value;
  const name = $("authName").value.trim();
  if (state.authMode === "signup" && name.length < 2) { $("authError").textContent = "Naam likhein."; return; }
  if (password.length < 6) { $("authError").textContent = "Password kam az kam 6 characters ka ho."; return; }
  $("authSubmit").disabled = true;
  $("authError").textContent = "";
  try {
    const body = state.authMode === "signup" ? { name, email, password } : { email, password };
    const data = await api("/api/auth/" + state.authMode, { method: "POST", body: JSON.stringify(body) });
    state.token = data.token; state.name = data.name;
    store.set("servio_token", data.token); store.set("servio_name", data.name);
    $("authPassword").value = "";
    showApp();
  } catch (err) {
    $("authError").textContent = err.message;
  } finally {
    $("authSubmit").disabled = false;
  }
});

function logout() {
  state.token = null; state.sessionId = null;
  store.del("servio_token"); store.del("servio_name");
  $("appView").classList.add("hidden");
  $("authView").classList.remove("hidden");
}
$("logoutBtn").addEventListener("click", logout);

async function showApp() {
  $("authView").classList.add("hidden");
  $("appView").classList.remove("hidden");
  $("userName").textContent = state.name || "";
  await loadAreas();
  await refreshSessions();
  await refreshWallet();
  if (!state.sessionId) renderWelcome();
}

// ---------------- Areas + location ----------------
async function loadAreas() {
  if ($("areaSelect").options.length > 1) return;
  const { areas } = await api("/api/areas");
  areas.forEach((a) => { const o = el("option", "", a); o.value = a; $("areaSelect").appendChild(o); });
  const saved = store.get("servio_area");
  if (saved) $("areaSelect").value = saved;
}

$("areaSelect").addEventListener("change", () => {
  store.set("servio_area", $("areaSelect").value);
  showAreaNote($("areaSelect").value ? "Area set: " + $("areaSelect").value : "");
});

$("locateBtn").addEventListener("click", () => {
  if (!navigator.geolocation) { showAreaNote("Is browser mein location nahi chalti. Area khud chunein."); return; }
  $("locateBtn").disabled = true;
  showAreaNote("Location dhoond rahe hain...");
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      try {
        // Sirf qareeb tareen area ka naam wapas aata hai; exact location kahin save nahi hoti
        const r = await api("/api/locate", { method: "POST", body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude }) });
        if (r.area) {
          $("areaSelect").value = r.area; store.set("servio_area", r.area);
          showAreaNote(`📍 Aap ka area: ${r.area} (takreeban ${r.distance_km} km). Ghalat ho to list se badal dein.`);
        } else { showAreaNote(r.message); }
      } catch (err) { showAreaNote(err.message); }
      $("locateBtn").disabled = false;
    },
    () => { showAreaNote("Location ki ijazat nahi mili. Area list se khud chunein."); $("locateBtn").disabled = false; },
    { timeout: 10000 }
  );
});

function showAreaNote(text) {
  $("areaNote").textContent = text;
  $("areaNote").classList.toggle("hidden", !text);
}

// ---------------- Sessions ----------------
async function refreshSessions() {
  const { sessions } = await api("/api/sessions");
  const list = $("sessionList");
  list.replaceChildren();
  sessions.forEach((s) => {
    const li = el("li", s.id === state.sessionId ? "active" : "", s.title || "Chat");
    li.title = s.title || "";
    li.addEventListener("click", () => openSession(s.id));
    list.appendChild(li);
  });
  if (!sessions.length) list.appendChild(el("li", "muted", "Abhi koi chat nahi"));
}

async function openSession(id) {
  state.sessionId = id;
  const data = await api("/api/sessions/" + id);
  $("messages").replaceChildren();
  data.messages.forEach((m) => addMessage(m.role, m.content));
  if (data.pending) addConfirmCard(data.pending);
  if (data.session.area) { $("areaSelect").value = data.session.area; }
  const lastReq = data.traces.length ? data.traces[0].request_id : null;
  renderTrace(data.traces.filter((t) => t.request_id === lastReq).sort((a, b) => a.step - b.step), null);
  $("suggestions").classList.toggle("hidden", data.messages.length > 0);
  refreshSessions();
}

$("newChatBtn").addEventListener("click", () => {
  state.sessionId = null;
  renderWelcome();
  renderTrace([], null);
  refreshSessions();
});

function renderWelcome() {
  $("messages").replaceChildren();
  addMessage("assistant", `Assalam o Alaikum ${state.name || ""}! Main Servio hoon.\nGhar ki services (AC, plumber, electrician, cleaning) aur doctor appointment book kar sakti hoon, policy ke sawalon ka jawab deti hoon, aur har booking se pehle aap se confirm karti hoon.\nUpar apna area chunein ya "📍 Auto" dabayein.`);
  $("suggestions").classList.remove("hidden");
}

// ---------------- Chat ----------------
function addMessage(role, text, extra = {}) {
  const m = el("div", "msg " + role, text);
  if (extra.sources && extra.sources.length) {
    const s = el("div", "sources", "Source (FAQ): " + extra.sources.join("  |  "));
    m.appendChild(s);
  }
  if (extra.meta) m.appendChild(el("span", "meta", extra.meta));
  $("messages").appendChild(m);
  $("messages").scrollTop = $("messages").scrollHeight;
  return m;
}

function addConfirmCard(p) {
  const card = el("div", "confirm-card");
  const isCancel = p.type === "cancel";
  card.appendChild(el("h4", "", isCancel ? "Cancel confirm karein?" : "Booking confirm karein?"));
  const dl = el("dl");
  const rows = isCancel
    ? [["Booking", p.booking_id], ["Service", p.service_name], ["Provider", p.provider_name], ["Waqt", `${p.date}, ${p.slot}`],
       ["Fee", "PKR " + Number(p.fee).toLocaleString()], ["Refund", "PKR " + Number(p.refund).toLocaleString()]]
    : [["Service", p.service_name], ["Provider", `${p.provider_name}${p.verified ? " ✔ Verified" : " (not verified)"}`],
       ["Rating", p.rating], ["Area", p.area], ["Waqt", `${p.date}, ${p.slot}`], ["Charge", "PKR " + Number(p.amount).toLocaleString()]];
  rows.forEach(([k, v]) => { dl.appendChild(el("dt", "", k)); dl.appendChild(el("dd", "", String(v))); });
  card.appendChild(dl);
  card.appendChild(el("div", "note", isCancel ? p.policy : p.price_note));
  const actions = el("div", "actions");
  const yes = el("button", "btn primary small", isCancel ? "Haan, cancel karo" : "Haan, confirm");
  const no = el("button", "btn ghost small", "Nahi");
  const decide = async (decision) => {
    yes.disabled = no.disabled = true;
    try {
      const r = await api("/api/confirm", { method: "POST", body: JSON.stringify({ session_id: state.sessionId, action_id: p.action_id, decision }) });
      card.classList.add("done");
      addMessage("assistant", r.reply);
      renderTrace(r.trace, null);
      refreshWallet();
    } catch (err) {
      addMessage("assistant", "⚠ " + err.message);
      yes.disabled = no.disabled = false;
    }
  };
  yes.addEventListener("click", () => decide("yes"));
  no.addEventListener("click", () => decide("no"));
  actions.append(yes, no);
  card.appendChild(actions);
  $("messages").appendChild(card);
  $("messages").scrollTop = $("messages").scrollHeight;
}

async function sendMessage(text) {
  text = text.trim();
  if (!text || state.busy) return;
  state.busy = true;
  $("sendBtn").disabled = true;
  $("suggestions").classList.add("hidden");
  addMessage("user", text);
  $("chatInput").value = "";
  const typing = el("div", "typing");
  typing.append("Agents kaam kar rahe hain ", el("span", "", "●"), el("span", "", "●"), el("span", "", "●"));
  $("messages").appendChild(typing);
  $("messages").scrollTop = $("messages").scrollHeight;
  try {
    const r = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message: text, session_id: state.sessionId, area: $("areaSelect").value || null }),
    });
    const isNew = state.sessionId !== r.session_id;
    state.sessionId = r.session_id;
    typing.remove();
    addMessage("assistant", r.reply, { sources: r.sources, meta: `${(r.latency_ms / 1000).toFixed(1)}s · ${r.tokens} tokens` });
    if (r.pending) addConfirmCard(r.pending);
    if (r.area && $("areaSelect").value !== r.area) { $("areaSelect").value = r.area; store.set("servio_area", r.area); }
    renderTrace(r.trace, r);
    if (isNew) refreshSessions();
  } catch (err) {
    typing.remove();
    addMessage("assistant", "⚠ " + err.message);
  } finally {
    state.busy = false;
    $("sendBtn").disabled = false;
    $("chatInput").focus();
  }
}

$("chatForm").addEventListener("submit", (e) => { e.preventDefault(); sendMessage($("chatInput").value); });
document.querySelectorAll(".sugg").forEach((b) => b.addEventListener("click", () => sendMessage(b.textContent)));

// ---------------- Trace panel ----------------
function renderTrace(steps, r) {
  const list = $("traceList");
  list.replaceChildren();
  $("traceMeta").textContent = r ? `${(r.latency_ms / 1000).toFixed(1)}s · ${r.tokens} tok` : "";
  if (!steps || !steps.length) { list.appendChild(el("li", "muted", "Message bhejein, yahan har qadam dikhega.")); return; }
  steps.forEach((s) => {
    const li = el("li");
    const row = el("div", "row");
    row.append(el("span", "agent", s.agent), el("span", "badge k-" + s.kind, s.kind));
    li.appendChild(row);
    const nameLine = s.name + (s.ms ? ` · ${s.ms}ms` : "") + (s.tokens ? ` · ${s.tokens} tok` : "") + (s.model ? ` · ${s.model}` : "");
    li.appendChild(el("div", "name", nameLine));
    if (s.detail) li.appendChild(el("div", "detail", s.detail));
    list.appendChild(li);
  });
}

// ---------------- Wallet + History ----------------
async function refreshWallet() {
  try {
    const d = await api("/api/dashboard");
    $("walletChip").textContent = "Wallet: PKR " + d.wallet.balance_pkr.toLocaleString();
    return d;
  } catch { return null; }
}

document.querySelectorAll("[data-tab]").forEach((b) =>
  b.addEventListener("click", async () => {
    document.querySelectorAll("[data-tab]").forEach((x) => x.classList.toggle("active", x === b));
    const showHistory = b.dataset.tab === "history";
    $("chatTab").classList.toggle("hidden", showHistory);
    $("historyTab").classList.toggle("hidden", !showHistory);
    if (showHistory) renderHistory(await refreshWallet());
  })
);

function renderHistory(d) {
  if (!d) return;
  $("statWallet").textContent = "PKR " + d.wallet.balance_pkr.toLocaleString();
  $("statBookings").textContent = d.bookings.length;
  $("statLimit").textContent = "PKR " + d.spend_limit_pkr.toLocaleString();
  $("statTickets").textContent = d.tickets.length;
  const body = $("bookingRows");
  body.replaceChildren();
  d.bookings.forEach((b) => {
    const tr = el("tr");
    [b.id, b.service_name, b.provider_name, b.area, b.date, b.slot, Number(b.amount).toLocaleString()].forEach((v) => tr.appendChild(el("td", "", v)));
    const td = el("td"); td.appendChild(el("span", "status " + b.status, b.status)); tr.appendChild(td);
    body.appendChild(tr);
  });
  $("noBookings").classList.toggle("hidden", d.bookings.length > 0);
  const tl = $("ticketList");
  tl.replaceChildren();
  d.tickets.forEach((t) => tl.appendChild(el("li", "", `${t.id} · ${t.subject} · ${t.status} · ${t.created_at}`)));
  if (!d.tickets.length) tl.appendChild(el("li", "muted", "Koi ticket nahi."));
}

// ---------------- 3D background (Three.js) ----------------
function start3D() {
  if (!window.THREE) return;   // CDN na chale to bhi app chalti rahe
  const canvas = $("bg3d");
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, 1, 0.1, 100);
  camera.position.z = 14;
  const css = getComputedStyle(document.documentElement);
  const c1 = new THREE.Color(css.getPropertyValue("--primary").trim() || "#2dd4bf");
  const c2 = new THREE.Color(css.getPropertyValue("--primary-2").trim() || "#6366f1");
  const shapes = [];
  const geos = [new THREE.IcosahedronGeometry(1.4, 0), new THREE.TorusKnotGeometry(0.9, 0.28, 90, 12), new THREE.OctahedronGeometry(1.2, 0), new THREE.TorusGeometry(1, 0.35, 16, 40)];
  for (let i = 0; i < 9; i++) {
    const mat = new THREE.MeshStandardMaterial({ color: i % 2 ? c1 : c2, metalness: 0.4, roughness: 0.35, transparent: true, opacity: 0.85 });
    const mesh = new THREE.Mesh(geos[i % geos.length], mat);
    mesh.position.set((Math.random() - 0.5) * 22, (Math.random() - 0.5) * 12, (Math.random() - 0.5) * 6 - 2);
    const s = 0.5 + Math.random() * 0.9; mesh.scale.set(s, s, s);
    mesh.userData = { spin: 0.002 + Math.random() * 0.006, float: Math.random() * Math.PI * 2 };
    scene.add(mesh); shapes.push(mesh);
  }
  scene.add(new THREE.AmbientLight(0xffffff, 0.45));
  const light = new THREE.PointLight(0xffffff, 1.2); light.position.set(6, 8, 10); scene.add(light);
  let mx = 0, my = 0;
  window.addEventListener("pointermove", (e) => { mx = e.clientX / innerWidth - 0.5; my = e.clientY / innerHeight - 0.5; });
  const resize = () => { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); };
  window.addEventListener("resize", resize); resize();
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  (function loop(t) {
    shapes.forEach((m) => { m.rotation.x += m.userData.spin; m.rotation.y += m.userData.spin * 1.3; m.position.y += Math.sin(t / 1400 + m.userData.float) * 0.003; });
    camera.position.x += (mx * 2 - camera.position.x) * 0.03;
    camera.position.y += (-my * 2 - camera.position.y) * 0.03;
    camera.lookAt(0, 0, 0);
    renderer.render(scene, camera);
    if (!reduce) requestAnimationFrame(loop);
  })(0);
}

// Cards par mouse se halka 3D jhukaao
document.addEventListener("pointermove", (e) => {
  const card = e.target.closest && e.target.closest(".auth-card, .stat");
  document.querySelectorAll(".auth-card, .stat").forEach((c) => { if (c !== card) c.style.transform = ""; });
  if (!card) return;
  const r = card.getBoundingClientRect();
  const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
  card.style.transform = `perspective(900px) rotateY(${x * 6}deg) rotateX(${-y * 6}deg) translateY(-3px)`;
});

// ---------------- Start ----------------
start3D();
if (state.token) {
  api("/api/auth/me").then((u) => { state.name = u.name; showApp(); }).catch(() => logout());
}
