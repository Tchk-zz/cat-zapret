"""Regression coverage for the HTTP access check."""

from unittest.mock import Mock

import pytest

from app import connectivity


@pytest.mark.parametrize(("status", "body", "reachable"), [
    (200, b"<html>Access denied</html>", False),
    (302, b"", False),
    (200, b'{"url":"wss://gateway.discord.gg"}', True),
])
def test_discord_gateway_checks_the_response(monkeypatch, status, body, reachable):
    reply = Mock(status_code=status)
    reply.iter_content.return_value = [body]
    response = Mock()
    response.__enter__ = Mock(return_value=reply)
    response.__exit__ = Mock(return_value=False)
    request = Mock(return_value=response)
    monkeypatch.setattr(connectivity.requests, "get", request)

    url = "https://discord.com/api/v9/gateway"
    result, _ = connectivity._probe(url, 1)

    assert result is reachable
    assert request.call_args.kwargs["allow_redirects"] is False
