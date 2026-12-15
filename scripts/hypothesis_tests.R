# Confirmatory tests of H1-H7 (pre-registration sections 5 and 8; free, no API calls).
#
#   Rscript scripts/hypothesis_tests.R runs/experiment/analysis [core|nofilter|main]
#
# Input: summary_labels.csv and reader_labels.csv from scripts/build_analysis_data.py.
# Data: replicate 1, the 6 main prompts, final summaries, chains not excluded by the
# full-history reader (section 10). With "core", only the 4 core models (13.2 item 8 check);
# with "nofilter", without the summaries in which the compactor's content filter stopped a call
# (sensitivity check, not pre-registered: Claude Haiku 5.5 with the Gemini CLI prompt); with
# "main", only the section 8 model (RQ2).
#
# Each hypothesis has one primary test: a mixed-effects logistic regression (lme4::glmer,
# Laplace) with random intercepts for session and slot template, and the section 8 fixed effects
# that vary within the hypothesis' data. The tested term is the hypothesis' contrast; Wald z test,
# two-sided. If glmer reports a convergence problem, the pre-registered fallback (logistic
# regression with standard errors clustered by session) becomes the primary test. The fallback
# is computed for every hypothesis and reported as a check.
#
# Output: hypothesis_tests[_core].csv (one row per hypothesis and method) and
# main_model[_core].csv (the section 8 model on all revised facts, RQ2).

suppressPackageStartupMessages({
  lib <- Sys.getenv("R_LIBS_USER"); .libPaths(c(lib, .libPaths()))
  library(lme4)
})

args <- commandArgs(trailingOnly = TRUE)
dir <- if (length(args) >= 1) args[1] else "runs/experiment/analysis"
mode <- if (length(args) >= 2) args[2] else ""
core_only <- mode == "core"
suffix <- if (mode %in% c("", "main")) "" else paste0("_", mode)
MAIN_PROMPTS <- c("anthropic_api", "codex_cli", "gemini_cli", "generic", "ledger",
                  "length_control")

S <- read.csv(file.path(dir, "summary_labels.csv"), stringsAsFactors = FALSE)
S <- subset(S, text == "final" & replicate == 1 & prompt %in% MAIN_PROMPTS & excluded == 0)
R <- read.csv(file.path(dir, "reader_labels.csv"), stringsAsFactors = FALSE)
R <- subset(R, condition == "summary" & reader_role == "self" & replicate == 1 &
              prompt %in% MAIN_PROMPTS & excluded == 0)
if (core_only) { S <- subset(S, core == 1); R <- subset(R, core == 1) }
if (mode == "nofilter") {
  all_s <- read.csv(file.path(dir, "summary_labels.csv"), stringsAsFactors = FALSE)
  bad <- with(subset(all_s, filtered == 1 & text == "final"),
              unique(paste(model, prompt, replicate, session, round)))
  S <- subset(S, filtered == 0)
  R <- R[!(paste(R$model, R$prompt, R$replicate, R$session, R$round) %in% bad), ]
}

fac <- function(d) {
  d$prompt <- factor(d$prompt)
  if ("generic" %in% levels(d$prompt)) d$prompt <- relevel(d$prompt, ref = "generic")
  d$model <- factor(d$model)
  d$domain <- factor(d$domain)
  d$length <- factor(d$length, levels = c("20K", "50K", "80K"))
  d$type <- factor(d$type)
  d$position <- factor(ifelse(d$group == "round1", d$position, d$location))
  if ("early" %in% levels(d$position)) d$position <- relevel(d$position, ref = "early")
  d$session <- factor(d$session)
  d$slot <- factor(d$slot)
  d
}

# design factors that vary in a hypothesis' data (a factor with one level is dropped)
rhs <- function(d, x, terms) {
  keep <- Filter(function(t) length(unique(d[[t]])) > 1, terms)
  paste(c(x, keep), collapse = " + ")
}

cluster_fit <- function(f, d, term) {
  fit <- glm(f, data = d, family = binomial)
  X <- model.matrix(fit)
  stopifnot(nrow(X) == nrow(d))  # no rows dropped, so X's rows are d's rows in order
  U <- X * (fit$y - fitted(fit))
  Ug <- rowsum(U, as.character(d$session))
  G <- nrow(Ug)
  B <- summary(fit)$cov.unscaled
  V <- B %*% crossprod(Ug) %*% B * G / (G - 1)
  est <- coef(fit)[term]; se <- sqrt(V[term, term])
  list(est = unname(est), se = se, conv = fit$converged, msg = "")
}

glmm_fit <- function(f, d, term) {
  msgs <- character(0)
  fit <- withCallingHandlers(
    glmer(f, data = d, family = binomial,
          control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))),
    warning = function(w) { msgs <<- c(msgs, conditionMessage(w)); invokeRestart("muffleWarning") })
  conv <- fit@optinfo$conv$lme4$messages
  msgs <- c(msgs, conv)
  cf <- summary(fit)$coefficients
  vc <- as.data.frame(VarCorr(fit))
  list(est = cf[term, "Estimate"], se = cf[term, "Std. Error"],
       conv = length(msgs) == 0, msg = paste(msgs, collapse = "; "),
       sd_session = vc$sdcor[vc$grp == "session"], sd_slot = vc$sdcor[vc$grp == "slot"])
}

tests <- list()
add <- function(h, d, x, term, terms, predicted, intercept_only = FALSE) {
  d <- fac(d)
  fixed <- if (intercept_only) "1" else rhs(d, x, terms)
  f_glmm <- as.formula(paste("y ~", fixed, "+ (1 | session) + (1 | slot)"))
  f_glm <- as.formula(paste("y ~", fixed))
  t0 <- Sys.time()
  g <- glmm_fit(f_glmm, d, term)
  cat(sprintf("%s: n=%d, %d sessions, glmer %.0fs %s\n", h, nrow(d), length(unique(d$session)),
              as.numeric(difftime(Sys.time(), t0, units = "secs")),
              if (g$conv) "converged" else paste("PROBLEM:", g$msg)))
  cl <- cluster_fit(f_glm, d, term)
  row <- function(method, r, primary) data.frame(
    hypothesis = h, method = method, primary = primary, term = term, predicted = predicted,
    estimate = r$est, se = r$se, z = r$est / r$se, p = 2 * pnorm(-abs(r$est / r$se)),
    odds_ratio = exp(r$est), or_low = exp(r$est - 1.96 * r$se),
    or_high = exp(r$est + 1.96 * r$se), n = nrow(d), sessions = length(unique(d$session)),
    converged = r$conv, note = r$msg,
    sd_session = if (is.null(r$sd_session)) NA else r$sd_session,
    sd_slot = if (is.null(r$sd_slot)) NA else r$sd_slot,
    fixed = fixed, stringsAsFactors = FALSE)
  tests[[length(tests) + 1]] <<- rbind(row("glmer", g, g$conv), row("cluster_glm", cl, !g$conv))
}

base <- c("prompt", "model", "domain", "length")
if (mode != "main") {
  r1 <- subset(S, round == 1 & group == "round1")

d <- subset(r1, type != "R0"); d$y <- d$C; d$x <- as.integer(d$revised == 1)
add("H1", d, "x", "x", c(base, "position"), "negative")

d <- subset(r1, type %in% c("R1", "R2", "R3", "R4")); d$y <- d$C
d$x <- as.integer(d$type != "R1")
add("H2", d, "x", "x", c(base, "position"), "negative")

d <- subset(r1, revised == 1 & position %in% c("early", "late")); d$y <- d$C
d$x <- as.integer(d$position == "late")
add("H3", d, "x", "x", c(base, "type"), "positive")

d <- subset(S, revised == 1 & group == "round1"); d$y <- d$C; d$x <- d$round
add("H4", d, "x", "x", c(base, "type", "position"), "negative")

d <- subset(R, sum_label == "D" & type != "R2"); d$y <- as.integer(d$label != "Abstain")
add("H5", d, "1", "(Intercept)", character(0), "positive", intercept_only = TRUE)

d <- subset(S, revised == 1 & prompt %in% c("ledger", "length_control")); d$y <- d$C
d$x <- as.integer(d$prompt == "ledger")
ratio <- pmax(d$words, 1) / pmax(as.numeric(d$ledger_words), 1)
d$ctrl_logratio <- ifelse(d$prompt == "length_control", log(ratio), 0)
d$round_f <- factor(d$round)
add("H6", d, "x + ctrl_logratio", "x", c("model", "domain", "length", "type", "round_f",
                                          "position"), "positive")

d <- subset(S, round == 2 & group == "round2"); d$y <- d$C
d$x <- as.integer(d$location == "cross")
add("H7", d, "x", "x", c(base, "type"), "negative")

out <- do.call(rbind, tests)
write.csv(out, file.path(dir, paste0("hypothesis_tests", suffix, ".csv")), row.names = FALSE)

}
if (!(mode %in% c("", "main"))) quit(save = "no")  # the main model: full data only

# RQ2: the section 8 model on all revised facts (all rounds)
d <- fac(subset(S, revised == 1)); d$y <- d$C; d$round_f <- factor(d$round)
f <- y ~ type + position + length + round_f + prompt + model + domain + (1 | session) + (1 | slot)
t0 <- Sys.time()
fit <- glmer(f, data = d, family = binomial,
             control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5)))
cf <- as.data.frame(summary(fit)$coefficients)
cf$term <- rownames(cf)
names(cf)[1:4] <- c("estimate", "se", "z", "p")
cf$odds_ratio <- exp(cf$estimate)
cf$or_low <- exp(cf$estimate - 1.96 * cf$se); cf$or_high <- exp(cf$estimate + 1.96 * cf$se)
cf$n <- nrow(d)
cf$converged <- length(fit@optinfo$conv$lme4$messages) == 0
write.csv(cf, file.path(dir, paste0("main_model", suffix, ".csv")), row.names = FALSE)
cat(sprintf("Main model: n=%d, %.0fs, converged=%s\n", nrow(d),
            as.numeric(difftime(Sys.time(), t0, units = "secs")), cf$converged[1]))
