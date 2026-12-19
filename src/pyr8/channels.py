import json
import logging
import subprocess
import sys

from pyr8.exceptions import ChannelClosedError, ChannelProtocolError

_logging = logging.getLogger(__name__)


class JsonChannel:
    """Communicate messages through LJSON over stdin/stdout of a subprocess."""
    _remote: subprocess.Popen[str] | None

    def __init__(self, /, args, *, stdout=None, stderr=None):
        self._remote = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            text=True,
            bufsize=1
        )
        self._prefix = "<pyr8>"
        self._decoder = json.JSONDecoder()
        if stdout is None:
            self._stdout = sys.stdout

    def write(self, /, msg):
        """Send a message to interpreter (as json)."""
        if self._remote is None:
            raise ChannelClosedError("The interpreter has been closed.")

        _logging.debug(f"Writing: {msg}")
        msg = json.dumps(msg)
        self._remote.stdin.write(msg)
        self._remote.stdin.write("\n")

    def read(self, /):
        """Receive a message from interpreter (as json)."""
        if self._remote is None:
            raise ChannelClosedError("The interpreter has been closed.")

        prefix = self._prefix
        while True:
            line = self._remote.stdout.readline()
            _logging.debug(f"Read: {line}")
            if line.startswith(prefix + "{"):
                break

            # Spurious stdout gets passed along
            self._stdout.write("<R output> " + line)

        try:
            value, _ending = self._decoder.raw_decode(line, len(prefix))
            return value
        except json.JSONDecodeError as exc:
            raise ChannelProtocolError(
                f"Invalid message ({line}). Perhaps print to stderr, not stdout."
            ) from exc

    @property
    def closed(self) -> bool:
        return self._remote is not None

    def close(self, /):
        """Close interpreter."""
        remote = self._remote

        if remote is not None:
            self._remote = None

            if remote.poll() is None:
                # An empty line is the signal to close it (protocol)
                remote.stdin.write("\n")
                remote.terminate()
                try:
                    remote.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    remote.kill()
                    remote.wait()
