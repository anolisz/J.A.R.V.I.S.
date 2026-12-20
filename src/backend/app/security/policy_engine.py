from app.models.tools import PermissionLevel

class PolicyEngine:
    def evaluate(self, tool):
        # Trusted application policy only; never model-controlled.
        # TODO(JARVIS): implement user-configurable policy and deny-by-default overrides.
        return tool.permission
