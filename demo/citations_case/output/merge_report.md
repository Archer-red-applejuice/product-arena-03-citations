# 文献去重与一致性报告

- case_id: demo-citations-001
- 去重前: 5 条，去重后: 4 条
- 核验 fail: 0，warn: 1
- DOI: 共 4 条，已核验 0，未核验 4

## 合并记录

- 合并：Graph Attention Networks（相同 DOI，合并 2 条）

## 核验

| 检查项 | 级别 | 结果 |
|-|-|-|
| citation_in_range | PASS | 正文引用 [1, 2, 3, 4]；超出列表范围(1..4): [] |
| bibliography_continuous | PASS | 文末列表编号 [1, 2, 3, 4]；缺失: [] |
| range_wellformed | PASS | 非法区间引用（a>b 或非整数）: [] |
| intext_list_bijection | PASS | 正文引用与文末列表逐一对应 |
| uncited_entries | PASS | 未被正文引用的条目: [] |
| citation_style_consistency | INFO | 数字式引用 6 处，著者-出版年式 0 处 |
| author_year_count | INFO | 检测到著者-出版年式引用 0 处（顺序编码制下可忽略） |
| doi_verification | WARN | DOI 现状: 共 4 条，已核验 0，未核验 4 |