import copy, json, os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")

def _tpl(title, desc, color="#5865F2", **kw):
    base = dict(content="", title=title, description=desc, color=color, image="", thumbnail="",
                footer="", button_label="", button_url="", reaction="")
    base.update(kw)
    return base

DEFAULTS = {
    "anti_link": True, "anti_word": True, "anti_dup": True, "anti_spam": True,
    "anti_raid": True, "anti_nuke": True,
    "timeout_seconds": 60, "dup_limit": 3, "dup_window": 30, "spam_limit": 6, "spam_window": 5,
    "raid_limit": 8, "raid_window": 10, "nuke_limit": 3, "nuke_window": 30,
    "bad_words": ["fuck", "bitch", "madarchod", "bokachoda", "khanki", "মাদারচোদ", "বোকাচোদা", "খানকি"],
    "allowed_domains": ["discord.com", "youtube.com", "youtu.be"],
    "exempt_roles": [], "log_channel": "", "welcome_channel": "",
    "link_lock": [], "member_counter": "", "member_counter_format": "👥 Members: {count}",
    "welcome_text": "Welcome {user} to {server}!", "staff_role": "", "ticket_category": "",
    "warns": {},
    "templates": {
        "announcement": _tpl("📢 Announcement", "Write your news here.", content="New update",
                             button_label="Watch video", button_url="https://youtube.com", reaction="👍"),
        "download": _tpl("⏬ Download center", "**Product A** `v1.0`\n[Download](https://example.com)\n\n**How to install**\n[Click here](https://example.com)"),
        "price": _tpl("💳 Price list", "```\n- Item one\n- Item two\n```\n30 days: 0 BDT\nLifetime: 0 BDT\n\nOpen a ticket to order.", "#ED4245"),
        "notice": _tpl("⚠️ Must read", "> Important rule goes here.\n\n**Required setup**\n• Step one\n• Step two", "#FEE75C"),
    },
}

class Store:
    def __init__(self):
        self.data = {}
        if os.path.exists(PATH):
            with open(PATH, encoding="utf-8") as f:
                self.data = json.load(f)

    def guild(self, gid):
        g = self.data.setdefault(str(gid), {})
        for k, v in DEFAULTS.items():
            if k not in g:
                g[k] = copy.deepcopy(v)
        return g

    def save(self):
        with open(PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(PATH + ".tmp", PATH)
