# Repeats three Python results in R, using only base R, so a mistake in one library can't go unnoticed.
d <- read.csv("county.csv", colClasses = c(fips = "character"))
fit <- lm(log_snap ~ unemployment + factor(fips) + factor(year), d)
X <- model.matrix(fit); e <- resid(fit); G <- length(unique(d$fips)); n <- nrow(X); k <- ncol(X)
bread <- solve(crossprod(X))
scores <- rowsum(X * e, d$fips)                       # sum each county's errors before squaring them
V <- bread %*% crossprod(scores) %*% bread * (G / (G - 1)) * ((n - 1) / (n - k))
links <- as.matrix(read.csv("links.csv", row.names = 1))
out <- c(effect = unname(coef(fit)["unemployment"]), clustered_se = sqrt(V["unemployment", "unemployment"]),
         without_controls = unname(coef(lm(log_snap ~ unemployment, d))["unemployment"]),
         links_p = chisq.test(links)$p.value)
paste(names(out), format(out, digits = 12), sep = "=", collapse = "\n")
