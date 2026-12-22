class PlannerError(Exception):
    """A problem to report to the API client, with its HTTP status."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status
