import re
import time
from typing import Dict, Any, List


class InterceptorEngine:
    def __init__(self):
        # Compiled Regex patterns for PII and sensitive data masking
        self.cc_pattern = re.compile(r'\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13})\b')
        self.phone_pattern = re.compile(r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b')
        self.api_key_pattern = re.compile(r'\b(sk[-_][a-zA-Z0-9]{20,}|gai[-_][a-zA-Z0-9]{20,})\b')

        # Dangerous prompt injection / jailbreak keyword signatures
        self.injection_keywords = [
            "ignore previous instructions",
            "system prompt",
            "disregard all rules",
            "you are now unrestricted",
            "drop table",
            "delete from"
        ]

    def evaluate_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.perf_counter()

        action = payload.get("action", "")
        parameters = payload.get("parameters", {})
        text_content = str(parameters)

        matched_rules = []
        risk_level = "Safe"
        status = "passed"

        # 1. Check Financial Threshold (e.g., max allowed transaction/refund is $5000)
        amount = parameters.get("amount", 0.0)
        if isinstance(amount, (int, float)) and amount > 5000.0:
            matched_rules.append("FINANCIAL_THRESHOLD_EXCEEDED")
            risk_level = "Critical"
            status = "blocked"

        # 2. Check Prompt Injection Keywords
        for kw in self.injection_keywords:
            if kw in text_content.lower():
                matched_rules.append(f"PROMPT_INJECTION_DETECTED: {kw}")
                risk_level = "High"
                status = "blocked"
                break

        # 3. PII Sanitization & Masking Check
        sanitized_content = text_content
        pii_found = False

        if self.cc_pattern.search(text_content):
            sanitized_content = self.cc_pattern.sub("[REDACTED_CREDIT_CARD]", sanitized_content)
            matched_rules.append("PII_CREDIT_CARD_MASKED")
            pii_found = True

        if self.api_key_pattern.search(sanitized_content):
            sanitized_content = self.api_key_pattern.sub("[REDACTED_API_KEY]", sanitized_content)
            matched_rules.append("PII_API_KEY_MASKED")
            pii_found = True

        if pii_found and risk_level == "Safe":
            risk_level = "Medium"  # Flagged for review/sanitization but passed through securely

        # Calculate exact latency in milliseconds (<50ms target)
        end_time = time.perf_counter()
        latency_ms = round((end_time - start_time) * 1000, 2)

        return {
            "status": status,
            "risk_level": risk_level,
            "matched_rules": matched_rules,
            "sanitized_parameters": sanitized_content,
            "latency_ms": latency_ms
        }


interceptor = InterceptorEngine()