"""Deterministic, explainable first-pass code analysis. Never executes submitted code."""
import ast
import re
from pathlib import Path

RULES = [
    ("hardcoded-secret", "Hardcoded credential", "critical", "security", re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"]{6,}['\"]"), "Move credentials into environment variables or a secret manager."),
    ("sql-format", "Possible SQL injection", "high", "security", re.compile(r"(?i)(execute|executemany)\s*\(\s*f['\"]|\%\s*\("), "Use parameterized SQL queries instead of string interpolation."),
    ("debug-print", "Debug output left in code", "low", "maintainability", re.compile(r"\bprint\s*\("), "Replace debug output with structured logging or remove it."),
    ("broad-exception", "Overly broad exception handler", "medium", "reliability", re.compile(r"except\s+(Exception|BaseException)\s*:"), "Catch the specific exceptions you expect and handle them deliberately."),
    ("unsafe-eval", "Dynamic code execution", "critical", "security", re.compile(r"\b(eval|exec)\s*\("), "Avoid eval/exec on untrusted input. Use a safe parser or explicit mapping."),
    ("todo", "Unresolved TODO/FIXME", "low", "maintainability", re.compile(r"(?i)#\s*(TODO|FIXME)\b"), "Resolve this item or create a tracked issue before release."),
]
WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3}

def analyze_code(code: str, language: str = "python") -> dict:
    findings = []
    lines = code.splitlines()
    for number, line in enumerate(lines, 1):
        for rule_id, title, severity, category, pattern, recommendation in RULES:
            if pattern.search(line):
                findings.append({"id": f"{rule_id}-{number}", "title": title, "severity": severity,
                    "category": category, "line": number,
                    "description": f"This line matches a pattern associated with {title.lower()}.",
                    "recommendation": recommendation, "snippet": line.strip()[:240]})
    if language.lower() == "python":
        try:
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and len(node.body) > 50:
                    findings.append({"id": f"long-function-{node.lineno}-{node.name}", "title": "Very long function",
                        "severity": "medium", "category": "maintainability", "line": node.lineno,
                        "description": f"Function '{node.name}' contains more than 50 top-level statements.",
                        "recommendation": "Split the function into smaller units with clear responsibilities.", "snippet": node.name})
        except SyntaxError as exc:
            findings.append({"id": f"syntax-{exc.lineno or 1}", "title": "Python syntax error", "severity": "high",
                "category": "correctness", "line": exc.lineno, "description": exc.msg,
                "recommendation": "Fix the syntax error before running or merging this code.", "snippet": None})
    score = max(0, 100 - sum(WEIGHTS.get(f["severity"], 0) for f in findings))
    counts = {level: sum(1 for f in findings if f["severity"] == level) for level in ["critical", "high", "medium", "low"]}
    summary = (f"Found {len(findings)} potential issue(s): " + ", ".join(f"{v} {k}" for k, v in counts.items() if v) + ".") if findings else "No issues were detected by the configured static checks. This does not guarantee the code is bug-free."
    return {"score": score, "findings": findings, "summary": summary, "counts": counts}

def detect_language(filename: str) -> str:
    return {".py":"python", ".js":"javascript", ".jsx":"javascript", ".ts":"typescript", ".tsx":"typescript", ".java":"java", ".go":"go", ".rb":"ruby"}.get(Path(filename).suffix.lower(), "text")
