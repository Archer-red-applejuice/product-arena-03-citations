# 提交前自评 — 参考文献与引用管理（挂得对 · 编得顺 · 收得净 · 对得上）

## 硬规则勾选
- [ ] 引用插到论断句末（数据/对比/方法归属/他人结论/限定主张），不整段塞
- [ ] 编号连锁更新，正文与文末列表双向同步，无断号/重复
- [ ] 去重可解释（DOI 或 归一化标题+作者+年份），merge_reason 逐条写
- [ ] 每条引用真实可定位，DOI/标题/作者/年份准确，不张冠李戴
- [ ] DOI 诚实核验（只认真实联网核验；离线一律标 not_checked，不标 verified）
- [ ] 区间引用 [3-5] 逐端点映射，中间项不丢
- [ ] output_contract 字段全部出现，缺失显式 null
- [ ] status 诚实（source_conflict/insufficient_evidence 不谎报 ok）

## 四不变式自评
- 挂得对：每处引用位置可回溯到论断句 + 匹配依据（新增引用带 claim+basis）
- 编得顺：编号连续、正文/列表/上标/交叉引用一致
- 收得净：重复条目归并 + 误合并防护（同名不同文献不并）
- 对得上：正文论断 ↔ 文献主题结论一致；DOI 诚实（未联网不标 verified）；新增引用有 claim+basis

## 五维评分对照（≥73 过关）
- 实际效果 40：真实稿件+文献库出发，完成插入/编号/去重/核验，交付可编辑稿件+同步文献表；每条引用真实可定位；覆盖全部引用点与条目；可回溯原始稿件/文献库/匹配依据/改动。
- 使用增益 25：编号连锁更新、双向同步、论断级匹配、去重可解释。
- 创新增益 15：编号连锁更新、双向同步、去重决策可解释、论断级匹配。
- 可靠体验 10：易用/稳定/异常。
- 生态贡献 10：文档/复用/分享。

## 运行自检
```bash
python3 scripts/citations.py dedup /app/work/bibliography.json /app/work/dedup.json
python3 scripts/citations.py renumber /app/work/manuscript.txt /app/work/dedup.json /app/work/renumber.json
python3 scripts/citations.py verify /app/work/manuscript_final.txt /app/work/bibliography_final.json /app/work/verification.json
python3 scripts/citations.py export /app/work /app/output
python3 scripts/citations.py selftest
```
selftest ok=true 且 verify 无 FAIL 才提交。
