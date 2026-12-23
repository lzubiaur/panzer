"""The one error type of this project."""


class UserError(Exception):
    """A problem the user can fix. The message says what went wrong and what to do.

    subtitles.py catches it and prints the message without a Python traceback.
    """
