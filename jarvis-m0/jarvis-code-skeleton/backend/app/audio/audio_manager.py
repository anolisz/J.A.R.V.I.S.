class AudioManager:
    async def start_capture(self):
        # TODO(JARVIS): microphone selection, bounded capture and lifecycle management.
        raise NotImplementedError

    async def stop_capture(self) -> bytes:
        raise NotImplementedError

    async def interrupt_playback(self):
        # TODO(JARVIS): stop current playback and cancel queued TTS immediately.
        raise NotImplementedError
