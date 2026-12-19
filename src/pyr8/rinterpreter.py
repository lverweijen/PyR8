from __future__ import annotations

import io
import os
from pathlib import Path
from typing import overload

from .channels import JsonChannel
from .convert_r import to_r, RCode, convert_r
from ._rhelpers import find_rscript
from .exceptions import InterpreterNotFoundError
from .interpreter import RemoteObject, Interpreter, RemoteName, Remote


class RemoteR(Remote):
    _interpreter: RInterpreter

    def __call__(self, *args, **kwargs) -> RemoteRObject:
        return self._interpreter.dirtycall(self, *args, **kwargs)

    def pipe(self, f: str | RemoteR | RCode, *args, **kwargs) -> RemoteRObject:
        return self._interpreter.dirtycall(f, self, *args, **kwargs)



class RemoteRObject(RemoteObject, RemoteR):
    def to_code(self):
        return f"`{self.id}`"


class RemoteRName(RemoteName, RemoteR):
    def __getattr__(self, item):
        raise NotImplementedError("Ambiguous attribute. Use `obj.dcolon/dollar/at(name)` instead.")

    # DEPRECATED
    def dcolon(self, name):
        """Insert double colon in name."""
        return RemoteRName(interpreter=self._interpreter, name=f"{self.name}::{name}")

    # DEPRECATED
    def dollar(self, name):
        """Insert dollar in name."""
        return RemoteRName(interpreter=self._interpreter, name=f"{self.name}${name}")

    # DEPRECATED
    def at(self, name):
        """Access S4 slot."""
        return RemoteRName(interpreter=self._interpreter, name=f"{self.name}@{name}")

    def to_code(self):
        if self.ns:
            return f"{self.ns}::`{self.name}`"
        else:
            return f"`{self.name}`"


class RModule:
    def __init__(self, interpreter: Interpreter, ns: str = None):
        self._ns = ns
        self._interpreter = interpreter

    def __getattr__(self, item: str) -> RemoteRName:
        """Get a name from remote module.

        :param item: The name in R (where "__" gets replaced by ".").
        :return: Remote name
        """
        return self.__getitem__(item.replace("__", "."))

    def __setattr__(self, key: str, value):
        """Set a name in a remote module.

        :param key: The name in R (where "__" gets replaced by ".").
        :param value: The value in R. Use R.insert(value) for more objects.
        :return: None
        """
        if key.startswith("_"):
            object.__setattr__(self, key, value)
        else:
            self.__setitem__(key.replace("__", "."), value)

    def __getitem__(self, item) -> RemoteRName:
        """Get a name from remote module.

        :param item: The name in R.
        :return: Remote name
        """
        ip = self._interpreter
        return ip.remote_name(ip, item, ns=self._ns)

    def __setitem__(self, key, value):
        """Set a name in a remote module.

        :param key: The name in R.
        :param value: The value in R. Use R.insert(value) for more objects.
        :return: None
        """
        ip = self._interpreter
        ip.cmd("assign", target=key, ns=self._ns, source=value.to_dict())


class RInterpreter(Interpreter):
    """Remote R interpreter."""
    remote_object = RemoteRObject
    remote_name = RemoteRName
    remote_expression = RCode

    worker_path = Path(__file__).parent / "workers/rworker.R"

    def __init__(
        self,
        program_path: str | os.PathLike | None = None,
        stdout: io.TextIOBase | None = None,
        stderr: io.TextIOBase | None = None,
    ):
        """
        Launch a remote R interpreter.

        :param program_path: Path to Rscript
        :param stdout: Where to write stout. None means stdout of main process.
        :param stderr: Where to write stderr. None means stderr of main process.
        """
        if program_path is None:
            if not (program_path := find_rscript()):
                raise InterpreterNotFoundError(
                    "Could not find Rscript. "
                    "Please install R or specify program_path explicitly."
                )

        self._program_path = Path(program_path)
        try:
            channel = JsonChannel([program_path, "--vanilla", self.worker_path],
                                  stdout=stdout, stderr=stderr)
        except FileNotFoundError as err:
            raise InterpreterNotFoundError(
                f"Unable to find Rscript at {program_path}.") from err
        super().__init__(channel)

    @property
    def program_path(self) -> Path:
        return self._program_path

    def __getitem__(self, item):
        if "::" in item:
            ns, name = item.split("::", maxsplit=1)
            return self.remote_name(name, ns=ns)
        else:
            return self.remote_name(item)

    def convert_object(self, obj):
        return convert_r(obj)

    def module(self, name: str) -> RModule:
        return RModule(self, name)

    def dirtycall(self, function: RemoteR, /, *args, **kwargs) -> RemoteObject:
        """Call function, but uses interpolation instead of protocol.

        This seems to be a more flexible approach to call R functions.
        """
        build = [to_r(function), "("]
        for arg in args:
            build.append(to_r(arg))
            build.append(",")
        for k, v in kwargs.items():
            build.append(f"{k} = {to_r(v)}")
            build.append(",")

        # remove trailing comma
        if build[-1] == ",":
            build.pop(-1)

        build.append(")")
        code = "".join(build)
        return self.eval(code)

    @overload
    def print(self, x: "Remote", capture_output=False) -> None: ...
    @overload
    def print(self, x: "Remote", capture_output=True) -> str: ...
    def print(self, x: "Remote", capture_output=False):
        """Print the canonical representation of an object.

        :param x: Object to print
        :param capture_output: If true, output is returned instead of printed.
        :return: Either output or nothing
        """
        remote_obj = self.eval(f"capture.output({to_r(x)})")
        output = self.get(remote_obj)

        # Output can be a str or list, because in R it's a character().
        if isinstance(output, str):
            output = [output]

        if capture_output:
            return "\n".join(output)
        else:
            for s in output:
                print(s)
