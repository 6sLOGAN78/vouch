"""Permissions: granted = requested AND allowed by level AND needed by the job."""

from __future__ import annotations

import pytest

from vouch_server.agents import permissions

EVERYTHING = {"job.accept", "input.public", "job.create", "apps.read", "apps.propose", "payments.send"}


@pytest.mark.parametrize("role", ["maker", "breaker", "judge"])
def test_level_0_gets_at_most_accept_and_synthetic_input(role: str) -> None:
    granted = permissions.grant(EVERYTHING, 0, role, False)
    assert granted <= {"job.accept", "input.synthetic"}
    assert "job.create" not in granted
    assert "apps.read" not in granted


def test_level_0_test_job_gets_accept_and_synthetic_input_when_asked() -> None:
    granted = permissions.grant({"job.accept", "input.synthetic"}, 0, "maker", True)
    assert granted == {"job.accept", "input.synthetic"}


@pytest.mark.parametrize("level", [1, 2, 5])
def test_a_breaker_never_gets_job_create_or_apps_read(level: int) -> None:
    asked = {"job.accept", "input.public", "job.create", "apps.read"}
    assert permissions.grant(asked, level, "breaker", False) == {"job.accept", "input.public"}


def test_an_invented_permission_is_never_granted() -> None:
    for level in (0, 1, 5):
        assert "payments.send" not in permissions.grant(EVERYTHING, level, "maker", False)


def test_a_permission_not_requested_is_not_granted_even_if_allowed_and_needed() -> None:
    # The maker needs job.create, but this agent never asked for it.
    granted = permissions.grant({"job.accept", "input.public"}, 1, "maker", False)
    assert "job.create" not in granted
    assert permissions.missing({"job.accept", "input.public"}, 1, "maker", False) == {"job.create"}


def test_a_maker_asking_for_everything_at_level_1_gets_what_it_needs_and_apps_read() -> None:
    granted = permissions.grant(EVERYTHING, 1, "maker", False)
    assert {"job.accept", "input.public", "job.create", "apps.read"} <= granted
    assert "payments.send" not in granted
