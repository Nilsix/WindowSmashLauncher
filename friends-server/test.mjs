// The server's rules, against a local one (Discord played by this file; "bad" is a token of another application):
//   npx wrangler dev --var DISCORD_API:http://127.0.0.1:8790 --var DISCORD_APP:1     then: node test.mjs
import assert from "node:assert/strict";
import http from "node:http";
const discord = http.createServer((q, r) => {
  const [id, username, global_name] = (q.headers.authorization ?? "").replace("Bearer ", "").split(".");
  r.writeHead(id === "no" ? 401 : 200).end(JSON.stringify({ application: { id: id === "bad" ? "2" : "1" }, user: { id, username, global_name } }));
}).listen(8790);
const base = process.argv[2] ?? "http://127.0.0.1:8787";
const call = async (who, path, body = {}) => {
  const r = await fetch(base + path, { method: "POST", body: JSON.stringify(body), headers: who ? { authorization: "Bearer " + who.token } : {} });
  return { status: r.status, ...(await r.json()) };
};
const ok = async (...a) => { const r = await call(...a); assert.equal(r.status, 200, a[1] + " " + r.error); return r; };
const no = async (status, ...a) => assert.equal((await call(...a)).status, status, a[1]);
const list = (mode, fingerprint = "8809-8748") => ({ format: "opensmash-mod-list", mods: [], fingerprint, ...(mode && { mode }) });

const sign = token => ok(null, "/register", { discord: token });
await no(401, null, "/register", { discord: "bad.x" }); await no(401, null, "/register", { discord: "no" }); await no(400, null, "/register", { discord: "a b" });
for (const t of ["901.TestA", "902.testb", "903.testc"]) await ok(await sign(t), "/forget");   // (an earlier run's, when the rate limit refused its end)
const [a, b, c] = [await sign("901.TestA.Alpha"), await sign("902.testb"), await sign("903.testc")];
try {
  assert.deepEqual([a.code, a.name, b.name], ["testa", "Alpha", "testb"]);
  await no(401, null, "/state"); await no(401, { token: "x" }, "/state"); await no(404, a, "/constructor");
  await no(404, a, "/friend/add", { code: "nosuch" }); await no(400, a, "/friend/add", { code: a.code });

  // nothing between two launchers before both agreed; the one who asked cannot accept for the other
  await no(403, a, "/ask", { to: b.code, kind: "sync", manifest: list() });
  await ok(a, "/friend/add", { code: " TestB " }); await ok(a, "/friend/add", { code: b.code });
  await no(403, a, "/ask", { to: b.code, kind: "sync", manifest: list() });
  assert.equal((await ok(a, "/state")).friends[0].state, "asked");
  assert.equal((await ok(a, "/state")).friends[0].online, false);
  assert.equal((await ok(b, "/state")).friends[0].state, "asks");
  await ok(b, "/friend/add", { code: a.code });
  for (const x of [a, b]) { const f = (await ok(x, "/state")).friends; assert.equal(f.length, 1); assert.equal(f[0].state, "friend"); assert.equal(f[0].online, true); }

  // a sync: seen by b only, a newer one replaces it, taken once, answered by b only
  await no(400, a, "/ask", { to: b.code, kind: "sync", manifest: { x: 1 } }); await no(400, a, "/ask", { to: b.code, kind: "sync", manifest: list("fuse") });
  const old = await ok(a, "/ask", { to: b.code, kind: "sync", manifest: list() }), ask = await ok(a, "/ask", { to: b.code, kind: "sync", manifest: list() });
  await no(404, b, "/take", { id: old.id });
  assert.deepEqual((await ok(b, "/state")).inbox.map(i => [i.id, i.name, i.kind, i.print]), [[ask.id, "Alpha", "sync", "8809-8748"]]);
  await no(404, c, "/take", { id: ask.id }); await no(404, a, "/take", { id: ask.id }); await no(404, b, "/answer", { id: ask.id, status: "done" });
  assert.equal((await ok(b, "/take", { id: ask.id })).manifest.format, "opensmash-mod-list");
  await no(404, b, "/take", { id: ask.id }); await no(404, c, "/answer", { id: ask.id, status: "done" });
  await ok(b, "/answer", { id: ask.id, status: "done" });
  assert.equal((await ok(a, "/state")).sent[0].status, "done"); assert.equal((await ok(b, "/state")).inbox.length, 0);

  // a fusion comes back to the one who asked, and only then
  const fuse = await ok(a, "/ask", { to: b.code, kind: "fuse", manifest: list("fuse") });
  await ok(b, "/take", { id: fuse.id }); await no(400, b, "/answer", { id: fuse.id, status: "done" });
  await ok(b, "/answer", { id: fuse.id, status: "done", manifest: list(null, "1111-2222") });
  const back = (await ok(a, "/state")).inbox;
  assert.deepEqual(back.map(i => [i.kind, i.print]), [["back", "1111-2222"]]);
  await ok(a, "/take", { id: back[0].id });

  // a second launcher of the same player, signed out alone; a user name that changes hands
  const a2 = await sign("901.testa.Alpha"); assert.equal((await ok(a2, "/state")).friends.length, 1);
  await ok(a2, "/signout"); await no(401, a2, "/state"); await ok(a, "/state");
  await sign("903.testb"); assert.equal((await ok(c, "/state")).code, "testb"); assert.notEqual((await ok(b, "/state")).code, "testb");
  await sign("903.testc"); await sign("902.testb"); assert.equal((await ok(b, "/state")).code, "testb");

  // refused; removed: nothing left, on either side
  const third = await ok(a, "/ask", { to: b.code, kind: "sync", manifest: list() });
  await ok(b, "/answer", { id: third.id, status: "refused" }); await no(404, b, "/take", { id: third.id });
  await ok(b, "/friend/remove", { code: a.code });
  const s = await ok(a, "/state"); assert.equal(s.friends.length + s.sent.length, 0);
  await no(403, a, "/ask", { to: b.code, kind: "sync", manifest: list() });
  await no(413, a, "/friend/add", { code: "x".repeat(500_000) });
} finally {
  for (const x of [a, b, c]) await call(x, "/forget"); }
await no(401, a, "/state");
console.log("PASS");
discord.close();
