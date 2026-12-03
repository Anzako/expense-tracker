class NotFound(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidData(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ConflictingExpensePeriods(InvalidData):
    pass


class Conflict(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class Forbidden(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class UnbalancedBalances(Exception):
    """Stored group totals cannot be settled because they do not sum to zero."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)
