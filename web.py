import datetime as dt, hashlib, logging, os, pathlib, re, secrets, time
import aiohttp, discord
from aiohttp import web

log = logging.getLogger("web")
ROOT = pathlib.Path(__file__).parent / "static"
TOGGLES = ["anti_link", "anti_word", "anti_dup", "anti_spam", "anti_raid", "anti_nuke"]
NUMBERS = {"timeout_seconds": (10, 2419200), "dup_limit": (2, 20), "dup_window": (5, 600),
           "spam_limit": (3, 30), "spam_window": (2, 60), "raid_limit": (3, 100),
           "raid_window": (5, 300), "nuke_limit": (2, 20), "nuke_window": (5, 300)}
IDS = ["log_channel", "welcome_channel", "staff_role", "ticket_category"]
LISTS = ["bad_words", "allowed_domains", "exempt_roles"]
FIELDS = {"content": 2000, "title": 256, "description": 4096, "color": 7, "image": 500, "thumbnail": 500,
          "footer": 2048, "button_label": 80, "button_url": 500, "reaction": 64}

def clean_tpl(d):
    t = {k: str(d.get(k, ""))[:n] for k, n in FIELDS.items()}
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", t["color"]): t["color"] = "#5865F2"
    return t

DEFAULT_PW = "admin123"

def err(msg, status=400):
    return web.json_response({"error": msg}, status=status)

async def start(bot, store, send_template, TicketOpen):
    a = store.data.setdefault("_auth", {})
    reset = pathlib.Path(__file__).parent / "reset_password.txt"
    if reset.exists():
        a.clear()
        reset.unlink()

    def hash_pw(pw, salt):
        return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()

    def set_pw(pw, default):
        a["salt"] = secrets.token_hex(16)
        a["hash"], a["default"] = hash_pw(pw, a["salt"]), default
        store.save()

    if "hash" not in a:
        set_pw(DEFAULT_PW, True)
    OPEN = ("/", "/login", "/api/login", "/api/logout", "/api/state", "/api/password")
    sessions, fails = set(), {}

    @web.middleware
    async def guard(req, handler):
        if req.path not in ("/login", "/api/login") and req.cookies.get("sid") not in sessions:
            if req.path.startswith("/api/"): return err("Not logged in", 401)
            raise web.HTTPFound("/login")
        if req.method != "GET" and req.headers.get("X-Requested-With") != "dash":
            return err("Bad request", 403)
        return await handler(req)

    async def login(req):
        ip = req.remote
        recent = [t for t in fails.get(ip, []) if time.time() - t < 300]
        if len(recent) >= 5: return err("Too many tries. Wait 5 minutes.", 429)
        try: given = str((await req.json()).get("password", ""))
        except ValueError: return err("Bad JSON")
        if not secrets.compare_digest(hash_pw(given, a["salt"]), a["hash"]):
            fails[ip] = recent + [time.time()]
            return err("Wrong password", 401)
        sid = secrets.token_urlsafe(32)
        sessions.add(sid)
        res = web.json_response({"ok": True})
        res.set_cookie("sid", sid, httponly=True, samesite="Strict", max_age=86400)
        return res

    NEED = ("send_messages", "embed_links", "manage_messages", "moderate_members", "manage_channels",
            "kick_members", "ban_members", "view_audit_log")

    def guild_info(g):
        try:
            p = g.me.guild_permissions
            missing = [n for n in NEED if not (p.administrator or getattr(p, n))]
        except AttributeError:
            missing = []
        return {"id": str(g.id), "name": g.name, "members": g.member_count or 0, "missing": missing}

    async def state(req):
        gs = bot.guilds
        return web.json_response({
            "ready": bot.is_ready(), "must_change": bool(a.get("default")), "privileged": bot.privileged, "name": str(bot.user), "latency": round(bot.latency * 1000) if bot.is_ready() else None,
            "uptime": int(time.time() - bot.started), "actions": bot.actions, "servers": len(gs),
            "members": sum(g.member_count or 0 for g in gs), "guilds": [guild_info(g) for g in gs]})

    def guild_of(req):
        g = bot.get_guild(int(req.match_info["gid"]))
        if not g: raise web.HTTPNotFound(text='{"error":"Unknown server"}', content_type="application/json")
        return g

    async def body(req):
        try:
            d = await req.json()
        except ValueError:
            raise web.HTTPBadRequest(text='{"error":"Bad JSON"}', content_type="application/json")
        if not isinstance(d, dict): raise web.HTTPBadRequest(text='{"error":"Bad JSON"}', content_type="application/json")
        return d

    async def guild_get(req):
        g = guild_of(req)
        cfg = {k: v for k, v in store.guild(g.id).items() if k != "warns"}
        return web.json_response({"name": g.name, "config": cfg,
            "channels": [{"id": str(c.id), "name": c.name} for c in g.text_channels],
            "categories": [{"id": str(c.id), "name": c.name} for c in g.categories],
            "roles": [{"id": str(r.id), "name": r.name} for r in g.roles if not r.is_default()]})

    async def settings(req):
        g, d = guild_of(req), await body(req)
        cfg = store.guild(g.id)
        for k in TOGGLES: cfg[k] = bool(d.get(k))
        for k, (lo, hi) in NUMBERS.items():
            v = d.get(k)
            if isinstance(v, int) and not isinstance(v, bool): cfg[k] = max(lo, min(hi, v))
        for k in IDS:
            v = str(d.get(k, "")).strip()
            cfg[k] = v if v.isdecimal() else ""
        for k in LISTS:
            v = d.get(k)
            if isinstance(v, list): cfg[k] = [str(x).strip().lower() for x in v if str(x).strip()]  # no item cap
        ll = d.get("link_lock")
        if isinstance(ll, list): cfg["link_lock"] = [str(x) for x in ll if str(x).isdecimal()]
        cfg["welcome_text"] = str(d.get("welcome_text", ""))[:1000]
        store.save()
        return web.json_response({"ok": True})

    async def template_save(req):
        g, d = guild_of(req), await body(req)
        name = re.sub(r"[^a-z0-9_-]", "", str(d.get("name", "")).lower())[:40]
        if not name: return err("Template name dao (a-z, 0-9, - _)")
        t = clean_tpl(d)
        store.guild(g.id)["templates"][name] = t
        store.save()
        return web.json_response({"ok": True, "name": name})

    async def template_delete(req):
        g = guild_of(req)
        if not store.guild(g.id)["templates"].pop(req.match_info["name"], None): return err("Not found", 404)
        store.save()
        return web.json_response({"ok": True})

    async def send(req):
        g, d = guild_of(req), await body(req)
        ch = g.get_channel(int(d["channel"])) if str(d.get("channel", "")).isdecimal() else None
        if not isinstance(ch, discord.TextChannel): return err("Channel select koro")
        try:
            if d.get("kind") == "ticket":
                await ch.send("Help / order er jonno ticket khulun.", view=TicketOpen())
            elif d.get("template") in store.guild(g.id)["templates"]:
                await send_template(ch, d["template"], bool(d.get("ping")))
            else:
                return err("Template select koro")
        except discord.HTTPException as ex:
            return err(f"Discord refused: {ex.text}", 502)
        bot.actions += 1
        return web.json_response({"ok": True})

    async def post(req):
        g, d = guild_of(req), await body(req)
        ch = g.get_channel(int(d["channel"])) if str(d.get("channel", "")).isdecimal() else None
        if not isinstance(ch, discord.TextChannel): return err("Channel select koro")
        t = clean_tpl(d)
        if not (t["title"] or t["description"] or t["content"]): return err("Kichu lekho")
        try:
            await send_template(ch, t, bool(d.get("ping")))
        except discord.HTTPException as ex:
            return err(f"Discord refused: {ex.text}", 502)
        bot.actions += 1
        return web.json_response({"ok": True})

    async def mod(req):
        g, d = guild_of(req), await body(req)
        act, none = d.get("action"), discord.AllowedMentions.none()
        ch = g.get_channel(int(d["channel"])) if str(d.get("channel", "")).isdecimal() else None
        try:
            if act in ("clear", "lock", "unlock", "slowmode", "say"):
                if not isinstance(ch, discord.TextChannel): return err("Channel select koro")
                if act == "clear":
                    gone = await ch.purge(limit=max(1, min(1000, int(d.get("amount") or 0))), check=lambda m: not m.pinned, reason="Dashboard")
                    msg = f"{len(gone)} message deleted"
                elif act == "slowmode":
                    await ch.edit(slowmode_delay=max(0, min(21600, int(d.get("seconds") or 0))))
                    msg = "Slowmode set"
                elif act == "say":
                    text = str(d.get("text", ""))[:2000]
                    if not text.strip(): return err("Text lekho")
                    await ch.send(text, allowed_mentions=none)
                    msg = "Sent"
                else:
                    ow = ch.overwrites_for(g.default_role)
                    ow.send_messages = False if act == "lock" else None
                    await ch.set_permissions(g.default_role, overwrite=ow)
                    msg = "Locked" if act == "lock" else "Unlocked"
            else:
                uid = str(d.get("user", "")).strip()
                if not uid.isdecimal(): return err("Numeric user ID dao")
                if act == "unban":
                    await g.unban(discord.Object(int(uid)), reason="Dashboard")
                    msg = "Unbanned"
                else:
                    m = g.get_member(int(uid)) or await g.fetch_member(int(uid))
                    if not m: return err("Member server e nai")
                    if m.id == g.owner_id or m.top_role >= g.me.top_role: return err("Bot er role oi member er upore rakho")
                    if act == "timeout":
                        await m.timeout(dt.timedelta(minutes=max(1, min(40320, int(d.get("minutes") or 10)))), reason="Dashboard")
                    elif act == "untimeout": await m.timeout(None, reason="Dashboard")
                    elif act == "kick": await m.kick(reason="Dashboard")
                    elif act == "ban": await m.ban(reason="Dashboard")
                    else: return err("Unknown action")
                    msg = f"{act} done: {m}"
        except (ValueError, TypeError):
            return err("Number thik dao")
        except discord.NotFound:
            return err("Not found", 404)
        except discord.HTTPException as ex:
            return err(f"Discord refused: {ex.text}", 502)
        bot.actions += 1
        await bot.report(g, f"🛠 dashboard: {act} ({msg})")
        return web.json_response({"ok": True, "msg": msg})

    async def password(req):
        d = await body(req)
        cur, new = str(d.get("current", "")), str(d.get("new", ""))
        if not secrets.compare_digest(hash_pw(cur, a["salt"]), a["hash"]): return err("Current password wrong", 403)
        if len(new) < 8 or new == DEFAULT_PW: return err("New password: min 8 characters, not the default")
        set_pw(new, False)
        sessions.intersection_update({req.cookies.get("sid")})
        return web.json_response({"ok": True})

    async def page(name):
        async def h(req): return web.FileResponse(ROOT / name)
        return h

    async def logout(req):
        sessions.discard(req.cookies.get("sid"))
        res = web.json_response({"ok": True})
        res.del_cookie("sid")
        return res

    app = web.Application(middlewares=[guard], client_max_size=50 * 1024 * 1024)  # room for very long word lists
    app.router.add_get("/", await page("index.html"))
    app.router.add_get("/login", await page("login.html"))
    app.router.add_post("/api/login", login)
    app.router.add_post("/api/logout", logout)
    app.router.add_get("/api/state", state)
    app.router.add_post("/api/password", password)
    app.router.add_get(r"/api/guild/{gid:\d+}", guild_get)
    app.router.add_post(r"/api/guild/{gid:\d+}/settings", settings)
    app.router.add_post(r"/api/guild/{gid:\d+}/template", template_save)
    app.router.add_delete(r"/api/guild/{gid:\d+}/template/{name}", template_delete)
    app.router.add_post(r"/api/guild/{gid:\d+}/send", send)
    app.router.add_post(r"/api/guild/{gid:\d+}/post", post)
    app.router.add_post(r"/api/guild/{gid:\d+}/mod", mod)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT") or os.getenv("SERVER_PORT") or 8080)
    await web.TCPSite(runner, "0.0.0.0", port).start()
    ip = "YOUR-SERVER-IP"
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s:
            async with s.get("https://api.ipify.org") as r:
                if r.status == 200: ip = (await r.text()).strip()
    except (aiohttp.ClientError, TimeoutError):
        log.warning("public IP lookup failed")
    log.info("Dashboard: http://%s:%d   (local: http://127.0.0.1:%d)", ip, port, port)
    if a["default"]:
        log.info("Dashboard login password: %s  (dashboard asks you to change it on first login)", DEFAULT_PW)
