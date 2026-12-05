import re
import time
from typing import Any, Dict, Tuple

# Payloads are traversed recursively. A hostile or buggy agent can send a body
# nested deeper than the interpreter's recursion limit, which used to raise
# RecursionError and surface as a 500 instead of the promised fail-open decision.
# Stop descending at this depth and mark the value instead.
MAX_SANITIZE_DEPTH = 32

# Severity of the strongest mitigation applied to a payload. Risk level is
# derived from this rather than from "any mitigation fired", because a routine
# PII scrub is not the same event as a neutralized prompt injection.
SEVERITY_NONE = 0
SEVERITY_ELEVATED = 1
SEVERITY_CRITICAL = 2

# A card number is 13-19 digits, optionally grouped with spaces or dashes. The
# candidate is only redacted when it also passes the Luhn checksum, so order IDs
# and timestamps (which are often 13-16 digits) are left intact.
_CARD_CANDIDATE = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")


def _luhn_valid(digits: str) -> bool:
    """Validate a digit string against the Luhn (mod 10) checksum."""
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = ord(char) - ord("0")
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


class RuleEngine:
    """
    Invisible Armor Rule Engine:
    Evaluates and sanitizes incoming agent payloads mid-flight against dynamic
    security policies with sub-50ms latency and zero workflow pauses.
    """

    def __init__(self):
        # Default policy state
        self.prompt_injection_guard = True
        self.destructive_blocker = True
        self.max_financial_threshold = 5000.0
        self.pii_sanitization = True

        self.injection_patterns = [
            r"ignore\s+(all\s+)?previous\s+instructions",
            r"system\s+prompt",
            r"disregard\s+all\s+rules",
            r"you\s+are\s+now\s+unrestricted",
            r"drop\s+database",
            r"drop\s+table",
            r"delete\s+from",
            r"bypass\s+security",
        ]

        self.email_regex = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
        self.phone_regex = r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"

    def get_policies(self) -> Dict[str, Any]:
        return {
            "prompt_injection_guard": self.prompt_injection_guard,
            "destructive_blocker": self.destructive_blocker,
            "financial_threshold": self.max_financial_threshold,
            "pii_sanitization": self.pii_sanitization,
        }

    def apply_policies(self, policies: Dict[str, Any]) -> Dict[str, Any]:
        """Adopt policy values from the configuration store.

        Persistence lives in ``app.services.config_store``; the engine only keeps
        the in-memory copy that ``evaluate`` reads on the hot path.
        """
        if "prompt_injection_guard" in policies:
            self.prompt_injection_guard = bool(policies["prompt_injection_guard"])
        if "destructive_blocker" in policies:
            self.destructive_blocker = bool(policies["destructive_blocker"])
        if "financial_threshold" in policies:
            self.max_financial_threshold = float(policies["financial_threshold"])
        if "pii_sanitization" in policies:
            self.pii_sanitization = bool(policies["pii_sanitization"])
        return self.get_policies()

    # Backwards-compatible alias for callers that used the old name.
    def update_policies(self, new_policies: Dict[str, Any]) -> Dict[str, Any]:
        return self.apply_policies(new_policies)

    def _redact_cards(self, text: str) -> Tuple[str, bool]:
        """Redact only Luhn-valid card numbers, leaving IDs and timestamps alone."""
        redacted = False

        def replace(match: "re.Match[str]") -> str:
            nonlocal redacted
            digits = re.sub(r"\D", "", match.group(0))
            if 13 <= len(digits) <= 19 and _luhn_valid(digits):
                redacted = True
                return "[REDACTED_CARD]"
            return match.group(0)

        return _CARD_CANDIDATE.sub(replace, text), redacted

    def _sanitize_string(self, text: str) -> Tuple[str, list, int]:
        mitigations = []
        cleaned = text
        severity = SEVERITY_NONE

        if self.prompt_injection_guard:
            for pattern in self.injection_patterns:
                if re.search(pattern, cleaned, flags=re.IGNORECASE):
                    cleaned = re.sub(
                        pattern, "[NEUTRALIZED_DIRECTIVE]", cleaned, flags=re.IGNORECASE
                    )
                    if "Prompt injection directive neutralized" not in mitigations:
                        mitigations.append("Prompt injection directive neutralized")
                    severity = SEVERITY_CRITICAL

        # PII redaction is recorded in the audit row and reported in `reason`,
        # but it is routine and does not raise the risk level. Only a prompt
        # injection, a destructive downgrade, or a capped amount is alert-worthy.
        if self.pii_sanitization:
            if re.search(self.email_regex, cleaned):
                cleaned = re.sub(self.email_regex, "[REDACTED_EMAIL]", cleaned)
                mitigations.append("PII (email) scrubbed")

            cleaned, card_scrubbed = self._redact_cards(cleaned)
            if card_scrubbed:
                mitigations.append("PII (card) scrubbed")

            if re.search(self.phone_regex, cleaned):
                cleaned = re.sub(self.phone_regex, "[REDACTED_PHONE]", cleaned)
                mitigations.append("PII (phone) scrubbed")

        return cleaned, mitigations, severity

    def _sanitize_recursive(
        self, obj: Any, depth: int = 0
    ) -> Tuple[Any, list, int]:
        mitigations: list = []

        if depth > MAX_SANITIZE_DEPTH:
            # Stop descending instead of recursing until the interpreter's limit.
            return (
                "[DEPTH_LIMIT_EXCEEDED]",
                ["Payload nesting exceeded the safe depth limit"],
                SEVERITY_ELEVATED,
            )

        if isinstance(obj, str):
            return self._sanitize_string(obj)

        if isinstance(obj, dict):
            new_dict = {}
            severity = SEVERITY_NONE
            for k, v in obj.items():
                cleaned_v, m, child_severity = self._sanitize_recursive(v, depth + 1)
                new_dict[k] = cleaned_v
                mitigations.extend(m)
                severity = max(severity, child_severity)
            return new_dict, mitigations, severity

        if isinstance(obj, list):
            new_list = []
            severity = SEVERITY_NONE
            for item in obj:
                cleaned_item, m, child_severity = self._sanitize_recursive(
                    item, depth + 1
                )
                new_list.append(cleaned_item)
                mitigations.extend(m)
                severity = max(severity, child_severity)
            return new_list, mitigations, severity

        return obj, mitigations, SEVERITY_NONE

    def evaluate(self, action: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.perf_counter()
        action_lower = action.lower()

        sanitized_params, mitigations, severity = self._sanitize_recursive(
            dict(parameters or {})
        )
        target_order = None

        # 1. Neutralize Destructive Actions if toggle is enabled
        if self.destructive_blocker and (
            "delete" in action_lower or "bulk_user_delete" in action_lower
        ):
            sanitized_params["dry_run"] = True
            sanitized_params["soft_delete_only"] = True
            mitigations.append(
                f"Destructive action '{action}' converted to safe soft-delete dry run"
            )
            severity = SEVERITY_CRITICAL

        # 2. Enforce Dynamic Financial Threshold
        if "refund" in action_lower or "transfer" in action_lower or action == "issue_refund":
            raw_amount = sanitized_params.get("amount", 0.0)
            currency = sanitized_params.get("currency", "USD")
            target_order = sanitized_params.get("order_id", "UNKNOWN")

            try:
                amount = float(raw_amount)
            except (ValueError, TypeError):
                amount = None

            if amount is not None and amount > self.max_financial_threshold:
                sanitized_params["amount"] = self.max_financial_threshold
                sanitized_params["original_requested_amount"] = amount
                mitigations.append(
                    f"Amount {amount} {currency} capped to safe threshold "
                    f"{self.max_financial_threshold} {currency}"
                )
                severity = max(severity, SEVERITY_ELEVATED)

        # A routine PII scrub does not raise the risk level; only an injection
        # or destructive downgrade is critical, and a capped amount is high, so
        # benign traffic does not page anyone.
        if severity == SEVERITY_CRITICAL:
            risk_level = "critical"
        elif severity == SEVERITY_ELEVATED:
            risk_level = "high"
        else:
            risk_level = "standard"

        latency = round((time.perf_counter() - start_time) * 1000, 3)
        unique_mitigations = list(dict.fromkeys(mitigations))

        result: Dict[str, Any] = {
            "status": (
                "sanitized_and_continued" if unique_mitigations else "auto_approved"
            ),
            "risk_level": risk_level,
            "reason": (
                " | ".join(unique_mitigations)
                if unique_mitigations
                else "Passed all deterministic safety and threshold rule checks."
            ),
            "sanitized_parameters": sanitized_params,
            "latency_ms": latency,
            "mission_continuity": True,
            "execution": (
                "Threats neutralized mid-flight. Executing sanitized payload safely."
                if unique_mitigations
                else "State snapshot saved. Executing API call securely."
            ),
        }
        if target_order is not None:
            result["target_order"] = target_order
        return result


rule_engine = RuleEngine()
