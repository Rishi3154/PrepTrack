"""SM-2 spaced-repetition scheduling (the algorithm behind Anki and SuperMemo 2).

Pure functions with no database or Flask code, so they are easy to unit test.
"""

from dataclasses import dataclass
from datetime import date, timedelta

MIN_EASE = 1.3
DEFAULT_EASE = 2.5


@dataclass(frozen=True)
class ReviewState:
    ease: float = DEFAULT_EASE
    interval_days: int = 0
    repetitions: int = 0


def next_state(state: ReviewState, quality: int) -> ReviewState:
    """Return the scheduling state after one review graded ``quality`` (0-5).

    0-2: failed recall. The problem resets and comes back tomorrow.
    3-5: passed. The interval grows: 1 day, then 6 days, then interval x ease.
    The ease factor moves up for easy recalls and down for hard ones, never below 1.3.
    """
    if not isinstance(quality, int) or isinstance(quality, bool) or not 0 <= quality <= 5:
        raise ValueError("quality must be an integer from 0 to 5")

    ease = state.ease + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
    ease = max(MIN_EASE, round(ease, 4))

    if quality < 3:
        return ReviewState(ease=ease, interval_days=1, repetitions=0)

    repetitions = state.repetitions + 1
    if repetitions == 1:
        interval = 1
    elif repetitions == 2:
        interval = 6
    else:
        interval = max(1, round(state.interval_days * ease))
    return ReviewState(ease=ease, interval_days=interval, repetitions=repetitions)


def due_date(reviewed_on: date, state: ReviewState) -> date:
    return reviewed_on + timedelta(days=state.interval_days)
