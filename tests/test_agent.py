import pytest
from unittest.mock import patch, MagicMock
from openqa_fixer.agent import FixerAgent
from openqa_fixer.sanitizer import DataSanitizer


@pytest.fixture
def mock_agent():
    sanitizer = DataSanitizer()
    fetcher = MagicMock()
    # Provide a mock cache directory
    fetcher.cache_dir = "/tmp/mock_cache"
    return FixerAgent(sanitizer, fetcher)


def test_resolve_repo_dir_strips_github_blob(mock_agent):
    # Test that hallucinated web URLs are stripped correctly
    raw_url = "https://github.com/os-autoinst/os-autoinst-distri-opensuse/blob/master/"

    with patch("subprocess.run") as mock_run, patch(
        "os.path.exists"
    ) as mock_exists, patch("os.path.isdir") as mock_isdir:
        # Pretend the repo doesn't exist yet, forcing a clone
        mock_exists.return_value = False
        mock_isdir.return_value = False
        mock_run.return_value = MagicMock(returncode=0)

        # We also need to mock fcntl file locking to avoid actual disk IO during test
        with patch("fcntl.flock"):
            with patch("builtins.open"):
                result = mock_agent._resolve_repo_dir(raw_url)

        # Verify the directory name is clean
        assert result.endswith("os-autoinst-distri-opensuse")

        # Verify the actual subprocess call used the CLEANED url, not the blob url
        called_args = mock_run.call_args[0][0]
        assert (
            "https://github.com/os-autoinst/os-autoinst-distri-opensuse" in called_args
        )
        assert "blob" not in called_args[4]


def test_resolve_repo_dir_handles_empty_clone(mock_agent):
    clean_url = "https://github.com/example/repo"

    with patch("subprocess.run") as mock_run, patch(
        "os.path.exists"
    ) as mock_exists, patch("os.path.isdir") as mock_isdir, patch(
        "os.listdir"
    ) as mock_listdir, patch(
        "shutil.rmtree"
    ) as mock_rmtree:

        # Pretend directory exists, but is empty (simulating interrupted run)
        mock_exists.return_value = True
        mock_isdir.return_value = True
        mock_listdir.return_value = [".git"]  # Only contains .git, so it's broken

        mock_run.return_value = MagicMock(returncode=0)

        with patch("fcntl.flock"):
            with patch("builtins.open"):
                mock_agent._resolve_repo_dir(clean_url)

        # Verify the system detected it was broken and called rmtree to wipe it
        mock_rmtree.assert_called_once()
        # Verify it attempted to clone again
        mock_run.assert_called_once()
