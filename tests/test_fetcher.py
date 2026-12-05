import pytest
import os
from unittest.mock import patch, MagicMock
from openqa_fixer.openqa_fetcher import OpenQAFetcher
from openqa_client.exceptions import RequestError
import requests

def test_fetcher_initialization():
    fetcher = OpenQAFetcher("https://openqa.example.com", insecure=True)
    assert fetcher.insecure is True
    assert fetcher.host == "https://openqa.example.com"

@patch('requests.get')
def test_fallback_direct_download_success(mock_get):
    fetcher = OpenQAFetcher("https://openqa.example.com", insecure=True)
    
    mock_response = MagicMock()
    mock_response.content = b"fake log content"
    mock_response.raise_for_status.return_value = None
    mock_get.return_value = mock_response
    
    save_path = "/tmp/test_log.txt"
    result = fetcher._fallback_direct_download("123", "journal.txt", save_path)
    
    assert result == save_path
    with open(save_path, 'rb') as f:
        assert f.read() == b"fake log content"
    os.remove(save_path)

@patch('requests.get')
def test_fallback_direct_download_404(mock_get):
    fetcher = OpenQAFetcher("https://openqa.example.com", insecure=True)
    
    mock_response = MagicMock()
    mock_response.status_code = 404
    
    # Create the HTTPError correctly using the built-in exceptions
    mock_error = requests.exceptions.HTTPError("404 Not Found")
    mock_error.response = mock_response
    mock_response.raise_for_status.side_effect = mock_error
    
    mock_get.return_value = mock_response
    
    result = fetcher._fallback_direct_download("123", "nonexistent.txt", "/tmp/nonexistent.txt")
    assert result is None
