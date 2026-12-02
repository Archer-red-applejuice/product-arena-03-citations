# 参考文献与引用管理 Skill

按「挂得对 · 编得顺 · 收得净 · 对得上」四不变式整理学术稿件中的参考文献与正文引用：引用插到论断句、编号连锁更新并双向同步、重复条目可解释归并、每条引用真实可定位。

## 结构
- `SKILL.md`：完整工作流（硬规则 + 六阶段 + 数据结构 + 输出契约 + 自检）。
- `scripts/citations.py`：`dedup`（去重归并，产出 id_map）/ `renumber`（编号连锁更新，消费 id_map）/ `verify`（一致性核验，8 项检查含区间良构/双射/DOI 诚实状态）/ `export`（导出 result.json + manuscript.md + bibliography.csv + merge_report.md）/ `selftest`（自测）。
- `reference/`：字段字典、质量清单、故障排查、核验 schema。
- `templates/result.template.json`：result.json 模板。
- `demo/citations_case/`：真实多文献案例（5 条含 2 条同 DOI 重复 → 去重后 4 条），含四步流水线产物与 output_contract.json/contract.json。
- `SELF_EVAL.md`：提交前自评对照。

## 运行
```bash
python3 scripts/citations.py selftest          # 自测（ok=true 才提交）
python3 scripts/citations.py dedup bib.json dedup.json
python3 scripts/citations.py renumber ms.txt dedup.json renumber.json
python3 scripts/citations.py verify manuscript_final.txt bibliography_final.json verification.json
python3 scripts/citations.py export /app/work /app/output
```

## 关键词
参考文献、引用管理、citation、参考文献去重、编号更新、交叉引用、正文文献一致性、BibTeX、GB/T 7714、DOI 核验。
