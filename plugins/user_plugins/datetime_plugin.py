from datetime import datetime

from plugins.base import Plugin


class DateTimePlugin(Plugin):
    name = "date-time"
    priority = 10

    def can_handle(self, query, context=None):
        lowered = query.casefold()
        if any(phrase in lowered for phrase in ("what time", "current time", "what date", "today's date")):
            return 1.0
        return 0.0

    def run(self, query, context=None):
        lowered = query.casefold()
        now = datetime.now().astimezone()
        if "date" in lowered or "today" in lowered:
            return now.strftime("Today is %A, %B %d, %Y.")
        return now.strftime("The current local time is %I:%M %p.")
