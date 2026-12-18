import datetime as dt
import discord
from discord import app_commands as ac

def register(bot, store, send_template, TicketOpen):
    tree = bot.tree

    def cmd(desc, **perm):
        def deco(f):
            f = ac.guild_only()(f)
            if perm:
                f = ac.checks.has_permissions(**perm)(ac.default_permissions(**perm)(f))
            return tree.command(description=desc)(f)
        return deco

    def deny(itx, m):
        g = itx.guild
        if m.id == itx.user.id: return "Nijeke na."
        if m.id == g.owner_id: return "Server owner ke na."
        if m.top_role >= g.me.top_role: return "Bot er role oi member er upore rakho."
        if itx.user.id != g.owner_id and m.top_role >= itx.user.top_role: return "Tomar role oi member er upore na."

    async def done(itx, text, log=None):
        bot.actions += 1
        await itx.response.send_message(text, ephemeral=True)
        if log: await bot.report(itx.guild, f"🛠 {itx.user}: {log}")

    @tree.error
    async def on_err(itx: discord.Interaction, e):
        e = getattr(e, "original", e)
        msg = "Tomar permission nai." if isinstance(e, ac.MissingPermissions) else \
              "Discord permission/role order problem." if isinstance(e, discord.Forbidden) else f"Error: {e}"
        send = itx.followup.send if itx.response.is_done() else itx.response.send_message
        await send(msg, ephemeral=True)

    @cmd("Bot latency")
    async def ping(itx: discord.Interaction):
        await itx.response.send_message(f"🏓 {round(bot.latency * 1000)} ms", ephemeral=True)

    @cmd("Info about a member")
    async def userinfo(itx: discord.Interaction, member: discord.Member = None):
        m = member or itx.user
        e = discord.Embed(title=str(m), color=m.color)
        e.set_thumbnail(url=m.display_avatar.url)
        e.add_field(name="ID", value=m.id)
        e.add_field(name="Joined", value=discord.utils.format_dt(m.joined_at, "R") if m.joined_at else "?")
        e.add_field(name="Created", value=discord.utils.format_dt(m.created_at, "R"))
        e.add_field(name="Warns", value=len(store.guild(itx.guild_id)["warns"].get(str(m.id), [])))
        await itx.response.send_message(embed=e, ephemeral=True)

    @cmd("Info about this server")
    async def serverinfo(itx: discord.Interaction):
        g = itx.guild
        e = discord.Embed(title=g.name, description=f"Owner: <@{g.owner_id}>")
        e.add_field(name="Members", value=g.member_count)
        e.add_field(name="Channels", value=len(g.channels))
        e.add_field(name="Roles", value=len(g.roles))
        if g.icon: e.set_thumbnail(url=g.icon.url)
        await itx.response.send_message(embed=e, ephemeral=True)

    @cmd("Show an avatar")
    async def avatar(itx: discord.Interaction, member: discord.Member = None):
        await itx.response.send_message((member or itx.user).display_avatar.url, ephemeral=True)

    @cmd("Delete messages (scans the last N messages)", manage_messages=True)
    @ac.describe(amount="How many recent messages to scan", user="Only this user", contains="Only messages containing this text",
                 only_bots="Only bot messages", only_links="Only messages with links/attachments")
    async def clear(itx: discord.Interaction, amount: ac.Range[int, 1, 1000], user: discord.Member = None,
                    contains: str = None, only_bots: bool = False, only_links: bool = False):
        await itx.response.defer(ephemeral=True)
        def check(m):
            return (not m.pinned and (not user or m.author.id == user.id) and (not only_bots or m.author.bot)
                    and (not contains or contains.lower() in m.content.lower())
                    and (not only_links or "http" in m.content.lower() or m.attachments))
        gone = await itx.channel.purge(limit=amount, check=check, reason=f"/clear by {itx.user}")
        bot.actions += 1
        await itx.followup.send(f"🧹 {len(gone)} message deleted", ephemeral=True)
        await bot.report(itx.guild, f"🧹 {itx.user} cleared {len(gone)} in <#{itx.channel_id}>")

    @cmd("Kick a member", kick_members=True)
    async def kick(itx: discord.Interaction, member: discord.Member, reason: str = "No reason"):
        if (d := deny(itx, member)): return await itx.response.send_message(d, ephemeral=True)
        await member.kick(reason=f"{itx.user}: {reason}")
        await done(itx, f"Kicked {member}", f"kick {member} ({reason})")

    @cmd("Ban a member", ban_members=True)
    async def ban(itx: discord.Interaction, member: discord.Member, reason: str = "No reason",
                  delete_days: ac.Range[int, 0, 7] = 0):
        if (d := deny(itx, member)): return await itx.response.send_message(d, ephemeral=True)
        await member.ban(reason=f"{itx.user}: {reason}", delete_message_seconds=delete_days * 86400)
        await done(itx, f"Banned {member}", f"ban {member} ({reason})")

    @cmd("Unban by user ID", ban_members=True)
    async def unban(itx: discord.Interaction, user_id: str):
        if not user_id.isdecimal(): return await itx.response.send_message("Numeric user ID dao.", ephemeral=True)
        try:
            await itx.guild.unban(discord.Object(int(user_id)), reason=str(itx.user))
        except discord.NotFound:
            return await itx.response.send_message("Oi ID banned na.", ephemeral=True)
        await done(itx, "Unbanned", f"unban {user_id}")

    @cmd("Timeout a member", moderate_members=True)
    async def timeout(itx: discord.Interaction, member: discord.Member, minutes: ac.Range[int, 1, 40320], reason: str = "No reason"):
        if (d := deny(itx, member)): return await itx.response.send_message(d, ephemeral=True)
        await member.timeout(dt.timedelta(minutes=minutes), reason=f"{itx.user}: {reason}")
        await done(itx, f"{member} timed out {minutes} min", f"timeout {member} {minutes}m ({reason})")

    @cmd("Remove a timeout", moderate_members=True)
    async def untimeout(itx: discord.Interaction, member: discord.Member):
        await member.timeout(None, reason=str(itx.user))
        await done(itx, f"{member} timeout removed", f"untimeout {member}")

    @cmd("Warn a member", moderate_members=True)
    async def warn(itx: discord.Interaction, member: discord.Member, reason: str):
        if (d := deny(itx, member)): return await itx.response.send_message(d, ephemeral=True)
        w = store.guild(itx.guild_id)["warns"].setdefault(str(member.id), [])
        w.append({"reason": reason[:200], "by": str(itx.user), "at": int(dt.datetime.now().timestamp())})
        store.save()
        await done(itx, f"{member} warned ({len(w)} total)", f"warn {member} ({reason})")

    @cmd("List warnings", moderate_members=True)
    async def warns(itx: discord.Interaction, member: discord.Member):
        w = store.guild(itx.guild_id)["warns"].get(str(member.id), [])
        text = "\n".join(f"{i}. {x['reason']} (<t:{x['at']}:R> by {x['by']})" for i, x in enumerate(w, 1)) or "No warns."
        await itx.response.send_message(text[:1900], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @cmd("Clear a member's warnings", moderate_members=True)
    async def clearwarns(itx: discord.Interaction, member: discord.Member):
        store.guild(itx.guild_id)["warns"].pop(str(member.id), None)
        store.save()
        await done(itx, "Warns cleared", f"clearwarns {member}")

    @cmd("Set slowmode (0 = off)", manage_channels=True)
    async def slowmode(itx: discord.Interaction, seconds: ac.Range[int, 0, 21600], channel: discord.TextChannel = None):
        await (channel or itx.channel).edit(slowmode_delay=seconds)
        await done(itx, f"Slowmode {seconds}s")

    async def set_lock(itx, channel, locked):
        ch = channel or itx.channel
        ow = ch.overwrites_for(itx.guild.default_role)
        ow.send_messages = False if locked else None
        await ch.set_permissions(itx.guild.default_role, overwrite=ow)
        await done(itx, f"{'🔒 Locked' if locked else '🔓 Unlocked'} {ch.mention}", f"{'lock' if locked else 'unlock'} {ch.mention}")

    @cmd("Lock a channel", manage_channels=True)
    async def lock(itx: discord.Interaction, channel: discord.TextChannel = None):
        await set_lock(itx, channel, True)

    @cmd("Unlock a channel", manage_channels=True)
    async def unlock(itx: discord.Interaction, channel: discord.TextChannel = None):
        await set_lock(itx, channel, False)

    @cmd("Change a nickname", manage_nicknames=True)
    async def nick(itx: discord.Interaction, member: discord.Member, nickname: str = None):
        if (d := deny(itx, member)): return await itx.response.send_message(d, ephemeral=True)
        await member.edit(nick=nickname)
        await done(itx, "Nickname updated")

    @cmd("Add or remove a role", manage_roles=True)
    @ac.choices(action=[ac.Choice(name="add", value="add"), ac.Choice(name="remove", value="remove")])
    async def role(itx: discord.Interaction, member: discord.Member, role: discord.Role, action: str):
        if role >= itx.guild.me.top_role or (itx.user.id != itx.guild.owner_id and role >= itx.user.top_role) or role.is_default():
            return await itx.response.send_message("Oi role dewa/neya jabe na (hierarchy).", ephemeral=True)
        await (member.add_roles if action == "add" else member.remove_roles)(role, reason=str(itx.user))
        await done(itx, f"{action} {role.name} -> {member}", f"role {action} {role.name} {member}")

    @cmd("Send a plain message as the bot", manage_messages=True)
    async def say(itx: discord.Interaction, text: str, channel: discord.TextChannel = None):
        await (channel or itx.channel).send(text[:2000], allowed_mentions=discord.AllowedMentions.none())
        await done(itx, "Sent")

    @cmd("Send a quick announcement embed", manage_guild=True)
    async def announce(itx: discord.Interaction, title: str, text: str, channel: discord.TextChannel = None,
                       color: str = "#5865F2", ping_everyone: bool = False):
        try:
            c = discord.Color(int(color.lstrip("#"), 16))
        except ValueError:
            return await itx.response.send_message("Color hex dao, jemon #F5C518", ephemeral=True)
        await (channel or itx.channel).send("@everyone" if ping_everyone else None,
            embed=discord.Embed(title=title[:256], description=text.replace("\\n", "\n")[:4096], color=c),
            allowed_mentions=discord.AllowedMentions(everyone=ping_everyone))
        await done(itx, "Sent")

    @cmd("Send a saved template", manage_guild=True)
    async def send(itx: discord.Interaction, template: str, channel: discord.TextChannel, ping_everyone: bool = False):
        if template not in store.guild(itx.guild_id)["templates"]:
            return await itx.response.send_message("Template nai.", ephemeral=True)
        await itx.response.defer(ephemeral=True)
        try:
            await send_template(channel, template, ping_everyone)
        except discord.HTTPException as ex:
            return await itx.followup.send(f"Failed: {ex.text}", ephemeral=True)
        await itx.followup.send("Sent", ephemeral=True)

    @send.autocomplete("template")
    async def names(itx: discord.Interaction, cur: str):
        return [ac.Choice(name=n, value=n) for n in store.guild(itx.guild_id)["templates"] if cur.lower() in n][:25]

    @cmd("Post the ticket button here", manage_guild=True)
    async def ticketpanel(itx: discord.Interaction):
        await itx.channel.send("Help / order er jonno ticket khulun.", view=TicketOpen())
        await itx.response.send_message("Done", ephemeral=True)

    @cmd("Lock or unlock link posting in a channel", manage_channels=True)
    @ac.describe(channel="Channel to lock", enabled="True = block links here, False = allow again")
    async def linklock(itx: discord.Interaction, channel: discord.TextChannel, enabled: bool):
        cfg = store.guild(itx.guild_id)
        locked = [x for x in cfg["link_lock"] if x != str(channel.id)]
        if enabled:
            locked.append(str(channel.id))
        cfg["link_lock"] = locked
        store.save()
        await done(itx, f"{'🔒 Link lock ON' if enabled else '🔓 Link lock OFF'} for {channel.mention}",
                   f"linklock {channel.mention} {enabled}")

    @cmd("Show a live member count in a channel name (leave channel empty to turn off)", manage_channels=True)
    @ac.describe(channel="Voice or text channel whose name shows the count", label="Name format, {count} is replaced")
    async def membercounter(itx: discord.Interaction, channel: discord.abc.GuildChannel = None,
                            label: ac.Range[str, 1, 80] = "👥 Members: {count}"):
        cfg = store.guild(itx.guild_id)
        if channel is None:
            cfg["member_counter"], cfg["member_counter_format"] = "", label
            store.save()
            return await done(itx, "Member counter OFF", "membercounter off")
        if not isinstance(channel, (discord.VoiceChannel, discord.TextChannel)):
            return await itx.response.send_message("Voice ba text channel dao.", ephemeral=True)
        cfg["member_counter"], cfg["member_counter_format"] = str(channel.id), label
        store.save()
        await done(itx, f"Member counter set on {channel.mention} (updates every ~10 min)",
                   f"membercounter {channel.mention}")

    @cmd("Add or remove a banned word (per server)", manage_guild=True)
    @ac.describe(word="The word or phrase to add/remove (any language)")
    @ac.choices(action=[ac.Choice(name="add", value="add"), ac.Choice(name="remove", value="remove")])
    async def badword(itx: discord.Interaction, action: str, word: ac.Range[str, 1, 60]):
        cfg = store.guild(itx.guild_id)
        w = word.strip().lower()
        words = [x for x in cfg["bad_words"] if x != w]
        if action == "add":
            words.append(w)
        cfg["bad_words"] = words
        store.save()
        await done(itx, f"Word {action}ed: {w} (total {len(words)})", f"badword {action} {w}")

    @cmd("Check whether protection can actually work on this server", manage_guild=True)
    async def protectcheck(itx: discord.Interaction):
        g, cfg, me = itx.guild, store.guild(itx.guild_id), itx.guild.me
        p = me.guild_permissions
        lines = [
            f"Message Content intent: {'OK' if bot.privileged else 'OFF -> text filters disabled (enable it in Developer Portal > Bot, restart)'}",
            f"Moderate Members (timeout): {'OK' if p.moderate_members or p.administrator else 'MISSING'}",
            f"Manage Messages (delete): {'OK' if p.manage_messages or p.administrator else 'MISSING'}",
            f"Bot role above members: {'check manually: bot role must be above the roles you want timed out'}",
            f"Link-locked channels: {len(cfg['link_lock'])}",
            f"Exempt roles: {len(cfg['exempt_roles'])} (owner + Administrators always exempt)",
            f"Anti-link {'ON' if cfg['anti_link'] else 'OFF'}, anti-word {'ON' if cfg['anti_word'] else 'OFF'}, "
            f"bad words {len(cfg['bad_words'])}, timeout {cfg['timeout_seconds']}s",
        ]
        await itx.response.send_message("\n".join(lines), ephemeral=True)
