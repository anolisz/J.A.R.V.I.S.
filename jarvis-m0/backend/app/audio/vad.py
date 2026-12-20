class VoiceActivityDetector:
    def load(self):
        # TODO(JARVIS): initialize Silero VAD and tune thresholds/hangover.
        raise NotImplementedError

    def is_speech(self, frame: bytes) -> bool:
        raise NotImplementedError
