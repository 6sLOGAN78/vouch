import pytest

from tests.scripted import Net, fix_or_plan, honest_breaker, honest_judge


@pytest.fixture
def net() -> Net:
    return Net()


@pytest.fixture
def crew(net: Net) -> dict[str, str]:
    return {
        "maker": net.agent("wander", "planner", "trip.plan", lambda i: fix_or_plan(i)),
        "breaker": net.agent("hawk", "eye", "trip.break", lambda i: honest_breaker(i["cards"])),
        "judge": net.agent("fair", "read", "trip.judge", lambda i: honest_judge(i["cards"])),
    }
