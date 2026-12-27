"""MacのiCloud上の本文と索引を読み取り専用で点検する。標準出力は集計だけ。"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

SCOPE = "wiki-index-md-v1"
MAX_BYTES = 64 * 1024 * 1024
DIGEST = re.compile("[0-9a-f]{64}")
SWIFT = """
import Foundation
let paths = try JSONDecoder().decode([String].self, from: FileHandle.standardInput.readDataToEndOfFile())
let keys: Set<URLResourceKey> = [.ubiquitousItemDownloadingStatusKey,
    .ubiquitousItemHasUnresolvedConflictsKey, .ubiquitousItemIsUploadedKey,
    .ubiquitousItemIsUploadingKey]
var rows = [[String]]()
for path in paths {
    var row = ["unknown", "unknown", "unknown"]
    if let v = try? URL(fileURLWithPath:path).resourceValues(forKeys:keys) {
        switch v.ubiquitousItemDownloadingStatus {
        case .current: row[0] = "current"
        case .downloaded: row[0] = "old"
        case .notDownloaded: row[0] = "absent"
        default: break
        }
        if let conflict = v.ubiquitousItemHasUnresolvedConflicts {
            row[1] = conflict ? "conflict" : "clear"
        }
        if v.ubiquitousItemIsUploaded == true && v.ubiquitousItemIsUploading == false {
            row[2] = "sent"
        } else if v.ubiquitousItemIsUploaded == false || v.ubiquitousItemIsUploading == true {
            row[2] = "pending"
        }
    }
    rows.append(row)
}
FileHandle.standardOutput.write(try JSONEncoder().encode(rows))
"""


def states(paths):
    proc = subprocess.run(["/usr/bin/swift", "-e", SWIFT], capture_output=True,
                          input=json.dumps(paths).encode(), check=True, timeout=60)
    rows = json.loads(proc.stdout)
    if len(rows) != len(paths):
        raise ValueError("状態の件数が一致しません")
    return rows


def valid(name):
    parts = name.split("/")
    return (name == "index.md" or
            (len(parts) > 1 and parts[0] in ("wiki", "index") and name.endswith(".md")
             and all(p not in ("", ".", "..") and chr(0) not in p for p in parts)))


def inventory(root):
    files = {}

    def visit(path):
        st = path.lstat()
        if stat.S_ISDIR(st.st_mode):
            for child in sorted(path.iterdir()):
                visit(child)
        elif stat.S_ISREG(st.st_mode):
            if path.suffix == ".md":
                name = path.relative_to(root).as_posix()
                if not valid(name):
                    raise ValueError("範囲外の項目です")
                files[name] = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns,
                               st.st_ctime_ns, getattr(st, "st_flags", 0))
        else:
            raise ValueError("リンクまたは特殊ファイルのため中止しました")

    for folder in ("wiki", "index"):
        if not stat.S_ISDIR((root / folder).lstat().st_mode):
            raise ValueError("対象のフォルダがありません")
        visit(root / folder)
    if os.path.lexists(root / "index.md"):
        visit(root / "index.md")
    if not files or sum(v[2] for v in files.values()) > MAX_BYTES:
        raise ValueError("対象が空か容量の上限を超えました")
    return files


def scan(root, inspect=states, bodies=False):
    """本文を保持するのは補助転送を明示したときの送信可能な版だけ。"""
    root = root.resolve(strict=True)
    for _ in range(2):
        start = time.time()
        before = inventory(root)
        paths = [str(root / name) for name in before]
        flags = inspect(paths)
        rows, content = {}, {}
        for (name, info), state in zip(before.items(), flags):
            row = rows[name] = [*state, None]
            if state[0] in ("absent", "unknown") or info[-1] & 0x40000000:
                continue
            try:
                with open(root / name, "rb", opener=lambda p, f: os.open(p, f | os.O_NOFOLLOW)) as stream:
                    data = stream.read(info[2] + 1)
            except OSError:
                continue
            if len(data) == info[2]:
                row[3] = hashlib.sha256(data).hexdigest()
                if bodies and ready(row):
                    content[name] = data
        if len(rows) == len(before) and flags == inspect(paths) and before == inventory(root):
            return dict(scope=SCOPE, started=start, finished=time.time(), rows=rows), content
    raise RuntimeError("検査中に版か一覧が変わりました。再検査が必要です")


def ready(row):
    return row[:3] == ["current", "clear", "sent"] and bool(row[3])


def validate(report):
    rows = report["rows"]
    if report["scope"] != SCOPE or not isinstance(rows, dict) or not rows:
        raise ValueError("検査範囲が不正です")
    for name, row in rows.items():
        if not (valid(name) and isinstance(row, list) and len(row) == 4
                and row[0] in ("current", "old", "absent", "unknown")
                and row[1] in ("clear", "conflict", "unknown")
                and row[2] in ("sent", "pending", "unknown")
                and (row[3] is None or DIGEST.fullmatch(row[3]))):
            raise ValueError("検査項目が不正です")
    return rows


def summary(report):
    rows = validate(report)
    return dict(total=len(rows), versions=dict(Counter(r[0] for r in rows.values())),
                conflicts=dict(Counter(r[1] for r in rows.values())),
                upload=dict(Counter(r[2] for r in rows.values())),
                hashed=sum(bool(r[3]) for r in rows.values()),
                ready=sum(ready(r) for r in rows.values()))


def compare(sender, receiver):
    left, right = validate(sender), validate(receiver)
    counts = Counter()
    for name in left.keys() | right.keys():
        a, b = left.get(name), right.get(name)
        if not a or not b:
            counts["receiver_only" if b else "sender_only"] += 1
        elif not a[3] or not b[3]:
            counts["unreadable"] += 1
        elif a[3] != b[3]:
            counts["different"] += 1
        elif ready(a) and ready(b):
            counts["verified"] += 1
        else:
            counts["same_but_held"] += 1
    complete = ("index.md" in left and all(any(n.startswith(d) for n in left)
                for d in ("index/", "wiki/")) and set(counts) == {"verified"})
    return dict(counts=dict(counts), complete=complete)


if __name__ == "__main__":
    try:
        report, _ = scan(Path.home() / "llm-wiki")
        print(json.dumps(summary(report), sort_keys=True))
        raise SystemExit(0 if compare(report, report)["complete"] else 2)
    except Exception as error:
        raise SystemExit("点検を完了できませんでした " + type(error).__name__) from None
