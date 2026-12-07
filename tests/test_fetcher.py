import pytest
import os
from unittest.mock import patch, MagicMock
from openqa_fixer.openqa_fetcher import OpenQAFetcher
import requests


@pytest.fixture
def fetcher():
    with patch("openqa_fixer.openqa_fetcher.OpenQA_Client"):
        return OpenQAFetcher(
            "https://openqa.example.com", apibase="/api/v1", insecure=True
        )


def test_fetcher_initialization(fetcher):
    assert fetcher.insecure is True
    assert fetcher.host == "https://openqa.example.com"


@patch("requests.get")
def test_fallback_direct_download_success(mock_get, fetcher, tmp_path):
    mock_response = MagicMock()
    mock_response.content = b"fake log content"
    mock_response.raise_for_status.return_value = None
    mock_get.return_value = mock_response

    save_path = str(tmp_path / "test_log.txt")
    result = fetcher._fallback_direct_download("123", "journal.txt", save_path)

    assert result == save_path
    with open(save_path, "rb") as f:
        assert f.read() == b"fake log content"
    os.remove(save_path)


@patch("requests.get")
def test_fallback_direct_download_404(mock_get, fetcher, tmp_path):
    mock_response = MagicMock()
    mock_response.status_code = 404

    # Create the HTTPError correctly using the built-in exceptions
    mock_error = requests.exceptions.HTTPError("404 Not Found")
    mock_error.response = mock_response
    mock_response.raise_for_status.side_effect = mock_error

    mock_get.return_value = mock_response

    result = fetcher._fallback_direct_download(
        "123", "nonexistent.txt", str(tmp_path / "nonexistent.txt")
    )
    assert result is None
