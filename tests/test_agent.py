import os
from unittest.mock import patch, MagicMock

import pytest
from openqa_fixer.agent import FixerAgent
from openqa_fixer.sanitizer import DataSanitizer


@pytest.fixture
def mock_agent(tmp_path):
    sanitizer = DataSanitizer()
    fetcher = MagicMock()
    fetcher.cache_dir = str(tmp_path / "cache")
    return FixerAgent(sanitizer, fetcher)


def test_resolve_repo_dir_strips_github_blob(mock_agent):
    # Test that hallucinated web URLs are stripped correctly
    raw_url = "https://github.com/os-autoinst/os-autoinst-distri-opensuse/blob/master/"

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)

        result = mock_agent._resolve_repo_dir(raw_url)

        # Verify the directory name is clean
        assert result.endswith("os-autoinst-distri-opensuse")

        # Verify the actual subprocess call used the CLEANED url, not the blob url
        called_args = mock_run.call_args[0][0]
        assert (
            "https://github.com/os-autoinst/os-autoinst-distri-opensuse" in called_args
        )
        assert "blob" not in called_args[4]


def test_resolve_repo_dir_handles_empty_clone(mock_agent, tmp_path):
    clean_url = "https://github.com/example/repo"
    local_clone = tmp_path / "cache" / "repos" / "repo"
    (local_clone / ".git").mkdir(parents=True)

    with patch("subprocess.run") as mock_run, patch("shutil.rmtree") as mock_rmtree:
        mock_run.return_value = MagicMock(returncode=0)

        mock_agent._resolve_repo_dir(clean_url)

        # Verify the system detected it was broken and called rmtree to wipe it
        mock_rmtree.assert_called_once()
        # Verify it attempted to clone again
        mock_run.assert_called_once()


def test_llm_initialization_failure_is_handled():
    agent = FixerAgent.__new__(FixerAgent)
    agent.llm_backend = "gemini"
    agent.llm_model = "test-model"

    with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}), patch(
        "langchain_google_genai.ChatGoogleGenerativeAI",
        side_effect=RuntimeError("initialization failed"),
    ):
        agent._initialize_llm()

    assert agent.llm is None
