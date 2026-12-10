import pytest

from kbtool.secrets import scan_text


@pytest.mark.parametrize("text,name", [
    ("key AKIAABCDEFGHIJKLMNOP", "aws-access-key"),
    ("-----BEGIN RSA PRIVATE KEY-----", "private-key"),
    ("ghp_" + "a" * 36, "github-token"),
    ("xoxb-1234567890-abcdef", "slack-token"),
    ("sk-ant-" + "a" * 24, "anthropic-key"),
    ("eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.abcdefghijkl", "jwt"),
    ("password = 'abcdEFGH12345678xyz'", "credential-assignment"),
])
def test_detects_errors(text, name):
    assert scan_text(text) == [(1, name, "error")]


def test_warnings_and_pii_toggle():
    text = "mail me@example.com host 192.168.1.5"
    assert {n for _, n, _ in scan_text(text)} == {"email-address", "private-ip"}
    assert scan_text(text, pii=False) == []


def test_allow_token_and_placeholders():
    assert scan_text("password = abcdEFGH12345678xyz  kb-allow-secret") == []
    assert scan_text("token: <your-token-here-please>") == []
    assert scan_text("nothing here\n") == []


def test_line_numbers_and_no_value_echo():
    out = scan_text("ok\nok\nAKIAABCDEFGHIJKLMNOP")
    assert out[0][0] == 3 and "AKIA" not in repr(out)
