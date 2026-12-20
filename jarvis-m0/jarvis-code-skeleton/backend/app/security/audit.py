import logging


class AuditLogger:
    def __init__(self):
        self.logger = logging.getLogger("jarvis.audit")

    async def record(self, event: str, metadata: dict):
        # TODO(JARVIS): persist sanitized structured events in SQLite.
        self.logger.info("%s %s", event, metadata)
