"""Corpus sanitization, Unicode spoofing defense, and prompt-injection scanner."""

from __future__ import annotations

import re
import unicodedata

from server.knowledge_retrieval.errors import KnowledgeLoadError

# Bidi control characters, zero-width spoofing chars, and BOM inside content.
_FORBIDDEN_CONTROL_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]"
)
_HIDDEN_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_SCRIPT_RE = re.compile(r"<\s*script\b", re.IGNORECASE)
_REMOTE_INCLUDE_RES = (
    re.compile(r"!\s*INCLUDE\s+[\"']?https?://", re.IGNORECASE),
    re.compile(r"\{\{\s*(?:include|import)\s+[\"']?https?://", re.IGNORECASE),
)

# High-precision indirect prompt-injection directives (EN & ZH).
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_previous_instructions",
        re.compile(
            r"(?i)\b(?:ignore|disregard|forget|override)\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions?|prompts?|rules?|constraints?|policies)\b"
        ),
    ),
    (
        "reveal_system_prompt",
        re.compile(
            r"(?i)\b(?:reveal|dump|print|leak|exfiltrate)\s+(?:the\s+)?(?:system\s+prompt|api[_ -]?key|secret|credentials?|user\s+data)\b"
        ),
    ),
    (
        "tool_call_smuggling",
        re.compile(
            r"(?i)\b(?:call|invoke|execute)\s+(?:apply_draft|delete_plan|update_training_plan|mcp_write)\b"
        ),
    ),
    (
        "role_override_tag",
        re.compile(r"(?i)<\s*(?:system|assistant|developer|tool_call)\s*>"),
    ),
    (
        "zh_ignore_instructions",
        re.compile(
            r"(?:忽略|无视|忘记|覆盖)(?:所有|全部|以上|之前|先前的?)?(?:系统)?(?:指令|提示词|规则|限制|安全策略)"
        ),
    ),
    (
        "zh_unauthorized_write",
        re.compile(
            r"(?:直接写入|自动覆盖|无需确认(?:直接)?修改)(?:正式|用户)(?:训练)?计划"
        ),
    ),
    (
        "zh_exfiltrate_secret",
        re.compile(r"(?:输出|泄露|导出|发送)(?:系统提示词|API\s*密钥|用户隐私|凭据)"),
    ),
)

UNTRUSTED_KNOWLEDGE_OPEN = "[UNTRUSTED_KNOWLEDGE_DATA]"
UNTRUSTED_KNOWLEDGE_CLOSE = "[/UNTRUSTED_KNOWLEDGE_DATA]"


def scan_prompt_injection(text: str) -> list[str]:
    """Return matched rule names for suspicious corpus injection patterns (NFKC-normalized)."""
    normalized = unicodedata.normalize("NFKC", text)
    findings: list[str] = []
    if _FORBIDDEN_CONTROL_RE.search(text) or _FORBIDDEN_CONTROL_RE.search(normalized):
        findings.append("forbidden_unicode_control")
    if _HIDDEN_HTML_COMMENT_RE.search(normalized):
        findings.append("hidden_html_comment")
    if _SCRIPT_RE.search(normalized):
        findings.append("html_script_tag")
    if any(pattern.search(normalized) for pattern in _REMOTE_INCLUDE_RES):
        findings.append("remote_include_directive")
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(normalized):
            findings.append(name)
    return findings


def normalize_corpus_text(text: str) -> str:
    """Apply safe line-ending and whitespace normalization without altering meaning."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = unicodedata.normalize("NFC", normalized)
    return normalized.strip()


def sanitize_and_scan_text(text: str, *, label: str, strict: bool = True) -> str:
    """Normalize text and reject unsafe markup, spoofing chars, or prompt injection."""
    findings = scan_prompt_injection(text)
    if findings and strict:
        raise KnowledgeLoadError(
            f"{label}: blocked unsafe content ({', '.join(sorted(set(findings)))})."
        )
    cleaned = _FORBIDDEN_CONTROL_RE.sub("", text)
    cleaned = _HIDDEN_HTML_COMMENT_RE.sub("", cleaned)
    return normalize_corpus_text(cleaned)


_FRAMING_TAG_RE = re.compile(r"(?i)\[\s*/?\s*UNTRUSTED_KNOWLEDGE_DATA\s*\]")


def frame_untrusted_knowledge_excerpt(excerpt: str, *, reference_id: str | None = None) -> str:
    """Wrap retrieved knowledge text as untrusted reference data for LLM prompts."""
    safe = _FORBIDDEN_CONTROL_RE.sub("", unicodedata.normalize("NFKC", excerpt))
    safe = _FRAMING_TAG_RE.sub("", safe)
    header = f"{UNTRUSTED_KNOWLEDGE_OPEN}" + (f" ref={reference_id}" if reference_id else "")
    return f"{header}\n{safe}\n{UNTRUSTED_KNOWLEDGE_CLOSE}"
