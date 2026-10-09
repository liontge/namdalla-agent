"""
patch_report.py — report.py의 Claude 관련 코드를 claude_block.py 내용으로 자동 교체한다.
  · 예전에 붙여넣은 Claude 관련 함수/상수를 전부 찾아 삭제 (중복 방지)
  · 새 블록을 send_morning_report() 바로 위에 삽입
  · send_morning_report() 안의 provider 분기를  ai_text = _generate(prompt)  로 교체
  · 원본은 report.py.bak 으로 백업하고, 결과 문법이 틀리면 아무것도 쓰지 않는다
여러 번 실행해도 안전하다.   실행: python patch_report.py
"""
import ast
import re
import shutil
import sys

TARGET, BLOCK, BACKUP = "report.py", "claude_block.py", "report.py.bak"
DEL_FUNCS = {"call_claude", "_claude_final_text", "_claude_sources", "_claude_model_order",
             "_latest_of", "_latest_sonnet", "_price_for", "_load_spend", "_save_spend",
             "_add_spend", "reset_claude_spend", "_generate"}
DEL_VARS = {"CLAUDE_PRICE", "_FAMILY_PRICE", "SEARCH_USD", "CLAUDE_SPEND_FILE", "_SONNET_PRICE"}


def read(path):
    raw = open(path, "rb").read().decode("utf-8")
    crlf = "\r\n" in raw
    return raw.replace("\r\n", "\n"), crlf


def main():
    src, crlf = read(TARGET)
    block, _ = read(BLOCK)
    ast.parse(block)                                       # 블록 자체가 정상인지 먼저 확인
    ast.parse(src)                                         # 원본이 정상인지 확인

    tree = ast.parse(src)
    ranges, removed = [], []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in DEL_FUNCS:
            ranges.append((node.lineno, node.end_lineno)); removed.append(node.name)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in DEL_VARS for t in node.targets):
            ranges.append((node.lineno, node.end_lineno)); removed.append(node.targets[0].id)
        elif isinstance(node, ast.Import) and any(a.asname == "_re" for a in node.names):
            ranges.append((node.lineno, node.end_lineno)); removed.append("import re as _re")

    lines = src.split("\n")
    kept = [l for i, l in enumerate(lines, 1) if not any(a <= i <= b for a, b in ranges)]
    text = "\n".join(kept)

    send = next((n for n in ast.parse(text).body
                 if isinstance(n, ast.FunctionDef) and n.name == "send_morning_report"), None)
    if send is None:
        sys.exit("❌ send_morning_report()를 찾지 못했습니다 — 아무것도 바꾸지 않았습니다")
    tl = text.split("\n")
    tl[send.lineno - 1:send.lineno - 1] = block.rstrip("\n").split("\n") + ["", ""]
    text = "\n".join(tl)

    pat = re.compile(r'(?m)^([ \t]*)if config\.LLM_PROVIDER == "gemini":\n\1    ai_text = call_gemini\(prompt\)\n'
                     r'\1else:\n\1    ai_text = call_claude\(prompt\)\n')
    text, n_sites = pat.subn(r"\1ai_text = _generate(prompt)\n", text)

    try:
        ast.parse(text)
    except SyntaxError as e:
        sys.exit(f"❌ 결과 코드에 문법 오류({e}) — 아무것도 바꾸지 않았습니다")

    shutil.copyfile(TARGET, BACKUP)
    out = text.replace("\n", "\r\n") if crlf else text
    open(TARGET, "wb").write(out.encode("utf-8"))
    uses = len(re.findall(r"ai_text = _generate\(prompt\)", text))
    print(f"✅ 완료 (원본 백업: {BACKUP})")
    print(f"   삭제한 기존 항목 {len(removed)}개: {', '.join(removed) or '없음'}")
    print(f"   새 블록 삽입: send_morning_report() 위 | provider 분기 교체 {n_sites}곳 (현재 _generate 사용 {uses}곳)")
    if uses < 2:
        print("   ⚠️ _generate 사용이 2곳(휴장용·평일용) 미만입니다 — 남은 분기는 직접 확인이 필요합니다")


main()