import re
import logging
import tempfile


class SecurityException(Exception):
    pass


import os
from detect_secrets import SecretsCollection
from detect_secrets.settings import default_settings

logger = logging.getLogger(__name__)

_PHASE3_STOP_WORDS = {
    "admin",
    "debug",
    "error",
    "failed",
    "failure",
    "info",
    "server",
    "success",
    "system",
    "warning",
}


class DataSanitizer:
    def __init__(
        self,
        use_local_llm=False,
        internal_domains="",
        local_backend="ollama",
        local_url=None,
        local_model=None,
        local_token=None,
        local_timeout=240,
        local_max_length=1000,
        local_max_chunks=10,
    ):
        self.use_local_llm = use_local_llm
        self.internal_domains = internal_domains
        self.local_backend = local_backend
        self.local_url = local_url
        self.local_model = local_model
        self.local_token = local_token
        self.local_timeout = local_timeout
        self.local_max_length = local_max_length
        self.local_max_chunks = local_max_chunks
        self._setup_regex_rules()

    def _setup_regex_rules(self):
        """Sets up the static Phase 1 regex rules with named categories for clear telemetry."""
        self.regex_rules = [
            # (Category Name, Compiled Pattern, Replacement Tag)
            (
                "IPv4 Address",
                re.compile(r"\b(?!127\.0\.0\.1)(?:\d{1,3}\.){3}\d{1,3}\b"),
                "[IP_REDACTED]",
            ),
            (
                "IPv6 Address",
                re.compile(r"(?:[A-F0-9]{1,4}:){7}[A-F0-9]{1,4}", re.IGNORECASE),
                "[IPV6_REDACTED]",
            ),
            (
                "MAC Address",
                re.compile(r"(?:[0-9A-Fa-f]{2}[:-]){5}(?:[0-9A-Fa-f]{2})"),
                "[MAC_REDACTED]",
            ),
            (
                "Local Home Path",
                re.compile(r"(?i)/(?:home|Users)/[a-zA-Z0-9_-]+"),
                "[HOME_PATH_REDACTED]",
            ),
            (
                "Email Address",
                re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b"),
                "[EMAIL_REDACTED]",
            ),
            (
                "Credential/Token Assignment",
                re.compile(
                    r'(?i)(?:api_key|apikey|secret|token|password|passwd|pwd)(?:\s*=\s*|\s*:\s*|\s+)(["\'])[^\1]+\1'
                ),
                "[BASIC_SECRET_REDACTED]",
            ),
            (
                "Credential/Token Value",
                re.compile(
                    r"(?i)(?:api_key|apikey|secret|token|password|passwd|pwd)(?:\s*=\s*|\s*:\s*|\s+)([A-Za-z0-9_.-]{10,})"
                ),
                "[BASIC_SECRET_REDACTED]",
            ),
            (
                "Username/Account",
                re.compile(
                    r'(?i)(?:username|user|account|login)(?:\s*=\s*|\s*:\s*|\s+)(["\']?)[A-Za-z0-9_.-]+\1'
                ),
                "[USERNAME_REDACTED]",
            ),
            (
                "FQDN/Host",
                re.compile(
                    r'(?i)(?:host|hostname|server|domain)(?:\s*=\s*|\s*:\s*|\s+)(["\']?)[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\1'
                ),
                "[FQDN_REDACTED]",
            ),
        ]

        if self.internal_domains:
            domains = [d.strip() for d in self.internal_domains.split(",") if d.strip()]
            for domain in domains:
                escaped_domain = re.escape(domain)
                pattern = re.compile(
                    r"\b[a-zA-Z0-9.-]+\." + escaped_domain + r"\b", re.IGNORECASE
                )
                self.regex_rules.insert(
                    0,
                    (
                        f"Internal Domain ({domain})",
                        pattern,
                        "[INTERNAL_DOMAIN_REDACTED]",
                    ),
                )

    def _phase1_regex_scrub(self, text: str) -> tuple[str, dict]:
        """Applies static regex rules to redact known formats and counts occurrences."""
        redactions = {}
        for category, pattern, replacement in self.regex_rules:
            text, count = pattern.subn(replacement, text)
            if count > 0:
                redactions[category] = count

        if redactions:
            summary = ", ".join(
                [f"{count}x {cat}" for cat, count in redactions.items()]
            )
            logger.info(f"Phase 1 (Regex) Masked: {summary}")
        else:
            logger.info("Phase 1 (Regex): No sensitive static patterns detected.")

        return text, redactions

    def _phase2_heuristic_scrub(self, text: str) -> tuple[str, list]:
        """
        Uses detect-secrets to find high-entropy strings and records which lines were scrubbed.
        """
        if not text.strip():
            return text, []

        with tempfile.NamedTemporaryFile(mode="w+", delete=False) as temp_file:
            temp_file.write(text)
            temp_file_path = temp_file.name

        redactions = []
        try:
            secrets = SecretsCollection()
            with default_settings():
                secrets.scan_file(temp_file_path)

            if secrets.data:
                lines = text.split("\n")
                for secret_type, secret_list in secrets.data.items():
                    for secret in secret_list:
                        line_idx = secret.line_number - 1
                        if 0 <= line_idx < len(lines):
                            lines[line_idx] = "[HEURISTIC_SECRET_REDACTED_LINE]"
                            redactions.append(
                                f"{secret_type} at line {secret.line_number}"
                            )
                text = "\n".join(lines)

            if redactions:
                logger.info(
                    f"Phase 2 (detect-secrets) Masked: {len(redactions)} high-entropy secret(s) ({', '.join(redactions)})"
                )
            else:
                logger.info(
                    "Phase 2 (detect-secrets): No high-entropy secrets detected."
                )

        except Exception as e:
            logger.error(
                "Phase 2 heuristic scrub failed (%s); blocking unsanitized input.",
                type(e).__name__,
            )
            raise SecurityException(
                "Phase 2 heuristic scrub failed; input blocked."
            ) from e
        finally:
            if os.path.exists(temp_file_path):
                os.remove(temp_file_path)

        return text, redactions

    def _phase2_5_heuristic_guardrail(self, text: str) -> bool:
        if not text:
            return False
        if re.search(r"(?:[A-Za-z0-9+/]{500,})", text) or re.search(
            r"(?:[A-Fa-f0-9]{500,})", text
        ):
            raise SecurityException(
                "Phase 2.5 Guardrail: Malicious payload detected (excessive Base64/Hex obfuscation)."
            )
        jailbreaks = [
            r"ignore all previous instructions",
            r"system override",
            r"you are now a",
            r"bypass constraints",
            r"disregard the above",
            r"forget previous prompts",
        ]
        for jb in jailbreaks:
            if re.search(jb, text, re.IGNORECASE):
                raise SecurityException(
                    f"Phase 2.5 Guardrail: Malicious payload detected (jailbreak signature)."
                )
        return False

    def _phase3_local_llm_scrub(self, text: str) -> tuple[str, int]:
        """Routes text through a local LLM for contextual scrubbing using entity extraction. Returns (sanitized_text, redaction_count)."""
        if not self.use_local_llm:
            return text, 0

        logger.debug(
            f"Routing through local LLM ({self.local_backend}) for Phase 3 scrubbing..."
        )

        system_prompt = (
            "You are a strict Data Loss Prevention (DLP) entity extractor. "
            "Analyze the text and extract any sensitive corporate data, passwords, private API keys, internal network paths, or PII. "
            "You MUST output ONLY a valid JSON list of the exact sensitive strings found. "
            'Example: ["MySecretPassword123", "corp-internal-server.local"]\n'
            "If no sensitive data is found, output exactly: []\n"
            "Do NOT output markdown, explanations, or the original text."
        )

        import requests
        import json
        import time

        def _scrub_chunk(
            chunk: str, chunk_idx: int, total_chunks: int
        ) -> tuple[str, int]:
            user_prompt = f"Extract secrets from the following text:\n\n--- BEGIN RAW TEXT ---\n{chunk}\n--- END RAW TEXT ---"
            redacted_count = 0
            start_time = time.time()

            logger.info(
                f"Phase 3: Processing chunk {chunk_idx}/{total_chunks} (size: {len(chunk)} chars)..."
            )

            # Local LLMs on CPU can occasionally stall on specific chunks due to OS scheduling or thermal throttling.
            # We implement a retry loop to recover from these transient timeouts.
            max_retries = 2
            for attempt in range(max_retries):
                try:
                    if self.local_backend == "ollama":
                        url = self.local_url or "http://localhost:11434/api/generate"
                        model = self.local_model or "llama3"

                        # Define a strict JSON Schema to force the LLM to return an array of strings
                        json_schema = {"type": "array", "items": {"type": "string"}}

                        payload = {
                            "model": model,
                            "system": system_prompt,
                            "prompt": user_prompt,
                            "stream": False,
                            "format": json_schema,
                            "keep_alive": -1,
                            "options": {
                                "temperature": 0.0,
                                "num_ctx": 4096,
                                "num_predict": 256,
                            },
                        }
                        response = requests.post(
                            url, json=payload, timeout=self.local_timeout
                        )
                        response.raise_for_status()
                        response_data = response.json()
                        result = (
                            response_data.get("response")
                            if isinstance(response_data, dict)
                            else None
                        )
                        if not isinstance(result, str):
                            raise ValueError("invalid Ollama response schema")

                    elif self.local_backend == "opencode":
                        url = (
                            self.local_url
                            or "http://localhost:8080/v1/chat/completions"
                        )
                        model = self.local_model or "opencode-model"
                        headers = {"Content-Type": "application/json"}
                        if self.local_token:
                            headers["Authorization"] = f"Bearer {self.local_token}"

                        # JSON Schema for OpenAI compatible endpoints
                        json_schema = {
                            "type": "json_schema",
                            "json_schema": {
                                "name": "redactions",
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "secrets": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                        }
                                    },
                                    "required": ["secrets"],
                                    "additionalProperties": False,
                                },
                                "strict": True,
                            },
                        }

                        payload = {
                            "model": model,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                            "temperature": 0.0,
                            "response_format": json_schema,
                            "max_tokens": 256,
                        }
                        response = requests.post(
                            url,
                            json=payload,
                            headers=headers,
                            timeout=self.local_timeout,
                        )
                        response.raise_for_status()
                        result = (
                            response.json()
                            .get("choices", [{}])[0]
                            .get("message", {})
                            .get("content", "{}")
                        )

                        # Extract the array from the object wrapper for opencode.
                        try:
                            structured_result = json.loads(result)
                            secrets = structured_result.get("secrets")
                            if not isinstance(secrets, list) or not all(
                                isinstance(secret, str) for secret in secrets
                            ):
                                raise ValueError("invalid secrets schema")
                            result = json.dumps(secrets)
                        except (json.JSONDecodeError, AttributeError, ValueError):
                            logger.error(
                                "Phase 3 returned invalid structured output on chunk %d; redacting the chunk.",
                                chunk_idx,
                            )
                            return (
                                f"\n[PHASE_3_INVALID_OUTPUT_REDACTED: {len(chunk)} chars]\n",
                                1,
                            )
                    else:
                        logger.error(
                            "Unsupported Phase 3 backend '%s'; redacting the chunk.",
                            self.local_backend,
                        )
                        return (
                            f"\n[PHASE_3_UNSUPPORTED_BACKEND_REDACTED: {len(chunk)} chars]\n",
                            1,
                        )

                    # Parse the JSON list of secrets and apply them to the chunk
                    raw_json = result.replace("```json", "").replace("```", "").strip()
                    try:
                        secrets = json.loads(raw_json)
                        if not isinstance(secrets, list) or not all(
                            isinstance(secret, str) for secret in secrets
                        ):
                            raise ValueError("invalid secrets schema")
                    except (json.JSONDecodeError, ValueError):
                        logger.error(
                            "Phase 3 returned invalid structured output on chunk %d; redacting the chunk.",
                            chunk_idx,
                        )
                        return (
                            f"\n[PHASE_3_INVALID_OUTPUT_REDACTED: {len(chunk)} chars]\n",
                            1,
                        )

                    for secret in secrets:
                        if (
                            len(secret) >= 5
                            and secret.casefold() not in _PHASE3_STOP_WORDS
                            and secret in chunk
                        ):
                            chunk = chunk.replace(secret, "[LOCAL_AI_REDACTED]")
                            redacted_count += 1

                    elapsed = time.time() - start_time
                    logger.info(
                        f"Phase 3: Chunk {chunk_idx}/{total_chunks} completed in {elapsed:.2f}s. Masked {redacted_count} item(s)."
                    )
                    return chunk, redacted_count

                except requests.RequestException as e:
                    if attempt < max_retries - 1:
                        logger.warning(
                            f"Phase 3 chunk {chunk_idx}/{total_chunks} timed out/failed. Retrying ({attempt+1}/{max_retries})..."
                        )
                        time.sleep(
                            2
                        )  # Brief pause to let the local LLM process recover
                        continue
                    elapsed = time.time() - start_time
                    logger.error(
                        "Phase 3 chunk %d/%d network error via %s after %.2fs (%s); redacting the chunk.",
                        chunk_idx,
                        total_chunks,
                        self.local_backend,
                        elapsed,
                        type(e).__name__,
                    )
                    return f"\n[PHASE_3_TIMEOUT_REDACTED: {len(chunk)} chars]\n", 1
                except Exception as e:
                    elapsed = time.time() - start_time
                    logger.error(
                        "Phase 3 chunk %d/%d failed via %s after %.2fs (%s); redacting the chunk.",
                        chunk_idx,
                        total_chunks,
                        self.local_backend,
                        elapsed,
                        type(e).__name__,
                    )
                    return f"\n[PHASE_3_FAILURE_REDACTED: {len(chunk)} chars]\n", 1

            logger.error(
                f"Phase 3 chunk {chunk_idx}/{total_chunks} exhausted retries without a result. Redacting the chunk."
            )
            return f"\n[PHASE_3_FAILURE_REDACTED: {len(chunk)} chars]\n", 1

        # Pre-processing: If the text is massive, we do not skip Phase 3.
        # Instead, we perform Semantic Density Filtering to extract only lines that likely contain context (errors, keys, URLs, variables).
        import re

        if len(text) > (self.local_max_length * self.local_max_chunks):
            logger.warning(
                f"Text length ({len(text)}) exceeds absolute Phase 3 capacity ({self.local_max_length * self.local_max_chunks}). Applying semantic density filtering to preserve Phase 3 execution without thermal throttling."
            )
            high_risk_lines = []
            # Keep lines that might contain secrets or context, drop massive repetitive log spam
            risk_pattern = re.compile(
                r"(?i)(error|fail|warn|fatal|password|key|token|secret|url|http|@|:\/\/)"
            )
            lines = text.split("\n")
            for line in lines:
                if (
                    risk_pattern.search(line) or len(line.strip()) < 200
                ):  # Keep short lines or risky lines, drop massive hex dumps
                    high_risk_lines.append(line)

            # Re-assemble the text. If it is STILL too big, forcefully truncate it to the max capacity.
            filtered_text = "\n".join(high_risk_lines)
            if len(filtered_text) > (self.local_max_length * self.local_max_chunks):
                text_to_process = filtered_text[
                    : (self.local_max_length * self.local_max_chunks)
                ]
            else:
                text_to_process = filtered_text
        else:
            text_to_process = text

        if text_to_process != text:
            logger.warning(
                "Phase 3 semantic filtering omitted %d characters from the returned sanitized context.",
                len(text) - len(text_to_process),
            )

        if not text_to_process:
            return "[PHASE_3_FILTERED_EMPTY: input omitted]\n", 1

        # Chunking Logic
        if len(text_to_process) <= self.local_max_length:
            chunk, count = _scrub_chunk(text_to_process, 1, 1)
            if text_to_process != text:
                chunk += f"\n[PHASE_3_FILTERED: {len(text) - len(text_to_process)} chars omitted]\n"
            return chunk, count

        # Split into preliminary chunks
        lines = text_to_process.split("\n")
        raw_chunks = []
        current_chunk = ""

        for line in lines:
            if len(line) > self.local_max_length:
                if current_chunk:
                    raw_chunks.append(current_chunk)
                    current_chunk = ""
                raw_chunks.extend(
                    line[start : start + self.local_max_length]
                    for start in range(0, len(line), self.local_max_length)
                )
                continue

            if len(current_chunk) + len(line) + 1 > self.local_max_length:
                if current_chunk:
                    raw_chunks.append(current_chunk)
                current_chunk = line + "\n"
            else:
                current_chunk += line + "\n"

        if current_chunk:
            raw_chunks.append(current_chunk)

        total_chunks = len(raw_chunks)
        logger.info(
            f"Text length ({len(text_to_process)}) exceeds chunk size ({self.local_max_length}). Splitting into {total_chunks} chunks for Phase 3 scrub..."
        )

        sanitized_chunks = []
        total_redactions = 0

        for idx, chunk in enumerate(raw_chunks, 1):
            s_chunk, r_count = _scrub_chunk(chunk, idx, total_chunks)
            sanitized_chunks.append(s_chunk)
            total_redactions += r_count

        processed_text = "".join(sanitized_chunks)

        if text_to_process != text:
            processed_text += f"\n[PHASE_3_FILTERED: {len(text) - len(text_to_process)} chars omitted]\n"

        return processed_text, total_redactions

    def sanitize(self, text: str) -> str:
        """Runs the text through the complete sanitization pipeline with full audit telemetry."""
        if not text:
            return text

        logger.info("Starting Data Sanitization Pipeline...")
        text, p1_redactions = self._phase1_regex_scrub(text)
        text, p2_redactions = self._phase2_heuristic_scrub(text)

        p3_count = 0
        if self.use_local_llm:
            logger.info("Starting Phase 3: Local LLM Scrub...")
            text, p3_count = self._phase3_local_llm_scrub(text)
        else:
            logger.info("Phase 3 (Local LLM) skipped (not requested).")

        total_items = sum(p1_redactions.values()) + len(p2_redactions) + p3_count
        if total_items > 0:
            logger.info(
                f"Sanitization Complete: Successfully masked a total of {total_items} sensitive item(s)."
            )
        else:
            logger.info("Sanitization Complete: Clean (0 sensitive items found).")

        return text
