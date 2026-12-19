from __future__ import annotations

import abc
import os
import tempfile
import threading
from abc import ABCMeta
from json import JSONDecodeError
from typing import Type, Any

import narwhals as nw
import pyarrow.ipc as ipc

from ._compat import TemplateLike, InterpolationLike
from .exceptions import InterpreterError, ChannelClosedError

ARROW_PROTOCOLS = [
    "__arrow_c_schema__",
    "__arrow_c_array__",
    "__arrow_c_stream__"
]


class Interpreter(metaclass=abc.ABCMeta):
    """Representation of remote interpreter."""
    remote_object: Type[RemoteObject]
    remote_name: Type[RemoteName]
    remote_expression: Type[RemoteExpression]

    def __init__(self, channel, df_backend='polars'):
        self._channel = channel
        self.df_backend = df_backend
        self._lock = threading.Lock()

    def __enter__(self):
        """Returns self."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Closes the interpreter."""
        self._channel.close()

    def __getitem__(self, item: str) -> "RemoteName":
        return self.remote_name(self, item)

    def __setitem__(self, name: str, source: "Remote"):
        self.cmd("assign", target=name, source=source.to_dict())

    def module(self, name: str = None) -> Any:
        """Return namespace of installed module/package."""
        raise NotImplementedError("This interpreter doesn't support modules.")

    def _convert_code(self, code: str | TemplateLike):
        if isinstance(code, str):
            return code
        else:
            parts = []
            for item in code:
                if isinstance(item, str):
                    parts.append(item)
                else:
                    parts.append(self.convert_object(item))
            return "".join(parts)

    def convert_object(self, code: InterpolationLike) -> str:
        """Converts an object to include in an eval/exec string."""
        raise NotImplementedError("This interpreter doesn't support templated code.")

    @property
    def env(self):
        """Offers read/write access to objects (available in exec/eval).."""
        return self.module(None)

    def cmd(self, cmd: str, **kwargs) -> dict:
        """Send a low-level message to interpreter (for internal use)."""
        with self._lock:
            self._channel.write({"cmd": cmd, **kwargs})
            msg = self._channel.read()

        status = msg["status"]
        if status == "ok":
            return msg
        else:
            raise InterpreterError(f"{msg}")

    def insert(self, data: Any, target_type=None) -> RemoteObject:
        """Send data from python into the interpreter.

        The data needs to be either json or arrow-serializable.
        It returns a reference to a remote-object.
        """
        if any(hasattr(data, protocol) for protocol in ARROW_PROTOCOLS):
            table = nw.from_native(data).to_arrow()
            with tempfile.NamedTemporaryFile(delete=False, mode="wb") as tmp:
                with ipc.new_stream(tmp, table.schema) as writer:
                    writer.write_table(table)

            msg = self.cmd("insert", encoding="arrow", path=tmp.name, type=target_type)
        else:
            # Serialize value to json
            try:
                msg = self.cmd("insert", value=data)
            except JSONDecodeError:
                raise ValueError("Value {type(data)} not a dataframe or json-serializable.")

        return self.remote_object(self, msg["id"])

    def get(self, obj: "Remote", df_backend=None) -> Any:
        """Obtain a remote object as python-equivalent.

        If the remote object is a dataframe, a backend (polars, pandas) can be specified.
        """
        msg = self.cmd("get", **obj.to_dict())
        try:
            value = msg["value"]
        except KeyError:
            with open(msg["path"], "rb") as f:
                arrow = ipc.open_stream(f).read_all()
                value = nw.from_arrow(arrow, backend=df_backend or self.df_backend).to_native()

            try:
                os.remove(msg["path"])
            except OSError:
                pass

        return value

    def call(self, function: "Remote", /, *args, **kwargs) -> RemoteObject:
        """Call a remote function."""
        packed_function = function.to_dict()
        packed_args = list(map(self._prepare_arg, args))
        packed_kwargs = {k: self._prepare_arg(v) for k, v in kwargs.items()}
        msg = self.cmd("call", function=packed_function, args=packed_args, kwargs=packed_kwargs)
        return self.remote_object(self, msg["id"])

    @staticmethod
    def _prepare_arg(obj) -> dict:
        if isinstance(obj, Remote):
            return obj.to_dict()
        else:
            return {'value': obj}

    def eval(self, code: str | TemplateLike) -> RemoteObject:
        """Execute code and return a remote object.

        If code is a t-string, remote objects and simple json-values can be interpolated.
        """
        code = self._convert_code(code)
        msg = self.cmd("eval", code=code)
        return self.remote_object(self, msg["id"])

    def exec(self, code: str | TemplateLike) -> None:
        """Execute code, but don't return anything.

        If code is a t-string, remote objects and simple json-values can be interpolated.
        """
        code = self._convert_code(code)
        self.cmd("exec", code=code)

    def expr(self, code: str | RemoteExpression | TemplateLike) -> RemoteExpression:
        """Create an expression

        This expression can be evaluated using self.eval(expression).
        :param code: string or t-string containing R
        :return: A remote expression object
        """
        if isinstance(code, RemoteExpression):
            code = code.to_code()
        else:
            code = self._convert_code(code)

        return type(self).remote_expression(code)

    def expression(self, code: str | RemoteExpression | TemplateLike) -> RemoteExpression:
        """Alias for self.expr(code)."""
        return self.expr(code)

    def close(self):
        """Explicitly closes the interpreter."""
        with self._lock:
            return self._channel.close()

    def __del__(self):
        """This is a fallback. Please call close explicitly."""

        # If the constructor failed, _channel doesn't exist
        if hasattr(self, "_channel"):
            self.close()


class Remote(metaclass=abc.ABCMeta):
    """Representation of something remote to the interpreter."""
    _interpreter: Interpreter

    @abc.abstractmethod
    def to_dict(self):
        pass

    @abc.abstractmethod
    def to_code(self):
        pass

    def fetch(self, df_backend=None):
        """Same as interpreter.get(self)."""
        return self._interpreter.get(self, df_backend=df_backend)
    
    def to_scalar(self):
        """Fetch the scalar value."""
        x = self.fetch()

        if isinstance(x, str) or not hasattr(x, "__len__"):
            return x
        if len(x) == 1:
            return x[0]
        else:
            raise ValueError(f"Expected exactly one scalar, got {len(x)}")

    def to_polars(self):
        """Fetch the polars DataFrame."""
        import polars as pl
        df = self.fetch(df_backend="polars")
        if not isinstance(df, pl.DataFrame):
            raise ValueError("Polars DataFrame expected")
        return df

    def to_pandas(self):
        """Fetch the pandas DataFrame."""
        import pandas as pd
        df = self.fetch(df_backend="pandas")
        if not isinstance(df, pd.DataFrame):
            raise ValueError("Pandas DataFrame expected")
        return df

    def __call__(self, *args, **kwargs):
        """If remote points to a function, call the function with given arguments."""
        return self._interpreter.call(self, *args, **kwargs)


class RemoteObject(Remote, metaclass=ABCMeta):
    """Representation of remote Object."""
    def __init__(self, interpreter, id):
        self._interpreter = interpreter
        self.id = id

    def __repr__(self):
        return f"{self.__class__.__name__}{self._interpreter, self.id})"

    def to_dict(self):
        return {"id": self.id}

    def delete(self):
        """Delete the remote object.

        Can be done automatically by interpreter.delete().
        """
        try:
            self._interpreter.cmd("delete", id=self.id)
        except ChannelClosedError:
            pass

        # Forget about the reference (could be recycled later)
        self.id = None

    def __del__(self):
        """Delete the remote object if object is deleted."""
        self.delete()


class RemoteName(Remote, metaclass=ABCMeta):
    """Representation of remote Name."""
    def __init__(self, interpreter: Interpreter, name: str, ns=None):
        self._interpreter = interpreter
        self.name = name
        self.ns = ns

    def __repr__(self):
        return f"{self.__class__.__name__}{self._interpreter, self.name}"

    def to_dict(self):
        if not self.ns:
            return {"name": self.name}
        else:
            return {"name": self.name, "ns": self.ns}

    def __getattr__(self, item) -> "RemoteName":
        raise NotImplementedError(f"Attributes are not implemented for {type(self._interpreter).__name__}")


class RemoteExpression:
    def __init__(self, code: str):
        self._code = code

    def to_code(self) -> str:
        return self._code

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self._code!r})"

    def __str__(self):
        return self._code


