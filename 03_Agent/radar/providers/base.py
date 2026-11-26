from typing import Protocol


class ProviderError(ValueError):
    def __init__(self, code, *, stop=False):
        super().__init__(code)
        self.code = code
        self.stop = stop


class Provider(Protocol):
    def capture(self, request: dict) -> dict:
        """Return the normalized capture contract for a validated request."""
