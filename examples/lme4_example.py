import pandas as pd

from polyester import RInterpreter

R = RInterpreter()

def main():
    example1()
    example2_sugar()


def example1():
    # Evaluation in R-space
    # Assigning to `R.env.name` makes `name` global in R
    # This is useful if you want to use it later in an R.eval
    R.env.df = R.eval("lme4::sleepstudy")

    # Bringing data over to python-space
    print(R.env.df.fetch())


def example2_sugar():
    # Declare package
    lme4 = R.module("lme4")

    # Create df in python
    df = pd.DataFrame([
        {"Reaction": 249.5600, "Days": 0, "Subject": 308},
        {"Reaction": 258.7047, "Days": 1, "Subject": 308},
        {"Reaction": 250.8006, "Days": 2, "Subject": 308},
        {"Reaction": 222.7339, "Days": 0, "Subject": 309},
        {"Reaction": 205.2658, "Days": 1, "Subject": 309},
        {"Reaction": 202.9778, "Days": 2, "Subject": 309},
    ])

    # Bring dataframe over to R-space
    rdf = R.insert(df)

    # Run a model on our df
    ft1 = lme4.lmer(R.expr("Reaction ~ Days + (Days | Subject)"), rdf)

    # Print the result
    R.print(ft1)


if __name__ == '__main__':
    main()
