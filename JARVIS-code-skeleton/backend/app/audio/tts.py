class TextToSpeech:
    async def synthesize(self, text: str) -> bytes:
        # TODO(JARVIS): local Piper synthesis, chunking and audio format handling.
        raise NotImplementedError

    async def stop(self):
        # TODO(JARVIS): cancel active synthesis/playback.
        return None
