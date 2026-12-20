class SpeechToText:
    def __init__(self, model_size="small", device="auto"):
        self.model_size, self.device, self.model = model_size, device, None

    def load(self):
        # TODO(JARVIS): Faster-Whisper initialization and explicit CUDA/CPU compute type.
        raise NotImplementedError

    def transcribe(self, audio: bytes, language="hu") -> str:
        raise NotImplementedError
