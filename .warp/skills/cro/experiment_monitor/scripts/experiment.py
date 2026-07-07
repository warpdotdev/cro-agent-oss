"""Statistical utilities for A/B experiment planning and analysis.

Used by:
- Agent 2 (Build & Ship): sample size calculation, experiment duration estimation
- Agent 3 (Experiment Monitor): significance testing during monitoring
- Agent 4 (Learn & Iterate): final analysis, confidence intervals

Usage from agent skill:
    python3 experiment-bud/.warp/skills/cro/experiment_monitor/scripts/experiment.py sample-size --baseline-cvr 0.28 --mde 0.05
    python3 experiment-bud/.warp/skills/cro/experiment_monitor/scripts/experiment.py significance --control-n 500 --control-conv 140 --variant-n 500 --variant-conv 160
    python3 experiment-bud/.warp/skills/cro/experiment_monitor/scripts/experiment.py duration --baseline-cvr 0.28 --mde 0.05 --daily-traffic 120
    python3 experiment-bud/.warp/skills/cro/experiment_monitor/scripts/experiment.py monitor --control-n 300 --control-conv 84 --variant-n 300 --variant-conv 96 --target-n 1000
    python3 experiment-bud/.warp/skills/cro/experiment_monitor/scripts/experiment.py bayesian --control-n 500 --control-conv 140 --variant-n 500 --variant-conv 160
    python3 experiment-bud/.warp/skills/cro/experiment_monitor/scripts/experiment.py bayesian --control-n 500 --control-conv 140 --variant-n 500 --variant-conv 160 --prior-alpha 1 --prior-beta 1 --day 3 --max-days 14
"""

import argparse
import json
import math
import random
import sys


def normal_cdf(x: float) -> float:
    """Approximate the standard normal CDF using the error function."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def normal_ppf(p: float) -> float:
    """Approximate the inverse normal CDF (percent point function).
    Uses rational approximation from Abramowitz and Stegun."""
    if p <= 0:
        return float('-inf')
    if p >= 1:
        return float('inf')
    if p == 0.5:
        return 0.0

    if p < 0.5:
        return -normal_ppf(1 - p)

    # Rational approximation for upper half
    t = math.sqrt(-2 * math.log(1 - p))
    c0, c1, c2 = 2.515517, 0.802853, 0.010328
    d1, d2, d3 = 1.432788, 0.189269, 0.001308
    return t - (c0 + c1 * t + c2 * t**2) / (1 + d1 * t + d2 * t**2 + d3 * t**3)


def sample_size_per_variant(
    baseline_cvr: float,
    mde: float,
    alpha: float = 0.05,
    power: float = 0.80,
) -> int:
    """Calculate required sample size per variant for a two-proportion z-test.

    Args:
        baseline_cvr: Current conversion rate (e.g. 0.28 for 28%)
        mde: Minimum detectable effect as relative lift (e.g. 0.05 for 5% relative)
        alpha: Significance level (default 0.05 for 95% confidence)
        power: Statistical power (default 0.80)

    Returns:
        Required sample size per variant (integer, rounded up)
    """
    p1 = baseline_cvr
    p2 = baseline_cvr * (1 + mde)

    z_alpha = normal_ppf(1 - alpha / 2)
    z_beta = normal_ppf(power)

    p_bar = (p1 + p2) / 2

    numerator = (z_alpha * math.sqrt(2 * p_bar * (1 - p_bar)) +
                 z_beta * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    denominator = (p2 - p1) ** 2

    return math.ceil(numerator / denominator)


def significance_test(
    control_n: int,
    control_conversions: int,
    variant_n: int,
    variant_conversions: int,
) -> dict:
    """Two-proportion z-test for A/B experiment results.

    Returns dict with p_value, z_score, significant (at 95%), confidence_interval,
    relative_lift, and recommendation.
    """
    p1 = control_conversions / control_n if control_n > 0 else 0
    p2 = variant_conversions / variant_n if variant_n > 0 else 0

    # Pooled proportion
    p_pool = (control_conversions + variant_conversions) / (control_n + variant_n)

    # Standard error
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / control_n + 1 / variant_n))

    if se == 0:
        return {
            "control_cvr": p1,
            "variant_cvr": p2,
            "relative_lift": 0,
            "z_score": 0,
            "p_value": 1.0,
            "significant_at_95": False,
            "significant_at_90": False,
            "confidence_interval_95": [0, 0],
            "recommendation": "insufficient_data",
        }

    z = (p2 - p1) / se
    p_value = 2 * (1 - normal_cdf(abs(z)))  # two-tailed

    # Confidence interval for the difference (p2 - p1)
    se_diff = math.sqrt(p1 * (1 - p1) / control_n + p2 * (1 - p2) / variant_n)
    ci_lower = (p2 - p1) - 1.96 * se_diff
    ci_upper = (p2 - p1) + 1.96 * se_diff

    relative_lift = (p2 - p1) / p1 if p1 > 0 else 0

    # Recommendation
    if p_value < 0.05 and p2 > p1:
        recommendation = "ship_variant"
    elif p_value < 0.05 and p2 < p1:
        recommendation = "keep_control"
    elif p_value < 0.10:
        recommendation = "trending_but_not_significant"
    else:
        recommendation = "no_significant_difference"

    return {
        "control_cvr": round(p1, 4),
        "variant_cvr": round(p2, 4),
        "relative_lift": round(relative_lift, 4),
        "absolute_lift": round(p2 - p1, 4),
        "z_score": round(z, 4),
        "p_value": round(p_value, 4),
        "significant_at_95": p_value < 0.05,
        "significant_at_90": p_value < 0.10,
        "confidence_interval_95": [round(ci_lower, 4), round(ci_upper, 4)],
        "recommendation": recommendation,
    }


def estimate_duration(
    baseline_cvr: float,
    mde: float,
    daily_traffic: int,
    num_variants: int = 2,
    alpha: float = 0.05,
    power: float = 0.80,
) -> dict:
    """Estimate how long an experiment needs to run.

    Args:
        baseline_cvr: Current conversion rate
        mde: Minimum detectable effect (relative)
        daily_traffic: Daily pageviews to the LP
        num_variants: Number of variants including control (default 2)
        alpha: Significance level
        power: Statistical power

    Returns:
        Dict with sample_size_per_variant, total_sample_size, estimated_days
    """
    n_per_variant = sample_size_per_variant(baseline_cvr, mde, alpha, power)
    total_n = n_per_variant * num_variants
    daily_per_variant = daily_traffic / num_variants
    days = math.ceil(n_per_variant / daily_per_variant) if daily_per_variant > 0 else float('inf')

    return {
        "sample_size_per_variant": n_per_variant,
        "total_sample_size": total_n,
        "daily_traffic": daily_traffic,
        "daily_per_variant": round(daily_per_variant),
        "estimated_days": days,
        "estimated_weeks": round(days / 7, 1),
        "parameters": {
            "baseline_cvr": baseline_cvr,
            "mde": mde,
            "alpha": alpha,
            "power": power,
            "num_variants": num_variants,
        },
    }


def monitor_experiment(
    control_n: int,
    control_conversions: int,
    variant_n: int,
    variant_conversions: int,
    target_n_per_variant: int,
) -> dict:
    """Daily monitoring check for a running experiment.

    Returns current stats, enrollment progress, health checks, and whether
    the experiment has reached target sample size.
    """
    results = significance_test(control_n, control_conversions, variant_n, variant_conversions)

    total_enrolled = control_n + variant_n
    target_total = target_n_per_variant * 2
    progress_pct = round(total_enrolled / target_total * 100, 1) if target_total > 0 else 0
    reached_target = control_n >= target_n_per_variant and variant_n >= target_n_per_variant

    # Health checks
    health_issues = []

    # Check split balance (should be roughly 50/50 for a 50/50 split)
    if total_enrolled > 100:
        split_ratio = control_n / total_enrolled
        if abs(split_ratio - 0.5) > 0.05:  # more than 5% imbalanced
            health_issues.append(
                f"Split imbalance: control={split_ratio:.1%}, variant={1-split_ratio:.1%} "
                f"(expected ~50/50)"
            )

    # Check for zero conversions (possible tracking issue)
    if total_enrolled > 200 and (control_conversions == 0 or variant_conversions == 0):
        health_issues.append(
            "One variant has zero conversions — possible tracking issue"
        )

    # Check for extreme conversion rate difference early (possible implementation bug)
    if total_enrolled > 100:
        if results["relative_lift"] > 0.5 or results["relative_lift"] < -0.5:
            health_issues.append(
                f"Extreme lift detected ({results['relative_lift']:.1%}) — "
                f"verify implementation is correct"
            )

    return {
        "enrollment": {
            "control_n": control_n,
            "variant_n": variant_n,
            "total_enrolled": total_enrolled,
            "target_per_variant": target_n_per_variant,
            "target_total": target_total,
            "progress_pct": progress_pct,
            "reached_target": reached_target,
        },
        "current_results": results,
        "health_issues": health_issues,
        "healthy": len(health_issues) == 0,
        "ready_for_analysis": reached_target,
    }


# ---------------------------------------------------------------------------
# Bayesian analysis (Beta-Binomial model)
# ---------------------------------------------------------------------------

def _log_beta(a: float, b: float) -> float:
    """Log of the Beta function using the log-gamma function."""
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _beta_mean(a: float, b: float) -> float:
    return a / (a + b)


def _monte_carlo_prob_b_greater_a(
    a_alpha: float, a_beta: float,
    b_alpha: float, b_beta: float,
    n_samples: int = 100_000,
    seed: int = 42,
) -> float:
    """Estimate P(B > A) via Monte Carlo sampling from two Beta distributions."""
    rng = random.Random(seed)
    wins = 0
    for _ in range(n_samples):
        sample_a = rng.betavariate(a_alpha, a_beta)
        sample_b = rng.betavariate(b_alpha, b_beta)
        if sample_b > sample_a:
            wins += 1
    return wins / n_samples


def bayesian_analysis(
    control_n: int,
    control_conversions: int,
    variant_n: int,
    variant_conversions: int,
    prior_alpha: float = 1.0,
    prior_beta: float = 1.0,
    day: int | None = None,
    max_days: int = 7,
    ship_threshold: float = 0.90,
    kill_threshold: float = 0.20,
    min_uplift: float = 0.05,
    min_sample_per_variant: int = 200,
) -> dict:
    """Bayesian A/B analysis using a Beta-Binomial conjugate model.

    Prior:  Beta(prior_alpha, prior_beta)  — default Beta(1,1) = uniform.
    Posterior for each arm:
        control  ~ Beta(prior_alpha + control_conv, prior_beta + control_n - control_conv)
        variant  ~ Beta(prior_alpha + variant_conv, prior_beta + variant_n - variant_conv)

    Returns probability variant > control, expected uplift, risk of loss,
    and a decision recommendation.
    """
    # Posterior parameters
    c_alpha = prior_alpha + control_conversions
    c_beta_param = prior_beta + (control_n - control_conversions)
    v_alpha = prior_alpha + variant_conversions
    v_beta_param = prior_beta + (variant_n - variant_conversions)

    # Point estimates (posterior means)
    control_cvr = _beta_mean(c_alpha, c_beta_param)
    variant_cvr = _beta_mean(v_alpha, v_beta_param)

    # P(variant > control) via Monte Carlo
    prob_variant_better = _monte_carlo_prob_b_greater_a(
        c_alpha, c_beta_param, v_alpha, v_beta_param,
    )
    prob_variant_worse = 1.0 - prob_variant_better

    # Expected relative uplift
    expected_uplift = (variant_cvr - control_cvr) / control_cvr if control_cvr > 0 else 0.0

    # Decision logic
    decision = "continue"
    decision_reason = ""
    below_min_sample = control_n < min_sample_per_variant or variant_n < min_sample_per_variant

    if below_min_sample:
        decision = "continue"
        decision_reason = (
            f"Below minimum sample size: control={control_n}, variant={variant_n}, "
            f"min={min_sample_per_variant}/variant. Posterior unreliable at this sample size."
        )
    elif prob_variant_better >= ship_threshold and expected_uplift >= min_uplift:
        decision = "ship"
        decision_reason = (
            f"P(variant>control)={prob_variant_better:.1%} >= {ship_threshold:.0%} "
            f"and expected uplift {expected_uplift:.1%} >= {min_uplift:.0%}"
        )
    elif prob_variant_better >= ship_threshold and expected_uplift < min_uplift:
        decision = "continue"
        decision_reason = (
            f"P(variant>control)={prob_variant_better:.1%} >= {ship_threshold:.0%} "
            f"but expected uplift {expected_uplift:.1%} < {min_uplift:.0%} guardrail"
        )
    elif prob_variant_better <= kill_threshold:
        decision = "kill"
        decision_reason = (
            f"P(variant>control)={prob_variant_better:.1%} <= {kill_threshold:.0%}"
        )
    elif day is not None and day >= max_days:
        # End of runway — decide based on probability + uplift
        # Min sample still applies at day limit
        if prob_variant_better >= 0.60 and expected_uplift >= min_uplift:
            decision = "ship"
            decision_reason = (
                f"Day {day}/{max_days} reached. "
                f"P(variant>control)={prob_variant_better:.1%}, "
                f"uplift={expected_uplift:.1%} — shipping on balance of evidence."
            )
        else:
            decision = "kill"
            decision_reason = (
                f"Day {day}/{max_days} reached. "
                f"P(variant>control)={prob_variant_better:.1%}, "
                f"uplift={expected_uplift:.1%} — insufficient evidence to ship."
            )
    else:
        decision_reason = "Thresholds not yet met; continue running."

    return {
        "method": "bayesian",
        "prior": {"alpha": prior_alpha, "beta": prior_beta},
        "posterior": {
            "control": {"alpha": c_alpha, "beta": c_beta_param},
            "variant": {"alpha": v_alpha, "beta": v_beta_param},
        },
        "control_cvr": round(control_cvr, 4),
        "variant_cvr": round(variant_cvr, 4),
        "prob_variant_better": round(prob_variant_better, 4),
        "prob_variant_worse": round(prob_variant_worse, 4),
        "expected_uplift": round(expected_uplift, 4),
        "absolute_lift": round(variant_cvr - control_cvr, 4),
        "day": day,
        "max_days": max_days,
        "decision": decision,
        "decision_reason": decision_reason,
        "thresholds": {
            "ship": ship_threshold,
            "kill": kill_threshold,
            "min_uplift": min_uplift,
            "min_sample_per_variant": min_sample_per_variant,
        },
        "below_min_sample": below_min_sample,
        "sample": {
            "control_n": control_n,
            "variant_n": variant_n,
            "total": control_n + variant_n,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="A/B experiment statistical utilities")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # sample-size
    ss = subparsers.add_parser("sample-size", help="Calculate required sample size per variant")
    ss.add_argument("--baseline-cvr", type=float, required=True, help="Baseline conversion rate (e.g. 0.28)")
    ss.add_argument("--mde", type=float, required=True, help="Minimum detectable effect as relative lift (e.g. 0.05)")
    ss.add_argument("--alpha", type=float, default=0.05)
    ss.add_argument("--power", type=float, default=0.80)

    # significance
    sig = subparsers.add_parser("significance", help="Run significance test on experiment results")
    sig.add_argument("--control-n", type=int, required=True)
    sig.add_argument("--control-conv", type=int, required=True)
    sig.add_argument("--variant-n", type=int, required=True)
    sig.add_argument("--variant-conv", type=int, required=True)

    # duration
    dur = subparsers.add_parser("duration", help="Estimate experiment duration")
    dur.add_argument("--baseline-cvr", type=float, required=True)
    dur.add_argument("--mde", type=float, required=True)
    dur.add_argument("--daily-traffic", type=int, required=True)
    dur.add_argument("--num-variants", type=int, default=2)
    dur.add_argument("--alpha", type=float, default=0.05)
    dur.add_argument("--power", type=float, default=0.80)

    # monitor
    mon = subparsers.add_parser("monitor", help="Daily monitoring check for running experiment")
    mon.add_argument("--control-n", type=int, required=True)
    mon.add_argument("--control-conv", type=int, required=True)
    mon.add_argument("--variant-n", type=int, required=True)
    mon.add_argument("--variant-conv", type=int, required=True)
    mon.add_argument("--target-n", type=int, required=True, help="Target sample size per variant")

    # bayesian
    bay = subparsers.add_parser("bayesian", help="Bayesian Beta-Binomial analysis for A/B experiment")
    bay.add_argument("--control-n", type=int, required=True)
    bay.add_argument("--control-conv", type=int, required=True)
    bay.add_argument("--variant-n", type=int, required=True)
    bay.add_argument("--variant-conv", type=int, required=True)
    bay.add_argument("--prior-alpha", type=float, default=1.0, help="Beta prior alpha (default 1 = uniform)")
    bay.add_argument("--prior-beta", type=float, default=1.0, help="Beta prior beta (default 1 = uniform)")
    bay.add_argument("--day", type=int, default=None, help="Current day of experiment (for max-day decisions)")
    bay.add_argument("--max-days", type=int, default=7, help="Maximum experiment duration in days")
    bay.add_argument("--ship-threshold", type=float, default=0.90, help="P(variant>control) to ship")
    bay.add_argument("--kill-threshold", type=float, default=0.20, help="P(variant>control) to kill")
    bay.add_argument("--min-uplift", type=float, default=0.05, help="Minimum expected uplift guardrail")
    bay.add_argument("--min-sample", type=int, default=200, help="Minimum visitors per variant before any ship/kill decision")

    args = parser.parse_args()

    if args.command == "sample-size":
        n = sample_size_per_variant(args.baseline_cvr, args.mde, args.alpha, args.power)
        result = {"sample_size_per_variant": n, "total_for_two_variants": n * 2}
    elif args.command == "significance":
        result = significance_test(args.control_n, args.control_conv, args.variant_n, args.variant_conv)
    elif args.command == "duration":
        result = estimate_duration(
            args.baseline_cvr, args.mde, args.daily_traffic,
            args.num_variants, args.alpha, args.power,
        )
    elif args.command == "monitor":
        result = monitor_experiment(
            args.control_n, args.control_conv, args.variant_n, args.variant_conv, args.target_n,
        )
    elif args.command == "bayesian":
        result = bayesian_analysis(
            args.control_n, args.control_conv, args.variant_n, args.variant_conv,
            prior_alpha=args.prior_alpha, prior_beta=args.prior_beta,
            day=args.day, max_days=args.max_days,
            ship_threshold=args.ship_threshold, kill_threshold=args.kill_threshold,
            min_uplift=args.min_uplift,
            min_sample_per_variant=args.min_sample,
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
