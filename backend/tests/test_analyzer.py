from app.analyzer import analyze_code, detect_language


def _ids(result):
    return {finding["id"].rsplit("-", 1)[0] for finding in result["findings"]}


def test_language_specific_python_rules():
    code = (
        "import subprocess\n"
        "import pickle\n"
        "subprocess.run(f'ls {path}', shell=True)\n"
        "payload = pickle.loads(data)\n"
        "requests.get(url, verify=False)\n"
    )
    result = analyze_code(code, "python")
    ids = _ids(result)
    assert {"python-shell", "python-deserialization", "python-ssl-disabled"} <= ids
    assert result["score"] < 100


def test_language_specific_javascript_rules():
    code = (
        "element.innerHTML = userInput;\n"
        "const fn = new Function('return 1');\n"
        "localStorage.setItem('auth_token', value);\n"
    )
    ids = _ids(analyze_code(code, "javascript"))
    assert {"js-inner-html", "js-dynamic-function", "js-token-storage"} <= ids


def test_language_specific_java_and_go_rules():
    java = 'Runtime.getRuntime().exec(cmd);\nstmt.executeQuery("SELECT * FROM users WHERE id=" + id);\n'
    go = "cmd := exec.Command(name)\nconfig := tls.Config{InsecureSkipVerify: true}\n"
    assert _ids(analyze_code(java, "java")) >= {"java-runtime-exec", "java-sql-concat"}
    assert _ids(analyze_code(go, "go")) >= {"go-command", "go-insecure-tls"}


def test_generic_rules_apply_across_languages_but_not_language_specific_ones():
    code = "API_KEY = 'abcdefghijk'\n// TODO: rotate this\n"
    javascript = _ids(analyze_code(code, "javascript"))
    python = _ids(analyze_code(code, "python"))
    assert "hardcoded-secret" in javascript
    assert "hardcoded-secret" in python
    assert "todo" in javascript and "todo" in python
    assert "python-shell" not in javascript


def test_clean_code_has_no_findings():
    result = analyze_code("const total = items.reduce((sum, item) => sum + item, 0);\n", "typescript")
    assert result["findings"] == []
    assert result["score"] == 100
    assert "No issues" in result["summary"]


def test_detect_language_from_filename():
    assert detect_language("server.ts") == "typescript"
    assert detect_language("Main.java") == "java"
    assert detect_language("README.md") == "text"
