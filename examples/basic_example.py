from pyr8 import RInterpreter

R = RInterpreter()

def main():
    # Simple calculations in R (both return a RemoteObject)
    x_r = R.eval("sin(100)")
    y_r = R.env.cos(x_r)

    # Print R object
    R.print(y_r)

    # Bring the result back to python
    y = y_r.to_scalar()
    print(y)

    # Bring a dataframe over from Rlang to python
    df = R.eval("iris").to_pandas()
    print(df)

if __name__ == "__main__":
    main()