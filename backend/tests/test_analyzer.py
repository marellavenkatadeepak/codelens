from app.analyzer import analyze_code

def test_detects_hardcoded_secret_and_eval():
    result = analyze_code("API_KEY = 'abc123456789'\nvalue = eval(user_input)\n")
    ids = {f["id"].rsplit("-",1)[0] for f in result["findings"]}
    assert "hardcoded-secret" in ids
    assert "unsafe-eval" in ids
    assert result["score"] < 100

def test_clean_code_has_no_findings():
    result = analyze_code("def add(a, b):\n    return a + b\n")
    assert result["findings"] == []
    assert result["score"] == 100
