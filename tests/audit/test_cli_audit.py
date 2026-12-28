"""Audit test: local demo agents fail when HTTP_PROXY is set in the environment."""

from __future__ import annotations

from pathlib import Path

import pytest

from vouch_network import Agent


def test_loopback_agent_ignores_http_proxy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """cli._wait_for_server sets trust_env=False, but Agent.__init__ does not, breaking `vouch demo` behind a proxy."""
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    agent = Agent(
        "test-co/bot",
        skills=["trip.break"],
        permissions=["job.accept"],
        server="http://127.0.0.1:8055",
        key_file=tmp_path / "k.key",
    )
    try:
        assert not agent._http._mounts, f"Loopback agent routes via HTTP_PROXY: {agent._http._mounts}"
    finally:
        agent._http.close()
