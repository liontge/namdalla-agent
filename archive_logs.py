"""
루트에 쌓이는 일별 txt 로그(accnt_*, pension_*, trend_* 등 파일명 끝에
YYYYMMDD가 붙은 파일들)를 log/ 폴더로 정리.
파일명에 박힌 날짜 기준 5일 이상 지난 파일만 이동한다 (mtime이 아님 —
백필/재실행으로 mtime이 바뀌어도 실제 로그 날짜는 그대로 유지되므로).

실행: python archive_logs.py           # 5일 기준
      python archive_logs.py --days 10 # 기준일 조정
"""
import os
import re
import shutil
import sys
from datetime import datetime, timedelta

LOG_DIR = "log"
DATE_RE = re.compile(r"(\d{8})\.txt$")


def archive_old_txt_logs(days: int = 5, base_dir: str = ".") -> int:
    cutoff = datetime.now() - timedelta(days=days)
    log_dir = os.path.join(base_dir, LOG_DIR)
    os.makedirs(log_dir, exist_ok=True)

    moved = 0
    for fname in os.listdir(base_dir):
        if not fname.endswith(".txt"):
            continue
        m = DATE_RE.search(fname)
        if not m:
            continue
        src = os.path.join(base_dir, fname)
        if not os.path.isfile(src):
            continue
        try:
            file_date = datetime.strptime(m.group(1), "%Y%m%d")
        except ValueError:
            continue
        if file_date < cutoff:
            shutil.move(src, os.path.join(log_dir, fname))
            moved += 1

    print(f"🗂️ txt 로그 {moved}개를 {log_dir}/ 로 이동 완료 (기준: {days}일 이전)")
    return moved


if __name__ == "__main__":
    n = 5
    if "--days" in sys.argv:
        n = int(sys.argv[sys.argv.index("--days") + 1])
    archive_old_txt_logs(n)
