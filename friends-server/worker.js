// NILSIX TOOLS friends: the launchers' mailbox (kit\nilsix\LauncherForm.Nilsix.cs is its only client). It keeps who is
// friends with whom and passes mod lists (names, GameBanana ids, hashes: mods_sync.py's manifest) between two friends
// who both agreed. No mod file, no e-mail and no address is kept. A player is a Discord account (id, user name, shown
// name): the launcher signs in to Discord itself and shows the access token once (/register), which is checked with
// Discord and not kept. From then on the launcher has a random token of its own (only its SHA-256 is here).
const MAX_MANIFEST = 400_000, MAX_FRIENDS = 100, KEEP = 7 * 86400;

const json = (body, status = 200) => Response.json(body, { status, headers: { "cache-control": "no-store" } });
const fail = (status, error) => { throw Object.assign(new Error(error), { status }); };
const now = () => Math.floor(Date.now() / 1000);
const hex = bytes => [...new Uint8Array(bytes)].map(b => b.toString(16).padStart(2, "0")).join("");
const random = n => crypto.getRandomValues(new Uint8Array(n));
const digest = async text => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
const cleanName = v => String(v ?? "").replace(/[\p{C}\p{Zl}\p{Zp}]/gu, "").trim().slice(0, 32) || "?";

async function body(request) {
  const text = await request.text();
  if (text.length > MAX_MANIFEST + 2000) fail(413, "too big");
  let v;
  try { v = JSON.parse(text || "{}"); } catch { fail(400, "not JSON"); }
  if (!v || typeof v !== "object" || Array.isArray(v)) fail(400, "not an object");
  return v;
}

function manifestText(v) {   // (the launcher checks the content again before it uses it: mods_sync.py checked)
  if (!v || v.format !== "opensmash-mod-list" || !Array.isArray(v.mods)) fail(400, "not a mod list");
  const text = JSON.stringify(v);
  if (text.length > MAX_MANIFEST) fail(413, "too many mods");
  return text;
}

// whose access token it is, when Discord says it was given to this application (another one's token proves nothing)
async function discordUser(env, token) {
  if (!/^[\w.-]{1,200}$/.test(token)) fail(400, "token");
  const r = await fetch(env.DISCORD_API + "/oauth2/@me", { headers: { authorization: "Bearer " + token } });
  if (r.status === 401) fail(401, "Discord refused the sign-in");
  if (!r.ok) fail(502, "Discord did not answer");
  const v = await r.json();
  if (v.application?.id !== env.DISCORD_APP || !v.user?.id || !v.user.username) fail(401, "not a sign-in for this launcher");
  return { discord: v.user.id, code: v.user.username.toLowerCase(), name: cleanName(v.user.global_name || v.user.username) };
}
const print = v => /^[0-9A-F]{4}-[0-9A-F]{4}$/i.test(v?.fingerprint) ? v.fingerprint : "";

const friendsOf = (db, me) => db.prepare(
  "SELECT u.id, u.code, u.name, u.seen, f.ok, f.a = ?1 AS mine FROM friends f JOIN users u ON u.id = f.b WHERE f.a = ?1 " +
  "UNION ALL SELECT u.id, u.code, u.name, u.seen, f.ok, 0 FROM friends f JOIN users u ON u.id = f.a WHERE f.b = ?1").bind(me);

async function friend(db, me, code) {   // the accepted friend with that code
  const f = (await friendsOf(db, me).all()).results.find(f => f.code === String(code).trim().toLowerCase());
  if (!f?.ok) fail(403, "not a friend");
  return f;
}

const routes = {
  // everything the page shows, in one call: the launcher asks it every 15 s
  "POST /state": async (db, me) => {
    if (now() - me.seen > 60)   // (not a write per call: the free plan has 100,000 a day)
      await db.prepare("UPDATE users SET seen = ? WHERE id = ?").bind(now(), me.id).run();
    const [friends, inbox, sent] = await db.batch([
      friendsOf(db, me.id),
      db.prepare("SELECT a.id, u.code, u.name, a.kind, a.status, a.print FROM asks a JOIN users u ON u.id = a.sender " +
        "WHERE a.target = ? AND a.status = 'new' ORDER BY a.made").bind(me.id),
      db.prepare("SELECT a.id, u.code, u.name, a.kind, a.status, a.print FROM asks a JOIN users u ON u.id = a.target " +
        "WHERE a.sender = ? AND a.kind != 'back' ORDER BY a.made DESC LIMIT 20").bind(me.id)]);
    return {
      code: me.code, name: me.name,
      friends: friends.results.map(f => ({ code: f.code, name: f.name, state: f.ok ? "friend" : f.mine ? "asked" : "asks",
        online: !!f.ok && now() - f.seen < 150 })),
      inbox: inbox.results, sent: sent.results };
  },
  "POST /friend/add": async (db, me, v) => {
    const other = await db.prepare("SELECT id FROM users WHERE code = ?").bind(String(v.code ?? "").trim().toLowerCase()).first();
    if (!other) fail(404, "never signed in");
    if (other.id === me.id) fail(400, "your own name");
    const back = await db.prepare("UPDATE friends SET ok = 1 WHERE a = ? AND b = ?").bind(other.id, me.id).run();
    if (back.meta.changes) return {};   // (they had asked: this is the answer)
    const n = await db.prepare("SELECT (SELECT COUNT(*) FROM friends WHERE a = ?1) + (SELECT COUNT(*) FROM friends WHERE b = ?1) AS n").bind(me.id).first();
    if (n.n >= MAX_FRIENDS) fail(400, "too many friends");
    await db.prepare("INSERT OR IGNORE INTO friends (a, b) VALUES (?, ?)").bind(me.id, other.id).run();
    return {};
  },
  "POST /friend/remove": async (db, me, v) => {   // (a refusal too; what was between the two goes with it)
    const other = await db.prepare("SELECT id FROM users WHERE code = ?").bind(String(v.code ?? "").trim().toLowerCase()).first();
    if (!other) return {};
    await db.batch(["DELETE FROM friends WHERE (a = ?1 AND b = ?2) OR (a = ?2 AND b = ?1)",
      "DELETE FROM asks WHERE (sender = ?1 AND target = ?2) OR (sender = ?2 AND target = ?1)"]
      .map(q => db.prepare(q).bind(me.id, other.id)));
    return {};
  },
  "POST /ask": async (db, me, v) => {
    if (v.kind !== "sync" && v.kind !== "fuse") fail(400, "kind");
    if ((v.manifest?.mode === "fuse") !== (v.kind === "fuse")) fail(400, "kind and mod list differ");
    const text = manifestText(v.manifest), to = await friend(db, me.id, v.to), id = crypto.randomUUID();
    await db.batch([   // (a new one replaces the one still waiting)
      db.prepare("DELETE FROM asks WHERE (sender = ? AND target = ? AND status = 'new' AND kind != 'back') OR made < ?").bind(me.id, to.id, now() - KEEP),
      db.prepare("INSERT INTO asks VALUES (?, ?, ?, ?, 'new', ?, ?, ?)").bind(id, me.id, to.id, v.kind, now(), print(v.manifest), text)]);
    return { id };
  },
  "POST /take": async (db, me, v) => {   // accepted: the mod list, once
    const a = await db.prepare("UPDATE asks SET status = 'accepted' WHERE id = ? AND target = ? AND status = 'new' RETURNING kind, manifest")
      .bind(String(v.id), me.id).first();
    if (!a) fail(404, "gone");
    await db.prepare("UPDATE asks SET manifest = '' WHERE id = ?").bind(String(v.id)).run();
    return { kind: a.kind, manifest: JSON.parse(a.manifest) };
  },
  "POST /answer": async (db, me, v) => {   // refused, or how the accepted one ended; a done fusion brings the list to send back
    if (!["refused", "done", "failed"].includes(v.status)) fail(400, "status");
    const a = await db.prepare("SELECT sender, kind FROM asks WHERE id = ? AND target = ? AND status = ?")
      .bind(String(v.id), me.id, v.status === "refused" ? "new" : "accepted").first();
    if (!a) fail(404, "gone");
    const back = a.kind === "fuse" && v.status === "done" ? manifestText(v.manifest) : null;
    const todo = [db.prepare("UPDATE asks SET status = ?, manifest = '', print = CASE WHEN ? = '' THEN print ELSE ? END WHERE id = ?")
      .bind(v.status, print(v.manifest), print(v.manifest), String(v.id))];
    if (back) todo.push(db.prepare("DELETE FROM asks WHERE sender = ? AND target = ? AND kind = 'back'").bind(me.id, a.sender), db.prepare("INSERT INTO asks VALUES (?, ?, ?, 'back', 'new', ?, ?, ?)")
      .bind(crypto.randomUUID(), me.id, a.sender, now(), print(v.manifest), back));
    await db.batch(todo);
    return {};
  },
  "POST /signout": async (db, me, v, token) => { await db.prepare("DELETE FROM launchers WHERE token = ?").bind(token).run(); return {}; },
  "POST /forget": async (db, me) => {   // this player and everything tied to it
    await db.batch(["DELETE FROM friends WHERE a = ?1 OR b = ?1", "DELETE FROM asks WHERE sender = ?1 OR target = ?1", "DELETE FROM launchers WHERE user = ?1", "DELETE FROM users WHERE id = ?1"]
      .map(q => db.prepare(q).bind(me.id)));
    return {};
  },
};

export default {
  async fetch(request, env) {
    try {
      const route = request.method + " " + new URL(request.url).pathname, db = env.DB;
      const limited = async key => { if (env.LIMIT && !(await env.LIMIT.limit({ key })).success) fail(429, "slow down"); };
      if (route === "GET /") return new Response("NILSIX TOOLS friends\n");
      if (route === "POST /register") {
        await limited("new " + request.headers.get("cf-connecting-ip"));
        const who = await discordUser(env, String((await body(request)).discord)), token = hex(random(32));
        await db.batch([   // (a Discord user name can change hands: its new owner's here, the old one's until they sign in again: none)
          db.prepare("UPDATE users SET code = '?' || id WHERE code = ? AND discord != ?").bind(who.code, who.discord),
          db.prepare("INSERT INTO users (discord, code, name, seen) VALUES (?, ?, ?, ?) ON CONFLICT (discord) DO UPDATE SET code = excluded.code, name = excluded.name, seen = excluded.seen")
            .bind(who.discord, who.code, who.name, now()),
          db.prepare("INSERT INTO launchers SELECT ?, id FROM users WHERE discord = ?").bind(await digest(token), who.discord)]);
        return json({ code: who.code, name: who.name, token });
      }
      const run = Object.hasOwn(routes, route) ? routes[route] : fail(404, "no such page");
      const shown = (request.headers.get("authorization") ?? "").replace(/^Bearer /, "");
      if (!/^[0-9a-f]{64}$/.test(shown)) fail(401, "unknown launcher");
      const token = await digest(shown);
      const me = await db.prepare("SELECT u.id, u.code, u.name, u.seen FROM launchers l JOIN users u ON u.id = l.user WHERE l.token = ?").bind(token).first();
      if (!me) fail(401, "unknown launcher");
      if (route !== "POST /state") await limited("user " + me.id);
      return json(await run(db, me, await body(request), token));
    } catch (e) {
      if (!e.status) console.error(e);
      return json({ error: e.status ? e.message : "server error" }, e.status ?? 500);
    }
  },
};
