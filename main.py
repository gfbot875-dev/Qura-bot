import importlib, subprocess, sys
if sys.version_info < (3, 9):
    raise SystemExit("Python 3.9+ lagbe (3.11 best). Hosting panel e Python version change koro.")
def _ensure(mod, pkg):
    try:
        __import__(mod)
        return
    except ImportError:
        pass
    print(f"[setup] installing {pkg} ...", flush=True)
    for extra in ([], ["--user"], ["--break-system-packages"]):
        if subprocess.call([sys.executable, "-m", "pip", "install", pkg, *extra]) == 0:
            break
    else:
        raise SystemExit("pip install failed. Install it by hand: pip install discord.py")
    importlib.invalidate_caches()

_ensure("discord", "discord.py>=2.4,<3")
import asyncio, datetime as dt, logging, os, time
import discord
from discord import app_commands
from filters import Window, bad_word, blocked_link, has_link
from store import Store
import cmds, web

log = logging.getLogger("bot")
store = Store()

def valid_url(u):
    return u.startswith(("https://", "http://"))

async def send_template(channel, name, ping=False):
    t = name if isinstance(name, dict) else store.guild(channel.guild.id)["templates"][name]
    try:
        color = discord.Color(int(t["color"].lstrip("#"), 16))
    except ValueError:
        color = discord.Color.blurple()
    e = discord.Embed(title=t["title"][:256] or None, description=t["description"][:4096] or None, color=color)
    if valid_url(t["image"]): e.set_image(url=t["image"])
    if valid_url(t["thumbnail"]): e.set_thumbnail(url=t["thumbnail"])
    if t["footer"]: e.set_footer(text=t["footer"][:2048])
    view = discord.utils.MISSING
    if t["button_label"] and valid_url(t["button_url"]):
        view = discord.ui.View(timeout=None)
        view.add_item(discord.ui.Button(label=t["button_label"][:80], url=t["button_url"]))
    content = (("@everyone\n" if ping else "") + t["content"])[:2000]
    msg = await channel.send(content or None, embed=e, view=view,
                             allowed_mentions=discord.AllowedMentions(everyone=ping, users=False, roles=False))
    if t["reaction"]:
        try:
            await msg.add_reaction(t["reaction"])
        except discord.HTTPException:
            log.warning("bad reaction emoji in template %s", name)

class TicketOpen(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.lock = asyncio.Lock()

    @discord.ui.button(label="Create ticket", emoji="🎫", custom_id="ticket:open")
    async def open(self, itx: discord.Interaction, _):
        await itx.response.defer(ephemeral=True)
        g, cfg = itx.guild, store.guild(itx.guild_id)
        async with self.lock:
            name = f"ticket-{itx.user.id}"
            ch = discord.utils.get(g.text_channels, name=name)
            if not ch:
                ow = {g.default_role: discord.PermissionOverwrite(view_channel=False),
                      itx.user: discord.PermissionOverwrite(view_channel=True, send_messages=True),
                      g.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)}
                staff = g.get_role(int(cfg["staff_role"] or 0))
                if staff:
                    ow[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
                cat = g.get_channel(int(cfg["ticket_category"] or 0))
                try:
                    ch = await g.create_text_channel(name, overwrites=ow,
                        category=cat if isinstance(cat, discord.CategoryChannel) else None)
                    await ch.send(f"{itx.user.mention} apnar problem likhun.", view=TicketClose())
                except discord.HTTPException as ex:
                    return await itx.followup.send(f"Ticket failed: {ex.text}", ephemeral=True)
        await itx.followup.send(ch.mention, ephemeral=True)

class TicketClose(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close ticket", style=discord.ButtonStyle.danger, custom_id="ticket:close")
    async def close(self, itx: discord.Interaction, _):
        if itx.channel.name.startswith("ticket-"):
            await itx.response.send_message("Closing...")
            await itx.channel.delete()

class Bot(discord.Client):
    def __init__(self, privileged=True):
        intents = discord.Intents.default()
        if privileged:
            intents.message_content = intents.members = True
        super().__init__(intents=intents)
        self.privileged, self.web_started = privileged, False
        self.tree = app_commands.CommandTree(self)
        self.spam, self.dup, self.raid, self.nuke = Window(), Window(), Window(), Window()
        self.synced = False
        self.counter_started = False
        self.started, self.actions = time.time(), 0

    async def setup_hook(self):
        self.add_view(TicketOpen())
        self.add_view(TicketClose())

    async def sync_guild(self, guild):
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)

    async def on_ready(self):
        if not self.synced:
            self.synced = True
            for guild in self.guilds:
                try:
                    await self.sync_guild(guild)
                except discord.HTTPException as ex:
                    log.error("Slash sync failed in %s: %s (re-invite with the link below)", guild.name, ex.text)
        if not self.counter_started:
            self.counter_started = True
            asyncio.create_task(self.counter_loop())
        if not self.web_started:
            self.web_started = True
            try:
                await web.start(self, store, send_template, TicketOpen)
            except Exception:
                log.exception("Dashboard failed to start (port busy?). Bot continues without it.")
        if not self.privileged:
            log.warning("Bot is online WITHOUT privileged intents: anti-link/word/duplicate/spam and welcome are OFF. "
                        "Enable Server Members + Message Content intents (Developer Portal > Bot) and restart.")
        perms = discord.Permissions(view_channel=True, send_messages=True, embed_links=True, add_reactions=True,
            read_message_history=True, manage_messages=True, manage_channels=True, manage_roles=True,
            moderate_members=True, kick_members=True, ban_members=True, view_audit_log=True,
            mention_everyone=True, manage_nicknames=True)
        log.info("ONLINE as %s in %d servers", self.user, len(self.guilds))
        log.info("Invite: %s", discord.utils.oauth_url(self.user.id, permissions=perms, scopes=("bot", "applications.commands")))

    async def on_guild_join(self, guild):
        await self.sync_guild(guild)

    async def report(self, guild, text):
        ch = guild.get_channel(int(store.guild(guild.id)["log_channel"] or 0))
        if ch:
            try:
                await ch.send(text[:2000], allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                log.warning("cannot write log channel")

    async def punish(self, member, seconds, reason):
        try:
            await member.timeout(dt.timedelta(seconds=seconds), reason=reason)
            self.actions += 1
            await self.report(member.guild, f"⛔ {member} ({member.id}): {reason}, timeout {seconds}s")
        except discord.HTTPException as ex:
            await self.report(member.guild, f"⚠️ timeout failed for {member}: {ex.text} (check role order)")

    async def counter_loop(self):
        """Keeps every 'member counter' channel name up to date (Discord limits renames, so every 10 min)."""
        await self.wait_until_ready()
        while not self.is_closed():
            for g in self.guilds:
                cfg = store.guild(g.id)
                ch = g.get_channel(int(cfg["member_counter"] or 0))
                if ch is None:
                    continue
                name = cfg["member_counter_format"].replace("{count}", str(g.member_count or 0))[:100]
                if ch.name != name:
                    try:
                        await ch.edit(name=name, reason="member counter")
                    except discord.HTTPException as ex:
                        log.warning("member counter rename failed in %s: %s", g.name, ex.text)
            await asyncio.sleep(600)

    async def moderate(self, m: discord.Message, edited=False):
        if not m.guild or m.author.bot or not isinstance(m.author, discord.Member):
            return
        cfg = store.guild(m.guild.id)
        # Only the server owner, Administrators and configured exempt roles skip protection.
        # (Manage Messages alone no longer exempts: add a staff role to exempt_roles instead.)
        if m.author.id == m.guild.owner_id or m.author.guild_permissions.administrator or \
           any(str(r.id) in cfg["exempt_roles"] for r in m.author.roles):
            return
        # Without Message Content intent the text is unreadable; text checks then simply find nothing,
        # but link-lock still works on attachments/stickers, which Discord always sends.
        content = m.content if self.privileged else ""
        key, now, reason, doomed = (m.guild.id, m.author.id), time.monotonic(), None, [m]
        if str(m.channel.id) in cfg["link_lock"] and (has_link(content) or m.attachments or m.stickers):
            reason = "link/file in locked channel"
        elif cfg["anti_link"] and blocked_link(content, cfg["allowed_domains"]):
            reason = "link"
        elif cfg["anti_word"] and bad_word(content, cfg["bad_words"]):
            reason = "bad word"
        elif not edited:
            if cfg["anti_dup"]:
                sig = (" ".join(content.lower().split()), tuple((a.filename, a.size) for a in m.attachments),
                       tuple(s.id for s in m.stickers))
                same = self.dup.add((*key, sig), now, cfg["dup_window"], m)
                if len(same) >= cfg["dup_limit"]:
                    reason, doomed = "duplicate message", same
                    self.dup.clear((*key, sig))
            if not reason and cfg["anti_spam"]:
                recent = self.spam.add(key, now, cfg["spam_window"], m)
                if len(recent) >= cfg["spam_limit"]:
                    reason, doomed = "spam", recent
                    self.spam.clear(key)
        if reason:
            for msg in doomed:
                try:
                    await msg.delete()
                except discord.HTTPException:
                    pass
            await self.punish(m.author, cfg["timeout_seconds"], reason)

    async def on_message(self, m):
        await self.moderate(m)

    async def on_message_edit(self, before, after):
        if before.content != after.content:
            await self.moderate(after, edited=True)

    async def on_member_join(self, member):
        cfg = store.guild(member.guild.id)
        if cfg["anti_raid"] and not member.bot:
            joined = self.raid.add(member.guild.id, time.monotonic(), cfg["raid_window"], member)
            if len(joined) >= cfg["raid_limit"]:
                for x in (joined if len(joined) == cfg["raid_limit"] else [member]):
                    await self.punish(x, 600, "join raid")
        ch = member.guild.get_channel(int(cfg["welcome_channel"] or 0))
        if ch and cfg["welcome_text"]:
            await ch.send(cfg["welcome_text"].replace("{user}", member.mention).replace("{server}", member.guild.name)[:2000])

    async def on_audit_log_entry_create(self, entry):
        A = discord.AuditLogAction
        cfg = store.guild(entry.guild.id)
        if not cfg["anti_nuke"] or entry.action not in (A.channel_delete, A.role_delete, A.ban, A.kick):
            return
        if entry.user_id in (self.user.id, entry.guild.owner_id):
            return
        key = (entry.guild.id, entry.user_id)
        if len(self.nuke.add(key, time.monotonic(), cfg["nuke_window"])) < cfg["nuke_limit"]:
            return
        self.nuke.clear(key)
        actor = entry.guild.get_member(entry.user_id)
        if actor:
            roles = [r for r in actor.roles if r.is_assignable()]
            try:
                await actor.remove_roles(*roles, reason="anti-nuke")
                await self.report(entry.guild, f"🚨 anti-nuke: removed {len(roles)} roles from {actor}")
            except discord.HTTPException as ex:
                await self.report(entry.guild, f"🚨 anti-nuke FAILED for {actor}: {ex.text}")

bot = None

def make_bot(privileged):
    b = Bot(privileged)
    cmds.register(b, store, send_template, TicketOpen)
    return b

def main():
    discord.utils.setup_logging()
    logging.getLogger().addHandler(logging.FileHandler(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot.log"), encoding="utf-8"))
    print("[1/2] Python", sys.version.split()[0], "- packages OK", flush=True)
    token = (os.getenv("DISCORD_TOKEN") or TOKEN).strip().strip("\"'")
    if token.startswith("PASTE") or token.count(".") != 2:
        raise SystemExit("Token nai: main.py er ekdom niche TOKEN = \"...\" e bot token boshao (ba .env e DISCORD_TOKEN)")
    print("[2/2] Connecting to Discord, wait ~10 sec ...", flush=True)
    import aiohttp
    global bot
    privileged = True
    while True:
        bot = make_bot(privileged)
        try:
            bot.run(token, log_handler=None)
            return
        except discord.LoginFailure:
            raise SystemExit("Discord rejected the token. Reset it in the Developer Portal and paste the new one")
        except discord.PrivilegedIntentsRequired:
            if not privileged:
                raise SystemExit("Discord refused the connection even without privileged intents.")
            print("[!] Privileged intents are OFF in the Developer Portal. Starting in limited mode "
                  "(protection filters disabled, everything else works)...", flush=True)
            privileged = False
        except (OSError, asyncio.TimeoutError, aiohttp.ClientError, discord.HTTPException) as ex:
            # Network/DNS/Discord hiccup at startup: retry instead of dying, so the bot comes online by itself.
            print(f"[!] Could not reach Discord ({ex}). Retrying in 20 sec...", flush=True)
            time.sleep(20)

# ============ BOT TOKEN: paste it between the quotes ============
TOKEN = "PASTE_YOUR_BOT_TOKEN_HERE"

if __name__ == "__main__":
    main()
