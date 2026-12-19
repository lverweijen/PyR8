"""
RInterpreter can also be used as a context manager
"""

import pyr8

with pyr8.RInterpreter() as r:
    # Simple calculations in R (both return a RemoteObject)
    x_r = r.eval("sin(100)")
    y_r = r.env.cos(x_r)

    # Print R object
    r.print(y_r)

    # Bring the result back to python
    y = y_r.to_scalar()

    # Bring a dataframe over from Rlang to python
    df = r.eval("iris").to_pandas()

print(y)
print(df)
