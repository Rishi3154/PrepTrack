from datetime import date

import pytest

from preptrack.sm2 import MIN_EASE, ReviewState, due_date, next_state


def test_first_two_successful_reviews_use_fixed_intervals():
    s1 = next_state(ReviewState(), 4)
    s2 = next_state(s1, 4)
    assert (s1.interval_days, s1.repetitions) == (1, 1)
    assert (s2.interval_days, s2.repetitions) == (6, 2)


def test_third_review_multiplies_interval_by_ease():
    s = next_state(next_state(ReviewState(), 5), 5)
    s3 = next_state(s, 5)
    assert s3.interval_days == round(6 * s3.ease)
    assert s3.interval_days > 6


def test_quality_4_keeps_ease_unchanged():
    assert next_state(ReviewState(), 4).ease == pytest.approx(2.5)


def test_quality_5_raises_ease_and_3_lowers_it():
    assert next_state(ReviewState(), 5).ease > 2.5
    assert next_state(ReviewState(), 3).ease < 2.5


@pytest.mark.parametrize("quality", [0, 1, 2])
def test_failed_recall_resets_progress(quality):
    learned = ReviewState(ease=2.6, interval_days=40, repetitions=5)
    s = next_state(learned, quality)
    assert (s.interval_days, s.repetitions) == (1, 0)
    assert s.ease < learned.ease


def test_ease_never_drops_below_minimum():
    s = ReviewState()
    for _ in range(20):
        s = next_state(s, 0)
    assert s.ease == MIN_EASE


@pytest.mark.parametrize("bad", [-1, 6, 2.5, "3", True, None])
def test_rejects_invalid_quality(bad):
    with pytest.raises(ValueError):
        next_state(ReviewState(), bad)


def test_due_date_adds_interval():
    assert due_date(date(2027, 1, 30), ReviewState(interval_days=6)) == date(2027, 2, 5)
