# 提交前质量清单（对照四不变式 + 评分五维）

## 挂得对
- [ ] 每条引用落到论断句末（数据/对比/方法归属/他人结论/限定主张）
- [ ] 一句多引 `[1,2]`、多句一引（复用编号）、作者-出版年式位置正确
- [ ] 新增引用带 claim+basis（论断依据），无依据不新增

## 编得顺
- [ ] 正文 `[n]`/`[n,m]`/`[n-m]` 与文末列表双向同步
- [ ] 编号连续无断号/重复，上标与交叉引用样式一致
- [ ] 区间引用逐端点映射，中间项不丢（`a>b`/非整数判非法）

## 收得净
- [ ] 相同 DOI / 归一化标题+作者+年份 的重复条目合并，merge_reason 逐条
- [ ] 同名作者不同文献（标题不同）不误合并

## 对得上
- [ ] 每条引用 DOI/标题/作者/年份准确，可定位
- [ ] 正文论断 ↔ 所引文献主题结论匹配，无张冠李戴
- [ ] 新增引用有 claim+basis（论断依据），无依据不新增
- [ ] DOI 只认真实联网核验；离线一律标 not_checked，不标 verified

## 合同
- [ ] output_contract 字段全部出现在 result.json，缺失显式 null
- [ ] case_id 正确、status 诚实

## 运行自检
```bash
python3 scripts/citations.py dedup /app/work/bibliography.json /app/work/dedup.json
python3 scripts/citations.py renumber /app/work/manuscript.txt /app/work/dedup.json /app/work/renumber.json
python3 scripts/citations.py verify /app/work/manuscript_final.txt /app/work/bibliography_final.json /app/work/verification.json
python3 scripts/citations.py export /app/work /app/output
python3 scripts/citations.py selftest
```
selftest ok=true 且 verify 无 FAIL 才提交。
