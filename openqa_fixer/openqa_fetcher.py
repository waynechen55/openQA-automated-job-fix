import os
import logging
import socket
import requests
import urllib3
from openqa_client.client import OpenQA_Client
from openqa_client.exceptions import RequestError

# Enforce a global socket timeout of 15s so opaque SDKs cannot hang the process for 3+ minutes
socket.setdefaulttimeout(15)

logger = logging.getLogger(__name__)


class OpenQAFetcher:
    def __init__(self, host, apibase, insecure=False):
        self.host = host.rstrip("/")
        if not self.host.startswith("http://") and not self.host.startswith("https://"):
            self.host = f"https://{self.host}"
            logger.debug(
                f"No HTTP scheme found in host. Auto-prepending https:// -> {self.host}"
            )

        self.apibase = apibase
        self.insecure = insecure

        if self.insecure:
            logger.warning(
                "SSL verification is globally disabled due to --insecure flag."
            )
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

            # The requests library strictly ignores Python's default SSL context (it uses certifi).
            # To bypass SSL in opaque SDKs that wrap requests (like openqa_client), we MUST monkey-patch.
            _orig_session_request = requests.Session.request

            def _insecure_session_request(*args, **kwargs):
                kwargs["verify"] = False
                return _orig_session_request(*args, **kwargs)

            requests.Session.request = _insecure_session_request

            _orig_api_request = requests.request

            def _insecure_api_request(*args, **kwargs):
                kwargs["verify"] = False
                return _orig_api_request(*args, **kwargs)

            requests.request = _insecure_api_request

        # Initialize the official openQA client.
        logger.debug(f"Initializing OpenQA_Client for {self.host}{self.apibase}")
        # The python openqa_client accepts server as the base URL.
        # It handles credentials via ~/.config/openqa/client.conf internally.
        # Note: openqa_client sometimes strictly expects just the domain without the scheme,
        # but modern versions handle the full URL. We will pass the sanitized self.host.
        self.client = OpenQA_Client(server=self.host)

        # Cache directory setup
        self.cache_dir = os.path.expanduser("~/.openqa-fixer/cache")
        os.makedirs(self.cache_dir, exist_ok=True)
        logger.debug(f"OpenQAFetcher initialized. Cache dir: {self.cache_dir}")

    def _get_job_cache_dir(self, job_id: str) -> str:
        """Returns the absolute path to a specific job's cache directory."""
        job_dir = os.path.join(self.cache_dir, str(job_id))
        os.makedirs(job_dir, exist_ok=True)
        return job_dir

    def fetch_job_details(self, job_id: str) -> dict:
        """Fetches metadata for a specific job."""
        logger.info(f"Fetching metadata for openQA job {job_id}...")

        if self.insecure:
            logger.debug(
                f"Directly using fast fallback for job {job_id} details due to --insecure flag."
            )
            return self._fallback_fetch_job_details(job_id)

        try:
            # Endpoint: /api/v1/jobs/{job_id}
            response = self.client.openqa_request("GET", f"jobs/{job_id}")
            return response.get("job", {})
        except RequestError as e:
            logger.error(f"Failed to fetch job {job_id} details: {e}")
            return self._fallback_fetch_job_details(job_id)
        except requests.RequestException as e:
            logger.error(f"Network/SSL error fetching job {job_id} details: {e}")
            return self._fallback_fetch_job_details(job_id)
        except Exception as e:
            error_str = str(e)
            if (
                "SSL" in error_str
                or "CERTIFICATE_VERIFY_FAILED" in error_str
                or "Max retries" in error_str
            ):
                logger.warning(
                    f"Network/SSL error fetching job {job_id} details (caught via string match). Routing to fallback."
                )
                return self._fallback_fetch_job_details(job_id)
            logger.error(f"Unexpected error fetching job {job_id}: {e}")
            return {}

    def _fallback_fetch_job_details(self, job_id: str) -> dict:
        """Attempts a direct HTTP GET request for job details if the authenticated client fails."""
        logger.debug("Attempting direct HTTP fallback for job details...")
        url = f"{self.host}/api/v1/jobs/{job_id}"
        try:
            response = requests.get(url, timeout=15, verify=not self.insecure)
            response.raise_for_status()
            return response.json().get("job", {})
        except Exception as e:
            logger.error(f"Direct fetch fallback failed for {url}: {e}")
            return {}

    def list_and_fetch_ulogs(self, job_id: str) -> list:
        """
        Lists and downloads all available 'ulogs' (uploaded SUT logs) for a job.
        Returns a list of local file paths to the downloaded logs.
        """
        logger.info(f"Checking for uploaded SUT logs (ulogs) for job {job_id}...")
        try:
            # First, fetch the job details to see what assets are available
            details = self.fetch_job_details(job_id)
            if not details:
                return []

            # openQA typically exposes uploaded logs in the 'ulogs' directory or via the assets API.
            # We will use the client to query the test details
            test_details = {}
            if self.insecure:
                logger.debug(
                    "Bypassing openqa_client for test details due to --insecure flag."
                )
                test_details = self._fallback_fetch_test_details(job_id)
            else:
                try:
                    test_details = self.client.openqa_request("GET", f"tests/{job_id}")
                except Exception as e:
                    error_str = str(e)
                    if (
                        "SSL" in error_str
                        or "CERTIFICATE_VERIFY_FAILED" in error_str
                        or "Max retries" in error_str
                    ):
                        logger.warning(
                            f"Network/SSL error fetching test {job_id} details. Routing to fallback."
                        )
                        test_details = self._fallback_fetch_test_details(job_id)
                    else:
                        logger.error(f"Unexpected error fetching test {job_id}: {e}")

            downloaded_paths = []

            # The structure of openQA responses can vary. Uploaded logs are usually found
            # in test_details['test']['ulogs'] or by scraping the file list.
            test_data = (
                test_details.get("test", {}) if isinstance(test_details, dict) else {}
            )
            ulogs = test_data.get("ulogs", {})

            if not ulogs:
                logger.debug(
                    f"No specific 'ulogs' section found for job {job_id}. Attempting to fetch common system logs directly."
                )
                # Attempt common known logs if the explicit list isn't present
                common_logs = ["journal.txt", "dmesg.txt", "y2log"]
                for log in common_logs:
                    path = self.download_text_log(job_id, f"ulogs/{log}")
                    if path:
                        downloaded_paths.append(path)
                return downloaded_paths

            for log_name, log_meta in ulogs.items():
                logger.info(f"Found uploaded log: {log_name}")
                # The path in openQA is usually 'ulogs/<log_name>'
                path = self.download_text_log(job_id, f"ulogs/{log_name}")
                if path:
                    downloaded_paths.append(path)

            return downloaded_paths

        except Exception as e:
            logger.error(f"Error while attempting to fetch ulogs for job {job_id}: {e}")
            return []

    def _fallback_fetch_test_details(self, job_id: str) -> dict:
        """Attempts a direct HTTP GET request for test details if the authenticated client fails."""
        logger.debug("Attempting direct HTTP fallback for test details...")
        url = f"{self.host}/api/v1/tests/{job_id}"
        try:
            response = requests.get(url, timeout=15, verify=not self.insecure)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.debug(f"Direct fetch fallback returned 404 Not Found for {url}")
            else:
                logger.error(f"Direct fetch fallback failed for {url}: {e}")
            return {}
        except Exception as e:
            logger.error(f"Direct fetch fallback failed for {url}: {e}")
            return {}

    def download_text_log(
        self, job_id: str, log_name: str = "autoinst-log.txt"
    ) -> str | None:
        """
        Downloads a specific text log and caches it locally.
        Returns the absolute path to the cached file, or None if it fails.
        """
        job_dir = self._get_job_cache_dir(job_id)
        cached_file_path = os.path.join(job_dir, log_name.replace("/", "_"))

        # Check if already cached
        if os.path.exists(cached_file_path):
            logger.info(f"Log '{log_name}' for job {job_id} found in cache.")
            return cached_file_path

        logger.info(f"Downloading '{log_name}' for job {job_id}...")

        # If --insecure is set, openqa_client is known to fail and stall on internal CAs;
        # directly execute the fast direct download fallback
        if self.insecure:
            logger.debug(
                f"Directly using fast direct download for {log_name} due to --insecure flag."
            )
            return self._fallback_direct_download(job_id, log_name, cached_file_path)

        try:
            # Construct the raw download URL.
            response = self.client.openqa_request(
                "GET", f"tests/{job_id}/file/{log_name}"
            )

            # Write to cache
            with open(cached_file_path, "wb") as f:
                if isinstance(response, bytes):
                    f.write(response)
                elif isinstance(response, str):
                    f.write(response.encode("utf-8"))
                else:
                    f.write(str(response).encode("utf-8"))

            logger.debug(f"Successfully cached {log_name} at {cached_file_path}")
            return cached_file_path

        except RequestError as e:
            logger.debug(
                f"Failed to download {log_name} via openqa_client: {e}. Trying fallback."
            )
            return self._fallback_direct_download(job_id, log_name, cached_file_path)
        except requests.RequestException as e:
            logger.debug(f"Network/SSL error via openqa_client: {e}. Trying fallback.")
            return self._fallback_direct_download(job_id, log_name, cached_file_path)
        except Exception as e:
            error_str = str(e)
            if (
                "SSL" in error_str
                or "CERTIFICATE_VERIFY_FAILED" in error_str
                or "Max retries" in error_str
            ):
                logger.debug(
                    f"Caught network/SSL error disguised as generic exception. Routing to fallback."
                )
                return self._fallback_direct_download(
                    job_id, log_name, cached_file_path
                )
            logger.error(f"Unexpected error downloading {log_name}: {e}")
            return None

    def _fallback_direct_download(
        self, job_id: str, log_name: str, save_path: str
    ) -> str | None:
        """Attempts a direct HTTP GET request if the authenticated client fails (e.g. for raw text files)."""
        logger.debug("Attempting direct HTTP fallback download...")
        url = f"{self.host}/tests/{job_id}/file/{log_name}"
        try:
            # Enforce 15s timeout to prevent 3-minute connection hangs, and apply verify flag
            response = requests.get(url, timeout=15, verify=not self.insecure)
            response.raise_for_status()
            with open(save_path, "wb") as f:
                f.write(response.content)
            logger.debug(f"Direct download successful for {log_name}")
            return save_path
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.debug(f"File {log_name} not found (404) at {url}")
            else:
                logger.error(f"Direct download fallback failed for {url}: {e}")
            return None
        except requests.RequestException as e:
            logger.error(f"Direct download fallback failed for {url}: {e}")
            return None
