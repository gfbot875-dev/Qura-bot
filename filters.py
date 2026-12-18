import re
from collections import defaultdict, deque

LINK = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]]+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|xyz|gg|io|me|co|ru|info|app|dev|link|shop|site|online|top|ly)\b(?:/[^\s<>()]*)?", re.I)

def has_link(text):
    return LINK.search(text) is not None

def blocked_link(text, allowed):
    for m in LINK.finditer(text):
        url = re.sub(r"^https?://", "", m.group(0), flags=re.I)
        host = re.split(r"[/?#]", url)[0].split("@")[-1].split(":")[0].lower().rstrip(".")
        host = host[4:] if host.startswith("www.") else host
        if host == "discord.gg" or url.lower().startswith("discord.com/invite"):
            return True
        if not any(host == d or host.endswith("." + d) for d in allowed):
            return True
    return False

def bad_word(text, words):
    low = text.lower().replace("\u200b", "")
    # \w does not cover Bengali vowel signs, so non-ASCII words use substring match
    return any(
        re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low) if w.isascii() else w in low
        for w in (x.strip().lower() for x in words) if w)

class Window:
    def __init__(self):
        self.hits = defaultdict(deque)

    def add(self, key, now, window, item=None):
        q = self.hits[key]
        q.append((now, item))
        while q and now - q[0][0] > window:
            q.popleft()
        return [i for _, i in q]

    def clear(self, key):
        self.hits.pop(key, None)
