import pyr8

R = pyr8.RInterpreter()

gg = R.module("ggplot2")

plot = (
    gg.ggplot(gg.mpg, gg.aes(R.expr("cty"), R.expr("hwy")))
    .pipe("+", gg.geom_point())
    .pipe("+", gg.geom_smooth(formula=R.expr("y ~ x"), method="lm"))
)

# We don't have access to the R canvas. Instead, we can save the output to a file.
gg.ggsave("my_plot.png", plot)

R.close()
