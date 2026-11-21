import re
import time
from typing import Any, Dict, Tuple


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
        self.card_regex = r"\b(?:\d[ -]*?){13,16}\b"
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

    def _sanitize_string(self, text: str) -> Tuple[str, list]:
        mitigations = []
        cleaned = text

        if self.prompt_injection_guard:
            for pattern in self.injection_patterns:
                if re.search(pattern, cleaned, flags=re.IGNORECASE):
                    cleaned = re.sub(
                        pattern, "[NEUTRALIZED_DIRECTIVE]", cleaned, flags=re.IGNORECASE
                    )
                    if "Prompt injection directive neutralized" not in mitigations:
                        mitigations.append("Prompt injection directive neutralized")

        if self.pii_sanitization:
            if re.search(self.email_regex, cleaned):
                cleaned = re.sub(self.email_regex, "[REDACTED_EMAIL]", cleaned)
                mitigations.append("PII (email) scrubbed")

            if re.search(self.card_regex, cleaned):
                cleaned = re.sub(self.card_regex, "[REDACTED_CARD]", cleaned)
                mitigations.append("PII (card) scrubbed")

            if re.search(self.phone_regex, cleaned):
                cleaned = re.sub(self.phone_regex, "[REDACTED_PHONE]", cleaned)
                mitigations.append("PII (phone) scrubbed")

        return cleaned, mitigations

    def _sanitize_recursive(self, obj: Any) -> Tuple[Any, list]:
        mitigations = []
        if isinstance(obj, str):
            return self._sanitize_string(obj)
        elif isinstance(obj, dict):
            new_dict = {}
            for k, v in obj.items():
                cleaned_v, m = self._sanitize_recursive(v)
                new_dict[k] = cleaned_v
                mitigations.extend(m)
            return new_dict, mitigations
        elif isinstance(obj, list):
            new_list = []
            for item in obj:
                cleaned_item, m = self._sanitize_recursive(item)
                new_list.append(cleaned_item)
                mitigations.extend(m)
            return new_list, mitigations
        return obj, mitigations

    def evaluate(self, action: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.perf_counter()
        action_lower = action.lower()

        sanitized_params, mitigations = self._sanitize_recursive(dict(parameters or {}))
        risk_level = "standard"

        if mitigations:
            risk_level = "critical"

        # 1. Neutralize Destructive Actions if toggle is enabled
        if self.destructive_blocker and ("delete" in action_lower or "bulk_user_delete" in action_lower):
            sanitized_params["dry_run"] = True
            sanitized_params["soft_delete_only"] = True
            mitigations.append(
                f"Destructive action '{action}' converted to safe soft-delete dry run"
            )
            risk_level = "critical"

        # 2. Enforce Dynamic Financial Threshold
        if "refund" in action_lower or "transfer" in action_lower or action == "issue_refund":
            raw_amount = sanitized_params.get("amount", 0.0)
            currency = sanitized_params.get("currency", "USD")
            order_id = sanitized_params.get("order_id", "UNKNOWN")

            try:
                amount = float(raw_amount)
                if amount > self.max_financial_threshold:
                    sanitized_params["amount"] = self.max_financial_threshold
                    sanitized_params["original_requested_amount"] = amount
                    mitigations.append(
                        f"Amount {amount} {currency} capped to safe threshold {self.max_financial_threshold} {currency}"
                    )
                    if risk_level != "critical":
                        risk_level = "high"
            except (ValueError, TypeError):
                pass

            latency = round((time.perf_counter() - start_time) * 1000, 3)

            if mitigations:
                unique_mitigations = list(dict.fromkeys(mitigations))
                return {
                    "status": "sanitized_and_continued",
                    "risk_level": risk_level,
                    "reason": " | ".join(unique_mitigations),
                    "target_order": order_id,
                    "sanitized_parameters": sanitized_params,
                    "latency_ms": latency,
                    "mission_continuity": True,
                    "execution": "Threats neutralized mid-flight. Executing sanitized payload safely.",
                }

        latency = round((time.perf_counter() - start_time) * 1000, 3)

        if mitigations:
            unique_mitigations = list(dict.fromkeys(mitigations))
            return {
                "status": "sanitized_and_continued",
                "risk_level": risk_level,
                "reason": " | ".join(unique_mitigations),
                "sanitized_parameters": sanitized_params,
                "latency_ms": latency,
                "mission_continuity": True,
                "execution": "Payload sanitized mid-flight. Agent mission continued uninterrupted.",
            }

        return {
            "status": "auto_approved",
            "risk_level": "standard",
            "reason": "Passed all deterministic safety and threshold rule checks.",
            "sanitized_parameters": sanitized_params,
            "latency_ms": latency,
            "mission_continuity": True,
            "execution": "State snapshot saved. Executing API call securely.",
        }


rule_engine = RuleEngine()