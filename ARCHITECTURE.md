=============================================================================
             Agentic openQA Job Fixer - High Level Design (As-Built)
=============================================================================

1. GOAL
Create an agentic, automated CLI program to analyze openQA job failures, trace the root cause across backend test modules, and generate production-ready `.patch` files. The system must adhere to the highest SUSE engineering standards, ensuring fixes are organically integrated, universally robust (multi-arch, multi-backend, remote `dst_machine` support), and fully verified.

2. OPERATING MODES & PARITY
* Agentic Mode: Powered by LangChain/LangGraph, the AI autonomously uses tools to download logs, clone repositories, search code, read files, test syntax, and draft patches.
* Traditional Mode (Fallback): A fully functional interactive diagnostic shell. If the agent hits a token limit, lacks credentials, or encounters a fatal error, it gracefully degrades to this shell, providing the human engineer with 100% feature parity (commands: `search`, `blame`, `history`, `syntax`, `test`, `vars`, `ls`, `view`, `cat`, `grep`, `ask`, `note`).

3. UNIFIED TOOLBOX ARCHITECTURE
The agent and user share a unified registry of tools:
* Local Repo Tools: `read_repository_code`, `search_codebase`, `git_blame_and_log`.
* Validation Tools: `run_perl_syntax_check`, `execute_unit_tests`.
* OpenQA Diagnostic Tools: `download_openqa_log`, `fetch_sut_logs`, `query_job_details`.
* Remote MCP Tools: Dynamically bridges external Model Context Protocol (MCP) servers (e.g., Bugzilla, OBS) via Stdio, wrapping them in LangChain `@tool` schemas with strict JSON constraints.

4. ZERO-TRUST SECURITY & SANITIZATION
All data ingress points (CLI arguments, API payloads, repo code, MCP outputs) must pass through a strict 3-Phase Sanitization Pipeline before touching the LLM or execution log:
* Phase 1 (Static): Regex redaction of IPs, internal domains, emails, and token assignments.
* Phase 2 (Heuristic): `detect-secrets` integration for high-entropy cryptographic keys.
* Phase 3 (Contextual Local LLM): Generative Entity Extraction using local models (Ollama/Opencode). Implements Semantic Density Filtering and chunking to prevent OOM/timeouts. 
* Fail-Secure: If a phase fails, the chunk is permanently redacted to guarantee zero leakage.

5. ROBUSTNESS & RESILIENCE
* Network & SSL: Enforces global socket timeouts (15s), fast-path direct fallbacks for opaque SDKs (like `openqa_client`), and strict SSL context overrides for `--insecure` operations.
* Subprocesses & WAFs: Uses `curl` fallbacks to bypass JA3 TLS fingerprinting on strict wikis (e.g., MediaWiki). Uses filesystem locks and normalized inputs to prevent Git clone race conditions.
* CPU Resource Management: Prevents local LLMs from melting host CPUs by enforcing `num_ctx`, `keep_alive=-1`, deterministic JSON schema output (`num_predict: 256`), and retry loops.

6. LEARNING & REFLECTION
* Telemetry: Screen-to-Log stream teeing captures all outputs (including ANSI-stripped tracebacks and prints) to `logs/execution.log`. Tool boundaries explicitly log inputs and outcomes.
* Persistent Memory: Technical lessons are written to `lessons_learned.json` and injected into future agent prompts. Architectural rules are codified in `GEMINI.md`.

7. CORE ENGINEERING PRINCIPLES
* Ground-Truth Inspection: No hallucinated patches. The agent must read actual repository code before modifying.
* Organic Integration: Subroutine shadowing is strictly banned. Fixes must extend original functions in-place, preserving naming, arguments (`%args = @_`), and style.
* Multi-Layer Completeness: Patches must address the backend callee, the top-level test caller, and the unit test suite simultaneously.