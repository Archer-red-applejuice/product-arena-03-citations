# Demo：参考文献去重 + 编号连锁更新

一个最小但真实的多文献案例，演示 citations.py 的四步流水线：
去重归并（相同 DOI 的重复条目）→ 编号按首次出现重排 → 一致性核验 → 导出。

- `case.json`：输入契约（output_contract + case_id + 目标引用规范）。
- `manuscript.txt`：正文（含 `[n]`、`[n,m]`、`[n-m]`、作者-出版年引用）。
- `bibliography.json`：文献库（6 条，其中 2 条是同一 DOI 的重复条目）。
- `result.json` / `manuscript.md` / `bibliography.csv` / `merge_report.md`：`citations.py export` 的真实产物。
- `verification.json`：`citations.py verify` 的真实产物。

运行：
```bash
python3 scripts/citations.py dedup bibliography.json dedup.json
python3 scripts/citations.py renumber manuscript.txt bibliography.json renumber.json
python3 scripts/citations.py verify manuscript.txt bibliography.json verification.json
python3 scripts/citations.py export . output
```
