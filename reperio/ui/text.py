"""Small text helpers of the pages: markup escaping and times in words
("just now", "5 minutes ago"). No widgets."""
import time

from gi.repository import GLib


def escape(text):
    return GLib.markup_escape_text(text)


def ago(seconds, now=None):
    """When `seconds` (unix time) was, to follow "Last contact": "just
    now", "5 minutes ago", "at 14:03" today, else "on 16 Dec"."""
    now = time.time() if now is None else now
    delta = max(0, int(now - seconds))
    if delta < 60:
        return "just now"
    if delta < 3600:
        minutes = delta // 60
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    then, today = time.localtime(seconds), time.localtime(now)
    if then[:3] == today[:3]:
        return time.strftime("at %H:%M", then)
    return time.strftime("on %-d %b", then)


def when(seconds, now=None):
    """A time as a row subtitle: "Just now", "5 minutes ago", "Today,
    14:03" or "16 Dec, 14:03"."""
    now = time.time() if now is None else now
    delta = max(0, int(now - seconds))
    if delta < 3600:
        text = ago(seconds, now)
        return text[:1].upper() + text[1:]
    then, today = time.localtime(seconds), time.localtime(now)
    if then[:3] == today[:3]:
        return time.strftime("Today, %H:%M", then)
    return time.strftime("%-d %b, %H:%M", then)
