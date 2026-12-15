import argparse
import sys
import logging
from colorama import init, Fore, Style

# Initialize colorama for colored terminal output
init(autoreset=True)

import os
import re

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")


class TeeStream:
    """Mirrors stream writes to both the original console stream and the log file."""

    def __init__(self, original_stream, log_file_path):
        self.original_stream = original_stream
        self.log_file = open(log_file_path, "a", encoding="utf-8")

    def write(self, data):
        self.original_stream.write(data)
        # Strip ANSI escape codes (colors) so the log file remains clean text
        clean_data = ANSI_ESCAPE.sub("", data)
        self.log_file.write(clean_data)
        self.log_file.flush()

    def flush(self):
        self.original_stream.flush()
        self.log_file.flush()

    def isatty(self):
        return getattr(self.original_stream, "isatty", lambda: False)()

    def fileno(self):
        return self.original_stream.fileno()

    @property
    def encoding(self):
        return getattr(self.original_stream, "encoding", "utf-8")


def setup_logger(log_level, verbose):
    """Sets up the global logging configuration and tees all stdout/stderr to file."""
    log_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "execution.log")

    # Mirror both stdout and stderr so ALL prints, library outputs, and tracebacks hit the log
    sys.stdout = TeeStream(sys.stdout, log_file)
    sys.stderr = TeeStream(sys.stderr, log_file)

    level = (
        logging.DEBUG if verbose else getattr(logging, log_level.upper(), logging.INFO)
    )
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(formatter)

    logging.basicConfig(level=level, handlers=[console_handler])
    logger = logging.getLogger("openqa_fixer")

    # Print the log location directly to the console in green so the user knows where it is
    print(
        Fore.GREEN
        + f"Logging initialized. All screen output is mirrored to: {log_file}"
    )

    return logger


def parse_args():
    parser = argparse.ArgumentParser(
        description="Agentic openQA Job Fixer - Automate analysis and patching for openQA failures."
    )

    # Core Issue Info
    parser.add_argument("--main-point", type=str, help="Failure summary.")
    parser.add_argument(
        "--issue-pattern",
        type=str,
        help="Error message text or absolute path to a file containing it.",
    )
    parser.add_argument(
        "--issue-log",
        type=str,
        help="Absolute path to the primary log file containing the error.",
    )

    # Additional Context
    parser.add_argument(
        "--extra-log",
        type=str,
        help="Comma-separated list of absolute paths to additional helpful log files.",
    )
    parser.add_argument(
        "--issue-triage",
        type=str,
        help="Your initial judgment/triage text about the failure.",
    )
    parser.add_argument(
        "--multi-modal-log",
        type=str,
        help="Comma-separated list of absolute paths to screenshots/images.",
    )
    parser.add_argument(
        "--all-cases",
        type=str,
        help="Comma-separated list of absolute paths/urls of all repositories/files related to the failure.",
    )
    parser.add_argument(
        "--reproducer",
        type=str,
        help="Text instructions or absolute path to an executable reproducer script.",
    )
    parser.add_argument(
        "--extra-source",
        type=str,
        help="Comma-separated list of any other sources of information.",
    )
    parser.add_argument(
        "--workaround",
        type=str,
        help="Text description of a known workaround to pass the failure.",
    )

    # Template
    parser.add_argument(
        "--issue-template",
        type=str,
        help="Absolute path to a text file containing all above information as a template.",
    )

    # OpenQA Specific
    parser.add_argument(
        "--openqa-job",
        type=str,
        help="Comma-separated list of failed openQA job links/IDs.",
    )
    parser.add_argument(
        "--openqa-apibase",
        type=str,
        default="/api/v1",
        help="API base, defaults to /api/v1",
    )
    parser.add_argument(
        "--openqa-apikey",
        type=str,
        help="API key. Prefer config file or env variables.",
    )
    parser.add_argument(
        "--openqa-apisecret",
        type=str,
        help="API secret. Prefer config file or env variables.",
    )
    parser.add_argument(
        "--openqa-host",
        type=str,
        default="http://localhost",
        help="Target host, defaults to http://localhost",
    )

    # Execution & Constraints
    parser.add_argument(
        "--verbose", action="store_true", help="Enable verbose execution logging."
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Set the log level.",
    )
    parser.add_argument(
        "--must-do", type=str, help="Constraints/actions the agent MUST perform."
    )
    parser.add_argument(
        "--must-not-do",
        type=str,
        help="Constraints/actions the agent MUST NOT perform.",
    )

    # Model and Limits
    parser.add_argument(
        "--llm-backend",
        type=str,
        default="gemini",
        choices=["gemini", "claude", "openai", "anthropic"],
        help="Cloud LLM backend to use (default: gemini).",
    )
    parser.add_argument(
        "--llm-model",
        "--model-name",
        dest="llm_model",
        type=str,
        default="gemini-3.1-pro-preview",
        help="Cloud LLM model to use (default: gemini-3.1-pro-preview). --model-name is a legacy alias.",
    )
    parser.add_argument(
        "--agent-max-turns",
        type=int,
        default=25,
        help="Maximum number of turns/iterations for the agent.",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        help="Hard limit on total token usage. Soft warning at 80%%.",
    )

    # Advanced Security Features
    parser.add_argument(
        "--use-local-sanitizer",
        action="store_true",
        help="Attempt to route data through a local LLM for enhanced data scrubbing before cloud transmission.",
    )
    parser.add_argument(
        "--internal-domains",
        type=str,
        default="",
        help="Comma-separated list of internal domains to redact (e.g., 'company.com,internal.org').",
    )
    parser.add_argument(
        "--local-sanitizer-backend",
        type=str,
        default="ollama",
        choices=["ollama", "opencode"],
        help="Backend to use for Phase 3 local LLM sanitization.",
    )
    parser.add_argument(
        "--local-sanitizer-url",
        type=str,
        help="URL for the local LLM (defaults: localhost:11434 for ollama, localhost:8080/v1 for opencode).",
    )
    parser.add_argument(
        "--local-sanitizer-model",
        type=str,
        help="Model name for the local LLM (defaults: llama3 for ollama).",
    )
    parser.add_argument(
        "--local-sanitizer-token",
        type=str,
        help="Auth token for opencode or other local LLMs if required.",
    )
    parser.add_argument(
        "--local-sanitizer-timeout",
        type=int,
        default=240,
        help="Timeout in seconds for local LLM requests.",
    )
    parser.add_argument(
        "--local-sanitizer-max-length",
        type=int,
        default=1000,
        help="Max string length per chunk into Phase 3 scrub to prevent local LLM timeout/OOM.",
    )
    parser.add_argument(
        "--local-sanitizer-max-chunks",
        type=int,
        default=10,
        help="Hard limit on total chunks processed by local LLM to prevent hours-long CPU thermal throttling.",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable SSL certificate verification for openQA server requests (useful for internal CAs).",
    )

    # MCP Integration
    parser.add_argument(
        "--mcp-config",
        type=str,
        help="Absolute path to a JSON configuration file defining MCP servers (similar to Claude Desktop).",
    )

    return parser.parse_args()


def parse_issue_template(
    template_path: str, args: argparse.Namespace, logger: logging.Logger
):
    """Parses the issue_template.txt file and injects values into the args namespace."""
    if not os.path.exists(template_path):
        logger.error(f"Template file not found at: {template_path}")
        return False

    logger.info(f"Parsing issue template from: {template_path}")
    try:
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()

        # Regex to match blocks like [MAIN_POINT]\n data... \n\n[NEXT_BLOCK]
        # It ignores lines starting with #
        blocks = re.split(r"\[([A-Z_]+)\]", content)

        # blocks[0] is everything before the first tag, skip it.
        # blocks[1::2] are the tag names (e.g., MAIN_POINT)
        # blocks[2::2] are the contents
        for i in range(1, len(blocks), 2):
            key = blocks[i].lower()
            raw_value = blocks[i + 1]

            # Clean up value: remove comments, strip whitespace
            clean_lines = [
                line
                for line in raw_value.split("\n")
                if not line.strip().startswith("#")
            ]
            clean_value = "\n".join(clean_lines).strip()

            if clean_value:
                # Only override if the user didn't explicitly pass the flag on the CLI
                if not getattr(args, key, None):
                    setattr(args, key, clean_value)
                    logger.debug(f"Loaded {key.upper()} from template.")

        return True
    except Exception as e:
        logger.error(f"Error parsing template {template_path}: {e}")
        return False


def validate_args(args, logger):
    """Ensures minimum required arguments are provided based on the design doc."""
    if args.issue_template:
        if not parse_issue_template(args.issue_template, args, logger):
            return False

    if args.openqa_job:
        logger.info(
            f"OpenQA job provided ({args.openqa_job}). Proceeding with openQA analysis mode."
        )
        return True

    # If no openQA job, user must provide the basic tri-factor
    if not (args.main_point and args.issue_pattern and args.issue_log):
        logger.error(
            "If --openqa-job is not provided, you MUST provide --main-point, --issue-pattern, and --issue-log."
        )
        return False

    return True


from sanitizer import DataSanitizer
from openqa_fetcher import OpenQAFetcher
from agent import FixerAgent


def print_execution_banner(args, logger):
    """Prints a highly visible, color-coded execution banner summarizing the run configuration."""
    from colorama import Fore, Back, Style

    banner = f"""
{Fore.CYAN}{Style.BRIGHT}================================================================================{Style.RESET_ALL}
{Fore.WHITE}{Back.BLUE}{Style.BRIGHT}                 🤖 AGENTIC openQA JOB FIXER - EXECUTION START                {Style.RESET_ALL}
{Fore.CYAN}{Style.BRIGHT}================================================================================{Style.RESET_ALL}
{Fore.YELLOW}{Style.BRIGHT}This autonomous agent will analyze the failure, clone repositories, and draft
a production-ready code patch using the following configuration:{Style.RESET_ALL}

{Fore.GREEN}{Style.BRIGHT}[ TARGET INFRASTRUCTURE ]{Style.RESET_ALL}
{Fore.CYAN}openQA Host:{Style.RESET_ALL}      {args.openqa_host}
{Fore.CYAN}openQA Job(s):{Style.RESET_ALL}    {args.openqa_job if args.openqa_job else 'N/A (Local Logs)'}
{Fore.CYAN}SSL Verification:{Style.RESET_ALL} {'BYPASSED (--insecure)' if args.insecure else 'Enabled'}

{Fore.GREEN}{Style.BRIGHT}[ LLM BACKEND ]{Style.RESET_ALL}
{Fore.CYAN}Cloud Provider:{Style.RESET_ALL}   {args.llm_backend.upper()}
{Fore.CYAN}Model Selected:{Style.RESET_ALL}   {args.llm_model}
{Fore.CYAN}Max Agent Turns:{Style.RESET_ALL}  {args.agent_max_turns}

{Fore.GREEN}{Style.BRIGHT}[ ZERO-TRUST DATA SANITIZATION ]{Style.RESET_ALL}
{Fore.CYAN}Phase 1 (Regex):{Style.RESET_ALL}  ACTIVE (Redacting IPs, Emails, Passwords, FQDNs)
{Fore.CYAN}Phase 2 (Yelp):{Style.RESET_ALL}   ACTIVE (detect-secrets high-entropy scrubbing)
{Fore.CYAN}Phase 3 (LLM):{Style.RESET_ALL}    {'ACTIVE (' + str(args.local_sanitizer_backend).upper() + ' via ' + str(args.local_sanitizer_model) + ')' if args.use_local_sanitizer else 'DISABLED'}
{Fore.CYAN}Custom Domains:{Style.RESET_ALL}   {args.internal_domains if args.internal_domains else 'None'}
{Fore.CYAN}Output Redaction:{Style.RESET_ALL} ACTIVE (All patches double-sanitized before save)

{Fore.GREEN}{Style.BRIGHT}[ INPUT CONTEXT ]{Style.RESET_ALL}
{Fore.CYAN}Main Point:{Style.RESET_ALL}       {args.main_point[:80] + '...' if args.main_point and len(args.main_point) > 80 else args.main_point}
{Fore.CYAN}Issue Template:{Style.RESET_ALL}   {args.issue_template if args.issue_template else 'Not Provided'}
{Fore.CYAN}{Style.BRIGHT}================================================================================{Style.RESET_ALL}
"""
    print(banner)
    logger.info("Execution Banner Printed.")


def main():
    args = parse_args()
    logger = setup_logger(args.log_level, args.verbose)

    logger.info("Starting Agentic openQA Job Fixer...")

    if not validate_args(args, logger):
        sys.exit(1)

    print_execution_banner(args, logger)

    print(Fore.GREEN + "Initialization successful! Ready to begin analysis.")

    # Initialize components
    sanitizer = DataSanitizer(
        use_local_llm=args.use_local_sanitizer,
        internal_domains=args.internal_domains,
        local_backend=args.local_sanitizer_backend,
        local_url=args.local_sanitizer_url,
        local_model=args.local_sanitizer_model,
        local_token=args.local_sanitizer_token,
        local_timeout=args.local_sanitizer_timeout,
        local_max_length=args.local_sanitizer_max_length,
        local_max_chunks=args.local_sanitizer_max_chunks,
    )
    fetcher = OpenQAFetcher(
        host=args.openqa_host, apibase=args.openqa_apibase, insecure=args.insecure
    )

    # Initialize and run agent
    agent = FixerAgent(
        sanitizer=sanitizer,
        fetcher=fetcher,
        llm_backend=args.llm_backend,
        llm_model=args.llm_model,
        mcp_config_path=args.mcp_config,
    )
    agent.run(args)


if __name__ == "__main__":
    main()
