"""Errors raised by the chat path. Each maps to one HTTP status and a stable machine code."""


class ChatError(Exception):
    status_code = 500
    code = "chat_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class MessageTooLongError(ChatError):
    status_code = 413
    code = "message_too_long"


class ConversationBusyError(ChatError):
    status_code = 409
    code = "conversation_busy"


class LLMError(ChatError):
    status_code = 502
    code = "llm_error"


class LLMUnavailableError(LLMError):
    status_code = 503
    code = "llm_unavailable"


class ModelNotInstalledError(LLMError):
    status_code = 503
    code = "model_not_installed"


class LLMTimeoutError(LLMError):
    status_code = 504
    code = "llm_timeout"


class LLMResponseError(LLMError):
    status_code = 502
    code = "llm_bad_response"


class LLMRepetitionError(LLMError):
    status_code = 502
    code = "llm_repetition"
