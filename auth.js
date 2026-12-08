// Accounts and shared data for Blox Combo Finder, powered by Firebase.
// The main page talks to `window.claude.use("db" | "user")`; this file provides that
// interface on a normal website using Firebase Auth + Cloud Firestore.
import { firebaseConfig, PHONE_LOGIN } from "./config.js";

const SDK = "https://www.gstatic.com/firebasejs/10.12.2/";
const resolveReady = window.__bcfResolve || (() => {});
const configured = !!(firebaseConfig && firebaseConfig.apiKey && !/YOUR_/.test(firebaseConfig.apiKey));
const $ = (s) => document.querySelector(s);
const el = (...a) => window.h(...a); // the page's DOM helper (sets text safely)
const toastMsg = (m) => window.toast && window.toast(m);

let busy = false, reloadPending = false;
const reloadSoon = () => { if (busy) { reloadPending = true; return; } location.reload(); };
const done = () => { busy = false; if (reloadPending) location.reload(); };

function initialsAvatar(name, id) {
  const txt = (name || "?").trim().split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase() || "?";
  let hsh = 0; for (const ch of String(id || name)) hsh = (hsh * 31 + ch.charCodeAt(0)) >>> 0;
  const hue = hsh % 360;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="20" fill="hsl(${hue} 55% 45%)"/><text x="20" y="25" font-family="Arial,sans-serif" font-size="15" font-weight="700" fill="#fff" text-anchor="middle">${txt.replace(/[<&>"]/g, "")}</text></svg>`;
  return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
}

function makeDb(F, fs) {
  const meta = (m) => ({ fromCache: m.fromCache, hasPendingWrites: m.hasPendingWrites });
  const wrapDoc = (s) => ({ id: s.id, exists: s.exists(), data: () => (s.exists() ? s.data() : undefined), metadata: meta(s.metadata) });
  const wrapErr = (e) => ({ code: e && e.code === "permission-denied" ? "invalid_argument" : "unavailable", message: e && e.code === "permission-denied" ? "Log in to do that." : String((e && e.message) || e) });
  const guard = (p) => p.catch((e) => { throw wrapErr(e); });
  const docRef = (path) => {
    const r = F.doc(fs, path);
    return {
      id: r.id, path,
      get: async () => wrapDoc(await F.getDoc(r)),
      set: (d) => guard(F.setDoc(r, d)),
      update: (d) => guard(F.updateDoc(r, d)),
      delete: () => guard(F.deleteDoc(r)),
      onSnapshot: (next, err) => F.onSnapshot(r, (s) => next(wrapDoc(s)), (e) => err && err(wrapErr(e))),
    };
  };
  const colRef = (path) => {
    const r = F.collection(fs, path);
    const wrapQ = (q) => ({ docs: q.docs.map(wrapDoc), size: q.size, empty: q.empty, metadata: meta(q.metadata), docChanges: () => [] });
    return {
      path,
      doc: (id) => docRef(path + "/" + id),
      get: async () => wrapQ(await F.getDocs(r)),
      onSnapshot: (next, err) => F.onSnapshot(r, (q) => next(wrapQ(q)), (e) => err && err(wrapErr(e))),
    };
  };
  return { doc: docRef, collection: colRef };
}

function makeUser(F, fs, u) {
  const cache = new Map();
  let adminP = null;
  return {
    id: async () => (u ? u.uid : null),
    isOwner: async () => false,
    canEdit: async () => {
      if (!u) return false;
      if (!adminP) adminP = F.getDoc(F.doc(fs, "admins/" + u.uid)).then((s) => s.exists()).catch(() => false);
      return adminP;
    },
    can: async (k) => (k === "data.write" ? !!u : false),
    me: async () => ({ id: u ? u.uid : null, name: (u && u.displayName) || "", avatarUrl: (u && u.photoURL) || initialsAvatar(u && u.displayName, u && u.uid), color: "#33b6c0", email: null, isOwner: false, canEdit: false }),
    profiles: async (ids) => {
      const list = [...new Set([].concat(ids || []))].filter((x) => typeof x === "string" && /^[A-Za-z0-9]{6,64}$/.test(x));
      const out = {};
      await Promise.all(list.map(async (id) => {
        if (!cache.has(id)) cache.set(id, F.getDoc(F.doc(fs, "profiles/" + id)).then((s) => (s.exists() ? s.data() : {})).catch(() => ({})));
        const d = await cache.get(id);
        const name = typeof d.name === "string" ? d.name.slice(0, 30) : "";
        const photo = typeof d.photo === "string" && /^https:\/\//.test(d.photo) ? d.photo : initialsAvatar(name, id);
        out[id] = { id, name, avatarUrl: photo, color: "#33b6c0", email: null, isMe: !!u && id === u.uid, guest: false, roles: null };
      }));
      return out;
    },
    search: async () => [],
  };
}

const ERR = {
  "auth/invalid-credential": "That email and password don't match.",
  "auth/wrong-password": "That email and password don't match.",
  "auth/user-not-found": "No account with that email yet. Create one instead.",
  "auth/email-already-in-use": "That email already has an account. Log in instead.",
  "auth/weak-password": "Use at least 6 characters for your password.",
  "auth/invalid-email": "That email address doesn't look right.",
  "auth/invalid-phone-number": "Enter your number with the country code, like +1 555 123 4567.",
  "auth/invalid-verification-code": "That code isn't right. Check the text and try again.",
  "auth/code-expired": "That code expired. Send a new one.",
  "auth/too-many-requests": "Too many tries. Wait a few minutes and try again.",
  "auth/unauthorized-domain": "This website address isn't allowed yet. In Firebase, add it under Authentication › Settings › Authorized domains.",
  "auth/operation-not-allowed": "This sign-in method isn't switched on in Firebase yet.",
  "auth/billing-not-enabled": "Phone sign-in needs billing turned on in Firebase.",
  "auth/network-request-failed": "Network problem. Check your connection and try again.",
};
const friendly = (e) => ERR[e && e.code] || "Something went wrong. Try again.";

function dialog() {
  let d = $("#authDlg");
  if (!d) {
    d = el("dialog", { class: "picker auth", id: "authDlg", "aria-label": "Account" });
    d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
    document.body.append(d);
  }
  return d;
}
function shell(kicker, a, b, ...body) {
  const d = dialog();
  d.replaceChildren(
    el("div", { class: "pk-head", style: "--c:var(--accent)" },
      el("div", { class: "pk-top" },
        el("div", null, el("span", { class: "kicker", text: kicker }), el("h2", null, a + " ", el("em", { text: b }))),
        el("button", { class: "btn small", type: "button", onclick: () => d.close() }, "Close"))),
    el("div", { class: "pk-body auth-body" }, ...body));
  if (!d.open) d.showModal();
  return d;
}

function openLogin(ctx) {
  const { A, auth } = ctx;
  const msg = el("p", { class: "auth-err", role: "alert" });
  const fail = (e) => { done(); if (e && (e.code === "auth/popup-closed-by-user" || e.code === "auth/cancelled-popup-request")) return; msg.textContent = friendly(e); };
  let mode = "login";

  const google = el("button", { class: "auth-google", type: "button", onclick: async () => {
    msg.textContent = ""; busy = true;
    try { await A.signInWithPopup(auth, new A.GoogleAuthProvider()); done(); } catch (e) { fail(e); }
  } }, el("span", { class: "g", text: "G" }), "Continue with Google");

  // email
  const name = el("input", { type: "text", id: "au-name", maxlength: "24", placeholder: "Player name", autocomplete: "nickname" });
  const email = el("input", { type: "email", id: "au-email", placeholder: "you@example.com", autocomplete: "email", required: true });
  const pass = el("input", { type: "password", id: "au-pass", placeholder: "Password (6+ characters)", autocomplete: "current-password", required: true, minlength: "6" });
  const nameRow = el("div", { class: "field", hidden: true }, el("label", { class: "label", for: "au-name", text: "Player name" }), name);
  const submit = el("button", { class: "btn primary", type: "submit" }, "Log in");
  const swap = el("button", { class: "linkish", type: "button" });
  const forgot = el("button", { class: "linkish", type: "button", onclick: async () => {
    if (!email.value.trim()) { msg.textContent = "Type your email first, then tap “Forgot password”."; return; }
    try { await A.sendPasswordResetEmail(auth, email.value.trim()); msg.textContent = ""; toastMsg("Reset link sent. Check your inbox."); } catch (e) { fail(e); }
  } }, "Forgot password?");
  const paintMode = () => {
    const create = mode === "create";
    nameRow.hidden = !create; submit.textContent = create ? "Create account" : "Log in";
    pass.autocomplete = create ? "new-password" : "current-password";
    swap.textContent = create ? "Already have an account? Log in" : "New here? Create an account";
    forgot.hidden = create;
  };
  swap.addEventListener("click", () => { mode = mode === "login" ? "create" : "login"; msg.textContent = ""; paintMode(); });
  const emailForm = el("form", { class: "stack", onsubmit: async (e) => {
    e.preventDefault(); msg.textContent = ""; busy = true;
    try {
      if (mode === "create") {
        const cred = await A.createUserWithEmailAndPassword(auth, email.value.trim(), pass.value);
        const nm = name.value.trim().slice(0, 24);
        if (nm) await A.updateProfile(cred.user, { displayName: nm });
      } else {
        await A.signInWithEmailAndPassword(auth, email.value.trim(), pass.value);
      }
      done();
    } catch (err) { fail(err); }
  } },
    nameRow,
    el("div", { class: "field" }, el("label", { class: "label", for: "au-email", text: "Email" }), email),
    el("div", { class: "field" }, el("label", { class: "label", for: "au-pass", text: "Password" }), pass),
    submit, el("div", { class: "row", style: "justify-content:space-between" }, swap, forgot));
  paintMode();

  // phone
  let confirmation = null, verifier = null;
  const phone = el("input", { type: "tel", id: "au-phone", placeholder: "+1 555 123 4567", autocomplete: "tel" });
  const code = el("input", { type: "text", id: "au-code", inputmode: "numeric", maxlength: "6", placeholder: "6-digit code", autocomplete: "one-time-code" });
  const codeRow = el("div", { class: "field", hidden: true }, el("label", { class: "label", for: "au-code", text: "Code from the text" }), code);
  const sendBtn = el("button", { class: "btn primary", type: "submit", id: "au-send" }, "Text me a code");
  const phoneForm = el("form", { class: "stack", onsubmit: async (e) => {
    e.preventDefault(); msg.textContent = "";
    try {
      if (!confirmation) {
        if (!verifier) verifier = new A.RecaptchaVerifier(auth, "au-send", { size: "invisible" });
        confirmation = await A.signInWithPhoneNumber(auth, phone.value.replace(/[^\d+]/g, ""), verifier);
        codeRow.hidden = false; phone.disabled = true; sendBtn.textContent = "Log in"; code.focus();
      } else {
        busy = true; await confirmation.confirm(code.value.trim()); done();
      }
    } catch (err) { fail(err); if (!confirmation && verifier) { try { verifier.clear(); } catch (_) {} verifier = null; } }
  } },
    el("div", { class: "field" }, el("label", { class: "label", for: "au-phone", text: "Phone number" }), phone), codeRow, sendBtn);

  const tabs = el("div", { class: "pills", role: "group" });
  const panes = { email: emailForm, phone: phoneForm };
  const show = (k) => { Object.entries(panes).forEach(([n, p]) => (p.hidden = n !== k)); tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k ? "true" : "false")); msg.textContent = ""; };
  tabs.append(el("button", { type: "button", "data-k": "email", onclick: () => show("email") }, "Email"));
  if (PHONE_LOGIN) tabs.append(el("button", { type: "button", "data-k": "phone", onclick: () => show("phone") }, "Phone"));

  shell("join the crew", "Log in or", "sign up",
    el("div", { class: "auth-grid" },
      el("div", { class: "stack" }, google, el("div", { class: "auth-or" }, el("span", { text: "or" })), tabs, emailForm, PHONE_LOGIN ? phoneForm : null, msg),
      el("div", { class: "auth-perks" },
        el("b", { class: "auth-perk-title", text: "With an account" }),
        el("ul", null, ["Likes, saves and Combo DNA follow you to any device", "Share combos and rate other players' combos", "Post in the Social Hub and follow players", "Submit Testing Lab results"].map((t) => el("li", { text: t }))),
        el("p", { class: "small muted", text: "No account? You can still use everything. Your changes just last until you close the tab." }))));
  show("email");
}

function openAccount(ctx) {
  const { A, F, auth, fs, user } = ctx;
  const nm = el("input", { type: "text", id: "au-pname", maxlength: "24", value: user.displayName || "", placeholder: "Pick a player name" });
  const how = user.providerData.map((p) => ({ "google.com": "Google", password: "email", phone: "phone" }[p.providerId] || p.providerId)).join(", ") || "account";
  const who = user.email || user.phoneNumber || "";
  shell("your account", "Ahoy,", (user.displayName || "pirate").slice(0, 24),
    el("div", { class: "stack", style: "max-width:460px" },
      el("div", { class: "row" }, el("img", { class: "auth-av", src: user.photoURL || initialsAvatar(user.displayName, user.uid), alt: "" }),
        el("div", null, el("b", { text: user.displayName || "No player name yet" }), el("div", { class: "small muted", text: "Signed in with " + how + (who ? " · " + who : "") }))),
      el("form", { class: "stack", onsubmit: async (e) => {
        e.preventDefault(); const v = nm.value.trim().slice(0, 24); if (!v) return;
        try { await A.updateProfile(user, { displayName: v }); await F.setDoc(F.doc(fs, "profiles/" + user.uid), { name: v, photo: user.photoURL || "" }); toastMsg("Player name saved"); location.reload(); }
        catch (err) { toastMsg("Couldn't save your name. Try again."); }
      } }, el("div", { class: "field" }, el("label", { class: "label", for: "au-pname", text: "Player name (shown on your posts)" }), nm), el("button", { class: "btn primary", type: "submit" }, "Save name")),
      el("button", { class: "btn", type: "button", onclick: async () => { await A.signOut(auth); location.reload(); } }, "Log out")));
}

function paintButton(ctx) {
  const b = $("#acctBtn"); if (!b) return;
  if (!ctx) { b.hidden = true; return; }
  b.hidden = false;
  if (ctx.user) {
    const u = ctx.user;
    b.replaceChildren(el("img", { class: "auth-av sm", src: u.photoURL || initialsAvatar(u.displayName, u.uid), alt: "" }), (u.displayName || "Account").slice(0, 16));
    b.onclick = () => openAccount(ctx);
  } else {
    b.textContent = "Log in";
    b.onclick = () => openLogin(ctx);
  }
  window.bcfLogin = () => (ctx.user ? openAccount(ctx) : openLogin(ctx));
}

async function main() {
  if (!configured) { paintButton(null); resolveReady({ use: async () => null }); return; }
  const [{ initializeApp }, A, F] = await Promise.all([import(SDK + "firebase-app.js"), import(SDK + "firebase-auth.js"), import(SDK + "firebase-firestore.js")]);
  const app = initializeApp(firebaseConfig);
  const auth = A.getAuth(app);
  const fs = F.getFirestore(app);
  let first = true;
  A.onAuthStateChanged(auth, async (user) => {
    if (!first) { reloadSoon(); return; }
    first = false;
    if (user) {
      try {
        const ref = F.doc(fs, "profiles/" + user.uid), s = await F.getDoc(ref);
        const want = { name: (user.displayName || "").slice(0, 24), photo: user.photoURL || "" };
        if (!s.exists() || (want.name && s.data().name !== want.name) || s.data().photo !== want.photo) await F.setDoc(ref, s.exists() && !want.name ? { name: s.data().name || "", photo: want.photo } : want);
      } catch (_) { /* profile card is optional */ }
    }
    const ctx = { A, F, auth, fs, user };
    paintButton(ctx);
    resolveReady({ use: async (n) => (n === "db" ? makeDb(F, fs) : n === "user" ? makeUser(F, fs, user) : null) });
    if (user && !user.displayName) setTimeout(() => { toastMsg("Pick a player name so others know who posted"); openAccount(ctx); }, 800);
  });
}
main().catch((e) => { console.warn("Accounts are unavailable:", e); paintButton(null); resolveReady({ use: async () => null }); });
