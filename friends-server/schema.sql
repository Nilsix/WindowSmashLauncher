-- NILSIX TOOLS friends (worker.js): npx wrangler d1 execute nilsix-friends --remote --file schema.sql
CREATE TABLE IF NOT EXISTS users (   -- code: the Discord user name, what a friend types
  id INTEGER PRIMARY KEY, discord TEXT NOT NULL UNIQUE, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, seen INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS launchers (   -- token: its SHA-256
  token TEXT PRIMARY KEY, user INTEGER NOT NULL) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS launchers_user ON launchers (user);
CREATE TABLE IF NOT EXISTS friends (   -- a asked b; ok = 1 once b accepted
  a INTEGER NOT NULL, b INTEGER NOT NULL, ok INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (a, b)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS friends_b ON friends (b);
CREATE TABLE IF NOT EXISTS asks (   -- kind: sync, fuse, back (the fused set, for the one who asked for the fusion)
  id TEXT PRIMARY KEY, sender INTEGER NOT NULL, target INTEGER NOT NULL, kind TEXT NOT NULL,
  status TEXT NOT NULL, made INTEGER NOT NULL, print TEXT NOT NULL, manifest TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS asks_target ON asks (target);
CREATE INDEX IF NOT EXISTS asks_sender ON asks (sender);
