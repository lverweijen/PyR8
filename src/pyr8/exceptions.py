from __future__ import annotations


class Pyr8Error(Exception):
    """Base class for all pyr8 exceptions."""


class ChannelError(Pyr8Error):
    """Base class for channel errors."""


class ChannelClosedError(ChannelError):
    """Raised when attempting to use a closed channel."""


class ChannelProtocolError(ChannelError):
    """Raised when receiving an invalid protocol message."""


class InterpreterError(Pyr8Error):
    """Raised when the interpreter reports an error."""


class InterpreterNotFoundError(InterpreterError):
    """Raised when pyr8 is unable to locate the interpreter."""
