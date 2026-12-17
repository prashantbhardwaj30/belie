import pytest

from belie import stats


@pytest.mark.parametrize("k, n, one_sided, two_sided", [
    # reference values from scipy.stats.beta.ppf (Clopper-Pearson), computed once offline
    (0, 100, 0.02951, 0.03622),
    (1, 100, 0.04656, 0.05446),
    (2, 100, 0.06162, 0.07038),
    (3, 100, 0.07571, 0.08518),
    (0, 150, 0.01977, 0.02429),
    (0, 300, 0.00994, 0.01222),
])
def test_clopper_pearson_matches_reference(k, n, one_sided, two_sided):
    assert stats.clopper_pearson_upper(k, n, 0.05) == pytest.approx(one_sided, abs=2e-5)
    assert stats.clopper_pearson_upper(k, n, 0.025) == pytest.approx(two_sided, abs=2e-5)


def test_bound_is_defined_by_cdf():
    u = stats.clopper_pearson_upper(2, 100, 0.05)
    assert stats.binom_cdf(2, 100, u) == pytest.approx(0.05, abs=1e-9)


def test_rule_of_three_is_close_but_not_exact():
    assert 3 / 100 > stats.clopper_pearson_upper(0, 100)   # 3.00% vs exact 2.95%


def test_fp_rule_at_n100():
    assert stats.max_fp_for_pass(100) == 2
    assert stats.fp_decision(0, 100)["decision"] == "PASS_SUPPORTED"
    assert stats.fp_decision(1, 100)["decision"] == "PASS"       # point estimate ok, bound 4.66% not < 3%
    assert stats.fp_decision(2, 100)["decision"] == "PASS"
    assert stats.fp_decision(3, 100)["decision"] == "FAIL"      # 3/100 is not < 3%
    assert stats.fp_decision(0, 99)["decision"] == "FAIL"       # n below the pre-registered minimum


def test_fp_rule_scales_with_n():
    assert stats.max_fp_for_pass(150) == 4
    assert stats.max_fp_for_pass(200) == 5
    assert stats.fp_decision(0, 150)["decision"] == "PASS_SUPPORTED"
    assert stats.fp_decision(1, 150)["decision"] == "PASS"      # one-sided bound 3.12%


def test_reduction_and_decision():
    base = [10.0, 20.0, 30.0, 40.0, 50.0] * 4          # n=20, median 30
    treat = [1.0, 2.0, 3.0, 4.0, 5.0] * 4              # median 3 -> 90% reduction
    assert stats.reduction(base, treat) == pytest.approx(0.9)
    d = stats.reduction_decision(base, treat, target=0.9, seed=1, resamples=500)
    assert d["decision"] in {"PASS", "PASS_SUPPORTED"}
    assert stats.reduction_decision(base[:10], treat[:10], 0.9, 1, resamples=200)["decision"] == "FAIL"  # n < 20


def test_bootstrap_is_deterministic():
    base, treat = [5.0, 8.0, 13.0, 21.0, 34.0], [1.0, 2.0, 2.0, 3.0, 9.0]
    a = stats.paired_bootstrap_reduction_ci(base, treat, seed=7, resamples=300)
    b = stats.paired_bootstrap_reduction_ci(base, treat, seed=7, resamples=300)
    assert a == b and a[0] <= a[1]
