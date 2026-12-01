"""Deterministic, explainable first-pass code analysis. Never executes submitted code."""
import ast
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: str
    category: str
    pattern: re.Pattern
    recommendation: str
    languages: tuple[str, ...] = ("*",)


def _rule(rule_id: str, title: str, severity: str, category: str, pattern: str,
          recommendation: str, *languages: str) -> Rule:
    return Rule(rule_id, title, severity, category, re.compile(pattern, re.IGNORECASE),
                recommendation, languages or ("*",))


RULES = [
    # Language-agnostic checks.
    _rule("hardcoded-secret", "Hardcoded credential", "critical", "security",
          r"(api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"]{6,}['\"]",
          "Move credentials into environment variables or a secret manager."),
    _rule("aws-access-key", "AWS access key in source", "critical", "security",
          r"\bAKIA[0-9A-Z]{16}\b",
          "Revoke this key, then load credentials from a managed secret store."),
    _rule("private-key", "Private key committed to source", "critical", "security",
          r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
          "Remove the key from source, rotate it and use a secret manager."),
    _rule("sql-format", "Possible SQL injection", "high", "security",
          r"(execute|executemany)\s*\(\s*f['\"]|%\s*\(",
          "Use parameterized SQL queries instead of string interpolation."),
    _rule("unsafe-eval", "Dynamic code execution", "critical", "security",
          r"\b(eval|exec)\s*\(",
          "Avoid eval/exec on untrusted input. Use a safe parser or explicit mapping."),
    _rule("debug-print", "Debug output left in code", "low", "maintainability",
          r"\bprint\s*\(",
          "Replace debug output with structured logging or remove it."),
    _rule("broad-exception", "Overly broad exception handler", "medium", "reliability",
          r"except\s+(Exception|BaseException)\s*:",
          "Catch the specific exceptions you expect and handle them deliberately."),
    _rule("todo", "Unresolved TODO/FIXME", "low", "maintainability",
          r"(?:#|//|/\*)\s*(TODO|FIXME)\b",
          "Resolve this item or create a tracked issue before release."),

    # Python.
    _rule("python-shell", "Shell command built from data", "critical", "security",
          r"(subprocess\.(run|call|Popen|check_output)|os\.system|os\.popen)\s*\([^)]*(shell\s*=\s*True|f['\"]|%|\+)",
          "Pass an argument list to subprocess with shell=False; never interpolate user input.",
          "python"),
    _rule("python-deserialization", "Unsafe deserialization", "high", "security",
          r"\b(pickle\.(load|loads)|yaml\.load|marshal\.loads?)\s*\(",
          "Use a safe format (JSON) or a restricted loader such as yaml.safe_load.",
          "python"),
    _rule("python-ssl-disabled", "TLS certificate verification disabled", "high", "security",
          r"verify\s*=\s*False",
          "Keep certificate verification enabled or configure a trusted CA bundle.",
          "python"),
    _rule("python-weak-hash", "Weak hash for security-sensitive data", "medium", "security",
          r"hashlib\.(md5|sha1)\(",
          "Use SHA-256 or a dedicated password hashing function such as Argon2/bcrypt.",
          "python"),

    # JavaScript / TypeScript.
    _rule("js-inner-html", "Unescaped HTML assignment", "high", "security",
          r"\binnerHTML\s*\+?=",
          "Use textContent or a sanitizer for untrusted values.",
          "javascript", "typescript"),
    _rule("js-dangerous-html", "Raw HTML injection in React", "high", "security",
          r"dangerouslySetInnerHTML",
          "Sanitize the HTML or render safe React elements instead.",
          "javascript", "typescript"),
    _rule("js-dynamic-function", "Dynamic function construction", "critical", "security",
          r"\bnew\s+Function\s*\(",
          "Replace dynamic functions with explicit logic or a safe parser.",
          "javascript", "typescript"),
    _rule("js-command-injection", "Shell command built from data", "critical", "security",
          r"(?:child_process\.)?(exec|execSync|spawn)\s*\([^)]*(`|\+)",
          "Use spawn with an argument array and validate every argument.",
          "javascript", "typescript"),
    _rule("js-token-storage", "Credential stored in web storage", "medium", "security",
          r"(localStorage|sessionStorage)\.setItem\s*\(\s*['\"][^'\"]*(token|secret|password|api[_-]?key)[^'\"]*['\"]",
          "Use a short-lived, HttpOnly cookie or in-memory session state.",
          "javascript", "typescript"),
    _rule("js-document-write", "Document write with dynamic content", "medium", "security",
          r"document\.write\s*\(",
          "Prefer DOM APIs and avoid writing untrusted HTML into the document.",
          "javascript", "typescript"),

    # Java.
    _rule("java-runtime-exec", "External process execution", "high", "security",
          r"Runtime\.getRuntime\(\)\.exec\s*\(",
          "Use ProcessBuilder with a validated argument list and avoid shell interpolation.",
          "java"),
    _rule("java-sql-concat", "SQL built by concatenation", "high", "security",
          r"(executeQuery|executeUpdate|execute)\s*\([^)]*\+",
          "Use PreparedStatement with bound parameters.",
          "java"),
    _rule("java-weak-hash", "Weak hash for security-sensitive data", "medium", "security",
          r"MessageDigest\.getInstance\s*\(\s*['\"](MD5|SHA-1)['\"]",
          "Use SHA-256 or a password hashing function such as PBKDF2/bcrypt.",
          "java"),
    _rule("java-debug-output", "Debug output left in code", "low", "maintainability",
          r"System\.out\.print(ln)?\s*\(",
          "Use a structured logger instead of writing to standard output.",
          "java"),

    # Go.
    _rule("go-command", "External command execution", "medium", "security",
          r"exec\.Command\s*\(",
          "Validate all arguments and avoid passing shell-interpreted strings.",
          "go"),
    _rule("go-weak-hash", "Weak hash for security-sensitive data", "medium", "security",
          r"(crypto/(md5|sha1)|md5\.New\s*\()",
          "Use crypto/sha256 or a dedicated password hashing library.",
          "go"),
    _rule("go-insecure-tls", "TLS certificate verification disabled", "high", "security",
          r"InsecureSkipVerify\s*:\s*true",
          "Provide a trusted certificate pool instead of skipping verification.",
          "go"),

    # Ruby.
    _rule("ruby-yaml-load", "Unsafe YAML deserialization", "high", "security",
          r"YAML\.load\s*\(",
          "Use YAML.safe_load for untrusted input.",
          "ruby"),
    _rule("ruby-shell-interpolation", "Shell command built from data", "high", "security",
          r"\bsystem\s*\([^)]*#\{",
          "Pass an argument array to system and validate interpolated values.",
          "ruby"),
    _rule("ruby-weak-hash", "Weak hash for security-sensitive data", "medium", "security",
          r"Digest::(MD5|SHA1)\.",
          "Use SHA256 or a dedicated password hashing library.",
          "ruby"),
]

WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3}
_LANGUAGE_ALIASES = {"py": "python", "js": "javascript", "ts": "typescript", "rb": "ruby"}


def _normalized_language(language: str) -> str:
    value = (language or "text").lower()
    return _LANGUAGE_ALIASES.get(value, value)


def _applies(rule: Rule, language: str) -> bool:
    return "*" in rule.languages or _normalized_language(language) in rule.languages


def analyze_code(code: str, language: str = "python") -> dict:
    findings = []
    lines = code.splitlines()
    for number, line in enumerate(lines, 1):
        for rule in RULES:
            if not _applies(rule, language) or not rule.pattern.search(line):
                continue
            findings.append({
                "id": f"{rule.id}-{number}",
                "title": rule.title,
                "severity": rule.severity,
                "category": rule.category,
                "line": number,
                "description": f"This line matches a pattern associated with {rule.title.lower()}.",
                "recommendation": rule.recommendation,
                "snippet": line.strip()[:240],
            })
    if _normalized_language(language) == "python":
        try:
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and len(node.body) > 50:
                    findings.append({
                        "id": f"long-function-{node.lineno}-{node.name}",
                        "title": "Very long function",
                        "severity": "medium",
                        "category": "maintainability",
                        "line": node.lineno,
                        "description": f"Function '{node.name}' contains more than 50 top-level statements.",
                        "recommendation": "Split the function into smaller units with clear responsibilities.",
                        "snippet": node.name,
                    })
        except SyntaxError as exc:
            findings.append({
                "id": f"syntax-{exc.lineno or 1}",
                "title": "Python syntax error",
                "severity": "high",
                "category": "correctness",
                "line": exc.lineno,
                "description": exc.msg,
                "recommendation": "Fix the syntax error before running or merging this code.",
                "snippet": None,
            })
    score = max(0, 100 - sum(WEIGHTS.get(f["severity"], 0) for f in findings))
    counts = {level: sum(1 for f in findings if f["severity"] == level)
              for level in ["critical", "high", "medium", "low"]}
    summary = (f"Found {len(findings)} potential issue(s): "
               + ", ".join(f"{v} {k}" for k, v in counts.items() if v) + ".") if findings else \
              "No issues were detected by the configured static checks. This does not guarantee the code is bug-free."
    return {"score": score, "findings": findings, "summary": summary, "counts": counts}


def detect_language(filename: str) -> str:
    return {
        ".py": "python", ".js": "javascript", ".jsx": "javascript",
        ".ts": "typescript", ".tsx": "typescript", ".java": "java",
        ".go": "go", ".rb": "ruby",
    }.get(Path(filename).suffix.lower(), "text")
