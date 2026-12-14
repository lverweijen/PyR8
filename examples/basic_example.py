from tstr import t

from pyr8 import RInterpreter

R = RInterpreter()

def main():
    # Try some simple calculations
    y1 = R.eval("sin(100)")
    y2 = R.eval(t("cos({y1})"))
    print(f"{y1.fetch(), y2.fetch()=}")

    # Remote objects can be printed without getting them first
    R.print(y2)

    # Bring a dataframe over from Rlang to python
    df = R.eval("iris").fetch("pandas")
    print(df)

main()
