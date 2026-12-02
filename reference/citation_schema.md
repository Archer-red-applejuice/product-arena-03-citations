# 参考文献与引用管理 — 去重判据、编号更新与核验口径

## 数据流

```
/input/case.json + 稿件 + 文献库(BibTeX/RIS/文末列表)
        │  (S0) 结构化 → bibliography.json + manuscript.txt
        ▼
/app/work/{bibliography.json, manuscript.txt}
        │  (S1) Agent 引用定位  (S2) citations.py dedup
        ▼
/app/work/{dedup.json(含 id_map), change_records.json}
        │  (S3) citations.py renumber(消费 id_map)  (S4) citations.py verify
        ▼
/app/work/{renumber.json, manuscript_final.txt, bibliography_final.json, verification.json}
        │  (S5) citations.py export
        ▼
/app/output/{result.json, manuscript.md, bibliography.csv, merge_report.md}
```

## 去重判据（可解释，收得净）

| 优先级 | 判据 | 归一化 |
|-|-|-|
| 1 | 相同 DOI | 小写、去 https://doi.org/ 与 doi: 前缀 |
| 2 | 标题 + 作者 + 年份一致 | 标题去版本号(v1/v2)/arXiv 号/URL/标点、小写、空白折叠；作者去 and/&/et al.、非字母、小写 |

- 中英文题名等价：Agent 在归一化前先统一（如 "图注意力网络" ↔ "Graph Attention Networks"）。
- **同名作者不同文献**：标题不同则不合并，避免误合并。
- dedup 产出 `id_map`：旧 id → 去重后规范 id，renumber 靠它归并重复条目。

## 编号连锁更新（编得顺）

1. 消费 `dedup.json` 的 `id_map`（旧编号→去重后规范编号），先归并重复条目。
2. 提取正文 `[n]` / `[n,m]` / `[n-m]`（含 `–`/`—` 区间）标记。
3. 按**首次出现顺序**排新编号 1..N。
4. 未在正文出现但仍在列表的条目追加到末尾（保留）。
5. 替换正文全部标记 + 按新编号重建文末列表，写 `manuscript_final.txt` / `bibliography_final.json`。
6. 区间 `[a-b]` 按「展开→逐项映射→重压缩」重组，中间项不丢（`a>b`/非整数判非法）。

## 一致性核验（对得上）

| 检查 | 级别 | 说明 |
|-|-|-|
| citation_in_range | FAIL | 正文引用编号超出列表范围(1..N) |
| bibliography_continuous | FAIL | 文末列表编号有缺失/断层 |
| range_wellformed | FAIL | 区间引用 `a>b` 或非整数 |
| intext_list_bijection | FAIL | 正文引用集合与文末列表编号集合未逐一对应 |
| uncited_entries | WARN | 列表有条目未被正文引用 |
| citation_style_consistency | WARN | 数字式与著者-出版年式混用 |
| author_year_count | INFO | 著者-出版年式引用计数（顺序编码制可忽略） |
| doi_verification | WARN | 有 DOI 未核验(not_checked>0)；只认真实联网核验 |

## 引用形式

- 顺序编码制：`[1]`、`[1,2]`、`[1-3]`，上标或行内，编号按出现顺序。
- 著者-出版年制：`(Smith, 2020)`、`(Smith et al., 2020)`、`Smith (2020)`。
- 脚注制：脚注编号与正文标记一致。
- 一句多引 `[1,2]`；多句一引复用编号。

## 四不变式 ↔ 机制对照

| 不变式 | 机制 |
|-|-|
| 挂得对 | S1 逐句判断需要来源的论断句，引用插句末非段末，新增引用带 claim+basis |
| 编得顺 | S3 renumber 消费 id_map 归并 + 首次出现顺序重排 + 双向同步 |
| 收得净 | S2 dedup DOI/标题+作者年份 可解释归并，防误合并 |
| 对得上 | S4 verify 范围/连续/区间良构/双射检查 + DOI 诚实核验（未联网标 not_checked） |

## 评分对照（100 + GitHub 5）

实际效果40 / 使用增益25 / 创新增益15 / 可靠体验10 / 生态贡献10 / GitHub5。

## 失败模式

- 引用堆段末 → 挂得对失分。
- 删改后不重排编号 → 编得顺失分。
- 同文多条不合并 / 同名不同文献误合并 → 收得净失分。
- 编造条目、元数据错配 → 对不上失分。
- 未联网核验却标 verified、谎报 doi_resolved → 对不上失分（诚实性问题）。
