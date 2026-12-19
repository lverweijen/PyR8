# 🏴‍☠️pyr8

**pyr8** makes it possible to use R from Python by running R in a background process and communicating through a lightweight message protocol.

The goal is simplicity and reliability — especially on Windows — while keeping the design extensible to other languages in the future.

---

## Quick Example

```python
import pyr8

# Start an R interpreter
R = pyr8.RInterpreter()

# Simple calculations in R (both return a RemoteObject)
x_r = R.eval("sin(100)")
y_r = R.env.cos(x_r)

# Print R object
R.print(y_r)

# Bring the result back to python
y = y_r.to_scalar()
print(y)

# Bring a dataframe from R to Python. Different backends (to_pandas, to_polars) are supported.
iris_df = R.eval("iris").to_pandas()
print(iris_df)

# Close interpreter (can also be used as context manager)
R.close()
```

---

## Core Concepts

pyr8 revolves around a single concept: **an interpreter**.

An interpreter manages:

* A background R process
* A private remote environment
* Communication over JSON Lines
* Data exchange using Apache Arrow

---

## Interpreter API

An interpreter supports the following operations:

| Operation                                     | Parameters                          | Returns             | Description                             |
|-----------------------------------------------|-------------------------------------|---------------------|-----------------------------------------|
| `insert`                                      | `x: simple/dataframe`               | `RemoteObject`      | Send Python data to R                   |
| `get`                                         | `x: Remote`                         | `simple/dataframe`  | Retrieve data from R                    |
| `R.env.name` or `R.env[name]`                 | `name: str`                         | `RemoteName` (lazy) | Reference a remote symbol               |
| `R.env.name = value` or `R.env[name] = value` | `name: str`, `value: simple/Remote` | –                   | Assign remotely                         |
| `eval`                                        | `code: str/Template`                | `RemoteObject`      | Evaluate R code                         |
| `exec`                                        | `code: str/Template`                | –                   | Execute R code (no return value)        |
| `call`                                        | `f: Remote`, `*args`, `**kwargs`    | `RemoteObject`      | Call a remote function                  |
| `print`                                       | `x: str`                            | –                   | Print a remote object                   |
| `module`                                      | `x: str`                            | `RemoteModule`      | Reference a remote namespace or package |
| `expression`                                  | `x: str`                            | `RemoteExpression`  | Create a remote expression              |


### Remote names and objects

* **RemoteObject**
  A concrete object that exists in the remote R environment.
  Automatically cleaned up when the Python object is deleted.

* **RemoteName**
  A lazy reference to a symbol or expression in R.
  It may or may not exist until evaluated.

Example:

```python
R.env.x = 10
result = R.get(R.env.x)   # 10

# This can also be written the following way
result = R.env.x.fetch()   # 10
```

The following methods can be used on both `RemoteName` and `RemoteObject`:

| Method          | Parameters           | Returns            | Description            |
|-----------------|----------------------|--------------------|------------------------|
| `obj.fetch`     | –                    | `simple/dataframe` | Same as `R.get(self)`  |
| `obj.call`      | `*args, **kwargs`    | `RemoteObject`     | Call a remote function |
| `obj.pipe`      | `f, *args, **kwargs` | `RemoteObject`     | Pipe object through f  |
| `obj.to_scalar` | –                    | `simple`           | Always a scalar        |
| `obj.to_polars` | –                    | `pl.DataFrame`     | Polars dataframe       |
| `obj.to_pandas` | –                    | `pd.DataFrame`     | Pandas dataframe       |

* **RemoteModule** A remote namespace to help construct `RemoteName`s.

Example:

```python
base = R.module("base")

# The __ is translated to a dot (calls base::data.frame)
df = base.data__frame(year = [2010, 2020],
                      population = [1_080_095, 1_120_015],
                      temperature = [20, 22]) 

# Functions in base (and other built-ins) can also be accessed through R.env directly
df = R.env.data__frame(...)
```

* **RemoteExpression** Pass a literal expression as an argument.
Can be used to construct datatypes like formulae
or function parameters that use Non Standard Evaluation.
Objects can be interpolated if given a [t-string](https://docs.python.org/3/reference/lexical_analysis.html#t-strings).
Various backports of tstrings (such as [https://github.com/mkzeender/future-tstrings](future-tstrings)) are also supported.

Example:

```python
nice_temperature = 21
subset_df = base.subset(df, R.expr(t"temperature >= {nice_temperature}"))
```

---

## Data Exchange

DataFrames are transferred using Apache Arrow files for efficiency.

You can request a specific backend when retrieving:

```python
df = iris_rdf.to_pandas()
df = iris_rdf.to_polars()
df = iris_rdf.fetch(df_backend="pyarrow")
```

---

## Important Notes

⚠ **Avoid printing to stdout from R.**

pyr8 uses `stdout` for communication with the R subprocess. Protocol messages are prefixed with the magic string `<pyr8>` to distinguish them from regular R output.

You can still print to `stdout()` in R, provided that:
- Each output line ends with a newline.
- No output line starts with the prefix `<pyr8>`.

Otherwise, pyr8 may mistake regular output for a protocol message or fail to parse a protocol response.

For debugging and logging inside R, prefer:

```r
message("debug info")
```

or explicitly write to `stderr()`.

To print a remote R object to Python's stdout, use:

```python
R.print(x)
```

---

## Why Not Use rpy2?

rpy2 is a mature and powerful solution.

However:

* rpy2 is currently difficult to use on Windows in many environments.
* pyr8 runs R as a subprocess and avoids tight binary coupling.
* The architecture is language-agnostic and may support additional languages (e.g., Julia) in the future.

If rpy2 becomes reliably usable in all target environments, pyr8 may optionally integrate with it.

---

## Design Goals

* ✅ Windows support
* ✅ Minimal external dependencies
* ✅ Simple, explicit API
* ✅ Subprocess isolation
* 🔄 Possible future multi-language support

Performance is important, but clarity and robustness are higher priorities at this stage.

---

## Implementation Details

* R is started as a background subprocess.
* Communication happens over JSON Lines.
* DataFrames are exchanged via Apache Arrow files.
* Remote objects are reference-tracked and cleaned up automatically.

Add the following lines to the top of your file to directly inspect the communication between Python and R.

```python
import logging

logging.basicConfig()
logging.getLogger("pyr8").setLevel(logging.DEBUG)
```

This will make detailed messages appear in the log:

```
DEBUG:pyr8.channels:Writing: {'cmd': 'eval', 'code': 'sin(100)'}
DEBUG:pyr8.channels:Read: <pyr8>{"status":"ok","id":".bc0a7f24-a64b-4e35-bf00-0b04c2a57b8d"}
```
