# 字段字典 — 文献条目与核验字段

## bibliography.json `entries[]`
| 字段 | 类型 | 必填 | 含义 |
|-|-|-|-|
| id | int | 是 | 条目编号（导出时按首次出现重排） |
| title | string | 是 | 标题（去版本号/arXiv/URL/标点归一化用于比对） |
| author | string | 是 | 作者（原文顺序） |
| year | int | 是 | 年份，缺失标 null |
| doi | string | 是 | DOI（比对时小写、去 doi.org 前缀，输出保留原格式） |
| journal | string | 否 | 期刊/会议 |
| volume | string | 否 | 卷 |
| pages | string | 否 | 页 |
| raw | string | 是 | 原始条目，可回溯 |

## dedup.json（去重产出）
- `entries[]`：去重后的规范条目（id 重赋 1..N）。
- `id_map`：旧 id → 规范 id（renumber 靠它归并）。
- `merge_records[]`：`{kept, merged, basis, variants}`。

## 去重判据（merge_records.basis）
- `相同 DOI`：忽略大小写与 doi.org 前缀后一致。
- `标题归一化后一致且作者/年份一致`：标题归一化（去版本号、arXiv 号、URL、标点、小写）后一致 + 作者/年份一致。
- 标题不同 → 绝不合并（同名作者不同文献防护）。

## change_records.json（引用定位产出）
每条 `{"type":"added_citation","citation":"[n]","bibliography_id":N,"doi":"…","claim":"被支撑论断原文","basis":"支撑理由一句话"}`。`claim`/`basis` 缺一 → S4 判 FAIL。

## 核验检查项（verification.findings）
`citation_in_range`（正文编号不出列表范围）/ `bibliography_continuous`（文末编号连续）/ `range_wellformed`（区间 `a>b` 或非整数）/ `intext_list_bijection`（正文引用与列表编号逐一对应）/ `uncited_entries`（未被引条目）/ `citation_style_consistency`（数字式与著者-出版年混用）/ `author_year_count`（作者-出版年计数）/ `doi_verification`（DOI 核验状态）。

## DOI 核验状态（诚实口径）
`doi_present`（有 DOI 条目数）/ `doi_verified`（真实联网核验数）/ `doi_not_checked`（未核验数）。未调用受许可核验服务一律 `not_checked`，绝不标 `verified`。

## 状态优先级
`blocked` > `partial`（有 fail）> `ok`。有未消解冲突标 source_conflict、材料不足标 insufficient_evidence（诚实）。
