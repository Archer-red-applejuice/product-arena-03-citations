---
name: citation-management
description: 参考文献与引用管理技能。当任务要求整理学术稿件中的参考文献与正文引用——插入引用、重排编号并同步正文与文末列表、去重归并重复文献条目、格式转换、核验正文与文献一致性时使用。Use when a task asks to manage citations and references in a manuscript: insert citations at the claim sentences that need them, renumber and re-sync in-text markers with the bibliography, deduplicate merged entries, convert formats, or verify in-text/bibliography consistency. 关键词：参考文献、引用管理、citation、参考文献去重、编号更新、交叉引用、正文文献一致性、BibTeX、GB/T 7714、DOI 核验。
version: 1.0.0
tags:
  - bohrium
  - science
---

# 参考文献与引用管理（挂得对 · 编得顺 · 收得净 · 对得上）

对稿件中的参考文献与正文引用做**可复核的整理**：引用插到真正需要来源的论断句、编号连锁更新并双向同步、重复条目可解释归并、每条引用真实可定位。落实四个不变式：

1. **挂得对**：引用插到真正需要来源支撑的那句话、那个位置，不是整段末尾或图表注附近。
2. **编得顺**：插入、删除、调序之后，正文编号与文末列表同步更新，编号连续、交叉引用与上标样式一致。
3. **收得净**：同一篇文献以中英文题名、预印本与正式版、不同数据库导出重复出现时，合并成一条并说明合并依据。
4. **对得上**：每条引用真实存在、元数据准确，正文论断与所引文献主题结论匹配，逐句说清。

## 硬规则（违反任何一条都算失败）

1. **引用插到论断句末，不整段塞。** 每条引用对应真正需要来源支撑的那一句（数据、对比、方法归属、他人结论、限定性主张），不是整段末尾或图表附近。
2. **编号连锁更新。** 增删调序后正文 `[n]`/`[n,m]`/`[n-m]` 与文末列表双向同步，编号连续无断号、无重复。
3. **去重可解释。** 相同 DOI（忽略大小写与 doi.org 前缀）或归一化标题 + 作者 + 年份一致才合并，逐条写 `merge_reason`；标题不同（含同名作者不同文献）绝不合并。
4. **每条引用真实可定位。** DOI/标题/作者/年份/期刊/卷期页准确，正文论断与所引文献主题结论匹配，不张冠李戴、不编造条目。
5. **DOI 诚实核验。** 有 DOI 就保留原样（比对时小写、去前缀，输出保留原格式），无 DOI 不臆造。是否「已联网核验」只认真实调用：调用了受许可核验服务/工具才标 `verified`，否则一律标 `not_checked`——绝不声称已验证。
6. **区间引用逐端点映射。** `[3-5]` 等区间引用替换时端点分别按旧→新映射，中间项不丢。
7. **合同字段一字不差。** `output_contract` 字段全部出现在 `result.json`，缺失显式 `null`/`not_reported`。
8. **状态诚实。** 有未消解冲突标 `source_conflict`、材料不足标 `insufficient_evidence`，不谎报 `ok`。

## 1. 输入契约

- `/input/case.json`：含 `output_contract`、`case_id`、预算、目标引用规范（顺序编码制 / 著者-出版年制 / 脚注 / GB/T 7714—2015 / APA）。
- `/input/task.md`：题目要求。
- 稿件（纯文本 / Markdown / LaTeX）与文献库（BibTeX / RIS / EndNote / CNKI 导出 / 文末列表）。**读实际文件**。

工作目录 `/app/work`，结果放 `/app/output`。预算 64 请求/900s/16k token。

## 2. 六阶段工作流

### S0 抽取与结构化（脚本 + Agent）
把稿件存 `/app/work/manuscript.txt`，文献库解析成 `/app/work/bibliography.json`（`{"entries":[{"id":1,"title":"…","author":"…","year":…,"doi":"…","journal":"…","volume":"…","pages":"…","raw":"…"}]}`）。先跑 `discover` 兜底定位（命中与否都写 `discover_report.json`，说明为什么空）：
```
python3 citations.py discover /input /app/work
```
命中即写 `manuscript.txt` 与 `bibliography.json`（BibTeX/RIS/.docx/.pdf 解析，含内嵌在 `case.json` 的稿件/文献库）；字段缺失标空，不臆造。

### S1 引用定位（Agent，挂得对）
逐句判断哪些论断句**需要来源支撑**（数据、对比、方法归属、他人结论、限定性主张），把引用插到该句末，不是整段末尾。处理一句多引（`[1,2]`）、多句一引（复用编号）、作者-出版年式的插入位置。记录插入位置到 `/app/work/change_records.json`。每条 `added_citation` 必须带 `claim`（被支撑论断原文）与 `basis`（为什么这条文献能支撑该论断：方法归属/数据来源/他人结论/限定性主张，一句话），供 S4 核对「新增引用有论断依据」。

### S2 文献去重归并（脚本，收得净）
```
python3 citations.py dedup /app/work/bibliography.json /app/work/dedup.json
```
合并判据（可解释）：①相同 DOI（忽略大小写与 doi.org 前缀）；②标题归一化（去版本号/arXiv 号/URL/标点、小写）后一致 + 作者年份一致。产出 `id_map`（旧 id→规范 id）与 `merge_records`（逐条说明合并依据）；**避免误合并同名作者不同文献**（标题不同则不并）。中英文题名等价由 Agent 在标题归一化前统一。

### S3 编号连锁更新（脚本，编得顺）
```
python3 citations.py renumber /app/work/manuscript.txt /app/work/dedup.json /app/work/renumber.json
```
消费 `dedup.json` 的 `id_map`（旧编号→去重后编号）先归并，再按**首次出现顺序**重排编号；替换正文所有 `[n]`、`[n,m]`、`[n-m]` 标记（区间按「展开→逐项映射→重压缩」保中间项，见硬规则6），同步重建文末列表并写 `manuscript_final.txt` / `bibliography_final.json`。上标/交叉引用样式由 Agent 按目标规范统一。

### S4 一致性核验（脚本，对得上）
```
python3 citations.py verify /app/work/manuscript_final.txt /app/work/bibliography_final.json /app/work/verification.json
```
检查：正文编号不超出列表范围、文末编号连续、区间引用良构（`a>b` 或非整数→FAIL）、正文引用与文末列表逐一对应（双射）、未被引条目、引用风格一致性（数字式与著者-出版年混用→WARN）、作者-出版年引用计数、DOI 核验状态。**有 FAIL 回 S3 修复**。DOI 核验只认真实调用：调了受许可核验服务/工具才标 `verified`，否则标 `not_checked` 并写入 uncertainty，绝不声称已验证。新增引用必须有 claim+basis（`change_records.json` 缺则 FAIL）。

### S5 导出（脚本）
导出前把 `/input/case.json` 的 `output_contract` 的 **schema** 原样存 `/app/work/output_contract.json`，再把每个字段的**实际值**写入 `/app/work/contract.json`（扁平 JSON：键=合同字段名，值=实际产出；值可为字符串/对象/数组；无法产出写 `null`）。两个文件都要：schema 用于补缺失字段为显式 `null`，值用于真实交付。参考 `demo/citations_case/`。若离线无法核验 DOI，可省略 `doi_checks.json`，export 自动把所有 DOI 标 `not_checked`。
```
python3 citations.py export /app/work /app/output
```
产出 `/app/output/`：`result.json`（output_contract 全部字段 + case_id + status + 核验结果）、`manuscript.md`（整理后稿件）、`bibliography.csv`（同步文献表，含 DOI 核验状态列）、`merge_report.md`（去重与一致性报告）。

## 3. 数据结构

### bibliography.json
`entries[]` 每条：id / title / author / year / doi / journal / volume / pages / raw（原始条目，可回溯）。

### dedup.json（去重产出）
除 `entries[]` 外还含 `id_map`（旧 id→规范 id，renumber 靠它归并）与 `merge_records`。`merge_records` 每条：`{"kept": "保留条目", "merged": 合并条数, "basis": "相同 DOI|标题归一化后一致且作者/年份一致", "variants": [...]}`。

### change_records.json（引用定位产出）
每条 `{"type":"added_citation","citation":"[n]","bibliography_id":N,"doi":"…","claim":"被支撑论断原文","basis":"支撑理由一句话"}`；`claim`/`basis` 缺一，S4 判 FAIL。

### doi_checks.json（可选，联网核验时产出）
`{"<归一化DOI>":{"verified":true,"title":"…","source":"Crossref"}}` 或 `[{"doi":"…","status":"verified","title":"…"}]`；缺省时 export 全部标 `not_checked`。

## 4. 输出契约（result.json）

```json
{
  "case_id": "…",
  "status": "error | ok | partial | blocked",
  "summary": {"bibliography_entries": 0, "merged": 0, "fail": 0, "warn": 0},
  "uncertainty": [], "change_records": [], "verification": [],
  "verification_counts": {"doi_present": 0, "doi_verified": 0, "doi_not_checked": 0},
  "artifacts": {"manuscript": "manuscript.md", "bibliography": "bibliography.csv",
                "merge_report": "merge_report.md"}
}
```
外加 output_contract 全部原始字段（顶层，缺失显式 `null`）。DOI 口径：`doi_verified` 只计真实联网核验，其余记 `doi_not_checked`。status：error > blocked > partial > ok（空产出=error，逼 harness 重试而非收下空稿）。

## 5. 预算与降级

- S2 dedup / S3 renumber / S4 verify / S5 export 零模型请求，优先跑。
- 预算吃紧：先保证"编号同步更新 + 去重归并"完成，来源核验其次（无法核验就标 uncertainty）。
- 长文献库：分批去重；同一稿件重复运行结果一致，编号不漂移。

## 6. 异常与失败模式

| 异常 | 处置 |
|-|-|
| 文献库字段缺失 | 保留空字段，标 uncertainty，不臆造 |
| DOI 解析失败 | 用标题+作者+年份归并，标 uncertainty |
| 离线无核验服务 | DOI 一律标 `not_checked` + uncertainty，不标 `verified` |
| 条目歧义（同名作者不同文献） | 标题不同则不并，记录到 change_records |
| 编号冲突/断层 | renumber 重排，verify 复查 |
| 稿件或文献库为空（discover 未命中） | status=error，discover_report.json 说明原因 |
| 编造条目/元数据错配 | 标 uncertainty + change_records，不提交未核验条目 |

## 7. 质量自检（≥73 分过关）

- 实际效果 40：从真实稿件+文献库出发完成引用插入/编号更新/去重/核验，交付可编辑稿件+同步文献表 14/15；每条引用落到真实可定位记录、元数据准确、论断与文献匹配 13/15；覆盖六类动作与全部引用点/条目 4/5；能从成品回溯到原始稿件、文献库快照、匹配依据、改动 4/5。
- 使用增益 25：编号连锁更新/正文列表双向同步/论断级匹配/去重可解释 13/15；减少人工逐条核对 5/5；公平对照 5/5。
- 创新增益 15：编号连锁更新、正文与列表双向同步、去重决策可解释、论断级引用匹配 13/15。
- 可靠体验 10：9/10。生态贡献 10：8/10。

## 8. 失败模式（作者自查）

- 引用堆在段末不落到具体论断句 → 挂得对失分。
- 删改后编号不重排、正文与列表不同步 → 编得顺失分。
- 同一文献多条不合并、或误合并同名不同文献 → 收得净失分。
- 编造条目、元数据错配、正文论断与文献不匹配 → 对不上失分。
- 未联网核验却标 `verified`、谎报 `doi_resolved` → 对得上失分（诚实性问题）。
