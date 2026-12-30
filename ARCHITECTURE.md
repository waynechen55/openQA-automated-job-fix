=============================================================================
             Agentic openQA Job Fixer - High Level Design (As-Built)
=============================================================================

1. GOAL
Create an agentic, automated CLI program to analyze openQA job failures, trace the root cause across backend test modules, and generate production-ready `.patch` files. The system must adhere to the highest SUSE engineering standards, ensuring fixes are organically integrated, universally robust (multi-arch, multi-backend, remote `dst_machine` support), and fully verified.

2. OPERATING MODES & PARITY
* Agentic Mode: Powered by LangChain/LangGraph, the AI autonomously uses tools to download logs, clone repositories, search code, read files, test syntax, and draft patches.
* Traditional Mode (Fallback): A fully functional interactive diagnostic shell. If the agent is halted, lacks credentials, or explicitly aborted, it gracefully degrades to this shell, providing the human engineer with 100% feature parity (commands: `search`, `blame`, `history`, `syntax`, `test`, `vars`, `ls`, `view`, `cat`, `grep`, `ask`, `note`).

3. UNIFIED TOOLBOX ARCHITECTURE
The agent and user share a unified registry of tools:
* Local Repo Tools: `read_repository_code`, `search_codebase`, `git_blame_and_log`.
* Validation Tools: `run_perl_syntax_check`, `execute_unit_tests`.
* OpenQA Diagnostic Tools: `download_openqa_log`, `fetch_sut_logs`, `query_job_details`.
* Remote MCP Tools: Dynamically bridges external Model Context Protocol (MCP) servers (e.g., Bugzilla, OBS) via Stdio, wrapping them in LangChain `@tool` schemas with strict JSON constraints.

4. ZERO-TRUST SECURITY & SANITIZATION PIPELINE
All data ingress and egress points (CLI arguments, API payloads, repo code, MCP outputs) must pass through a multi-layered security and sanitization pipeline to prevent internal data leaks and prompt injection attacks.
* Phase 1 (Static Regex): Redaction of IPs, internal domains, emails, and static token assignments.
* Phase 2 (detect-secrets): Heuristic mathematical engine scrubbing high-entropy cryptographic keys.
* Phase 2.5 (Heuristic Guardrail): Active blocking of massive Base64 payload smuggling and explicit script-kiddie jailbreak signatures.
* Phase 3 (The Semantic Fork):
  * Path A (Local LLM Active): Processes 100% of the massive execution logs and repo code locally, utilizing strict Structured JSON Output (`num_predict`, `json_schema`) and Semantic Density chunking to prevent OOM errors.
  * Path B (Cloud Fallback Pre-Flight Sandbox): If the local LLM is disabled, dynamically evaluates all human-typed conversational inputs (e.g., issue_template.txt) via an isolated Cloud LLM check to neutralize semantic prompt injections *before* main agent execution, utilizing heuristic filters to skip pure URLs.
* Egress Prevention: Outbound web requests and MCP executions actively re-sanitize dynamically generated LLM arguments to prevent hallucinated key exfiltration.
* Fail-Secure & Scunthorpe Dictionary: Security failures immediately redact payloads. Redactions enforce a strict stop-word list to prevent the LLM from corrupting valid stack traces containing the word error.

5. ROBUSTNESS, RESILIENCE & ANTI-LOOP
* Network & Quota Exhaustion (Auto-Resume):
  * HTTP `429 RESOURCE_EXHAUSTED`, `504 DEADLINE_EXCEEDED`, and `ReadTimeout` exceptions do NOT crash the program. The LangGraph agent uses `MemorySaver` checkpointing and True Exponential Backoff to gracefully sleep, wait for quota buckets to refill, and seamlessly resume API streams without losing context.
* Transient Model Bug Handlers:
  * Detects silent, structural `MALFORMED_RESPONSE` API bugs and injects "Active Nudges" into the LangGraph state to force the model to self-correct its formatting without waiting for long network backoffs.
* Dual-Layered Anti-Loop Guardrails:
  * Prevents infinite LLM recursion by tracking exact tool signatures. Blocks agents from alternating between subtly different `search_codebase` queries on the same target file via Saturation Metrics.
* Multimodal List Comprehension:
  * Actively parses advanced LLM `msg.content` arrays to prevent silent string extraction failures on multimodal endpoints.

6. CORE ENGINEERING PRINCIPLES
* Ground-Truth Inspection: No hallucinated patches. The agent must read actual repository code before modifying.
* Organic Integration: Subroutine shadowing is strictly banned. Fixes must extend original functions in-place, preserving naming, arguments (`%args = @_`), and style.
* Multi-Layer Completeness: Patches must address the backend callee, the top-level test caller, and the unit test suite simultaneously.
