# abtest/analysis.py  (synthetic sample code)
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest


def srm_check(n_control: int, n_treatment: int, expected_split: float = 0.5) -> float:
    """p-value of a chi-square test for sample-ratio mismatch; < 0.001 means stop and debug."""
    total = n_control + n_treatment
    expected = [total * (1 - expected_split), total * expected_split]
    return stats.chisquare([n_control, n_treatment], f_exp=expected).pvalue


def cuped(df: pd.DataFrame, metric: str, pre_metric: str) -> pd.Series:
    """Variance-reduced metric using the pre-experiment value as covariate."""
    theta = np.cov(df[metric], df[pre_metric])[0, 1] / df[pre_metric].var()
    return df[metric] - theta * (df[pre_metric] - df[pre_metric].mean())


def conversion_test(conv_c: int, n_c: int, conv_t: int, n_t: int) -> dict:
    _, p_value = proportions_ztest([conv_t, conv_c], [n_t, n_c])
    low, high = confint_proportions_2indep(conv_t, n_t, conv_c, n_c, compare="diff")
    return {"control": conv_c / n_c, "treatment": conv_t / n_t,
            "diff_ci": (low, high), "p_value": p_value}
