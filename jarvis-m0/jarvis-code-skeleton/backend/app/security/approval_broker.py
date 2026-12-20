class ApprovalBroker:
    def __init__(self, timeout_seconds: int = 30):
        self.timeout_seconds = timeout_seconds

    async def request(self, call, session_id: str) -> bool:
        # TODO(JARVIS): create expiring one-shot request, emit UI event, await UI resolution.
        # Fail closed until approval workflow exists.
        return False
