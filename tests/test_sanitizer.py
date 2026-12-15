import pytest
import os
from openqa_fixer.sanitizer import DataSanitizer


def test_sanitizer_initialization():
    sanitizer = DataSanitizer()
    assert not sanitizer.use_local_llm
    assert sanitizer.local_timeout == 240


def test_regex_ip_redaction():
    sanitizer = DataSanitizer()
    text = "Error connecting to 10.200.1.5 on port 80"
    sanitized, redactions = sanitizer._phase1_regex_scrub(text)
    assert "[IP_REDACTED]" in sanitized
    assert "10.200.1.5" not in sanitized
    assert "IPv4 Address" in redactions


def test_regex_internal_domain_redaction():
    sanitizer = DataSanitizer(internal_domains="company.com")
    text = "Access denied at internal.company.com/api"
    sanitized, redactions = sanitizer._phase1_regex_scrub(text)
    assert "[INTERNAL_DOMAIN_REDACTED]" in sanitized
    assert "company.com" not in sanitized


def test_regex_username_and_fqdn_redaction():
    sanitizer = DataSanitizer()
    text = "username='qa-user' host=worker.example.com"

    sanitized, redactions = sanitizer._phase1_regex_scrub(text)

    assert "[USERNAME_REDACTED]" in sanitized
    assert "[FQDN_REDACTED]" in sanitized
    assert "qa-user" not in sanitized
    assert "worker.example.com" not in sanitized
    assert redactions["Username/Account"] == 1
    assert redactions["FQDN/Host"] == 1


def test_full_sanitize_pipeline():
    sanitizer = DataSanitizer()
    text = "My email is admin@example.com and IP is 192.168.1.100"
    result = sanitizer.sanitize(text)
    assert "[EMAIL_REDACTED]" in result
    assert "[IP_REDACTED]" in result
    assert "admin@example.com" not in result
    assert "192.168.1.100" not in result
