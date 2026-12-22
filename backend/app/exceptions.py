class AppError(Exception):
    status_code = 500


class InputFileNotFoundError(AppError):
    status_code = 404


class ResultsNotFoundError(AppError):
    status_code = 404


class RunInProgressError(AppError):
    status_code = 409


class InvalidDatasetError(AppError):
    """The input exists but cannot be processed (bad format, empty, corrupt, missing columns)."""

    status_code = 422


class LLMFatalError(AppError):
    """Retrying other items won't help: bad key, unknown model, rate limit or network still failing."""

    status_code = 502


class LLMResponseError(AppError):
    """This particular request failed or returned unusable output; a smaller batch may work."""

    status_code = 502
