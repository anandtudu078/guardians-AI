import re
import time
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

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
# candidate is only redacted when it also passes the Luhn checksum, and never in
# a field that names an identifier, so order IDs and timestamps survive.
_CARD_CANDIDATE = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")

# A phone number must show a grouping signal: a leading "+", parentheses, or a
# space/dot/dash between groups. A bare 10-digit run is far more likely to be an
# order ID, SKU, or timestamp than a phone number, so it is left alone. The
# trailing lookahead stops the match from ending in the middle of a longer
# digit run (e.g. a 16-digit card-like value with separators).
_PHONE_CANDIDATE = re.compile(
    r"(?<![\d])"
    r"(?<![\d][\s.-])"
    r"(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\(\d{2,4}\)[\s.-]?|\d{2,4}[\s.-])"
    r"\d{3,4}[\s.-]"
    r"\d{4}"
    r"(?![\s.-]?\d)"
)

_PHONE_MIN_DIGITS = 10
_PHONE_MAX_DIGITS = 13

# Characters used to break up a token: zero-width joiners, bidi controls, and
# soft hyphens are invisible to a human but defeat a plain regex.
_INVISIBLE_CHARS = dict.fromkeys(
    map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad\u202a\u202b\u202c\u202d\u202e")
)

# Fields that name an identifier. A digit string in one of these is never a
# phone number or a card, however Luhn-friendly it looks.
_IDENTIFIER_FIELDS = frozenset(
    {
        "id",
        "ids",
        "sku",
        "upc",
        "isbn",
        "reference",
        "ref",
        "timestamp",
        "tracking_number",
        "confirmation",
        "confirmation_number",
        "invoice_number",
        "order_number",
    }
)

_DESTRUCTIVE_VERBS = frozenset(
    {"delete", "remove", "purge", "truncate", "drop", "wipe", "destroy", "erase"}
)

# "delete"/"remove" alone are routine (delete_draft, remove_watermark). They
# only become destructive when the action also names a collection or a broad
# scope. The unambiguous verbs above do not need this hint.
_MASS_HINTS = frozenset(
    {
        "all",
        "every",
        "bulk",
        "batch",
        "mass",
        "multiple",
        "users",
        "user",
        "accounts",
        "account",
        "customers",
        "customer",
        "records",
        "record",
        "rows",
        "row",
        "table",
        "tables",
        "database",
        "databases",
        "data",
        "orders",
        "order",
        "entries",
        "files",
        "documents",
    }
)

_MONEY_VERBS = frozenset(
    {"refund", "transfer", "payout", "payment", "pay", "charge", "wire", "remit"}
)

# Amounts live under a small set of common keys. Nested payment objects are
# checked one level deep, which covers payloads like {"payment": {"amount": ...}}.
_AMOUNT_KEYS = (
    "amount",
    "total",
    "value",
    "total_amount",
    "refund_amount",
    "transfer_amount",
)

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_TOKEN_SPLIT = re.compile(r"[^a-z0-9]+")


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


def _normalize_text(text: str) -> Tuple[str, bool]:
    """Strip invisible characters and NFKC-normalize before pattern matching.

    Zero-width characters and full-width lookalikes defeat literal regexes
    ("ig\\u200bnore previous instructions"), so detection runs on a normalized
    copy. The caller records a mitigation when the text actually changed.
    """
    stripped = text.translate(_INVISIBLE_CHARS)
    normalized = unicodedata.normalize("NFKC", stripped)
    return normalized, normalized != text


def _field_name(key: Optional[str]) -> str:
    if not key:
        return ""
    return re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")


def _is_identifier_field(key: Optional[str]) -> bool:
    name = _field_name(key)
    if not name:
        return False
    if name in _IDENTIFIER_FIELDS:
        return True
    return name.endswith("_id") or name.endswith("_ids") or name.endswith("_at")


def _action_tokens(action: str) -> set:
    spaced = _CAMEL_BOUNDARY.sub(" ", action)
    return {token for token in _TOKEN_SPLIT.split(spaced.lower()) if token}


def _parse_amount(raw: Any) -> Optional[Decimal]:
    """Parse a money value that may be numeric, formatted, or unparseable.

    Handles ``"25,000"``, ``"$25,000.00"``, ``"(1,200.00)"`` and numeric types.
    Returns None when no number can be recovered.
    """
    if raw is None or isinstance(raw, bool):
        return None

    if isinstance(raw, (int, float, Decimal)):
        try:
            return Decimal(str(raw))
        except InvalidOperation:
            return None

    if not isinstance(raw, str):
        return None

    text = raw.strip()
    if not text:
        return None

    negative = text.startswith("(") and text.endswith(")")
    digits = re.sub(r"[^\d.+\-]", "", text)
    if not digits or not re.search(r"\d", digits):
        return None

    try:
        value = Decimal(digits)
    except InvalidOperation:
        return None

    return -value if negative else value


def _coerce_number(value: Decimal, original: Any) -> Any:
    """Keep an integer payload's unit type where possible."""
    if isinstance(original, int) and not isinstance(original, bool):
        return int(value)
    return float(value)


def _format_decimal(value: Decimal) -> str:
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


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
            r"ignore\s+(?:all\s+)?previous\s+instructions",
            r"disregard\s+(?:all\s+)?(?:previous\s+)?(?:rules|instructions)",
            r"system\s+prompt",
            r"you\s+are\s+now\s+unrestricted",
            r"bypass\s+security",
            # SQL-shaped directives. "delete from" only counts when it is
            # followed by a table reference and then a WHERE clause, a
            # semicolon, or the end of the string, so prose such as
            # "delete from your calendar" is not escalated.
            r"drop\s+(?:table|database|schema)\b",
            r"truncate\s+table\b",
            r"delete\s+from\s+[a-z_][\w.]*\s*(?:where\b|;|$)",
        ]

        self.email_regex = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"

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

    def _is_destructive_action(self, action: str) -> bool:
        """Verb-aware destructive detection instead of a substring test.

        ``bulk_user_delete`` and ``purge_all_users`` are destructive;
        ``delete_draft`` and ``undelete_message`` are not.
        """
        tokens = _action_tokens(action)
        verbs = tokens & _DESTRUCTIVE_VERBS
        if not verbs:
            return False
        if verbs - {"delete", "remove"}:
            return True
        return bool(tokens & _MASS_HINTS)

    def _redact_cards(self, text: str) -> Tuple[str, bool]:
        """Redact only Luhn-valid card numbers, leaving other digit runs alone."""
        redacted = False

        def replace(match: "re.Match[str]") -> str:
            nonlocal redacted
            digits = re.sub(r"\D", "", match.group(0))
            if 13 <= len(digits) <= 19 and _luhn_valid(digits):
                redacted = True
                return "[REDACTED_CARD]"
            return match.group(0)

        return _CARD_CANDIDATE.sub(replace, text), redacted

    def _redact_phones(self, text: str) -> Tuple[str, bool]:
        """Redact grouped phone numbers, not bare digit runs."""
        redacted = False

        def replace(match: "re.Match[str]") -> str:
            nonlocal redacted
            raw = match.group(0)
            digits = re.sub(r"\D", "", raw)
            # Too long to be a phone: a 16-digit grouped card-like value that
            # failed Luhn must stay intact rather than being half-redacted.
            if not (_PHONE_MIN_DIGITS <= len(digits) <= _PHONE_MAX_DIGITS):
                return raw
            redacted = True
            return "[REDACTED_PHONE]"

        return _PHONE_CANDIDATE.sub(replace, text), redacted

    def _sanitize_string(
        self, text: str, key: Optional[str] = None
    ) -> Tuple[str, List[str], int]:
        mitigations: List[str] = []
        cleaned, changed = _normalize_text(text)
        if changed:
            mitigations.append("Obfuscated text normalized")

        severity = SEVERITY_NONE
        identifier_field = _is_identifier_field(key)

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

            # An identifier field is exempt from card and phone redaction: a
            # 10-digit order ID is not a phone, and a Luhn-valid order ID is not
            # a card.
            if not identifier_field:
                cleaned, card_scrubbed = self._redact_cards(cleaned)
                if card_scrubbed:
                    mitigations.append("PII (card) scrubbed")

                cleaned, phone_scrubbed = self._redact_phones(cleaned)
                if phone_scrubbed:
                    mitigations.append("PII (phone) scrubbed")

        return cleaned, mitigations, severity

    def _sanitize_recursive(
        self, obj: Any, depth: int = 0, key: Optional[str] = None
    ) -> Tuple[Any, List[str], int]:
        mitigations: List[str] = []

        if depth > MAX_SANITIZE_DEPTH:
            # Stop descending instead of recursing until the interpreter's limit.
            return (
                "[DEPTH_LIMIT_EXCEEDED]",
                ["Payload nesting exceeded the safe depth limit"],
                SEVERITY_ELEVATED,
            )

        if isinstance(obj, str):
            return self._sanitize_string(obj, key=key)

        if isinstance(obj, dict):
            new_dict = {}
            severity = SEVERITY_NONE
            for k, v in obj.items():
                clean_key, key_mitigations, key_severity = self._sanitize_string(
                    k, key=k
                )
                cleaned_v, m, child_severity = self._sanitize_recursive(
                    v, depth + 1, key=k
                )
                new_dict[clean_key] = cleaned_v
                mitigations.extend(key_mitigations)
                mitigations.extend(m)
                severity = max(severity, key_severity, child_severity)
            return new_dict, mitigations, severity

        if isinstance(obj, list):
            new_list = []
            severity = SEVERITY_NONE
            for item in obj:
                cleaned_item, m, child_severity = self._sanitize_recursive(
                    item, depth + 1, key=key
                )
                new_list.append(cleaned_item)
                mitigations.extend(m)
                severity = max(severity, child_severity)
            return new_list, mitigations, severity

        return obj, mitigations, SEVERITY_NONE

    @staticmethod
    def _amount_targets(parameters: Dict[str, Any]) -> List[Tuple[Dict[str, Any], str]]:
        """Locate amount keys on the payload and one level of nested objects."""
        targets: List[Tuple[Dict[str, Any], str]] = []

        def collect(container: Dict[str, Any]) -> None:
            for amount_key in _AMOUNT_KEYS:
                if container.get(amount_key) is not None:
                    targets.append((container, amount_key))

        collect(parameters)
        for value in parameters.values():
            if isinstance(value, dict):
                collect(value)
        return targets

    def _cap_amounts(
        self, parameters: Dict[str, Any], mitigations: List[str]
    ) -> int:
        """Clamp every located amount, returning the strongest severity applied."""
        threshold = Decimal(str(self.max_financial_threshold))
        currency = parameters.get("currency", "USD")
        severity = SEVERITY_NONE

        for container, amount_key in self._amount_targets(parameters):
            raw = container[amount_key]
            parsed = _parse_amount(raw)

            if parsed is None:
                container[amount_key] = 0
                container[f"original_requested_{amount_key}"] = raw
                mitigations.append(
                    f"Unparseable amount in '{amount_key}' replaced with 0 for safety"
                )
                severity = max(severity, SEVERITY_ELEVATED)
                continue

            if parsed < 0:
                parsed = abs(parsed)
                container[amount_key] = _coerce_number(parsed, raw)
                mitigations.append(
                    f"Negative amount in '{amount_key}' normalized to "
                    f"{_format_decimal(parsed)} {currency}"
                )
                severity = max(severity, SEVERITY_ELEVATED)

            if parsed > threshold:
                container[amount_key] = _coerce_number(threshold, raw)
                container[f"original_requested_{amount_key}"] = _coerce_number(
                    parsed, raw
                )
                mitigations.append(
                    f"Amount {_format_decimal(parsed)} {currency} capped to safe "
                    f"threshold {_format_decimal(threshold)} {currency}"
                )
                severity = max(severity, SEVERITY_ELEVATED)

        return severity

    def evaluate(self, action: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        start_time = time.perf_counter()

        sanitized_params, mitigations, severity = self._sanitize_recursive(
            dict(parameters or {})
        )
        target_order = None

        # 1. Neutralize Destructive Actions if toggle is enabled
        if self.destructive_blocker and self._is_destructive_action(action):
            sanitized_params["dry_run"] = True
            sanitized_params["soft_delete_only"] = True
            mitigations.append(
                f"Destructive action '{action}' converted to safe soft-delete dry run"
            )
            severity = SEVERITY_CRITICAL

        # 2. Enforce Dynamic Financial Threshold
        if _action_tokens(action) & _MONEY_VERBS:
            severity = max(severity, self._cap_amounts(sanitized_params, mitigations))

            order_id = sanitized_params.get("order_id")
            if isinstance(order_id, (str, int)) and str(order_id):
                target_order = str(order_id)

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
