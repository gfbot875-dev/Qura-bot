# Discord bot + web dashboard

## Discord setup
1. discord.com/developers/applications: New Application, Bot, copy token.
2. Bot page: enable **Server Members Intent** and **Message Content Intent**.
3. OAuth2 URL Generator: scopes `bot`, `applications.commands`; permissions: View Channels, Send Messages, Embed Links, Add Reactions, Read Message History, Manage Messages, Manage Channels, Manage Roles, Moderate Members, View Audit Log, Mention Everyone.
4. Drag the bot role above member roles.

## Run
Python 3.9+ (3.11 best). Paste the token at the very end of `main.py` (`TOKEN = "..."`), then run `python main.py`. Missing packages install automatically.
Console prints `ONLINE`, the invite link and the dashboard URL. Dashboard login: password `admin123` on first run, the dashboard forces you to change it (Account tab).
Forgot the password? Create an empty file `reset_password.txt` next to main.py and restart: password goes back to `admin123`.
Errors are also saved in `bot.log`.

## Commands
`/send template channel ping_everyone`, `/ticketpanel`

## Bot online na hole
Read the console or `bot.log`. Common: token not pasted/wrong, Members + Message Content intents off (Developer Portal > Bot), dashboard port busy (bot still runs), commands missing (re-invite with the printed link).

## Hosting panel (e.g. Wisbyte)
Startup file: `main.py`. Put the token at the very end of `main.py` (`TOKEN = "..."`), keep `requirements.txt`, and use the panel's port (the bot reads `SERVER_PORT`/`PORT`). Do not share main.py after pasting the token.
