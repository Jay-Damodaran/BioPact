// Talks to the BioPact backend with fetch(). Never stores health data in the browser.
//
// Until Bilal's goal_compiler and coupon_catalog are merged, their endpoints don't exist
// yet. Then (and only then) the matching sample responses below are used, and the app
// shows a "Sample data" label. Pact, login and cheer endpoints are always real.
"use strict";

class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

const SAMPLE = {
  rules: [
    { rule_id: 1, goal_text: "Walk more than my normal", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "movement", title: "Beat your normal steps",
              summary: "You walk at least 10% more steps than your normal, and low-recovery rest days count.",
              days_required: 5, period_days: 7, rest_day_credit: true, user_message: "", conditions: [] } },
    { rule_id: 2, goal_text: "Go to bed at the same time every night", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "sleep", title: "Consistent bedtime",
              summary: "You fall asleep within 30 minutes of your usual bedtime.",
              days_required: 5, period_days: 7, rest_day_credit: false, user_message: "", conditions: [] } },
    { rule_id: 3, goal_text: "Sleep at least 7 hours", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "sleep", title: "Seven hours of sleep",
              summary: "You sleep at least 7 hours a night.",
              days_required: 5, period_days: 7, rest_day_credit: false, user_message: "", conditions: [] } },
    { rule_id: 4, goal_text: "Run or walk the most miles this week", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "movement", title: "Most miles this week",
              summary: "Every mile you run or walk counts. Most miles by the end of the week wins.",
              days_required: 7, period_days: 7, rest_day_credit: false, user_message: "",
              conditions: [{ metric: "step_distance_mi", comparator: "at_least", target_kind: "absolute", target: 0.1 }] } },
    { rule_id: 5, goal_text: "Be active for the most minutes this week", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "movement", title: "Most active minutes",
              summary: "Every minute you spend moving counts. Most minutes wins.",
              days_required: 7, period_days: 7, rest_day_credit: false, user_message: "",
              conditions: [{ metric: "step_active_min", comparator: "at_least", target_kind: "absolute", target: 0.1 }] } },
    { rule_id: 6, goal_text: "Take the most steps this week", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "movement", title: "Most steps",
              summary: "Every step counts. Most steps by the end of the week wins.",
              days_required: 7, period_days: 7, rest_day_credit: false, user_message: "",
              conditions: [{ metric: "steps", comparator: "at_least", target_kind: "absolute", target: 0.1 }] } },
    { rule_id: 7, goal_text: "Work out for the most minutes this week", source: "saved", user_approved: true, issues: [],
      rule: { status: "ok", category: "movement", title: "Most workout minutes",
              summary: "Every minute of recorded exercise counts. Most minutes wins.",
              days_required: 7, period_days: 7, rest_day_credit: false, user_message: "",
              conditions: [{ metric: "workout_minutes", comparator: "at_least", target_kind: "absolute", target: 0.1 }] } },
  ],
  offers: [
    { id: 1, sponsor: "Nike", title: "20% off running shoes", category: "movement", discount_text: "20% off (demo)",
      description: "Demo offer for movement pacts." },
    { id: 2, sponsor: "Adidas", title: "25% off Ultraboost", category: "movement", discount_text: "25% off (demo)",
      description: "Demo offer for movement pacts." },
    { id: 3, sponsor: "LMNT", title: "Free electrolyte sample pack", category: "any", discount_text: "Free pack (demo)",
      description: "Demo offer for any pact." },
    { id: 4, sponsor: "Liquid I.V.", title: "30% off your first order", category: "any", discount_text: "30% off (demo)",
      description: "Demo offer for any pact." },
    { id: 5, sponsor: "Hatch", title: "15% off the Restore sunrise alarm", category: "sleep", discount_text: "15% off (demo)",
      description: "Demo offer for sleep pacts." },
    { id: 6, sponsor: "Therabody", title: "20% off a Theragun mini", category: "recovery", discount_text: "20% off (demo)",
      description: "Demo offer for recovery pacts." },
  ],
};

function sampleFor(method, path, body) {
  if (path.startsWith("/goals/compile")) {
    const text = (body && body.goal_text || "").toLowerCase();
    const race = SAMPLE.rules.find(r => r.rule_id >= 4 && r.goal_text.toLowerCase() === text);
    if (race) return { ...race, source: "saved" };
    const pick = /mile|run/.test(text) ? 3 : /bed|sleep|night/.test(text) ? (/hour/.test(text) ? 2 : 1) : 0;
    return { ...SAMPLE.rules[pick], goal_text: body.goal_text, source: "compiled", user_approved: null };
  }
  if (/^\/goals\/\d+\/(approve|reject)/.test(path)) return { ok: true };
  if (path.startsWith("/goals")) return SAMPLE.rules;
  if (path.startsWith("/coupons/offers")) {
    const cat = new URLSearchParams(path.split("?")[1] || "").get("category");
    return SAMPLE.offers.filter(o => !cat || o.category === cat || o.category === "any");
  }
  if (path.startsWith("/coupons/wallet")) return [];
  return undefined;
}

const api = {
  usingSamples: false,

  async request(method, path, body) {
    let res;
    try {
      res = await fetch(path, {
        method,
        credentials: "same-origin",
        headers: body !== undefined ? { "Content-Type": "application/json" } : {},
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new ApiError(0, "Can't reach BioPact. Check your connection.");
    }
    const isJson = (res.headers.get("content-type") || "").includes("application/json");
    const data = isJson ? await res.json() : null;
    // Endpoint not built yet: the server's generic reply, not one of our own messages.
    const generic = !data || data.detail === "Not Found" || data.detail === "Method Not Allowed";
    if ((res.status === 404 || res.status === 405) && generic) {
      const sample = sampleFor(method, path, body);
      if (sample !== undefined) { api.usingSamples = true; return sample; }
    }
    if (!res.ok) {
      let msg = data && data.detail;
      if (Array.isArray(msg)) msg = "Please check what you entered.";
      throw new ApiError(res.status, msg || "Something went wrong. Try again.");
    }
    return data;
  },
  get(path) { return api.request("GET", path); },
  post(path, body) { return api.request("POST", path, body === undefined ? {} : body); },
  put(path, body) { return api.request("PUT", path, body); },
  del(path) { return api.request("DELETE", path); },
};
