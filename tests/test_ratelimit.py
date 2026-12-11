from preptrack.ratelimit import SlidingWindowLimiter


def test_blocks_after_limit_and_recovers_when_window_slides():
    now = [0.0]
    limiter = SlidingWindowLimiter(2, 10.0, clock=lambda: now[0])
    assert limiter.allow("ip")
    assert limiter.allow("ip")
    assert not limiter.allow("ip")
    assert limiter.retry_after("ip") > 0
    now[0] = 10.0
    assert limiter.allow("ip")


def test_keys_are_independent():
    limiter = SlidingWindowLimiter(1, 60.0, clock=lambda: 0.0)
    assert limiter.allow("a")
    assert limiter.allow("b")
    assert not limiter.allow("a")
