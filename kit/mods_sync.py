#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mods sync between two OpenSmash Ultimate folders (Nilsix tools, github.com/Nilsix/WindowSmashLauncher).

    mods_sync.py make  --tree <game folder> [--out <folder>]   your mods -> "Synchro mods/Synchro mods - <you>.bat"
    mods_sync.py make  ... --fuse                             a fusion file: "Fusion mods/Fusion mods - <you>.bat"
    mods_sync.py sync  --tree <game folder> --manifest <json>  (run by that .bat) this folder's mods made the sender's
                       [--out <folder>]                        (a fusion: the file to send back goes there)
    mods_sync.py check --tree <game folder> --manifest <json>  only say whether they are the same
    mods_sync.py modonly --tree <game folder>                 (OpenSmash's Play set to MOD ONLY) the select screen with
                                                               the turned-on mods' characters only (mod_only)
(--out: the game folder when not given; each kind of file in its own folder there, named in English "Mods sync" and
"Mods fusion". --show: the file written is then shown selected in an Explorer window. --out <file>.json: the manifest
alone, no .bat: what two launchers that are friends pass each other, kit 6.0's LauncherForm.Nilsix.cs.)

Online, two games are the same when the mods they report are (runtime/net_relay.c mod_set_make: for each mod of
dump/mods/applied.json, its folder's name and a hash of its files' paths and sizes, plus ARCropolis' code patches when
they are on). The .bat carries this file and a manifest: every mod of the sender's mods/mods.json (name, switch,
GameBanana file, that hash), their order, the code patches' switch, the standard plugins and the set expected online.
sync takes each mod from the friend's own folders (same files, renamed when needed) or from GameBanana (the sender's
file: "update" means the sender's version), turns on what the sender has on and off everything else (the friend's
own mods stay, turned off; its older version of one of the sender's GameBanana mods is replaced), applies as the Mods
page does, then compares the set with the sender's.
make first updates the sender's GameBanana mods that have a newer file of their own (newer_file: not another file of
the page, an add-on or a variant), in place: same folder names, switches and order; then the game applies them. So the
file gives both the newest.
A fusion (make --fuse) adds the sender's mods to the friend's instead of turning the friend's off. Only the mods that
are turned on travel. On the friend's PC, sync first updates the friend's own turned-on GameBanana mods (as make does
for the sender's). It then takes each mod of the sender's as above, and keeps the friend's own mods with their
switches. A mod on at either side is on, and the friend's own mods follow the sender's in the order, so they win a
conflict. A friend's mod that is another version of one of the sender's is turned off, and the plugins are the union.
At the end, sync writes the file the friend sends back: an ordinary sync file of the fused set (its turned-on mods).
With it, the sender gets the same mods and the same code.
Runs with the OpenSmash folder's Python and its tools (tools/mods.py).
"""
import argparse
import collections
import concurrent.futures
import datetime
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
import zipfile

FORMAT = "opensmash-mod-list"   # (tools/mods.py LIST_FORMAT: the Mods page's "import a list" reads these "mods" too)
SYNC = 1
META = ("title", "gamebanana", "file_id", "file", "md5", "author", "image", "category")
CODE = "ARCropolis code patches"                                  # (runtime/mod_diff.h MOD_CODE_PATCHES)
CODE_SEED = b"WindowSmash: ARCropolis code patches, 13.0.5\0"     # (net_relay.c hashes 45 bytes: the text and its NUL)
FNV0, PRIME, MASK = 0xCBF29CE484222325, 0x100000001B3, (1 << 64) - 1
NATIVE = (".dll", ".so", ".dylib")
OFF_PLUGINS = "off (mods sync)"   # (skyline/plugins/<this>: a plugin the sender doesn't have; the game reads only *.nro at the top)
MARK = "#@@"                      # (the .bat's parts; built here so no line of this file starts with it)
FR = False
BAR = True   # (the PROGRESS and RESULT lines, for the NILSIX TOOLS page; a sync in the .bat's console: off)
SHOW = False   # (--show: the file written, selected in Explorer)


def L(en, fr):
    return fr if FR else en


def say(text=""):
    print(text, flush=True)


def step(label, done=-1, total=0):
    """make's step for OpenSmash.exe's NILSIX TOOLS page (LauncherForm.Nilsix.cs NilsixLine), which shows it in the
    bar at the bottom as OpenSmash's own jobs: "PROGRESS <0..1, or -1 while not known> <label>", not in the log"""
    if BAR:
        print(f"PROGRESS {done / total if total else -1:.3f} {label}", flush=True)


# ---- what the game reports online ---------------------------------------------------------------------------------
def fnv64(h, data):
    for b in data:
        h = ((h ^ b) * PRIME) & MASK
    return h


def fold(h):
    return (h ^ (h >> 32)) & 0xFFFFFFFF


def tree_hash(folder):
    """runtime/net_relay.c mod_tree_hash, folded as mod_set_make does: (hash, files). The sum over the folder's files
    of FNV-1a 64 of their path (lower case, '/' between) then of their size (8 bytes, little-endian)."""
    total, files = 0, 0
    stack = [(folder, "", 0)]
    while stack:
        d, rel, depth = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            r = rel + "/" + e.name if rel else e.name
            try:
                if e.is_dir():
                    if depth < 16:
                        stack.append((e.path, r, depth + 1))
                    continue
                size = e.stat().st_size
            except OSError:
                continue
            low = e.name.lower()
            if (e.name.startswith(".") or low == "info.toml" or low.startswith(("preview.", "readme."))
                    or any(len(low) > len(x) and low.endswith(x) for x in NATIVE)):
                continue
            total += fnv64(fnv64(FNV0, r.encode("utf-8").lower()), size.to_bytes(8, "little"))
            files += 1
    return fold(total & MASK), files


def online_set(tree, names, code_on, hashes=None):
    """[(name, hash)] sorted: what the game reports for these applied mods (mod_set_make, before its 32-entry cut)"""
    out = [(CODE, fold(fnv64(FNV0, CODE_SEED)))] if code_on else []
    for n in names:
        out.append((n, hashes[n] if hashes and n in hashes else tree_hash(os.path.join(tree.mods, n))[0]))
    return sorted(out, key=lambda e: (e[0].lower(), e[0], e[1]))


def fingerprint(entries):
    h = FNV0
    for name, x in entries:
        h = fnv64(fnv64(h, name.encode("utf-8") + b"\0"), x.to_bytes(4, "big"))
    x = fold(h)
    return f"{x >> 16:04X}-{x & 0xFFFF:04X}"


# ---- the folder -----------------------------------------------------------------------------------------------------
def tools(root):
    sys.path.insert(0, os.path.join(root, "tools"))
    import mods
    import os_mods
    import std_plugins
    mods.extract = quick_unzip(mods.extract)
    return mods, os_mods, std_plugins


def first_line(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return (f.readline() or "").strip()
    except OSError:
        return ""


def player(root):
    return first_line(os.path.join(root, "config", "online_name.txt")) or first_line(os.path.join(root, "online_name.txt"))


def version(root):
    return (first_line(os.path.join(root, "tools", "source_version.txt")).split() or [""])[0].lower()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# HDR's stage plugins, there for good once HDR is installed: Play runs them only with HDR on (skyline.py write_list)
HDR_PLUGINS = ("libstage_alts.nro", "libstage_config.nro")


def plugins(root):
    """{file: sha256} of the standard plugins (skyline/plugins/*.nro: tools/skyline.py standard), without HDR's"""
    folder = os.path.join(root, "skyline", "plugins")
    out = {}
    if os.path.isdir(folder):
        for n in sorted(os.listdir(folder)):
            if n.lower().endswith(".nro") and n.lower() not in HDR_PLUGINS and os.path.isfile(os.path.join(folder, n)):
                out[n] = sha256(os.path.join(folder, n))
    return out


def real_conflicts(mods, tree):
    """the files two different turned-on mods change (mods.conflicts also counts a mod the order lists twice)"""
    return [c for c in mods.conflicts(tree) if len(set(c["mods"])) > 1]


def free_name(base, taken):
    name, k = base, 2
    while name.lower() in taken:
        name, k = f"{base} {k}", k + 1
    return name


# ---- GameBanana updates -----------------------------------------------------------------------------------------
VERSION = r"(?:^|_)v?(\d+(?:_\d+)*)(?=_|$)"   # (a version in a file's name: v21, v3_2, 1_2; not sl2 or arcropolisv11)
GAME = r"(?:^|_)((?:9|1[0-3])_0_\d+)(?=_|$)"  # (13_0_4: the game's version a file is built for, part of what it is)


def norm(name):
    """a file's name in lower case without its extension, GameBanana's mark of a name uploaded again (_ and 5 hex
    digits, one a digit at least: not a word such as _faded) and punctuation (one _ between words)"""
    s = os.path.splitext(os.path.basename(str(name)).lower())[0]
    s = re.sub(r"_(?=[a-f]{0,4}\d)[0-9a-f]{5}$", "", s)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def parts(name):
    """(stem, version): what stays from one version of a file to the next, and its version (a tuple, or None).
    moveset_cuphead_6f5db.zip, moveset_cuphead_b7db9.zip -> moveset_cuphead; paper_mario_moveset_1_2.rar -> (
    paper_mario_moveset, (1, 2)); x_moveset_13_0_4.rar -> x_moveset_13_0_4 (another game's build, not a newer x_moveset)"""
    s = norm(name)
    games = re.findall(GAME, s)
    s = re.sub(GAME, "", s)
    version = tuple(int(x) for v in re.findall(VERSION, s) for x in v.split("_")) or None
    return re.sub(VERSION, "", s).strip("_") + "".join("_" + g for g in games), version


def stem(name):
    return parts(name)[0]


def version_of(name):
    return parts(name)[1]


def lineage(e):
    """a mod's (GameBanana page, stem of its file): the same from one of its files to the next; None without a page"""
    return (str(e["gamebanana"]), stem(e.get("file") or "")) if e.get("gamebanana") else None


def newer_file(files, file_id, file_name, installed):
    """the file of a GameBanana page (its _aFiles) that replaces the installed one, else None: the newest with the
    same stem, uploaded after it (any time when the page no longer has it), not a lower version, not installed itself
    (installed: the page's file ids installed here). Another stem is another file of the page: an add-on (Knuckles'
    track list), a variant (Cuphead without UI) or an older game's build (Mega Man X's moveset_x for 13.0.4)."""
    mine = next((f for f in files if str(f.get("_idRow")) == str(file_id)), None)
    name = mine.get("_sFile", "") if mine else file_name
    key, ver = stem(name), version_of(name)
    after = (mine.get("_tsDateAdded") or 0) if mine else -1
    best = None
    for f in files if key else ():
        when, v = f.get("_tsDateAdded") or 0, version_of(f.get("_sFile", ""))
        if (str(f.get("_idRow")) in installed or stem(f.get("_sFile", "")) != key or when <= after
                or (ver and v and v < ver)):
            continue
        if best is None or when > (best.get("_tsDateAdded") or 0):
            best = f
    return best


def files_of(folder):
    out = set()
    for dp, _dirs, files in os.walk(folder):
        out.update(os.path.relpath(os.path.join(dp, n), folder).replace(os.sep, "/").lower() for n in files)
    return out


def pair(olds, news):
    """{old folder: new folder}: one each, else each old one with the new one sharing most of its files (a pack's
    parts); None when an old one has none (the author changed the pack: that one is updated by hand)"""
    if len(olds) == 1 and len(news) == 1:
        return {olds[0]: news[0]}
    sets = {p: files_of(p) for p in olds + news}
    scored = sorted(((len(sets[o] & sets[n]) / len(sets[o] | sets[n]), o, n) for o in olds for n in news
                     if sets[o] & sets[n]), reverse=True)
    out = {}
    for _score, o, n in scored:
        if o not in out and n not in out.values():
            out[o] = n
    return out if len(out) == len(olds) else None


def game_running(tree):
    """this folder's game runs (Windows keeps a running exe from being opened for writing)"""
    try:
        with open(os.path.join(tree.root, "build", "ssbu.exe"), "r+b"):
            return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


PAGE = "_idRow,_sName,_aFiles,_aPreviewMedia,_aSubmitter,_aCategory"   # (what tools/mods.py gamebanana_install reads)
CHUNK, CONNECTIONS = 8 << 20, 8


def gb_pages(mods, gbs):
    """GameBanana's page of each of these mods: ({id: page}, the last error). 40 a request; one that doesn't come that
    way is asked alone, 6 at a time."""
    pages, error = {}, None
    for i in range(0, len(gbs), 40):
        try:
            for d in mods.gamebanana_get(f"/Mod/Multi?_csvRowIds={','.join(str(int(g)) for g in gbs[i:i + 40])}&_csvProperties={PAGE}")[0]:
                if d.get("_aFiles"):
                    pages[str(d["_idRow"])] = d
        except Exception as ex:   # (one bad id refuses the whole request)
            error = ex

    def one(gb):
        try:
            return gb, mods.gamebanana_get(f"/Mod/{int(gb)}?_csvProperties={PAGE}")[0], None
        except Exception as ex:
            return gb, None, ex
    left = [g for g in gbs if g not in pages]
    for part in (left[:3], left[3:]):   # (none of the first three: no internet, not worth 30 s a page)
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            for gb, page, ex in pool.map(one, part):
                if page is not None:
                    pages[gb] = page
                error = ex or error
        if not pages:
            break
    return pages, error


class Download:
    """one file of a GameBanana page, fetched in pieces by download_all's connections"""
    def __init__(self, page, f, path):
        self.page, self.f, self.path = page, f, path
        self.size = int(f.get("_nFilesize") or 0)
        self.todo = list(range(0, self.size, CHUNK))[::-1]
        self.active, self.error = 0, None


def download_all(items, ctx, moved):
    """Fetch these Downloads over CONNECTIONS connections in all, yielding each as it ends (error set when it failed).
    GameBanana's file servers go from 0.1 to 9 MB/s, and one connection can be cut in the middle of a file: the
    connections spread over up to that many files, then join on the ones left, and a piece cut short is asked again."""
    ended, lock, stop = queue.Queue(), threading.Lock(), threading.Event()

    def piece(d, at):
        end = min(at + CHUNK, d.size)
        with open(d.path, "r+b") as out:
            out.seek(at)
            tries = 0
            while at < end and not stop.is_set():
                before = at
                try:
                    req = urllib.request.Request(d.f["_sDownloadUrl"], headers={"User-Agent": "OpenSmash mod manager", "Range": f"bytes={at}-{end - 1}"})
                    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
                        if r.status != 206:   # (the whole file again for each piece: OpenSmash's own way instead)
                            raise ValueError("no partial download")
                        while at < end and not stop.is_set():
                            data = r.read(min(1 << 16, end - at))
                            if not data:
                                break
                            out.write(data)
                            at += len(data)
                            moved(len(data))
                except OSError:   # (the network's, HTTP's included)
                    if tries == 4:
                        raise
                tries = 0 if at > before else tries + 1
                if tries == 5:
                    raise OSError("the download was cut")
                stop.wait(tries)

    def work():
        while not stop.is_set():
            with lock:
                live = [d for d in items if d.todo][:CONNECTIONS]
                if not live:
                    return
                d = min(live, key=lambda x: x.active)
                at = d.todo.pop()
                d.active += 1
            error = None
            try:
                piece(d, at)
            except Exception as ex:
                error = ex
            with lock:
                d.active -= 1
                d.error = d.error or error
                if d.error:
                    d.todo.clear()
                last = not d.active and not d.todo
            if last:
                ended.put(d)
    for d in items:
        with open(d.path, "wb") as f:
            f.truncate(d.size)
    threads = [threading.Thread(target=work, daemon=True) for _ in range(CONNECTIONS)]
    try:
        for t in threads:
            t.start()
        for _ in items:
            yield ended.get()
    finally:
        stop.set()


def quick_unzip(extract):
    """tools/mods.py extract with a .zip's files written by 8 threads: an antivirus that looks at each new file made it
    80 s for 700 files one by one"""
    def unpack(archive, into):
        if not zipfile.is_zipfile(archive):
            return extract(archive, into)
        with zipfile.ZipFile(archive) as z:
            top = os.path.realpath(into) + os.sep
            files = {}   # (a name twice: the last one, as one by one)
            for m in z.infolist():
                if not os.path.realpath(os.path.join(into, m.filename)).startswith(top):
                    return extract(archive, into)   # (refused there, with its message)
                if m.is_dir():
                    z.extract(m, into)
                else:
                    files[m.filename.lower()] = m
        files = list(files.values())

        def some(k):
            with zipfile.ZipFile(archive) as z:
                for m in files[k::8]:
                    z.extract(m, into)
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            list(pool.map(some, range(8)))
    return unpack


def gb_install(mods, stage, jobs, label, pages=None):
    """GameBanana files into folders of their own under stage: jobs [(mod id, file id)], in any order; yields
    (job, its Tree, the folders added, or the error). The files come together and are unpacked one by one meanwhile.
    One already there from a run that was closed before its end (its .ok, written last) is not fetched again."""
    todo, kept = [], []
    for job in jobs:
        try:
            with open(os.path.join(stage, f"{job[0]}_{job[1]}.ok"), encoding="utf-8") as f:
                added = json.load(f)
            st = mods.Tree(os.path.join(stage, f"{job[0]}_{job[1]}"))
            assert added and all(os.path.isdir(os.path.join(st.mods, n)) for n in added)
            kept.append((job, st, added))
        except (OSError, ValueError, AssertionError):
            todo.append(job)
    count = len(jobs)
    if kept:
        say(L(f"  {len(kept)} already downloaded last time", f"  {len(kept)} déjà téléchargés la dernière fois"))
    for job, st, added in kept:
        yield job, st, added, None
    jobs = todo
    if pages is None:
        pages = gb_pages(mods, list(dict.fromkeys(gb for gb, _f in jobs)))[0]
    items, alone = {}, []
    os.makedirs(stage, exist_ok=True)
    for gb, fid in jobs:
        f = next((x for x in (pages.get(gb) or {}).get("_aFiles") or [] if str(x.get("_idRow")) == str(fid)), None)
        if (f and f.get("_sAvResult") in (None, "", "clean") and f.get("_nFilesize") and f.get("_sMd5Checksum")
                and str(f.get("_sDownloadUrl")).startswith("https://")):
            items[Download(pages[gb], f, os.path.join(stage, f"{gb}_{fid}.download"))] = (gb, fid)
        else:   # (its own message: no such file, refused by the virus scan...)
            alone.append((gb, fid))
    total, got, shown, ready = sum(d.size for d in items), [0], [-1], [len(kept)]
    lock = threading.Lock()

    def moved(n):
        with lock:
            got[0] += n
            x = got[0] * 100 // total
            if x != shown[0]:
                shown[0] = x
                step(f"{label} {ready[0]}/{count}", got[0], total)
                if not BAR and x % 10 == 0:
                    say(f"    {x}%")

    def keep(job, added):
        with open(os.path.join(stage, f"{job[0]}_{job[1]}.ok"), "w", encoding="utf-8") as f:
            json.dump(added, f)

    def tree(job):
        path = os.path.join(stage, f"{job[0]}_{job[1]}")
        shutil.rmtree(path, ignore_errors=True)
        return mods.Tree(path)
    if items:
        say(L(f"  {total / 1e6:.0f} MB to download", f"  {total / 1e6:.0f} Mo à télécharger"))
    for d in download_all(list(items), mods.ssl.create_default_context(), moved) if items else ():
        job, st, added = items[d], None, None
        try:
            if d.error:
                raise d.error
            md5 = hashlib.md5()
            with open(d.path, "rb") as f:
                for data in iter(lambda: f.read(1 << 20), b""):
                    md5.update(data)
            if md5.hexdigest() != d.f["_sMd5Checksum"].lower():
                raise OSError("checksum")
            images = (d.page.get("_aPreviewMedia") or {}).get("_aImages") or []
            image = f"{images[0]['_sBaseUrl']}/{images[0].get('_sFile530') or images[0]['_sFile']}" if images else ""
            named = os.path.join(stage, f"{job[0]}_{job[1]}.file", os.path.basename(d.f["_sFile"]))   # (unpacked by its extension)
            os.makedirs(os.path.dirname(named), exist_ok=True)
            os.replace(d.path, named)
            st = tree(job)
            added = mods.install(st, named, d.page.get("_sName") or d.f["_sFile"], {   # (as gamebanana_install's)
                "gamebanana": int(job[0]), "title": d.page.get("_sName", ""), "image": image,
                "author": (d.page.get("_aSubmitter") or {}).get("_sName", ""),
                "category": (d.page.get("_aCategory") or {}).get("_sName", ""), "file": d.f["_sFile"], "file_id": d.f["_idRow"],
                "md5": d.f["_sMd5Checksum"]})
        except Exception:   # (OpenSmash's own way, once, at the end: its message is the one shown)
            alone.append(job)
        for path in (d.path, os.path.join(stage, f"{job[0]}_{job[1]}.file")):
            shutil.rmtree(path, ignore_errors=True) if os.path.isdir(path) else os.path.exists(path) and os.remove(path)
        if added is not None:
            keep(job, added)
            ready[0] += 1
            say(f"  [{ready[0]}/{count}] {d.page.get('_sName') or d.f['_sFile']}")
            yield job, st, added, None
    for job in alone:
        st, added, error = tree(job), None, None
        try:
            added = mods.gamebanana_install(st, *job)
            keep(job, added)
        except Exception as ex:   # (mods.Error, the network, the archive: that mod only)
            error = ex
        ready[0] += 1
        say(f"  [{ready[0]}/{count}] {(pages.get(job[0]) or {}).get('_sName') or job[0]}" + (f": {error}" if error else ""))
        yield job, st, added, error


def update(mods, os_mods, tree, state, only=None, apply=True):
    """make's first step: each GameBanana mod with a newer file of its own (newer_file) gets it in place - the same
    folder names, switches and order - then the game applies them (apply). Asks each page once. Returns the state.
    only: the folders to look at (a fusion's sync: this PC's own turned-on mods), else all of them."""
    groups = {}   # (gamebanana, file_id): the folders installed from that file (a pack has several)
    for n in dict.fromkeys(state["order"]):
        m = state["mods"][n]
        if m.get("gamebanana") and m.get("file_id"):
            groups.setdefault((str(m["gamebanana"]), str(m["file_id"])), []).append(n)
    every = dict(groups)
    if only is not None:   # (a pack's file whole, when one of its folders is asked for)
        groups = {k: names for k, names in groups.items() if only & set(names)}
    if not groups:
        return state
    say(L("Checking GameBanana for newer files...", "Recherche de versions plus récentes sur GameBanana..."))
    label = L("CHECKING GAMEBANANA", "VÉRIFICATION SUR GAMEBANANA")
    gbs = list(dict.fromkeys(gb for gb, _fid in groups))
    step(label)
    whole, error = gb_pages(mods, gbs)   # (a page missing: no internet, GameBanana down, taken off: that mod as it is)
    pages = {gb: d.get("_aFiles") or [] for gb, d in whole.items()}
    if not pages:
        say(L(f"GameBanana could not be asked ({error}): the file gives your mods as they are.",
              f"GameBanana n'a pas pu être interrogé ({error}) : le fichier donne tes mods tels quels."))
        return state
    todo = []
    for (gb, fid), names in groups.items():
        e = state["mods"][names[0]]
        title = e.get("title") or names[0]
        if gb not in pages:
            say(L(f"  {title}: its GameBanana page could not be read (not checked)",
                  f"  {title} : sa page GameBanana n'a pas pu être lue (pas vérifié)"))
            continue
        new = newer_file(pages[gb], fid, e.get("file", ""), {f for g, f in every if g == gb})
        if new:
            todo.append((gb, fid, names, title, new))
        elif not any(str(f.get("_idRow")) == fid for f in pages[gb]):
            say(L(f"  {title}: its file ({e.get('file') or fid}) is no longer on GameBanana: send the folder mods\\{names[0]} yourself",
                  f"  {title} : son fichier ({e.get('file') or fid}) n'est plus sur GameBanana : envoie toi-même le dossier mods\\{names[0]}"))
    if not todo:
        say(L("Every GameBanana mod is at its newest file.", "Tous les mods GameBanana sont à leur dernière version."))
        return state
    say(L(f"{len(todo)} mod(s) have a newer file on GameBanana:", f"{len(todo)} mod(s) ont une version plus récente sur GameBanana :"))
    for _gb, fid, names, title, new in todo:
        say(f"  {title}: {state['mods'][names[0]].get('file') or fid} -> {new.get('_sFile')}")
    try:
        building = bool(os_mods.recomp_busy(tree.root))
    except Exception:   # (upstream's check changed: the game's lock still says whether it runs)
        building = False
    if game_running(tree) or building:
        say(L("The game (or a build of it) is running: close it, then make this file again to update them. "
              "This file gives your versions.",
              "Le jeu (ou sa compilation) tourne : ferme-le, puis refais ce fichier pour les mettre à jour. "
              "Ce fichier donne tes versions."))
        return state
    stage = os.path.join(tree.root, "dump", "mods_update")
    done = 0
    shutil.rmtree(stage, ignore_errors=True)
    byfile = collections.defaultdict(list)   # (two old files of one page can have the same newer one)
    for t in todo:
        byfile[t[0], str(t[4]["_idRow"])].append(t)
    ready = gb_install(mods, stage, [j for j, ts in byfile.items() if len(ts) == 1], L("UPDATING YOUR MODS", "MISE À JOUR DE TES MODS"), whole)
    again = ((t[0], str(t[4]["_idRow"]), t) for ts in byfile.values() if len(ts) > 1 for t in ts)

    def each():
        for job, st, got, ex in ready:
            yield byfile[job][0], st, got, ex
        for gb, fid, t in again:
            for _job, st, got, ex in gb_install(mods, stage, [(gb, fid)], L("UPDATING YOUR MODS", "MISE À JOUR DE TES MODS"), whole):
                yield t, st, got, ex
    for k, ((gb, fid, names, title, new), st, got, ex) in enumerate(each(), 1):
        say(L(f"Updating {title} ({k}/{len(todo)})...", f"Mise à jour de {title} ({k}/{len(todo)})..."))
        if ex:   # (that mod stays as it is)
            say(L(f"  not updated, the download failed ({ex}): the file gives your version",
                  f"  pas mis à jour, le téléchargement a échoué ({ex}) : le fichier donne ta version"))
            continue
        staged = st.load()["mods"]
        olds = [os.path.join(tree.mods, n) for n in names]
        pairs = pair(olds, [os.path.join(st.mods, g) for g in got])
        if pairs is None:
            say(L("  not updated, its new version is laid out differently (update it by hand): the file gives your version",
                  "  pas mis à jour, sa nouvelle version est organisée autrement (à mettre à jour à la main) : le fichier donne ta version"))
            continue
        extra = [g for g in got if os.path.join(st.mods, g) not in pairs.values()]   # (a part the new version adds)
        taken = {x.lower() for x in os.listdir(tree.mods)}
        moved, added = [], []
        try:   # (the old folders aside under hidden names, the new ones to their names; the old ones go at the end)
            for i, o in enumerate(olds):
                tmp = os.path.join(tree.mods, f".mods-update-{os.getpid()}-{k}-{i}")
                os.rename(o, tmp)
                moved.append((o, tmp))
            for o, n in pairs.items():
                shutil.move(n, o)
                moved.append((n, o))
            for g in extra:
                name = free_name(g, taken)
                taken.add(name.lower())
                shutil.move(os.path.join(st.mods, g), os.path.join(tree.mods, name))
                moved.append((os.path.join(st.mods, g), os.path.join(tree.mods, name)))
                added.append((name, g))
        except OSError as ex:
            for a, b in reversed(moved):   # (back as they were: nothing half updated)
                try:
                    shutil.move(b, a)
                except OSError:
                    pass
            say(L(f"  not updated, a folder could not be moved ({ex}): close the windows open in the mods folder; the file gives your version",
                  f"  pas mis à jour, un dossier n'a pas pu être déplacé ({ex}) : ferme les fenêtres ouvertes dans le dossier mods ; le fichier donne ta version"))
            continue
        for _o, tmp in moved[:len(olds)]:
            shutil.rmtree(tmp, ignore_errors=True)
        for o, n in pairs.items():   # (GameBanana's details of the new file; the switch and anything else as they were)
            name = os.path.basename(o)
            state["mods"][name] = dict(state["mods"][name], **{x: v for x, v in staged[os.path.basename(n)].items() if x != "enabled"})
        at = max(i for i, x in enumerate(state["order"]) if x in names) + 1
        for name, g in added:
            state["mods"][name] = staged[g]
        state["order"][at:at] = [name for name, _g in added]
        tree.save(state)
        done += 1
        say(L(f"  updated: {new.get('_sFile')}", f"  mis à jour : {new.get('_sFile')}"))
    shutil.rmtree(stage, ignore_errors=True)
    if not done or not apply:
        return tree.load()
    step(L("APPLYING THE MODS", "APPLICATION DES MODS"))
    say(L("Applying the mods...", "Application des mods..."))
    try:
        mods.apply(tree, lambda t: say("  " + str(t)))
    except Exception as ex:   # (the game applies them at its next start)
        os_mods.apply_pending(tree)
        say(L(f"  not applied now ({ex}): start the game once, then make this file again",
              f"  pas appliqués maintenant ({ex}) : lance le jeu une fois, puis refais ce fichier"))
    return tree.load()


# ---- make: the sender's side ------------------------------------------------------------------------------------
def make(root, out, fuse=False):
    mods, os_mods, _std = tools(root)
    tree = mods.Tree(root)
    return write(root, out, mods, os_mods, tree, update(mods, os_mods, tree, tree.load()), fuse)


def write(root, out, mods, os_mods, tree, state, fuse=False, back_to="", others=frozenset()):
    """the file to send: every mod of this folder; only the turned-on ones in a fusion's file (fuse) and in the one
    sent back after it (back_to: the sender's name; others: the sender's mods)"""
    hashes, listed = {}, []
    for i, n in enumerate(state["order"]):
        step(L("READING YOUR MODS", "LECTURE DE TES MODS"), i, len(state["order"]))
        m = state["mods"][n]
        if (fuse or back_to) and not m.get("enabled"):
            continue
        if n not in hashes:
            hashes[n] = tree_hash(os.path.join(tree.mods, n))[0]
        e = {"name": n, "enabled": bool(m.get("enabled"))}
        e.update({k: m[k] for k in META if m.get(k) not in (None, "")})
        e["hash"] = hashes[n]
        listed.append(e)
    on = [n for n in state["order"] if state["mods"][n].get("enabled")]
    code = state.get("code_patches") if isinstance(state.get("code_patches"), bool) else None
    expected = online_set(tree, on, os_mods.code_patches_on(tree, state), hashes)
    who = player(root) or "?"
    unique = {e["name"]: e for e in listed}
    say(L(f"{len(unique)} mods ({len(set(on))} on), online set {fingerprint(expected)}",
          f"{len(unique)} mods ({len(set(on))} activés), empreinte en ligne {fingerprint(expected)}"))
    if [n for n in (tree.applied() or {}).get("mods") or [] if n != mods.CHARACTERS] != on:   # (MOD ONLY's entry: mod_only)
        say(L("Note: your mods changed since the game last applied them: start the game once, then make this file again.",
              "Note : tes mods ont changé depuis que le jeu les a appliqués : lance le jeu une fois, puis refais ce fichier."))
    manual = [n for n, e in unique.items() if not (e.get("gamebanana") and e.get("file_id")) and n not in others]
    if manual:
        say(L(f"Not from GameBanana (your friend needs these folders from you, mods\\<name>): {', '.join(manual)}",
              f"Pas de GameBanana (ces dossiers sont à envoyer toi-même, mods\\<nom>) : {', '.join(manual)}"))
    step(L("LOOKING FOR CONFLICTS", "RECHERCHE DES CONFLITS"))
    found = real_conflicts(mods, tree)
    cross = [c for c in found if set(c["mods"]) & others and set(c["mods"]) - others]   # (after a fusion: yours against theirs)
    say(L(f"Conflicts: {len(found)} file(s) changed by more than one turned-on mod (the later one in the order wins; "
          "your friend gets the same order)",
          f"Conflits : {len(found)} fichier(s) modifiés par plusieurs mods activés (le dernier dans l'ordre gagne ; "
          "le fichier donne le même ordre)"))
    if cross:
        say(L(f"  {len(cross)} of them between your mods and {back_to}'s: yours come later, so they win",
              f"  dont {len(cross)} entre tes mods et ceux de {back_to} : les tiens passent après, ils gagnent"))
    for c in (cross + [c for c in found if c not in cross])[:5]:
        say(f"  {c['path']}: {' > '.join(c['mods'])}")
    step(L("WRITING THE FILE", "ÉCRITURE DU FICHIER"), 1, 1)
    manifest = {"format": FORMAT, "version": 1, "sync": SYNC, "from": who,
                "made": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "opensmash": version(root),
                "code_patches": code, "mods": listed, "set": [[n, h] for n, h in expected],
                "fingerprint": fingerprint(expected), "plugins": plugins(root), "conflicts": len(found)}
    if fuse:
        manifest["mode"] = "fuse"
    safe = re.sub(r"[^A-Za-z0-9 _.-]+", "_", who).strip(" ._") or "OpenSmash"
    kind = L("Mods fusion", "Fusion mods") if fuse else L("Mods sync", "Synchro mods")   # (the file's folder too)
    if out.lower().endswith((".bat", ".json")):
        path = out
    else:
        os.makedirs(os.path.join(out, kind), exist_ok=True)
        path = os.path.join(out, kind, f"{kind} - {safe}.bat")
    if path.lower().endswith(".json"):   # (the launchers send it themselves: nothing to tell the player to do)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        return 0
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(bat_text(manifest, safe))
    say(L(f"Written: {path}", f"Fichier créé : {path}"))
    if SHOW and os.name == "nt":
        try:   # (explorer's own syntax: /select,"<path>", one argument)
            subprocess.Popen(f'explorer.exe /select,"{path}"')
        except OSError:
            pass
    fp = manifest["fingerprint"]
    if back_to:
        say(L(f"Send it back to {back_to}: {back_to} double-clicks it (OpenSmash closes by itself). At the end it must say SYNC OK and {fp}, as here.",
              f"Renvoie-le à {back_to} : {back_to} double-clique dessus (OpenSmash se ferme tout seul). À la fin, {back_to} doit voir SYNCHRO OK et {fp}, comme ici."))
    elif fuse:
        say(L("Send it to your friend: they double-click it (OpenSmash closes by itself). Their mods stay and yours are added. At the end it says "
              "FUSION OK and shows a file in their OpenSmash folder: they send it back to you, you double-click it, and you both have the same mods.",
              "Envoie-le à la personne qui joue avec toi : elle double-clique dessus (OpenSmash se ferme tout seul). Ses mods restent, les tiens s'ajoutent. "
              "À la fin, elle voit FUSION OK et un fichier s'affiche dans son dossier OpenSmash : elle te le renvoie, tu double-cliques dessus, et vous avez les mêmes mods."))
    else:
        say(L(f"Send it to your friend: they double-click it (OpenSmash closes by itself, then opens again). At the end it must say SYNC OK and {fp}.",
              f"Envoie-le à la personne qui joue avec toi : elle double-clique dessus (OpenSmash se ferme tout seul, puis se rouvre). À la fin, elle doit voir SYNCHRO OK et {fp}."))
    if BAR:
        print("RESULT " + json.dumps({"ok": True, "file": path, "fingerprint": fp}), flush=True)
    return 0


ABOUT = r"""rem Mods sync for OpenSmash Ultimate from @WHO@ (@MADE@). Double-click it: OpenSmash closes by itself, gets the
rem same mods, turned on and off the same way, at the same versions, and opens again. Nilsix tools (OpenSmash Ultimate
rem Launcher)."""
ABOUT_FUSE = r"""rem Mods fusion for OpenSmash Ultimate from @WHO@ (@MADE@). Double-click it: OpenSmash closes by itself, gets the
rem mods @WHO@ has on and keeps yours. At the end, a file to send back to @WHO@ is written in your OpenSmash folder and
rem shown. Nilsix tools (OpenSmash Ultimate Launcher)."""

BAT_HEAD = r"""@echo off
@ABOUT@
setlocal
set "MS_SELF=%~f0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; try { $t=[IO.File]::ReadAllText($env:MS_SELF); $m=[regex]::Match($t,'(?s)\r?\n@MARK@BEGIN sync\.ps1\r?\n(.*?)\r?\n@MARK@END sync\.ps1'); if(-not $m.Success){ throw 'incomplete file' }; $f=Join-Path $env:TEMP ('mods-sync-'+$PID+'.ps1'); [IO.File]::WriteAllText($f,$m.Groups[1].Value,(New-Object Text.UTF8Encoding $true)); & $f -Self $env:MS_SELF; $rc=$LASTEXITCODE; Remove-Item -LiteralPath $f -ErrorAction SilentlyContinue; exit $rc } catch { Write-Host ('Mods sync error / erreur de la synchro: '+$_.Exception.Message) -ForegroundColor Red; exit 2 }"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
"""

SYNC_PS1 = r"""param([string]$Self = '')
$ErrorActionPreference = 'Stop'
$Fr = (Get-UICulture).TwoLetterISOLanguageName -eq 'fr'
function L([string]$En, [string]$FrText) { if ($Fr) { $FrText } else { $En } }
function Read-First([string]$File) { try { return ([IO.File]::ReadAllLines($File) | Select-Object -First 1).Trim().Trim('"') } catch { return '' } }
function Test-Game([string]$Dir) { try { return [bool]($Dir -and (Test-Path -LiteralPath (Join-Path $Dir 'tools\mods.py'))) } catch { return $false } }
function Get-Python([string]$Dir) {
    # (OpenSmash.Launcher ModManagerProcess.FindPython: deps\venv once its packages are in, else deps\python)
    $venv = Join-Path $Dir 'deps\venv\Scripts\python.exe'
    if ((Test-Path -LiteralPath $venv) -and (Test-Path -LiteralPath (Join-Path $Dir 'deps\venv\.opensmash-ready'))) { return $venv }
    $own = Join-Path $Dir 'deps\python\python.exe'
    if (Test-Path -LiteralPath $own) { return $own }
    return ''
}
$text = [IO.File]::ReadAllText($Self)
function Get-Part([string]$Name) {
    $m = [regex]::Match($text, '(?s)\r?\n@MARK@BEGIN ' + [regex]::Escape($Name) + '\r?\n(.*?)\r?\n@MARK@END ' + [regex]::Escape($Name))
    if (-not $m.Success) { throw "incomplete file ($Name)" }
    return $m.Groups[1].Value
}

# the OpenSmash folder: the one OpenSmash.exe remembers, the kit's, this file's, a desktop shortcut's, the default one
$cands = @((Read-First (Join-Path $env:LOCALAPPDATA 'OpenSmash\project_folder.txt')), (Read-First (Join-Path $env:LOCALAPPDATA 'WindowSmash-setup\repo.txt')), (Split-Path -Parent $Self))
try {
    $sh = New-Object -ComObject WScript.Shell
    foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory'))) {
        foreach ($lnk in @(Get-ChildItem -LiteralPath $d -Filter '*.lnk' -ErrorAction SilentlyContinue)) {
            $target = $sh.CreateShortcut($lnk.FullName).TargetPath
            if ($target -and [IO.Path]::GetFileName($target) -ieq 'OpenSmash.exe') { $cands += Split-Path -Parent $target }
        }
    }
} catch { }
$cands += Join-Path $env:USERPROFILE 'Games\OpenSmash-Ultimate'
$Game = $cands | Where-Object { Test-Game $_ } | Select-Object -First 1
if (-not $Game) {
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = L 'Choose your OpenSmash folder (the one with OpenSmash.exe)' 'Choisis ton dossier OpenSmash (celui qui contient OpenSmash.exe)'
    if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK -and (Test-Game $dlg.SelectedPath)) { $Game = $dlg.SelectedPath }
}
if (-not $Game) {
    Write-Host (L 'No OpenSmash folder found: install OpenSmash first (github.com/OpenSmash-Ultimate/OpenSmash-Ultimate).' "Aucun dossier OpenSmash trouvé : installe d'abord OpenSmash (github.com/OpenSmash-Ultimate/OpenSmash-Ultimate).") -ForegroundColor Red
    exit 1
}
$Game = $Game.TrimEnd('\')
Write-Host (L "OpenSmash folder: $Game" "Dossier OpenSmash : $Game")

# nothing of that folder running: the game (a match is never cut), a job (a build, shaders: waited for a little), then
# OpenSmash, closed the way its X button does (kit 5.10); a sync opens it again at the end
function Get-Mine([string]$Name) { @(Get-Process -Name $Name -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($Game + '\', [StringComparison]::OrdinalIgnoreCase) }) }
function Get-Jobs { @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue | Where-Object { ("$($_.ExecutablePath) $($_.CommandLine)").IndexOf($Game, [StringComparison]::OrdinalIgnoreCase) -ge 0 }) }
if ((Get-Mine 'ssbu').Count) {
    Write-Host (L 'The game is running: close it, then run this file again.' 'Le jeu est lancé : ferme-le, puis relance ce fichier.') -ForegroundColor Yellow
    exit 1
}
for ($i = 0; $i -lt 30 -and (Get-Jobs).Count; $i++) {
    if ($i -eq 0) { Write-Host (L 'Waiting for an OpenSmash job to end...' "Attente de la fin d'une tâche d'OpenSmash...") }
    Start-Sleep -Seconds 1
}
if ((Get-Jobs).Count) {
    Write-Host (L 'OpenSmash is busy (a build, shaders): wait for it to end, then run this file again.' "OpenSmash est occupé (une compilation, des shaders) : attends la fin, puis relance ce fichier.") -ForegroundColor Yellow
    exit 1
}
$open = Get-Mine 'OpenSmash'
if ($open.Count) {
    Write-Host (L 'Closing OpenSmash...' "Fermeture d'OpenSmash...")
    foreach ($p in $open) { [void]$p.CloseMainWindow() }
    foreach ($p in $open) { [void]$p.WaitForExit(15000) }
    if ((Get-Mine 'OpenSmash').Count) {
        Write-Host (L 'OpenSmash did not close (a job or a question open in it?): close it, then run this file again.' "OpenSmash ne s'est pas fermé (une tâche ou une question ouverte ?) : ferme-le, puis relance ce fichier.") -ForegroundColor Yellow
        exit 1
    }
}
$py = Get-Python $Game
if (-not $py) {
    Write-Host (L 'This OpenSmash has no Python yet: open OpenSmash once, then run this file again.' "Cet OpenSmash n'a pas encore son Python : ouvre OpenSmash une fois, puis relance ce fichier.") -ForegroundColor Red
    exit 1
}
$dir = Join-Path $env:TEMP ('mods-sync-' + $PID)
if (Test-Path -LiteralPath $dir) { Remove-Item -LiteralPath $dir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$utf8 = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText((Join-Path $dir 'mods_sync.py'), (Get-Part 'mods_sync.py'), $utf8)
[IO.File]::WriteAllText((Join-Path $dir 'manifest.json'), (Get-Part 'manifest.json'), $utf8)
$lang = if ($Fr) { 'fr' } else { 'en' }
& $py -I -X utf8 (Join-Path $dir 'mods_sync.py') sync --tree $Game --manifest (Join-Path $dir 'manifest.json') --lang $lang --show
$rc = $LASTEXITCODE
Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
$exe = Join-Path $Game 'OpenSmash.exe'
$fuse = (Get-Part 'manifest.json') -match '"mode":\s*"fuse"'   # (a fusion's file to send back stays in front instead)
if ($rc -eq 0 -and -not $fuse -and (Test-Path -LiteralPath $exe)) { Start-Process -FilePath $exe -WorkingDirectory $Game }
exit $rc
"""


def bat_text(manifest, who):
    with open(os.path.abspath(__file__), encoding="utf-8") as f:
        me = f.read()
    head = (BAT_HEAD.replace("@ABOUT@", ABOUT_FUSE if manifest.get("mode") == "fuse" else ABOUT)
            .replace("@WHO@", who).replace("@MADE@", manifest["made"]).replace("@MARK@", MARK))
    assert head.isascii()   # (cmd reads only this part, in the console's code page)
    parts = [head]
    for name, body in (("sync.ps1", SYNC_PS1.replace("@MARK@", MARK)), ("mods_sync.py", me),
                       ("manifest.json", json.dumps(manifest, indent=1, ensure_ascii=True))):
        parts.append(f"{MARK}BEGIN {name}\n{body.rstrip()}\n{MARK}END {name}\n")
    return "".join(parts).replace("\r\n", "\n")   # (written with newline="\r\n": CRLF everywhere)


# ---- sync: the friend's side ------------------------------------------------------------------------------------
def entry_of(e):
    out = {"enabled": bool(e.get("enabled"))}
    out.update({k: e[k] for k in META if k in e})
    return out


def checked(man):
    """the manifest with only what sync may use as it is: it comes from another PC, and its names become folders in mods\\
    and its ids a download's address and folder"""
    def text(v, most=300):
        return isinstance(v, str) and len(v) <= most and v.isprintable()

    def folder(n):
        return bool(text(n, 200) and n and n == n.strip() and not n.startswith(".") and not n.endswith(".") and not re.search(r'[\\/:*?"<>|]', n)
                and not re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", n))

    def bad(what):
        raise ValueError(L(f"this mod list is refused: {what}", f"cette liste de mods est refusée : {what}"))
    man = dict(man)
    for k in ("from", "made", "opensmash", "fingerprint"):
        if man.get(k) is not None and not text(man[k], 100):
            bad(k)
    mods = man.get("mods")
    if not isinstance(mods, list) or len(mods) > 5000:
        bad("mods")
    man["mods"] = []
    for e in mods:
        if not isinstance(e, dict) or not folder(e.get("name")) or type(e.get("hash")) is not int:
            bad(L("a mod's name", "le nom d'un mod") + f" ({str(e.get('name') if isinstance(e, dict) else e)[:60]!a})")
        for k in ("gamebanana", "file_id"):
            if e.get(k) not in (None, "") and not re.fullmatch(r"[0-9]{1,12}", str(e[k])):
                bad(k)
        man["mods"].append({k: v for k, v in e.items() if k in ("name", "enabled", "hash", "gamebanana", "file_id")
                            or k in META and text(v) and (k != "image" or v.startswith("https://images.gamebanana.com/"))})   # (another address would learn this PC's)
    if len({e["name"].lower() for e in man["mods"]}) != len(man["mods"]):
        bad(L("two mods of one name", "deux mods du même nom"))
    pairs = man.get("set") or []
    if not isinstance(pairs, list) or not all(isinstance(p, list) and len(p) == 2 and text(p[0]) and type(p[1]) is int for p in pairs):
        bad("set")
    wanted = man.get("plugins") or {}
    if not isinstance(wanted, dict) or not all(folder(n) and text(v, 64) for n, v in wanted.items()):
        bad("plugins")
    man["plugins"] = {n: v for n, v in wanted.items() if n.lower() not in HDR_PLUGINS}   # (a list made before kit 6.3)
    return man


def sync(root, man, out=""):
    mods, os_mods, std_plugins = tools(root)
    tree = mods.Tree(root)
    owner = man.get("from") or "?"
    fuse = man.get("mode") == "fuse"
    say(L(f"Mods of {owner} ({man.get('made', '')}): {man.get('fingerprint', '')}",
          f"Mods de {owner} ({man.get('made', '')}) : {man.get('fingerprint', '')}"))
    if fuse:
        say(L(f"Fusion: the mods {owner} has on are added to yours, and none of yours is turned off.",
              f"Fusion : les mods activés de {owner} s'ajoutent aux tiens, aucun des tiens n'est désactivé."))
    if man.get("opensmash") and version(root) != man["opensmash"]:
        say(L(f"Warning: your OpenSmash is not the version {owner} has ({version(root)[:7] or '?'} here, "
              f"{man['opensmash'][:7]} there). Update both to the latest one (OpenSmash offers it when it starts).",
              f"Attention : ton OpenSmash n'est pas à la même version que celui de {owner} ({version(root)[:7] or '?'} ici, "
              f"{man['opensmash'][:7]} chez {owner}). Mettez-vous tous les deux à jour (OpenSmash le propose au démarrage)."))
    order, want = [], {}
    for e in man.get("mods") or []:
        if isinstance(e, dict) and e.get("name") and isinstance(e.get("hash"), int):
            order.append(e["name"])
            want.setdefault(e["name"], e)
    os.makedirs(tree.mods, exist_ok=True)
    before = tree.load()
    versions = collections.defaultdict(set)   # (lineage: the sender's files of it; another file of it is another version)
    for e in want.values():
        if lineage(e):
            versions[lineage(e)].add(str(e.get("file_id")))

    def other_version(m):
        return lineage(m) in versions and str(m.get("file_id")) not in versions[lineage(m)]

    if fuse:   # (this PC's own turned-on GameBanana mods at their newest first, as make does for the sender's)
        low = {n.lower() for n in want}
        before = update(mods, os_mods, tree, before, {n for n in before["order"] if before["mods"][n].get("enabled")
                        and n.lower() not in low and not other_version(before["mods"][n])}, apply=False)
    cache = {}

    def h(n):
        if n not in cache:
            cache[n] = tree_hash(os.path.join(tree.mods, n))[0]
        return cache[n]

    # 1. each of the sender's mods from a folder here with the same files: its own name first, else any other
    plan, used = {}, set()
    for n, e in want.items():
        if n in before["mods"] and h(n) == e["hash"]:
            plan[n] = n
            used.add(n)
    for n, e in want.items():
        if n not in plan:
            src = next((f for f in before["order"] if f not in used and h(f) == e["hash"]), None)
            if src:
                plan[n] = src
                used.add(src)
    # 2. the others from GameBanana, the sender's own file, into dump/mods_sync first
    stage = os.path.join(tree.root, "dump", "mods_sync")   # (one left by a run closed before its end: gb_install takes from it)
    groups, problems, staged = {}, [], {}
    for n, e in want.items():
        if n in plan:
            continue
        if e.get("gamebanana") and e.get("file_id"):
            groups.setdefault((str(e["gamebanana"]), str(e["file_id"])), []).append(n)
        else:
            problems.append(L(f"{n}: not from GameBanana: copy the folder mods\\{n} from {owner}'s PC into yours",
                              f"{n} : pas sur GameBanana : copie le dossier mods\\{n} du PC de {owner} dans le tien"))
    say(L(f"{len(plan)} of {len(want)} mods already here; {len(groups)} download(s) from GameBanana",
          f"{len(plan)} mods sur {len(want)} déjà là ; {len(groups)} téléchargement(s) depuis GameBanana"))
    for job, st, got, ex in gb_install(mods, stage, list(groups), L("DOWNLOADING THE MODS", "TÉLÉCHARGEMENT DES MODS")):
        names = groups[job]
        if ex:   # (that mod only)
            problems += [L(f"{n}: the download failed ({ex}): run this file again", f"{n} : le téléchargement a échoué ({ex}) : relance ce fichier")
                         for n in names]
            continue
        pool = collections.defaultdict(list)
        for g in got:
            pool[tree_hash(os.path.join(st.mods, g))[0]].append(os.path.join(st.mods, g))
        for n in names:
            if pool.get(want[n]["hash"]):
                staged[n] = pool[want[n]["hash"]].pop(0)
            else:
                problems.append(L(f"{n}: {owner}'s folder is not GameBanana's file (changed by hand?): copy mods\\{n} from {owner}'s PC",
                                  f"{n} : le dossier de {owner} n'est pas le fichier de GameBanana (modifié à la main ?) : copie mods\\{n} depuis son PC"))
    # 3. the folders to their names, in two steps (a folder can hold a name another one goes to); a folder of this
    # PC's own that has a name the sender's mod needs is kept under another name, turned off (a fusion: its switch)
    moves = [(f, n) for n, f in plan.items() if f != n]
    sources = {f for f, _n in moves}
    present = {x.lower(): x for x in os.listdir(tree.mods)}
    taken = set(present) | {n.lower() for n in want}
    olds, drops = {}, []
    for n in list(plan) + list(staged):
        holder = present.get(n.lower())
        if holder is None or holder == plan.get(n) or holder in sources:
            continue
        gb = before["mods"].get(holder, {}).get("gamebanana")
        if gb and str(gb) == str(want[n].get("gamebanana")):   # (this PC's other version of the sender's mod: replaced)
            drops.append((holder, f".mods-sync-{os.getpid()}-old-{len(drops)}"))
            moves.append(drops[-1])
            continue
        new = free_name(holder if fuse else holder + L(" (old)", " (ancien)"), taken)   # (a fusion: "<name> 2")
        taken.add(new.lower())
        moves.append((holder, new))
        olds[new] = holder
    done = []   # shortcut: a sync killed between the two steps leaves mods\.mods-sync-* (hidden from OpenSmash), to rename back by hand
    try:
        temps = []
        for i, (src, dst) in enumerate(moves):
            tmp = os.path.join(tree.mods, f".mods-sync-{os.getpid()}-{i}")
            os.rename(os.path.join(tree.mods, src), tmp)
            done.append((os.path.join(tree.mods, src), tmp))
            temps.append((tmp, os.path.join(tree.mods, dst)))
        for tmp, dst in temps:
            os.rename(tmp, dst)
            done.append((tmp, dst))
        for n, path in staged.items():
            shutil.move(path, os.path.join(tree.mods, n))
            done.append((path, os.path.join(tree.mods, n)))
    except OSError as ex:
        for a, b in reversed(done):   # (back as they were: nothing half moved)
            try:
                shutil.move(b, a)
            except OSError:
                pass
        shutil.rmtree(stage, ignore_errors=True)
        raise mods.Error(L(f"a mod folder could not be moved ({ex}): close every window open in the mods folder, then run this file again",
                           f"un dossier de mod n'a pas pu être déplacé ({ex}) : ferme les fenêtres ouvertes dans le dossier mods, puis relance ce fichier"))
    shutil.rmtree(stage, ignore_errors=True)
    for holder, hidden in drops:
        shutil.rmtree(os.path.join(tree.mods, hidden), ignore_errors=True)
        say(L(f"  your {holder} (another version of {owner}'s mod) is replaced by {owner}'s",
              f"  ton {holder} (une autre version du mod de {owner}) est remplacé par celui de {owner}"))
    off = "" if fuse else L(", turned off", ", désactivé")
    for old, holder in olds.items():
        say(L(f"  your own {holder} (other files than {owner}'s) is kept as {old}{off}",
              f"  ton propre {holder} (pas les mêmes fichiers que celui de {owner}) est gardé sous le nom {old}{off}"))
    # 4. the switches and the order: the sender's, then this PC's own mods, turned off (a fusion keeps their
    # switches, except for another version of one of the sender's mods); so this PC's own win a conflict
    filled = set(plan) | set(staged)
    state = tree.load()
    for n in state["mods"]:
        if n in filled:
            state["mods"][n] = entry_of(want[n])
            continue
        if n in olds:
            state["mods"][n] = dict(before["mods"].get(olds[n], {}))
        m = state["mods"][n]
        if fuse and m.get("enabled") and other_version(m):
            say(L(f"  {n}: another version of one of {owner}'s mods: turned off (kept)",
                  f"  {n} : une autre version d'un mod de {owner} : désactivé (gardé)"))
        elif fuse:
            continue
        elif m.get("enabled") and n not in olds:
            say(L(f"  {n}: {owner} doesn't have it: turned off (kept)", f"  {n} : {owner} ne l'a pas : désactivé (gardé)"))
        m["enabled"] = False
    state["order"] = [n for n in order if n in filled] + [n for n in state["order"] if n not in filled]
    code = man.get("code_patches") if isinstance(man.get("code_patches"), bool) else None
    if fuse:   # (on when on at either side, else automatic when automatic at either side)
        mine = before.get("code_patches") if isinstance(before.get("code_patches"), bool) else None
        code = True if True in (code, mine) else None if None in (code, mine) else False
    if code is None:
        state.pop("code_patches", None)
    else:
        state["code_patches"] = code
    tree.save(state)   # (every folder is in mods.json now: OpenSmash won't ask to turn one on, LauncherForm ScanForNewMods)
    # 5. the standard plugins: one the sender doesn't have is set aside (a fusion keeps it); a missing or different
    # one is fetched again
    want_p = {k.lower(): v for k, v in (man.get("plugins") or {}).items()}
    folder = os.path.join(root, "skyline", "plugins")
    for n in plugins(root):
        if n.lower() not in want_p and not fuse:
            os.makedirs(os.path.join(folder, OFF_PLUGINS), exist_ok=True)
            os.replace(os.path.join(folder, n), os.path.join(folder, OFF_PLUGINS, n))
            say(L(f"  plugin {n}: {owner} doesn't have it: moved to skyline\\plugins\\{OFF_PLUGINS}",
                  f"  plugin {n} : {owner} ne l'a pas : déplacé dans skyline\\plugins\\{OFF_PLUGINS}"))
    have_p = {k.lower(): v for k, v in plugins(root).items()}
    for n, sha in (man.get("plugins") or {}).items():
        if have_p.get(n.lower()) != sha and n in std_plugins.PLUGINS:
            try:
                std_plugins.fetch(root, n, lambda t: say("  " + str(t)))
            except (Exception, SystemExit) as ex:   # (fetch says a download that isn't the release with SystemExit)
                say(L(f"  plugin {n}: not downloaded ({ex})", f"  plugin {n} : pas téléchargé ({ex})"))
    step(L("APPLYING THE MODS", "APPLICATION DES MODS"))
    # 6. applied as the Mods page does (tools/os_mods.py apply, without its pick rule: the sender's switches as they are)
    say(L("Applying the mods...", "Application des mods..."))
    mods.apply(tree, lambda t: say("  " + str(t)))
    refresh_plugins(tree, mods, os_mods.skyline)
    rc = report(tree, man, mods, os_mods, problems, fuse)
    if fuse and rc == 0:   # (the file to send back: the fused mods, for the sender to get them the same way)
        say("")
        rc = write(root, out, mods, os_mods, tree, tree.load(), back_to=owner, others=set(want))
    return rc


def refresh_plugins(tree, mods, skyline):
    """7. the turned-on mods' plugins made into their DLLs as OpenSmash's REFRESH PLUGIN does (os_mods.py refresh), so
    Play doesn't ask for it (kit 5.10). Linking the game again (UPDATE PLUGINS), when it has to be, is left to Play."""
    state = tree.load()
    for n in state["order"]:   # (a Mac's zip leaves "._plugin.nro", not an NRO: the plugin step stops there for every
        folder = os.path.join(tree.mods, n)   # mod; the game's online check skips dot files, so the set stays the same)
        for rel in mods.plugins(folder) if state["mods"][n].get("enabled") else ():
            if os.path.basename(rel).startswith("._"):
                os.replace(os.path.join(folder, rel), os.path.join(folder, rel + ".mac"))
                say(L(f"  {n}: {rel} is a Mac's leftover, not a plugin: renamed {os.path.basename(rel)}.mac",
                      f"  {n} : {rel} est un reste de Mac, pas un plugin : renommé {os.path.basename(rel)}.mac"))
    if not skyline.plugin_refresh_reason(tree.root):
        return
    say(L("Refreshing the mods' plugins, as REFRESH PLUGIN in OpenSmash (a few minutes, then a test start of the game)...",
          "Rafraîchissement des plugins des mods, comme REFRESH PLUGIN dans OpenSmash (quelques minutes, puis un démarrage test du jeu)..."))
    step(L("PREPARING THE MODS' PLUGINS", "PRÉPARATION DES PLUGINS DES MODS"))
    log = lambda t: say("  " + str(t))
    try:
        jobs = skyline.build_jobs()
        skyline.sync(tree.root, log, jobs)
        skyline.cache_mod_plugins(tree.root, jobs, log)
        skyline.probe_and_apply(tree.root, log)
        left = skyline.plugin_refresh_reason(tree.root)
    except (Exception, SystemExit) as ex:   # (a plugin that doesn't compile: the mods are synced all the same)
        left = (str(ex).strip() or type(ex).__name__)[:400]
    say(L(f"  Plugins not all ready ({left}): OpenSmash asks for it at Play.",
          f"  Plugins pas tous prêts ({left}) : OpenSmash le demande à Jouer.") if left
        else L("  Plugins ready.", "  Plugins prêts."))


def report(tree, man, mods, os_mods, problems=(), fuse=False):
    """the online set here against the sender's, the plugins and the conflicts; 0 when the same (fuse: when all of
    the sender's are here, beside this PC's own)"""
    owner = man.get("from") or "?"
    names = [n for n in (tree.applied() or {}).get("mods") or [] if n != mods.CHARACTERS]   # (MOD ONLY's entry: mod_only)
    mine = online_set(tree, names, os_mods.code_patches_on(tree))
    theirs = [(n, x) for n, x in man.get("set") or []]
    a, b = collections.Counter(mine), collections.Counter(theirs)
    lacking, extra = b - a, a - b
    diff = []
    for n, _x in sorted(set(lacking) | (set() if fuse else set(extra))):
        if n in {m for m, _ in lacking} and n in {m for m, _ in extra}:
            line = L(f"{n}: not the same files as {owner}'s", f"{n} : pas les mêmes fichiers que chez {owner}")
        elif n in {m for m, _ in lacking}:
            line = L(f"{n}: on at {owner}'s, not here", f"{n} : activé chez {owner}, pas ici")
        else:
            line = L(f"{n}: on here, not at {owner}'s", f"{n} : activé ici, pas chez {owner}")
        if line not in diff:
            diff.append(line)
    mine_p = {k.lower(): v for k, v in plugins(tree.root).items()}
    for n, sha in (man.get("plugins") or {}).items():
        if mine_p.get(n.lower()) != sha:
            diff.append(L(f"plugin {n}: not the same as {owner}'s (update OpenSmash, both of you)",
                          f"plugin {n} : pas le même que chez {owner} (mettez OpenSmash à jour tous les deux)"))
    want_on = [e["name"] for e in man.get("mods") or [] if e.get("enabled")]
    if not diff and [n for n in names if not fuse or n in want_on] != want_on:
        # (the online check doesn't see it, but the later mod's files win a conflict: another order is another game)
        diff.append(L(f"the mods are not in {owner}'s order (the later one wins a conflict)",
                      f"les mods ne sont pas dans l'ordre de {owner} (le dernier gagne un conflit)"))
    conflicts = len(real_conflicts(mods, tree))
    for p in problems:
        say("  " + p)
    on = len(set(names))
    off = len(tree.load()["mods"]) - on
    if not diff:
        say("")
        if fuse:
            say(L(f"FUSION OK: {owner}'s mods are added to yours ({on} on, {off} off), online set {fingerprint(mine)}; "
                  f"{conflicts} conflict(s).",
                  f"FUSION OK : les mods de {owner} sont ajoutés aux tiens ({on} activés, {off} désactivés), empreinte "
                  f"{fingerprint(mine)} ; {conflicts} conflit(s)."))
        else:
            say(L(f"SYNC OK: the same mods as {owner} ({on} on, {off} off), online set {fingerprint(mine)}; "
                  f"{conflicts} conflict(s), as at {owner}'s.",
                  f"SYNCHRO OK : les mêmes mods que {owner} ({on} activés, {off} désactivés), empreinte {fingerprint(mine)} ; "
                  f"{conflicts} conflit(s), comme chez {owner}."))
        say(L("In OpenSmash, press Play (if the game itself has to be updated for a mod, it asks once).",
              "Dans OpenSmash, clique sur Jouer (si le jeu lui-même doit être mis à jour pour un mod, il le demande une fois)."))
        return 0
    say("")
    if fuse:
        say(L(f"FUSION NOT FINISHED with {owner}:", f"FUSION PAS FINIE avec {owner} :"))
    else:
        say(L(f"NOT IN SYNC with {owner} (online set {fingerprint(mine)} here, {man.get('fingerprint', '?')} there):",
              f"PAS SYNCHRO avec {owner} (empreinte {fingerprint(mine)} ici, {man.get('fingerprint', '?')} chez {owner}) :"))
    for line in diff:
        say("  " + line)
    if fuse:
        say(L(f"Fix that, then run this file again: the file to send back to {owner} is written at the end.",
              f"Corrige ça, puis relance ce fichier : le fichier à renvoyer à {owner} est créé à la fin."))
    return 1


# ---- MOD ONLY: the select screen with the modded characters only (kit 5.12) -----------------------------------------
CHARA_DB = ("ui", "param", "database", "ui_chara_db.prc")
MOD_ONLY = "nilsix_modonly.json"   # (dump/mods: OpenSmash's next start in another mode applies the mods again first)
# the game's fighters whose tile has another name (ui_chara_<name>: Ice Climbers, Pokemon Trainer), and Pyra/Mythra,
# whose tile is two rows (fighter_kind eflame and elight)
TILE_OF = {"popo": "ice_climber", "nana": "ice_climber", "pzenigame": "ptrainer", "pfushigisou": "ptrainer",
           "plizardon": "ptrainer"}
PAIR = ("eflame", "elight", "element")
MIIS = ("miifighter", "miiswordsman", "miigunner")


def has_bytes(path, needle):
    try:
        with open(path, "rb") as f:
            return needle in f.read()
    except OSError:
        return False


def adds_rows(path, game_rows):
    """whether a ui_chara_db.prcxml adds select-screen rows (a struct past the game's rows, or one naming a ui_chara_id),
    not only patches the game's (Diluc's: color_num of row 37, a moveset on that fighter's new costumes)"""
    import prc
    try:
        with open(path, "rb") as f:
            kind, db = prc.read_xml(f.read())
    except Exception:   # (unreadable: taken as a character of its own, as before)
        return True
    for _key, (list_kind, entries) in db if kind == prc.STRUCT else []:
        if list_kind == prc.LIST:
            for i, (entry_kind, entry) in enumerate(entries):
                if entry_kind == prc.STRUCT and (i >= game_rows or prc.hash40("ui_chara_id") in dict(entry)):
                    return True
    return False


def new_moves(mods, tree, on, game_rows=10 ** 9):
    """the game's fighters (fighter/<name>) that turned-on mods give new moves: those a mod with a plugin has files for,
    when that mod adds no character of its own (none through the CSK Collection, add_chara_db_entry_info, and no
    ui_chara_db file, but a .prcxml that only patches the game's rows: adds_rows). A moveset on the fighter's new
    costumes counts too: its tile is the only way to it. Not a skin (no plugin), Kirby's copy hats, nor fighter/common."""
    kinds = set()
    for name in on:
        folder = os.path.join(tree.mods, name)
        plugs = mods.plugins(folder)
        roots = mods.find_roots(folder) or [folder]
        own = lambda r, x: os.path.join(r, *CHARA_DB[:-1], "ui_chara_db" + x)
        if not plugs or any(has_bytes(os.path.join(folder, p), b"add_chara_db_entry_info") for p in plugs) or any(
                os.path.isfile(own(r, x)) for r in roots for x in (".prc", ".prcx")) or any(
                os.path.isfile(own(r, ".prcxml")) and adds_rows(own(r, ".prcxml"), game_rows) for r in roots):
            continue
        for r in roots:
            base = os.path.join(r, "fighter")
            for dp, _dirs, files in os.walk(base):
                parts = os.path.relpath(dp, base).replace(os.sep, "/").lower().split("/")
                if files and parts[0] not in (".", "common") and not (parts[0] == "kirby" and any(p.startswith("copy_") for p in parts)):
                    kinds.add(parts[0])
    return kinds


def mod_only(root):
    """MOD ONLY (OpenSmash's Play in that mode, LauncherForm.Nilsix.cs): the game's fighters off the select screen
    (disp_order -1) but Random and those new_moves finds; the mods' new characters stay. Written over the
    ui_chara_db.prc of mods/.characters, which ARCropolis loads last (made from the game's own, or a mod's whole copy,
    when the mods made none). The next apply makes it as it was: a mod turned on or off, or a start in another mode.
    0: done; 3: not done, said why."""
    mods, os_mods, _std = tools(root)
    import prc
    tree = mods.Tree(root)
    if not os.path.exists(os.path.join(root, "skyline", "plugins", "libarcropolis.nro")):
        say(L("MOD ONLY needs ARCropolis, one of OpenSmash's standard plugins: it is not in skyline\\plugins.",
              "MOD ONLY a besoin d'ARCropolis, un des plugins standard d'OpenSmash : il n'est pas dans skyline\\plugins."))
        return 3
    state = tree.load()
    on = [n for n in state["order"] if state["mods"].get(n, {}).get("enabled")]
    listed_path = os.path.join(root, "dump", "skyline", "mods.txt")
    listed = [l.strip() for l in open(listed_path, encoding="utf-8")] if os.path.exists(listed_path) else []
    pending = os.path.join(tree.work, "apply_pending")
    if os.path.exists(pending) or (on and not [l for l in listed if l and l != mods.CHARACTERS]):
        # (the game's settings changed the mods, and its start would apply them over this; or none is applied yet)
        os_mods.normalize_picks(tree)
        mods.apply(tree, lambda t: say("  " + str(t)))
        if os.path.exists(pending):
            os.remove(pending)
        state = tree.load()
        on = [n for n in state["order"] if state["mods"].get(n, {}).get("enabled")]
    image = mods.RomfsImage(tree.vanilla_cfg)
    try:
        arc_at = next(o for p, o, _s in mods.romfs_entries(image) if p == "data.arc")
        table = mods.Table(mods.Arc(lambda off, n: image.read(arc_at + off, n)))
        game = table.original(*table.file_targets("/".join(CHARA_DB))[0])
    finally:
        mods.close_image(image)
    out = os.path.join(tree.mods, mods.CHARACTERS, *CHARA_DB)
    base, hide = game, []
    if os.path.isfile(out):   # (mods.characters_mod's: with the plugins' characters)
        with open(out, "rb") as f:
            base = f.read()
    else:
        for name in on:   # (as characters_mod: a mod's whole copy, the last one, which ARCropolis is then told to leave)
            for r in mods.find_roots(os.path.join(tree.mods, name)) or [os.path.join(tree.mods, name)]:
                own = os.path.join(r, *CHARA_DB)
                if os.path.isfile(own):
                    with open(own, "rb") as f:
                        base = f.read()
                    hide.append(os.path.relpath(own, tree.mods).replace(os.sep, "/"))
    H = prc.hash40
    ID, KIND, DISP, SELECT = H("ui_chara_id"), H("fighter_kind"), H("disp_order"), H("can_select")
    rows = lambda db: dict(db[1])[H("db_root")][1]
    games = {dict(st).get(ID, (None, None))[1] for _k, st in rows(prc.read(game))}
    kinds = new_moves(mods, tree, on, len(rows(prc.read(game))))
    keep = {H("ui_chara_random")} | {H("ui_chara_" + TILE_OF.get(k, k)) for k in kinds}
    if kinds & set(MIIS):
        keep.add(H("ui_chara_miiall"))   # (the Miis' own row)
    fighters = {H("fighter_kind_" + k) for k in kinds | (set(PAIR[:2]) if kinds & set(PAIR) else set())}
    db = prc.read(base)
    new = kept = hidden = 0
    for _k, fields in rows(db):
        f = dict(fields)
        if DISP not in f or f[DISP][1] < 0:   # (not on the select screen)
            continue
        uid = f.get(ID, (None, None))[1]
        if uid not in games:
            new += 1
        elif uid in keep or f.get(KIND, (None, None))[1] in fighters:
            kept += uid != H("ui_chara_random")
        else:
            # as the game's own hidden rows (all 32: disp_order -1 and can_select false). disp_order -1 alone left the
            # fighters on the screen (2026-11-27, the owner's MOD ONLY).
            for field, value in ((DISP, -1), (SELECT, False)):
                i = next((i for i, (k, _v) in enumerate(fields) if k == field), None)
                if i is not None:
                    fields[i] = (field, (fields[i][1][0], value))
            hidden += 1
    patched = any(os.path.isfile(os.path.join(r, *CHARA_DB[:-1], "ui_chara_db" + x))   # (characters a .prcxml adds)
                  for n in on for r in mods.find_roots(os.path.join(tree.mods, n)) for x in (".prcx", ".prcxml"))
    if not new and not kept and not patched:
        say(L("MOD ONLY: no turned-on mod adds a character or gives a fighter new moves, so the select screen would be "
              "empty. Turn on a moveset in MODS, or pick PLAY with the arrows beside the button.",
              "MOD ONLY : aucun mod activé n'ajoute de perso ni ne donne de nouveaux coups à un combattant, donc l'écran "
              "de sélection serait vide. Active un moveset dans MODS, ou choisis JOUER avec les flèches à côté du bouton."))
        return 3
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(prc.write(db))
    # The real CSK Collection makes the select screen's database itself, from the game's own rows plus its entries
    # (its dump, dump/skyline/sd/chara.prc, had every fighter back on, 2026-11-27): the same rows off again as
    # entries of its JSON database (mods:/database/*.json, which it reads at start), each changing a game row.
    # (the game's select-screen rows off in this file: also those an earlier MOD ONLY took off, the base being its file)
    on_screen = {dict(st).get(ID, (None, None))[1] for _k, st in rows(prc.read(game)) if dict(st).get(DISP, (0, -1))[1] >= 0}
    off = [u for u in (dict(st).get(ID, (None, None))[1] for _k, st in rows(db) if dict(st).get(DISP, (0, 0))[1] < 0)
           if u in on_screen]
    hidden = len(off)
    csk_db = os.path.join(tree.mods, mods.CHARACTERS, "database", "nilsix_modonly.json")
    os.makedirs(os.path.dirname(csk_db), exist_ok=True)
    with open(csk_db, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"character_database_entries": [{"ui_chara_id": f"{u:#x}", "disp_order": -1, "can_select": False}
                                                  for u in off]}, f, indent=1)
    hidden_path = os.path.join(root, "dump", "skyline", "hidden.txt")
    for path, add in ((hidden_path, hide), (listed_path, [mods.CHARACTERS])):   # (mods.txt: .characters, last, as sync_plugins)
        have = [l.strip() for l in open(path, encoding="utf-8")] if os.path.exists(path) else []
        more = [a for a in add if a not in have]
        if more:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.writelines(l + "\n" for l in [l for l in have if l] + more)
    # online: the game's mod set (runtime/net_relay.c, from applied.json's list) gets .characters too, so a game in
    # MOD ONLY meets only games in MOD ONLY with the same mods. Two select screens that differ crash the match's start
    # (std::out_of_range, 2026-11-27: Local Wireless with a friend on PLAY). The next apply writes the list without it.
    os.makedirs(tree.work, exist_ok=True)
    applied_path = os.path.join(tree.work, "applied.json")
    try:
        with open(applied_path, encoding="utf-8") as f:
            applied = json.load(f)
    except (OSError, ValueError):   # (none yet: the apply above writes one, so not seen)
        applied = {"mods": [], "files": 0, "skipped": {}, "arcropolis": True}
    if mods.CHARACTERS not in applied.get("mods", []):
        applied["mods"] = applied.get("mods", []) + [mods.CHARACTERS]
        with open(applied_path, "w", encoding="utf-8") as f:
            json.dump(applied, f)
    with open(os.path.join(tree.work, MOD_ONLY), "w", encoding="utf-8") as f:
        json.dump({"made": datetime.datetime.now().isoformat(timespec="seconds"), "new": new, "fighters": sorted(kinds),
                   "hidden": hidden}, f)
    say(L(f"MOD ONLY: {new} new character(s) and {kept} fighter(s) with new moves on the select screen, {hidden} of the "
          f"game's off it.",
          f"MOD ONLY : {new} nouveau(x) perso(s) et {kept} combattant(s) aux nouveaux coups sur l'écran de sélection, "
          f"{hidden} du jeu enlevés."))
    return 0


def main(argv):
    global FR, BAR, SHOW
    ap = argparse.ArgumentParser(description="OpenSmash mods sync (Nilsix tools)")
    ap.add_argument("command", choices=("make", "sync", "check", "modonly"))
    ap.add_argument("--tree", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--lang", default="")
    ap.add_argument("--fuse", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--bar", action="store_true")   # (sync run by the launcher: its steps in the bar too)
    a = ap.parse_args(argv[1:])
    FR = (a.lang or first_line(os.path.join(os.environ.get("LOCALAPPDATA", ""), "WindowSmash-setup", "lang.txt"))) == "fr"
    BAR = a.command == "make" or a.bar
    SHOW = a.show
    root = os.path.abspath(a.tree)
    out = a.out or root
    if not os.path.exists(os.path.join(root, "tools", "mods.py")):
        say(L(f"{root} is not an OpenSmash folder (no tools\\mods.py).", f"{root} n'est pas un dossier OpenSmash (pas de tools\\mods.py)."))
        return 2
    try:
        if a.command == "make":
            return make(root, out, a.fuse)
        if a.command == "modonly":
            return mod_only(root)
        with open(a.manifest, encoding="utf-8-sig") as f:
            man = json.load(f)
        if not isinstance(man, dict) or man.get("format") != FORMAT or man.get("sync") != SYNC:
            say(L("This is not a mods sync file of this version.", "Ce n'est pas un fichier de synchro de cette version."))
            return 2
        man = checked(man)
        if a.command == "sync":
            return sync(root, man, out)
        mods, os_mods, _std = tools(root)
        return report(mods.Tree(root), man, mods, os_mods, fuse=man.get("mode") == "fuse")
    except Exception as ex:   # (mods.Error is the person's to act on; anything else is said the same way)
        say(L(f"Stopped: {ex}", f"Arrêté : {ex}"))
        if a.command == "make":
            print("RESULT " + json.dumps({"ok": False, "error": str(ex)}), flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
