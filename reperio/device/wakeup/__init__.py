"""Wake-up methods: each only says "check now" by calling the function
it was given (docs/architecture.md, "Modules")."""


class CheckFailed(Exception):
    """What a check raises when it could not be done now and should be
    tried again later. `retry_after` is the shortest wait in seconds the
    cause asks for, 0 when it has none."""

    def __init__(self, retry_after=0):
        super().__init__()
        self.retry_after = retry_after
