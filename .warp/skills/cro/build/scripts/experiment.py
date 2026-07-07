"""
Statistical utilities for A/B experiment planning and analysis.

Used by:
- Agent 2 (Build & Ship): sample size calculation, experiment duration estimation
- Agent 3 (Experiment Monitor): significance testing during monitoring
- Agent 4 (Learn & Iterate): final analysis, confidence intervals

Usage from agent skill:
    python3 experiment-bud/.warp/skills/cro/build/scripts/experiment.py sample-size --baseline-cvr 0.28 --mde 0.05
    python3 experiment-bud/.warp/skills/cro/build/scripts/experiment.py significance --control-n 500 --control-conv 140 --variant-n 500 --variant-conv 160
    python3 experiment-bud/.warp/skills/cro/build/scripts/experiment.py duration --baseline-cvr 0.28 --mde 0.05 --daily-traffic 120
    python3 experiment-bud/.warp/skills/cro/build/scripts/experiment.py monitor --control-n 300 --control-conv 84 --variant-n 300 --variant-conv 96 --target-n 1000
"""

import argparse
import json
import math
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

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
