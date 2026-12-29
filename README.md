# 🤖 Agentic openQA Job Fixer

![Python Version](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-Apache%202.0-green)
![CI Pipeline](https://github.com/os-autoinst/openQA-automated-job-fix/actions/workflows/ci.yml/badge.svg)

An intelligent, secure, and fully autonomous CLI engineering assistant designed to triage **openQA job failures**, trace root causes across complex backend test modules, and generate production-ready code patches.

Debugging enterprise-grade openQA failures is notoriously difficult—it often requires cross-referencing multi-gigabyte log files, navigating deeply nested Perl testing frameworks, and hunting through remote GitHub repositories. This tool acts as a senior automation engineer, orchestrating the entire lifecycle (Research -> Triage -> Code -> Validate) autonomously.

---

## 🌟 Distinguished Features

### 🛡️ Zero-Trust Data Sanitization (3-Phase Pipeline)
Because the agent processes internal corporate logs and user triage notes, security is our primary mandate. **No raw data ever reaches the cloud unscrubbed.** Every CLI argument, API response, and file read passes through a strict [Fail-Secure](SECURITY.md) pipeline:
1. **Static Regex:** Instantly strips IPs, emails, and dynamically configured internal domains (`--internal-domains`).
2. **Heuristic Engine:** Utilizes Yelp's `detect-secrets` to eliminate high-entropy hashes, passwords, and API keys.
3. **Phase 2.5 Heuristic Guardrails:** Instantly blocks Base64 payload smuggling and exact-match jailbreak prompt injections.
4. **The Semantic Fork (Phase 3):**
   - **Local AI Scrubbing:** If enabled, routes all files and logs through a local, on-device LLM (e.g., Ollama) acting as a Generative Entity Extractor to redact contextual secrets.
   - **Cloud Pre-Flight Sandbox:** If local AI is disabled, dynamically extracts human conversational inputs and isolates them in a cloud sandbox to neutralize semantic prompt injections before agent execution.
5. **Egress Prevention:** All outbound tool requests (web fetching, MCP integrations) actively resanitize LLM-generated arguments to prevent data exfiltration.

### 🧠 Autonomous, Grounded Code Generation
The LLM does not hallucinate patches. The agent utilizes a **Unified Toolbox** to operate exactly like a human:
- 🔍 **Safe Codebase Caching:** Shallow-clones GitHub repositories using `fcntl` filesystem locks and 300s timeouts, avoiding race conditions and IO stalls. Auto-corrects hallucinated GitHub web URLs to proper clone endpoints.
- 📖 **WAF-Bypassing Web Fetching:** Spoofs User-Agents and utilizes `curl` fallback paths to bypass JA3 TLS fingerprinting on strict wikis (e.g. MediaWiki, Cloudflare).
- 🧪 **Validation Loop:** Checks syntax (`perl -cw`) and runs unit tests (`prove`) against its own drafted code before presenting the final `.patch` file.
- 🔄 **Auto-Resume Checkpointing:** The agent is impervious to HTTP 429 and HTTP 504 limits. Using True Exponential Backoff and memory checkpointing, the agent intelligently sleeps and automatically resumes exactly where it left off without losing context.
- 🛑 **Dual-Layered Anti-Loop Guardrails:** Features strict state saturation tracking, preventing agents from getting stuck repeating searches across the same target file.

### 💻 Dual-Mode Parity (Interactive Fallback)
If the AI hits an API quota, lacks permissions, or gets confused, it **gracefully degrades into Traditional Mode**—a fully-featured interactive diagnostic shell. You get the exact same toolset the AI uses: `search`, `blame`, `syntax`, `test`, `grep`, `vars`, and `view`.

### 🔌 Universal MCP Support
Extensible by design, the agent dynamically integrates with external [Model Context Protocol (MCP)](https://modelcontextprotocol.io) servers via `--mcp-config`. Securely grant the agent access to Bugzilla, Jira, or Open Build Service (OBS) without hardcoding custom integrations.

### 💾 Telemetry & Persistent Memory
- **Full Traceability:** 100% of terminal output is streamed and logged to `logs/execution.log` for debugging and auditing.
- **Architectural Learning:** Discovered fixes and architectural quirks are permanently recorded in `~/.openqa-fixer/lessons_learned.json` and fed into future prompts.

---

## 🚀 Getting Started

### Prerequisites
- Linux or macOS with Python 3.11+
- `git`, `perl`, and `curl` installed.
- **Google Cloud ADC** (run `gcloud auth application-default login`) OR export your `GOOGLE_API_KEY`.

### Quick Setup
You do not need to manage virtual environments manually. The bootstrap script detects your OS, installs `python3-venv`, and isolates dependencies.

```bash
git clone https://github.com/your-org/openQA-automated-job-fix.git
cd openQA-automated-job-fix
chmod +x run.sh
```

---

## 🛠️ Typical Usage

**1. Heavily Verified / Production Usage (Most Common):**
This is the heavily tested, production-grade command providing maximum privacy and robustness via local sanitizers and SSL bypasses:
```bash
./run.sh \
  --issue-template /path/issue_template.txt \
  --insecure \
  --llm-backend gemini \
  --llm-model gemini-2.5-pro \
  --openqa-host openqa.example.com \
  --agent-max-turns 50 \
  --use-local-sanitizer \
  --local-sanitizer-backend ollama \
  --local-sanitizer-model gpt-oss \
  --local-sanitizer-timeout 240
```

**2. Fast Triage (Direct Job ID & Internal Domain Scrubbing):**
```bash
./run.sh \
  --main-point "Systemd-boot config failure" \
  --openqa-job "25821541" \
  --internal-domains "company.com,internal.org"
```

---

## ⚙️ CLI Arguments Reference

| Argument | Description | Default |
| :--- | :--- | :--- |
| **Input & Context** | | |
| `--issue-template` | Path to a text file mapping to all context arguments (Recommended). | `None` |
| `--main-point` | Core failure summary. | `""` |
| `--issue-triage` | Your initial judgment/triage notes. | `None` |
| `--reproducer` | Text instructions or path to an executable reproducer script. | `None` |
| `--workaround` | Text description of a known workaround. | `None` |
| `--must-do` | Strict constraints the agent MUST perform. | `None` |
| `--must-not-do` | Strict constraints the agent MUST NOT perform. | `None` |
| **Log Targeting** | | |
| `--openqa-job` | Comma-separated list of failed openQA job links/IDs. | `None` |
| `--issue-log` | Absolute path to a local log file (if not using openQA IDs). | `None` |
| `--issue-pattern` | Error message string to grep for in local logs. | `None` |
| **Agent Configuration** | | |
| `--llm-backend` | Cloud LLM provider (`gemini`, `claude`, `anthropic`, or `openai`). | `gemini` |
| `--llm-model` | Cloud LLM model to use. `--model-name` remains a legacy alias. | `gemini-3.1-pro-preview` |
| `--agent-max-turns` | Max iterations the agent can run before dropping to Traditional Mode. | `25` |
| `--mcp-config` | Path to JSON config defining MCP servers (like Claude Desktop). | `None` |
| **OpenQA API Auth** | | |
| `--openqa-host` | Target host. | `http://localhost` |
| `--openqa-apikey` | API Key (falls back to `~/.config/openqa/client.conf`). | `None` |
| `--openqa-apisecret`| API Secret (falls back to `~/.config/openqa/client.conf`). | `None` |
| `--insecure` | Bypass SSL certificate verification for openQA SDK network issues. | `False` |
| **Sanitizer & Privacy** | | |
| `--internal-domains`| Comma-separated list of proprietary domains to regex redact. | `""` |
| `--use-local-sanitizer`| Enable Phase 3 local LLM entity extraction. | `False` |
| `--local-sanitizer-backend`| Backend for Phase 3 scrub (`ollama` or `opencode`). | `ollama` |
| `--local-sanitizer-model`| Local LLM model name. | `llama3` |
| `--local-sanitizer-timeout`| Timeout for local LLM requests in seconds. | `240` |
| `--local-sanitizer-max-chunks`| Prevent CPU thermal throttling by truncating massive files logically. | `10` |

---

## 📁 Directory Structure

```text
openQA-automated-job-fix/
├── openqa_fixer/             # Core application code
│   ├── main.py               # CLI entrypoint, argument parsing, Stream Teeing
│   ├── agent.py              # LangGraph Agent, Tools, Traditional Mode Shell, MCP bridge
│   ├── openqa_fetcher.py     # OpenQA API client, SDK Fast-Paths, Log downloading
│   └── sanitizer.py          # 3-Phase Zero-Trust DLP sanitization engine
├── tests/                    # Pytest unit tests
│   └── test_sanitizer.py     # Coverage for regex & heuristic masking
├── .github/                  # CI/CD and automation
│   ├── workflows/ci.yml      # Automated flake8, black, pytest pipeline
│   └── dependabot.yml        # Monthly dependency updates
├── fixes/                    # Output directory where generated .patch files are saved
├── logs/                     # Local output directory for execution.log
├── ~/.openqa-fixer/cache/    # (Created at runtime) Cloned repos and downloaded logs
├── run.sh                    # OS-aware virtual environment bootstrap script
├── issue_template.txt        # Fillable template for structured AI prompting
├── ARCHITECTURE.md           # Engineering principles & As-Built system design
├── GEMINI.md                 # Rules ensuring strict AI agent behavior (no shadowing)
└── SKILL.md                  # Instructions for AI assistants maintaining this codebase
```

---

## 🏗️ Architecture & Philosophy

This project enforces strict engineering mandates designed to create high-quality, organic code integrations:
- **No Subroutine Shadowing:** The agent is explicitly banned from duplicating functions. It must trace failures back to their native modules (e.g., `lib/backend_utils.pm`) and modify them in-place.
- **Fail-Secure Telemetry:** If a local AI redaction fails, the chunk is permanently deleted. Zero data leakage is guaranteed.

For a deeper dive into the system's design, concurrency locks, and network fallbacks, read the [High-Level Architecture (ARCHITECTURE.md)](ARCHITECTURE.md).

## 🤝 Contributing & Security
- Want to contribute? Check out our [Contributing Guidelines](CONTRIBUTING.md).
- Found a vulnerability in the data sanitizer? Please read our [Security Policy](SECURITY.md) for private disclosure instructions.

---
*Licensed under the [Apache License 2.0](LICENSE).*
