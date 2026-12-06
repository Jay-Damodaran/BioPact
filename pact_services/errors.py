"""Errors shared by the pact_services submodules."""


class PactError(ValueError):
    """Something the user can fix or should know. The message is safe to show them
    and never contains health data."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code
