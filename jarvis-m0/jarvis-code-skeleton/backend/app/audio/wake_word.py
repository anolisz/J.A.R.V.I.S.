class WakeWordDetector:
    # Do not assume pretrained openWakeWord models understand Hungarian.
    # Validate false accepts/rejects; keep push-to-talk as a fallback.
    def load(self):
        # TODO(JARVIS): openWakeWord/custom model integration.
        raise NotImplementedError

    def process(self, frame: bytes) -> bool:
        raise NotImplementedError
