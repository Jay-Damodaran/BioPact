// BioPact web app entry point. Calls the backend API with fetch(); live updates use EventSource.
// Screens: login, consent, home (my pacts), new pact, pact page, join with code, rewards.
// Privacy: other members' raw health numbers are shown only in head-to-head races they agreed to share in.
"use strict";

const view = document.getElementById("view");
let me = null;          // { id, display_name, needs_consent, demo_mode, ... }
let cheerStream = null; // EventSource for live cheers

// --- Small helpers ------------------------------------------------------------

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function render(html) { view.innerHTML = html; window.scrollTo(0, 0); }
function loading() { render('<div class="spinner" role="status" aria-label="Loading"></div>'); }
function go(hash) { location.hash = hash; }

function toast(text, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = text;
  document.getElementById("toasts").appendChild(el);
  setTimeout(() => el.remove(), 4500);
}

function sheet(html) {
  const root = document.getElementById("sheet-root");
  root.innerHTML = `<div class="sheet-backdrop"><div class="sheet" role="dialog" aria-modal="true">${html}</div></div>`;
  const backdrop = root.firstElementChild;
  const close = () => { root.innerHTML = ""; };
  backdrop.addEventListener("click", e => { if (e.target === backdrop) close(); });
  return { el: backdrop.firstElementChild, close };
}

function showError(el, err) {
  if (el) { el.textContent = err.message; el.hidden = false; } else toast(err.message);
}

function sampleBadge() {
  return api.usingSamples ? ' <span class="badge sample" title="Shown until the goal and coupon services are merged">Sample data</span>' : "";
}

const MODE_LABEL = { solo: "Just me", friends: "Friends", matched: "Matched" };
const RANKING = {
  improvement: { name: "Beat your normal", text: "Everyone competes against their own baseline, so anyone can win." },
  raw: { name: "Head-to-head", text: "Real totals: whoever runs the most miles wins. Everyone in the pact sees each other's numbers." },
  completion: { name: "% of your target", text: "Each person sets a target; closest to 100% wins." },
};
const EXAMPLES = ["Go to bed at the same time every night", "Walk more than my normal",
                  "Sleep at least 7 hours", "Recover better after workouts"];
// Head-to-head races: ranked by real totals. The goal text goes through the goal checker like any goal.
const RACES = [
  { icon: "🏃", title: "Most miles this week", goal: "Run or walk the most miles this week" },
  { icon: "⏱️", title: "Most active minutes", goal: "Be active for the most minutes this week" },
  { icon: "👟", title: "Most steps", goal: "Take the most steps this week" },
  { icon: "💪", title: "Most workout minutes", goal: "Work out for the most minutes this week" },
];
// Never ranked head-to-head: these stay private to each person (matches the server's rule).
const PRIVATE_METRICS = new Set(["resting_hr_bpm", "resting_hrv_ms", "sleep_avg_hr_bpm", "sleep_hrv_ms",
  "sleep_spo2_pct", "sleep_resp_rate_brpm", "recovery_score"]);
function canRace(rule) {
  const c = (rule.conditions || [])[0];
  return !c || (!PRIVATE_METRICS.has(c.metric) && c.comparator === "at_least");
}

function parseDay(iso) { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); }
function fmtDay(iso) { return parseDay(iso).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" }); }

function pactTiming(p) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const start = parseDay(p.start_date), end = parseDay(p.end_date);
  const total = Math.round((end - start) / 864e5) + 1;
  if (p.status === "ended") return { label: "Finished", day: total, total };
  if (today < start) {
    const days = Math.round((start - today) / 864e5);
    return { label: days === 1 ? "Starts tomorrow" : `Starts ${fmtDay(p.start_date)}`, day: 0, total };
  }
  const day = Math.min(total, Math.round((today - start) / 864e5) + 1);
  return { label: `Day ${day} of ${total}`, day, total };
}

function myPlace(p) {
  const mine = p.members.find(m => m.is_me);
  return mine && mine.place ? `#${mine.place} of ${p.member_count}` : null;
}
function ordinal(n) {
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}

// --- Session ------------------------------------------------------------------

async function loadMe() {
  try { me = await api.get("/auth/me"); } catch (e) { me = null; }
  document.getElementById("topbar").hidden = !me;
  document.getElementById("tabbar").hidden = !me || me.needs_consent;
  if (me && !me.needs_consent) startCheers(); else stopCheers();
  return me;
}

function startCheers() {
  if (cheerStream || !window.EventSource) return;
  cheerStream = new EventSource("/cheers/stream");
  cheerStream.addEventListener("cheer", e => {
    const c = JSON.parse(e.data);
    toast(`${c.from_name}: ${c.text}`, "cheer");
  });
}

function stopCheers() { if (cheerStream) { cheerStream.close(); cheerStream = null; } }

document.getElementById("logout-btn").addEventListener("click", async () => {
  await api.post("/auth/logout").catch(() => {});
  stopCheers();
  me = null;
  go("#/login");
  route();
});

// --- Login and consent ---------------------------------------------------------

async function screenLogin(params) {
  const signingUp = params && params.get("new") === "1";
  let demo = null;
  try { demo = await api.get("/auth/demo-accounts"); } catch (e) { /* not in demo mode */ }
  render(`
    <div class="welcome">
      <div class="logo">Bio<span>Pact</span></div>
      <p class="muted">Make a pact with your friends. Your wristband keeps score, and everyone competes against their own normal.</p>
    </div>
    <form class="card stack" id="auth">
      <h2>${signingUp ? "Create your account" : "Log in"}</h2>
      ${signingUp ? `<div>
        <label class="field" for="name">Your name</label>
        <input id="name" type="text" maxlength="40" autocomplete="nickname" placeholder="What your pact members will see" required>
      </div>` : ""}
      <div>
        <label class="field" for="email">Email</label>
        <input id="email" type="email" maxlength="254" autocomplete="${signingUp ? "email" : "username"}" required>
      </div>
      <div>
        <label class="field" for="password">Password</label>
        <input id="password" type="password" minlength="${signingUp ? 8 : 1}" maxlength="128"
          autocomplete="${signingUp ? "new-password" : "current-password"}" required>
        ${signingUp ? '<p class="small muted">At least 8 characters.</p>' : ""}
      </div>
      <button class="btn" type="submit">${signingUp ? "Create account" : "Log in"}</button>
      <p class="error" id="err" hidden></p>
      <p class="small muted">${signingUp
        ? 'Already have an account? <a href="#/login">Log in</a>'
        : 'New to BioPact? <a href="#/login?new=1">Create an account</a>'}</p>
    </form>
    ${demo && demo.emails.length ? `<p class="privacy"><span>🧪</span><span>Demo accounts:
      ${demo.emails.map(e => `<code>${esc(e)}</code>`).join(", ")}. Password <code>${esc(demo.password)}</code>.</span></p>` : ""}`);
  view.querySelector("#auth").addEventListener("submit", async e => {
    e.preventDefault();
    const btn = view.querySelector("#auth button[type=submit]");
    const body = { email: view.querySelector("#email").value, password: view.querySelector("#password").value };
    btn.disabled = true;
    try {
      if (signingUp) await api.post("/auth/signup", { ...body, display_name: view.querySelector("#name").value });
      else await api.post("/auth/login", body);
      afterLogin();
    } catch (err) { showError(view.querySelector("#err"), err); btn.disabled = false; }
  });
}

async function afterLogin() {
  await loadMe();
  go(me && me.needs_consent ? "#/consent" : "#/");
  route();
}

async function screenConsent() {
  const terms = await api.get("/auth/terms");
  render(`
    <h1>Before you start</h1>
    <p class="muted">Here's exactly what BioPact uses and who sees it.</p>
    <div class="card"><ul class="terms">${terms.points.map(t => `<li>${esc(t)}</li>`).join("")}</ul></div>
    <form class="card stack" id="consent">
      <label class="toggle"><input type="checkbox" id="progress" checked>
        <span><strong>Share my progress with pact members</strong><br>
        <span class="muted small">Your place, points and progress against your own normal. Needed to join pacts.</span></span></label>
      <label class="toggle"><input type="checkbox" id="raw">
        <span><strong>Also share raw numbers</strong><br>
        <span class="muted small">Like steps or miles. Lets matchmaking put you in head-to-head races with other top athletes. Heart-rate variability and stress are never shared.</span></span></label>
      <button class="btn" type="submit">I agree</button>
      <p class="error" id="err" hidden></p>
    </form>
    <p class="muted small">Terms version ${esc(terms.version)}. BioPact is a wellness game, not medical advice.</p>`);
  view.querySelector("#consent").addEventListener("submit", async e => {
    e.preventDefault();
    try {
      await api.post("/auth/consent", {
        share_progress: view.querySelector("#progress").checked,
        share_raw_values: view.querySelector("#raw").checked,
      });
      await loadMe();
      go("#/");
    } catch (err) { showError(view.querySelector("#err"), err); }
  });
}

// --- Home ---------------------------------------------------------------------

function pactCard(p) {
  const t = pactTiming(p);
  const place = myPlace(p);
  return `
    <a class="card" href="#/pact/${p.id}">
      <div class="row between">
        <span class="badge ${p.status === "ended" ? "grey" : ""}">${esc(MODE_LABEL[p.mode] || p.mode)}</span>
        <span class="muted small">${esc(t.label)}</span>
      </div>
      <h2 style="margin-top:10px">${esc(p.title)}</h2>
      <div class="row between small">
        <span class="muted">${p.member_count} ${p.member_count === 1 ? "person" : "people"}</span>
        ${p.i_won ? '<span class="badge gold">You won!</span>' : place ? `<strong>${esc(place)}</strong>` : ""}
      </div>
    </a>`;
}

async function screenHome() {
  const [pacts, queue] = await Promise.all([api.get("/pacts/mine"), api.get("/match/queue")]);
  const active = pacts.filter(p => p.status !== "ended");
  const ended = pacts.filter(p => p.status === "ended");
  render(`
    <h1>Hi, ${esc(me.display_name)}</h1>
    <p class="muted">${active.length ? "Here's how your pacts are going." : "Pick a health goal and make a pact."}</p>
    <div class="row">
      <a class="btn" href="#/new">New pact</a>
      <a class="btn secondary" href="#/join">Join with code</a>
    </div>
    ${queue.length ? `<p class="section-title">Finding your group</p>
      <div class="stack">${queue.map(q => `
        <div class="card row between">
          <div><strong>${esc(q.title)}</strong><br>
            <span class="muted small">${q.waiting_count} of ${q.needed} people ready. We match people at a similar level.</span></div>
          <button class="btn small ghost" data-unqueue="${q.goal_rule_id}">Cancel</button>
        </div>`).join("")}</div>` : ""}
    <a class="card replay-link" href="#/scoring">
      <span class="replay-icon">🔁</span>
      <span><strong>Ways to score</strong><span class="muted small">The same real data, scored three different ways.</span></span>
    </a>
    <p class="section-title">Active pacts</p>
    ${active.length ? `<div class="stack">${active.map(pactCard).join("")}</div>` : `
      <div class="card empty"><div class="big">🤝</div><p>No pacts yet.</p>
        <p class="muted small">Go solo, invite friends, or get matched with people at your level.</p></div>`}
    ${ended.length ? `<p class="section-title">Finished</p><div class="stack">${ended.map(pactCard).join("")}</div>` : ""}
    <div class="row" style="margin-top:16px"><button class="btn small ghost" id="sync">↻ Sync my wristband</button></div>
    ${me.demo_mode ? `<p class="section-title">Demo controls</p>
      <div class="row"><button class="btn small ghost" id="run-match">Run matchmaking</button>
      <button class="btn small ghost" id="advance">Start/end pacts on schedule</button></div>` : ""}`);

  view.querySelectorAll("[data-unqueue]").forEach(b => b.addEventListener("click", async () => {
    await api.del(`/match/queue/${b.dataset.unqueue}`).catch(e => toast(e.message));
    route();
  }));
  const sync = view.querySelector("#sync");
  sync.addEventListener("click", async () => {
    sync.disabled = true; sync.textContent = "Syncing…";
    try {
      await api.post("/api/sync");
      for (let i = 0; i < 60; i++) {  // up to about 2 minutes
        await new Promise(r => setTimeout(r, 2000));
        const st = await api.get("/api/sync");
        if (!st.running) { toast(st.last_error ? "Sync didn't finish. Try again later." : "Up to date"); break; }
      }
      route();
    } catch (e) { toast(e.message); sync.disabled = false; sync.textContent = "↻ Sync my wristband"; }
  });
  const run = view.querySelector("#run-match");
  if (run) run.addEventListener("click", async () => {
    try { const r = await api.post("/demo/match/run"); toast(`${r.new_pacts.length} new matched pact(s)`); route(); }
    catch (e) { toast(e.message); }
  });
  const adv = view.querySelector("#advance");
  if (adv) adv.addEventListener("click", async () => {
    try { const r = await api.post("/demo/advance"); toast(`Started ${r.started.length}, ended ${r.ended.length}`); route(); }
    catch (e) { toast(e.message); }
  });
}

// --- New pact (goal -> check the rule -> set up the pact) ------------------------

const draft = { rule: null, race: false };

function steps(n) {
  return `<div class="steps" aria-hidden="true">${[1, 2, 3].map(i => `<span class="${i <= n ? "on" : ""}"></span>`).join("")}</div>`;
}

async function screenNewGoal() {
  let saved = [];
  try { saved = await api.get("/goals?approved_only=true"); } catch (e) { /* list is optional */ }
  render(`
    ${steps(1)}
    <h1>What's your goal?</h1>
    <p class="section-title">Race your friends</p>
    <div class="race-grid">${RACES.map((r, i) => `
      <button type="button" class="card race" data-race="${i}"><span class="race-icon">${r.icon}</span>
        <strong>${esc(r.title)}</strong></button>`).join("")}</div>
    <p class="section-title">Or set your own goal</p>
    <p class="muted">Say it in your own words. We'll work out how your wristband can track it.</p>
    <form class="card stack" id="goal">
      <textarea id="goal-text" rows="3" maxlength="300" placeholder="e.g. I want to go to bed at the same time every night" required></textarea>
      <div class="chips">${EXAMPLES.map(x => `<button type="button" class="chip" data-example="${esc(x)}">${esc(x)}</button>`).join("")}</div>
      <button class="btn" type="submit" id="go">Check my goal</button>
      <p class="error" id="err" hidden></p>
    </form>
    ${saved.length ? `<p class="section-title">Popular goals${sampleBadge()}</p>
      <div class="stack">${saved.slice(0, 6).map(r => `
        <button class="card choice" data-rule="${r.rule_id}" style="width:100%;text-align:left">
          <span><strong>${esc(r.rule.title)}</strong><span class="muted small">${esc(r.rule.summary)}</span></span>
        </button>`).join("")}</div>` : ""}`);

  const text = view.querySelector("#goal-text");
  view.querySelectorAll("[data-race]").forEach(b => b.addEventListener("click", () => {
    text.value = RACES[Number(b.dataset.race)].goal;
    draft.race = true;
    view.querySelector("#goal").requestSubmit();
  }));
  text.addEventListener("input", () => { draft.race = false; });
  view.querySelectorAll("[data-example]").forEach(b => b.addEventListener("click", () => { text.value = b.dataset.example; text.focus(); }));
  view.querySelectorAll("[data-rule]").forEach(b => b.addEventListener("click", () => {
    draft.rule = saved.find(r => String(r.rule_id) === b.dataset.rule);
    draft.race = false;
    go("#/new/setup");
  }));
  view.querySelector("#goal").addEventListener("submit", async e => {
    e.preventDefault();
    const btn = view.querySelector("#go");
    btn.disabled = true; btn.textContent = "Checking…";
    try {
      draft.rule = await api.post("/goals/compile", { goal_text: text.value, research: false });
      go("#/new/check");
    } catch (err) {
      showError(view.querySelector("#err"), err.status === 503 ? new Error("The goal checker is busy. Try a popular goal below.") : err);
      btn.disabled = false; btn.textContent = "Check my goal";
    }
  });
}

function screenNewCheck() {
  const r = draft.rule;
  if (!r) return go("#/new");
  const rule = r.rule;
  const trackable = (rule.status === "ok" || rule.status === "unsafe_softened");
  render(`
    ${steps(2)}
    <h1>${trackable ? "Here's how we'll track it" : "We can't track that one"}</h1>
    <div class="card stack">
      <div class="row between"><span class="badge">${esc(rule.category)}</span>${sampleBadge()}</div>
      <h2>${esc(rule.title)}</h2>
      <p>${esc(rule.summary)}</p>
      ${trackable && draft.race ? `<p class="muted small">A race: real totals over the pact, most wins.</p>` : ""}
      ${trackable && !draft.race ? `<p class="muted small">Goal met on ${rule.days_required} of ${rule.period_days} days.
        ${rule.rest_day_credit ? "Low-recovery rest days don't count against you." : ""}</p>` : ""}
      ${rule.user_message ? `<p class="muted">${esc(rule.user_message)}</p>` : ""}
    </div>
    ${trackable ? `
      <div class="row"><button class="btn" id="yes">Looks right</button><button class="btn ghost" id="no">Not quite</button></div>` : `
      <a class="btn" href="#/new">Try a different goal</a>`}
    <p class="error" id="err" hidden></p>`);
  if (!trackable) return;
  view.querySelector("#yes").addEventListener("click", async () => {
    try { await api.post(`/goals/${r.rule_id}/approve`); go("#/new/setup"); }
    catch (e) { showError(view.querySelector("#err"), e); }
  });
  view.querySelector("#no").addEventListener("click", () => {
    const s = sheet(`
      <h2>What's not right?</h2>
      <p class="muted small">This helps us get it right next time.</p>
      <textarea id="why" rows="3" maxlength="200" placeholder="e.g. I meant fewer hours on my phone, not more sleep"></textarea>
      <div class="row" style="margin-top:12px"><button class="btn" id="send">Try again</button></div>`);
    s.el.querySelector("#send").addEventListener("click", async () => {
      await api.post(`/goals/${r.rule_id}/reject`, { reason: s.el.querySelector("#why").value }).catch(() => {});
      s.close();
      go("#/new");
    });
  });
}

async function screenNewSetup() {
  const r = draft.rule;
  if (!r) return go("#/new");
  const raceable = canRace(r.rule);
  const firstRanking = draft.race && raceable ? "raw" : "improvement";
  let offers = [];
  try { offers = await api.get(`/coupons/offers?category=${encodeURIComponent(r.rule.category)}`); } catch (e) { /* optional */ }
  render(`
    ${steps(3)}
    <h1>Set up your pact</h1>
    <p class="muted">${esc(r.rule.title)}</p>
    <form class="stack" id="setup">
      <p class="section-title">Who's in?</p>
      <div class="choices">
        <label class="choice"><input type="radio" name="mode" value="friends" checked>
          <span><strong>Friends</strong><span class="muted small">Invite people with a code. Starts tomorrow.</span></span></label>
        <label class="choice"><input type="radio" name="mode" value="matched">
          <span><strong>Match me</strong><span class="muted small">Join 3–5 people at a similar fitness level.</span></span></label>
        <label class="choice"><input type="radio" name="mode" value="solo">
          <span><strong>Just me</strong><span class="muted small">Hit your goal on enough days to win. Starts today.</span></span></label>
      </div>

      <div id="friends-only" class="stack">
        <p class="section-title">How do we rank?</p>
        <div class="choices">${Object.entries(RANKING).filter(([k]) => k !== "raw" || raceable).map(([k, v]) => `
          <label class="choice"><input type="radio" name="ranking" value="${k}" ${k === firstRanking ? "checked" : ""}>
            <span><strong>${v.name}</strong><span class="muted small">${v.text}</span></span></label>`).join("")}
        </div>
        ${raceable ? "" : '<p class="muted small">This goal uses private health data, so it can\'t be a head-to-head race.</p>'}
        <label class="toggle" id="share-wrap"><input type="checkbox" id="share">
          <span>I agree that everyone in this pact sees my totals for this goal. Heart rate and HRV always stay private.</span></label>
        <div><label class="field" for="size">Group size</label>
          <select id="size">${[2, 3, 4, 5, 6, 8, 10].map(n => `<option ${n === 6 ? "selected" : ""}>${n}</option>`).join("")}</select></div>
      </div>

      <div id="length-wrap"><label class="field" for="length">How long?</label>
        <select id="length"><option value="3">3 days</option><option value="7" selected>1 week</option><option value="14">2 weeks</option></select></div>

      <div id="reward-wrap" class="stack">
        <p class="section-title">Reward for 1st place${sampleBadge()}</p>
        <div class="choices">
          <label class="choice"><input type="radio" name="reward" value="" checked>
            <span><strong>🎁 Surprise reward</strong><span class="muted small">A sponsor deal that fits this goal, revealed at the end.</span></span></label>
          ${offers.map(o => `
          <label class="choice"><input type="radio" name="reward" value="${o.id}">
            <span><strong>${esc(o.sponsor)}: ${esc(o.title)}</strong><span class="muted small">${esc(o.discount_text || "")}</span></span></label>`).join("")}
        </div>
        <label class="toggle" id="surprise-wrap"><input type="checkbox" id="surprise">
          <span>Keep the reward hidden until the pact ends</span></label>
      </div>

      <button class="btn" type="submit" id="create">Make the pact</button>
      <p class="error" id="err" hidden></p>
    </form>`);

  const form = view.querySelector("#setup");
  const sync = () => {
    const mode = form.querySelector("input[name=mode]:checked").value;
    view.querySelector("#friends-only").hidden = mode !== "friends";
    view.querySelector("#length-wrap").hidden = mode === "matched";
    view.querySelector("#reward-wrap").hidden = mode === "matched";
    view.querySelector("#create").textContent = mode === "matched" ? "Find my group" : "Make the pact";
    const ranking = form.querySelector("input[name=ranking]:checked");
    view.querySelector("#share-wrap").hidden = !(mode === "friends" && ranking && ranking.value === "raw");
  };
  form.querySelectorAll("input[name=mode], input[name=ranking]").forEach(i => i.addEventListener("change", sync));
  sync();

  form.addEventListener("submit", async e => {
    e.preventDefault();
    const mode = form.querySelector("input[name=mode]:checked").value;
    const err = view.querySelector("#err");
    try {
      if (mode === "matched") {
        await api.post("/match/queue", { goal_rule_id: r.rule_id });
        toast("You're in the queue. We'll group you with people at your level.");
        draft.rule = null;
        return go("#/");
      }
      const reward = form.querySelector("input[name=reward]:checked").value;
      const ranking = mode === "friends" ? form.querySelector("input[name=ranking]:checked").value : "completion";
      const share = view.querySelector("#share").checked;
      if (ranking === "raw" && !share) throw new Error("Tick the box to share your totals, or pick another way to rank.");
      const pact = await api.post("/pacts", {
        goal_rule_id: r.rule_id,
        mode,
        ranking_mode: ranking,
        share_numbers: ranking === "raw" && share,
        period_days: Number(view.querySelector("#length").value),
        max_members: mode === "friends" ? Number(view.querySelector("#size").value) : undefined,
        reward_coupon_id: reward ? Number(reward) : undefined,
        reward_is_surprise: view.querySelector("#surprise").checked,
      });
      draft.rule = null; draft.race = false;
      go(`#/pact/${pact.id}${mode === "friends" ? "?invite=1" : ""}`);
    } catch (ex) { showError(err, ex); }
  });
}

// --- Pact page ------------------------------------------------------------------

// Friendly names for the "your data looked unusual" note (only ever shown to that person).
const METRIC_LABELS = { steps: "steps", step_distance_mi: "distance", step_active_min: "active minutes",
  workout_minutes: "workout minutes", sleep_duration_min: "sleep", time_in_bed_min: "time in bed",
  active_calories: "active calories" };

async function screenPact(id, params) {
  const [p, fair] = await Promise.all([
    api.get(`/pacts/${id}`),
    api.get(`/fair-play/pacts/${id}`).catch(() => ({})),  // Jay's fair play; optional
  ]);
  const underReview = uid => !!(fair[String(uid)] && fair[String(uid)].under_review);
  const myUnusual = (fair[String(me.id)] && fair[String(me.id)].unusual) || [];
  const t = pactTiming(p);
  // Bars run from the lowest score to the highest, so "below my normal" (negative) scores still draw.
  const scored = p.members.filter(m => m.points !== null).map(m => m.points);
  const lo = Math.min(0, ...scored), hi = Math.max(lo + 1e-9, ...scored);
  const barPct = m => m.points === null ? 0 : Math.max(4, Math.round(((m.points - lo) / (hi - lo)) * 100));
  const totalText = m => m.total === null || m.total === undefined ? ""
    : `${m.total.toLocaleString()}${p.unit ? " " + p.unit : ""}${p.total_is_average ? " a day" : ""}`;
  const pct = t.total ? Math.round((t.day / t.total) * 100) : 0;
  const offer = p.reward.offer;
  const reward = p.reward.hidden ? "🎁 Surprise reward, revealed when the pact ends"
    : offer ? `🎁 1st place wins: <strong>${esc(offer.sponsor)}</strong>, ${esc(offer.title)}`
    : p.reward.kind === "chosen" ? "🎁 A sponsor reward chosen by the creator"
    : "🎁 A surprise sponsor deal that fits this goal";

  render(`
    <div class="card hero stack">
      <div class="row between"><span class="badge" style="background:rgba(255,255,255,.18);color:#fff">${esc(MODE_LABEL[p.mode])}</span>
        <span class="small">${esc(t.label)}</span></div>
      <h1 style="margin:4px 0 0">${esc(p.title)}</h1>
      ${p.summary && p.summary !== p.title ? `<p class="muted" style="margin:0">${esc(p.summary)}</p>` : ""}
      <div class="progress" aria-label="Pact progress"><span style="width:${pct}%"></span></div>
      <div class="row between small"><span>${fmtDay(p.start_date)}</span>
        <span>${p.ranking_mode ? esc(RANKING[p.ranking_mode].name) : ""}</span><span>${fmtDay(p.end_date)}</span></div>
    </div>

    ${p.status === "ended" ? `<div class="card reward stack">
        <h2>${p.i_won ? "🏆 You won!" : "Pact finished"}</h2>
        ${p.mode === "solo" ? `<p><strong>${p.i_won ? "You hit your goal." : "You didn't quite hit your goal this time."}</strong></p>`
          : myPlace(p) ? `<p><strong>You finished ${esc(ordinal(p.members.find(m => m.is_me).place))} of ${p.member_count}.</strong>
          ${!p.i_won && p.winner_names.length ? `${esc(p.winner_names.join(" and "))} took 1st.` : ""}</p>` : ""}
        ${offer ? `<p>${p.i_won ? "You won" : "The prize was"} <strong>${esc(offer.sponsor)}</strong>: ${esc(offer.title)}.</p>` : ""}
        <p>${p.i_won ? "Your reward is waiting in Rewards." : "Nice work showing up. Ready for the next one?"}</p>
        ${p.i_won ? '<a class="btn" href="#/wallet">Open my reward</a>' : '<a class="btn" href="#/new">Start a new pact</a>'}
      </div>` : `<div class="card reward small">${reward}</div>`}

    ${p.can_invite ? `<div class="card stack">
        <div class="row between"><h2 style="margin:0">Invite friends</h2>
          <span class="muted small">${p.member_count} of ${p.max_members} joined</span></div>
        <div id="invite-box"><button class="btn secondary" id="invite">Get an invite code</button></div>
      </div>` : ""}

    <p class="section-title">${p.mode === "solo" ? "Your progress" : "Leaderboard"}</p>
    <div class="card">
      ${p.members.some(m => m.points !== null) ? "" : `<p class="muted small">Scores appear after the first day of data syncs from your wristband.</p>`}
      <ol class="board">${p.members.map(m => `
        <li>
          <span class="place ${m.place && m.place <= 3 ? "p" + m.place : ""}">${m.place || "–"}</span>
          <div><strong>${esc(m.display_name)}</strong>${m.is_me ? '<span class="me-tag">YOU</span>' : ""}${m.won ? " 🏆" : ""}
            ${underReview(m.user_id) ? '<span class="badge grey review">Under review</span>' : ""}
            ${p.shows_numbers && totalText(m) ? `<span class="total">${esc(totalText(m))}</span>` : ""}
            <div class="bar"><span style="width:${barPct(m)}%"></span></div></div>
          ${m.is_me || p.mode === "solo" || p.status === "ended" ? `<span class="small muted">${p.shows_numbers ? "" : (m.points ?? "")}</span>`
            : `<div class="row-actions"><button class="btn small secondary" data-cheer="${m.user_id}" data-name="${esc(m.display_name)}">Cheer</button>
               <button class="report-btn" data-report="${m.user_id}" data-name="${esc(m.display_name)}">Report</button></div>`}
        </li>`).join("")}</ol>
    </div>
    ${myUnusual.length ? `<p class="privacy"><span>👀</span><span>${myUnusual.map(u =>
      `Your ${esc(METRIC_LABELS[u.metric] || "numbers")} on ${esc(fmtDay(u.day))} looked unusual.`).join(" ")}
      If that's right, there's nothing to do. Only you can see this.</span></p>` : ""}
    <p class="privacy"><span>🔒</span><span>${p.shows_numbers
      ? "Head-to-head: everyone here agreed to share their totals for this goal. Heart rate and HRV always stay private."
      : "Members see places and points against each person's own normal. Raw health data and heart-rate variability stay private."}</span></p>

    <div class="stack" style="margin-top:20px">
      ${me.demo_mode && p.status !== "ended" ? '<button class="btn ghost" id="end">Demo: skip to the end</button>' : ""}
      ${p.status !== "ended" ? '<button class="btn danger" id="leave">Leave pact</button>' : ""}
    </div>`);

  const inviteBtn = view.querySelector("#invite");
  const getCode = async () => {
    try {
      const inv = await api.post(`/pacts/${id}/invites`);
      const link = `${location.origin}/#/join/${inv.code}`;
      view.querySelector("#invite-box").innerHTML = `
        <div class="invite-code">${esc(inv.code)}</div>
        <p class="muted small" style="text-align:center">Works for one friend for 3 days. Make another for each person.</p>
        <div class="row"><button class="btn" id="share">Share</button><button class="btn ghost" id="another">New code</button></div>`;
      view.querySelector("#share").addEventListener("click", async () => {
        const text = `Join my BioPact "${p.title}" with code ${inv.code}: ${link}`;
        if (navigator.share) navigator.share({ title: "BioPact", text, url: link }).catch(() => {});
        else { await navigator.clipboard.writeText(text).catch(() => {}); toast("Invite copied"); }
      });
      view.querySelector("#another").addEventListener("click", getCode);
    } catch (e) { toast(e.message); }
  };
  if (inviteBtn) { inviteBtn.addEventListener("click", getCode); if (params.get("invite")) getCode(); }

  view.querySelectorAll("[data-cheer]").forEach(b => b.addEventListener("click", () =>
    openCheer(Number(id), Number(b.dataset.cheer), b.dataset.name)));
  view.querySelectorAll("[data-report]").forEach(b => b.addEventListener("click", () =>
    openReport(Number(id), Number(b.dataset.report), b.dataset.name)));

  const leave = view.querySelector("#leave");
  if (leave) leave.addEventListener("click", async () => {
    if (!confirm("Leave this pact? There's no penalty.")) return;
    try { await api.post(`/pacts/${id}/leave`); go("#/"); } catch (e) { toast(e.message); }
  });
  const end = view.querySelector("#end");
  if (end) end.addEventListener("click", async () => {
    try { await api.post(`/demo/pacts/${id}/end`); route(); } catch (e) { toast(e.message); }
  });
}

let reasonsCache = null;
async function openReport(pactId, userId, name) {
  try { reasonsCache = reasonsCache || await api.get("/fair-play/reasons"); }
  catch (e) { return toast("Reporting isn't available right now."); }
  const s = sheet(`
    <h2>Report ${esc(name)}?</h2>
    <p class="muted small">Tell us what seems unfair. ${esc(name)} won't see who reported them. Nobody is removed on a report alone: we also check their data.</p>
    <div class="choices">${Object.entries(reasonsCache).map(([code, label], i) => `
      <label class="choice"><input type="radio" name="reason" value="${esc(code)}" ${i === 0 ? "checked" : ""}>
        <span>${esc(label)}</span></label>`).join("")}</div>
    <div class="row" style="margin-top:12px"><button class="btn" id="send-report">Send report</button>
      <button class="btn ghost" id="cancel-report">Cancel</button></div>
    <p class="error" id="report-err" hidden></p>`);
  s.el.querySelector("#cancel-report").addEventListener("click", s.close);
  s.el.querySelector("#send-report").addEventListener("click", async () => {
    try {
      await api.post("/fair-play/reports", { pact_id: pactId, reported_user_id: userId,
        reason: s.el.querySelector("input[name=reason]:checked").value });
      s.close();
      toast("Report received. Thanks for keeping it fair.");
    } catch (e) { showError(s.el.querySelector("#report-err"), e); }
  });
}

let presetsCache = null;
async function openCheer(pactId, toUserId, name) {
  presetsCache = presetsCache || await api.get("/cheers/presets");
  const s = sheet(`
    <h2>Cheer on ${esc(name)}</h2>
    <div class="chips">${presetsCache.map(p => `<button class="chip" data-preset="${p.id}">${esc(p.text)}</button>`).join("")}</div>
    <p class="section-title">Or write your own</p>
    <div class="row"><input type="text" id="cheer-text" maxlength="100" placeholder="Keep it kind!">
      <button class="btn small" id="send">Send</button></div>
    <p class="error" id="cheer-err" hidden></p>`);
  const send = async body => {
    try {
      await api.post("/cheers", { pact_id: pactId, to_user_id: toUserId, ...body });
      s.close();
      toast(`Cheer sent to ${name}`);
    } catch (e) { showError(s.el.querySelector("#cheer-err"), e); }
  };
  s.el.querySelectorAll("[data-preset]").forEach(b => b.addEventListener("click", () => send({ preset: b.dataset.preset })));
  s.el.querySelector("#send").addEventListener("click", () => send({ text: s.el.querySelector("#cheer-text").value }));
}

// --- Ways to score (Jay's season replay, scoring_engine.routes) ---------------------------------

const REPLAY_MODES = [
  { key: "raw", name: "Raw numbers", text: "Most wins. Rewards whoever is already fittest." },
  { key: "completion", name: "% of the goal", text: "Did you hit the target? Ties are common." },
  { key: "improvement", name: "Beat your normal", text: "Ranked against your own usual. Anyone can win." },
];

function replayScore(row) {
  if (row.total === null || row.total === undefined) return "no data";
  const n = Number(row.total);
  if (/SD/.test(row.unit)) return `${n > 0 ? "+" : ""}${n.toFixed(1)} vs. their normal`;
  if (/%/.test(row.unit)) return `${Math.round(n)}% of goal`;
  const unit = row.unit.replace(" per day", "/day");
  return `${Math.round(n).toLocaleString()} ${unit}`;
}

async function screenReplay(params) {
  const goal = params.get("goal") || "steps";
  const withDemo = params.get("demo") === "1";
  const [goals, r] = await Promise.all([
    api.get("/replay/goals"),
    api.get(`/replay?goal=${encodeURIComponent(goal)}&days=6${withDemo ? "&with_demo=true" : ""}`),
  ]);
  const link = (g, d) => `#/scoring?goal=${encodeURIComponent(g)}${d ? "&demo=1" : ""}`;
  render(`
    <p class="eyebrow">Ways to score</p>
    <h1>${r.winners_differ ? "Same data, different winners" : "Same data, three ways to score it"}</h1>
    <p class="muted">All the ways BioPact can score people against each other. The goal is
      ${esc(r.goal)}, with real wristband data from ${r.people} people, ${esc(fmtDay(r.start))} – ${esc(fmtDay(r.end))}.
      Only the scoring changes.</p>
    <div class="chips">${Object.entries(goals).map(([k, label]) => `
      <a class="chip ${k === goal ? "on" : ""}" href="${link(k, withDemo)}">${esc(label)}</a>`).join("")}
      <a class="chip ${withDemo ? "on" : ""}" href="${link(goal, !withDemo)}">${withDemo ? "✓ " : ""}Include demo people</a></div>
    <div class="replay-grid">${REPLAY_MODES.map(m => {
      const rows = (r.rankings[m.key] || []).slice(0, 5);
      const winners = r.winners[m.key] || [];
      return `
      <div class="card stack replay-col">
        <div><p class="tag">${esc(m.name)}</p><p class="muted small">${esc(m.text)}</p></div>
        <div class="replay-winner"><span>🏆</span><strong>${esc(winners.join(" & ") || "Nobody yet")}</strong></div>
        <ol class="replay-list">${rows.map(row => `
          <li><span class="place ${row.rank <= 3 ? "p" + row.rank : ""}">${row.rank}</span>
            <span><span class="replay-name">${esc(row.name)}</span>
              <span class="muted small replay-score">${esc(replayScore(row))}</span></span></li>`).join("")}</ol>
      </div>`;
    }).join("")}</div>
    <p class="privacy"><span>🔒</span><span>Real people appear only as “Participant N”. Heart rate, HRV and recovery are never shown.</span></p>`);
}

// --- Join with a code -------------------------------------------------------------

function screenJoin(code) {
  render(`
    <h1>Join a pact</h1>
    <p class="muted">Enter the code a friend sent you.</p>
    <form class="card stack" id="join">
      <input class="code" id="code" type="text" maxlength="6" autocomplete="off" autocapitalize="characters" value="${esc(code || "")}" required>
      <button class="btn" type="submit">Look it up</button>
      <p class="error" id="err" hidden></p>
    </form>
    <div id="preview"></div>`);
  const form = view.querySelector("#join");
  const lookup = async () => {
    const value = view.querySelector("#code").value.trim();
    const err = view.querySelector("#err"); err.hidden = true;
    try {
      const p = await api.get(`/invites/${encodeURIComponent(value)}`);
      view.querySelector("#preview").innerHTML = `
        <div class="card stack" style="margin-top:12px">
          <span class="badge">${esc(MODE_LABEL[p.mode])}</span>
          <h2>${esc(p.title)}</h2>
          ${p.summary && p.summary !== p.title ? `<p>${esc(p.summary)}</p>` : ""}
          <p class="muted small">${fmtDay(p.start_date)} – ${fmtDay(p.end_date)} · ${p.member_count} of ${p.max_members} joined:
            ${p.member_names.map(esc).join(", ")}</p>
          ${p.ranking_mode ? `<p class="muted small">Ranked by: ${esc(RANKING[p.ranking_mode].name)}</p>` : ""}
          ${p.shows_numbers ? `<p class="privacy"><span>👀</span><span>This is a head-to-head race: everyone in it sees each other's totals for this goal. Heart rate and HRV always stay private.</span></p>` : ""}
          <button class="btn" id="accept">${p.shows_numbers ? "Join and share my totals" : "Join this pact"}</button>
        </div>`;
      view.querySelector("#accept").addEventListener("click", async () => {
        try {
          const joined = await api.post(`/invites/${encodeURIComponent(value)}/accept`, { share_numbers: !!p.shows_numbers });
          go(`#/pact/${joined.id}`);
        }
        catch (e) { showError(err, e); }
      });
    } catch (e) { showError(err, e); view.querySelector("#preview").innerHTML = ""; }
  };
  form.addEventListener("submit", e => { e.preventDefault(); lookup(); });
  if (code) lookup();
}

// --- Rewards wallet --------------------------------------------------------------

async function screenWallet() {
  const coupons = await api.get("/coupons/wallet");
  const won = coupons.length ? [] : await api.get("/rewards/mine").catch(() => []);
  render(`
    <h1>Rewards${sampleBadge()}</h1>
    <p class="muted">Win 1st place in a pact to earn deals from sponsors. Sponsors never see your health data.</p>
    ${!coupons.length && won.length ? `<div class="stack">${won.map(w => `
      <a class="card reward stack" href="#/pact/${w.pact_id}">
        <div class="row between"><strong>${esc(w.offer ? w.offer.sponsor : "Reward")}</strong>
          <span class="badge gold">Won ${w.won_on ? esc(fmtDay(w.won_on)) : ""}</span></div>
        <h2>${esc(w.offer ? w.offer.title : "A sponsor reward")}</h2>
        <p class="muted small">${w.mode === "solo" ? "Goal hit" : "1st place"} in “${esc(w.pact_title)}”. Your code appears here once rewards go live.</p>
      </a>`).join("")}</div>` : coupons.length ? `<div class="stack">${coupons.map(c => `
      <div class="card ${c.revealed ? "" : "reward"} stack">
        ${c.revealed && c.offer ? `
          <div class="row between"><strong>${esc(c.offer.sponsor)}</strong>
            <span class="badge ${c.redeemed ? "grey" : "gold"}">${c.redeemed ? "Used" : esc(c.offer.discount_text || "")}</span></div>
          <h2>${esc(c.offer.title)}</h2>
          <div class="invite-code" style="font-size:1.3rem">${esc(c.code)}</div>
          ${c.redeemed ? "" : `<button class="btn secondary" data-redeem="${c.id}">Mark as used</button>`}` : `
          <h2>🎁 ${esc(c.teaser || "Surprise reward")}</h2>
          <button class="btn" data-reveal="${c.id}">Open it</button>`}
      </div>`).join("")}</div>` : `
      <div class="card empty"><div class="big">✦</div><p>No rewards yet.</p>
        <p class="muted small">Finish 1st in a pact to earn one.</p></div>`}`);
  view.querySelectorAll("[data-reveal]").forEach(b => b.addEventListener("click", async () => {
    try { await api.post(`/coupons/${b.dataset.reveal}/reveal`); route(); } catch (e) { toast(e.message); }
  }));
  view.querySelectorAll("[data-redeem]").forEach(b => b.addEventListener("click", async () => {
    try { await api.post(`/coupons/${b.dataset.redeem}/redeem`); route(); } catch (e) { toast(e.message); }
  }));
}

// --- Router -----------------------------------------------------------------------

async function route() {
  const [path, query] = (location.hash.replace(/^#/, "") || "/").split("?");
  const params = new URLSearchParams(query || "");
  const parts = path.split("/").filter(Boolean);
  const tab = { "": "home", pact: "home", scoring: "home", replay: "home", new: "new", join: "join", wallet: "wallet" }[parts[0] || ""];
  document.querySelectorAll(".tabbar a").forEach(a => a.classList.toggle("active", a.dataset.tab === tab));
  view.classList.toggle("wide", parts[0] === "scoring" || parts[0] === "replay");  // three columns side by side

  if (me === null) await loadMe();
  if (!me) {
    // Keep invite links working: remember where to go after logging in.
    if (parts[0] === "join" && parts[1]) sessionStorage.setItem("afterLogin", location.hash);
    return parts[0] === "login" ? screenLogin(params) : go("#/login");
  }
  if (me.needs_consent && parts[0] !== "consent") return go("#/consent");
  const pending = sessionStorage.getItem("afterLogin");
  if (pending && !me.needs_consent) { sessionStorage.removeItem("afterLogin"); return go(pending); }

  loading();
  try {
    switch (parts[0] || "") {
      case "": return await screenHome();
      case "login": return go("#/");
      case "consent": return await screenConsent();
      case "new":
        if (parts[1] === "check") return screenNewCheck();
        if (parts[1] === "setup") return await screenNewSetup();
        return await screenNewGoal();
      case "pact": return await screenPact(parts[1], params);
      case "join": return screenJoin(parts[1]);
      case "wallet": return await screenWallet();
      case "scoring": case "replay": return await screenReplay(params);
      default: return go("#/");
    }
  } catch (e) {
    if (e.status === 401) { me = null; return go("#/login"); }
    render(`<div class="card empty"><div class="big">😕</div><p>${esc(e.message)}</p><a class="btn ghost" href="#/">Back to my pacts</a></div>`);
  }
}

window.addEventListener("hashchange", route);
route();
