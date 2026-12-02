#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""citations.py — 参考文献与引用管理 Skill 的确定性脚本。

子命令：
  discover  <input_dir> <workdir>      -> S0 抽取：定位稿件 + 定位文献库，写 manuscript.txt / bibliography.json / discover_report.json
  dedup     <bib.json>                 -> 文献去重归并（可解释合并依据 + id_map）
  renumber  <manuscript.txt> <dedup.json> -> 按首次出现顺序重排编号，同步正文与文末列表
                                              （消费去重后的 dedup.json；区间引用展开→映射→重压缩）
  verify    <manuscript.txt> <bib.json> -> 正文—文献一致性核验（对得上 + 区间良构 + 双射 + DOI 状态）
  export    <workdir>                  -> 渲染 result.json / manuscript.md / bibliography / merge_report
  selftest                             -> 合成样例自测（断言式，失败退出码 1）

四不变式：挂得对 / 编得顺 / 收得净 / 对得上。确定性脚本承担编号连锁更新、去重归并、
一致性核验；"挂得对"（引用是否插到需要来源的论断句）由 Agent 依据规则判断。

DOI 核验诚实口径：脚本本身绝不联网。有 DOI 只有两种出路——
① 受许可服务产出 `doi_checks.json`（{"<归一化doi>": {"verified": true, "source": …, "checked_at": …}}）→ 标 verified；
② 无该记录 → 一律标 `not_checked`，绝不声称已联网验证。无 DOI 不臆造。
"""
import csv, html, io, json, os, re, sys, tempfile, zipfile

CIT_NUM = re.compile(r"\[(\d+(?:\s*[,，\-–—]\s*\d+)*)\]")           # [1] [1,2] [1-3]
AUTHOR_YEAR = re.compile(r"\(([A-Z][A-Za-z\-]+(?:\s+(?:and|&|et\s+al\.?)?\s*[A-Z][A-Za-z\-]+)?(?:\s+et\s+al\.?)?,\s*\d{4}[a-z]?)\)")

def _read(path):
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return io.open(path, encoding=enc).read()
        except Exception:
            continue
    return io.open(path, encoding="utf-8", errors="replace").read()

def _read_json(path):
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return json.loads(io.open(path, encoding=enc).read())
        except Exception:
            continue
    return json.loads(io.open(path, encoding="utf-8", errors="replace").read())

def _write_json(path, obj):
    io.open(path, "w", encoding="utf-8").write(json.dumps(obj, ensure_ascii=False, indent=2))

def _to_int(v):
    if v is None:
        return None
    try:
        return int(v)
    except Exception:
        return None

def _entries_of(bib):
    """从文献库对象里取 entries 列表（兼容 bibliography.json / dedup.json / bibliography_final.json）。"""
    if isinstance(bib, dict):
        for k in ("entries", "bibliography"):
            if k in bib and isinstance(bib[k], list):
                return bib[k]
        return []
    if isinstance(bib, list):
        return bib
    return []

# ----------------------------------------------------------------------------
# 归一化与匹配
# ----------------------------------------------------------------------------
def _norm_title(t):
    t = (t or "").lower()
    t = re.sub(r"\b(?:v|ver|version)\s*\d+(\.\d+)?\b", "", t)
    t = re.sub(r"arxiv\s*:\s*[\w.\-/]+", "", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def _norm_doi(d):
    d = (d or "").strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.strip()

def _norm_author(a):
    a = (a or "").lower()
    a = re.sub(r"\b(and|&|et\s+al\.?)\b", " ", a)
    a = re.sub(r"[^a-z\u4e00-\u9fff]+", " ", a)
    return re.sub(r"\s+", " ", a).strip()

def _entry_key(e):
    """可解释匹配键：DOI 优先，否则 归一化标题+作者+年份。"""
    doi = _norm_doi(e.get("doi", ""))
    if doi:
        return ("doi", doi)
    t = _norm_title(e.get("title", ""))
    a = _norm_author(e.get("author", "") or e.get("authors", ""))
    y = str(e.get("year", "")).strip()
    if t:
        return ("title", f"{t}|{a}|{y}")
    return ("raw", _norm_title(e.get("raw", "")))

def _expand_range(part):
    """把单个引用片段展开为整数列表：'3'->[3]，'3-5'/'3–5'/'3—5'/'3 - 5'->[3,4,5]。
    非法（a>b、非整数）返回 None。"""
    part = (part or "").strip()
    if re.fullmatch(r"\d+", part):
        return [int(part)]
    m = re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)", part)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b:
            return list(range(a, b + 1))
    return None

def _compress(nums):
    """排序去重后把连续段压成 '1-3,5' 形式（连续长度>=2 才用区间），保证中间项不丢。"""
    nums = sorted(set(int(x) for x in nums))
    if not nums:
        return ""
    out = []
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 1:
            out.append(f"{nums[i]}-{nums[j]}")
        else:
            out.append(str(nums[i]))
        i = j + 1
    return ",".join(out)

def _doi_status(entries, doi_checks):
    """诚实 DOI 状态：present / verified / not_checked / no_doi + 逐条状态。
    doi_checks 支持 dict（键=归一化 doi）或 list（元素带 doi 字段）。"""
    checks = {}
    if isinstance(doi_checks, dict):
        checks = {_norm_doi(k): v for k, v in doi_checks.items() if isinstance(v, dict)}
    elif isinstance(doi_checks, list):
        for item in doi_checks:
            if isinstance(item, dict) and item.get("doi"):
                checks[_norm_doi(item["doi"])] = item
    present = verified = not_checked = 0
    per = []
    for e in entries:
        raw_doi = e.get("doi", "") if isinstance(e, dict) else ""
        nd = _norm_doi(raw_doi)
        eid = e.get("id", e.get("num")) if isinstance(e, dict) else None
        if not nd:
            per.append({"id": eid, "doi": None, "status": "no_doi"})
            continue
        present += 1
        rec = checks.get(nd) or checks.get(raw_doi)
        if rec and rec.get("verified"):
            verified += 1
            per.append({"id": eid, "doi": raw_doi, "status": "verified",
                        "source": rec.get("source"), "checked_at": rec.get("checked_at")})
        else:
            not_checked += 1
            per.append({"id": eid, "doi": raw_doi, "status": "not_checked"})
    return {"doi_present": present, "doi_verified": verified, "doi_not_checked": not_checked,
            "doi_status": per}

# ----------------------------------------------------------------------------
# dedup
# ----------------------------------------------------------------------------
def cmd_dedup(bib_path, out_path):
    bib = _read_json(bib_path)
    entries = _entries_of(bib)
    # 缺数字 id 的条目按位置序补 id（1..N），保证 id_map 能正确建立（discover 解析 .bib 时 id 是字符串 key）
    for pos, e in enumerate(entries, 1):
        if isinstance(e, dict) and _to_int(e.get("id", e.get("num"))) is None:
            e["id"] = pos
    groups = {}
    order = []
    for e in entries:
        kind, key = _entry_key(e)
        gk = (kind, key)
        groups.setdefault(gk, []).append(e)
        if gk not in order:
            order.append(gk)
    merged = []
    merge_records = []
    id_map = {}  # 旧条目 id -> 去重后规范 id
    for i, gk in enumerate(order, 1):
        grp = groups[gk]
        for e in grp:
            old = _to_int(e.get("id", e.get("num")))
            if old is not None:
                id_map[old] = i
        if len(grp) == 1:
            e = dict(grp[0])
            e["id"] = i
            merged.append(e)
            continue
        # 合并：取字段最全的一条为主，其余并入 variants
        main = max(grp, key=lambda e: sum(1 for k in ("doi", "title", "author", "year", "journal", "volume", "pages") if e.get(k)))
        main = dict(main)
        main["id"] = i
        main["merged_from"] = [e.get("raw") or e.get("title") for e in grp]
        kind, key = gk
        basis = "相同 DOI" if kind == "doi" else "标题归一化后一致且作者/年份一致"
        main["merge_basis"] = basis
        merge_records.append({"kept": main.get("title") or main.get("raw"),
                              "merged": len(grp), "basis": basis,
                              "variants": [e.get("raw") or e.get("title") for e in grp]})
        merged.append(main)
    result = {"entries": merged, "id_map": id_map, "merge_records": merge_records,
              "before": len(entries), "after": len(merged)}
    if out_path:
        _write_json(out_path, result)
    return result

# ----------------------------------------------------------------------------
# renumber
# ----------------------------------------------------------------------------
def _citation_order(text):
    """按首次出现顺序返回正文引用编号列表（旧编号，未映射）。"""
    seen = []
    for m in CIT_NUM.finditer(text):
        for part in re.split(r"[,，]", m.group(1)):
            nums = _expand_range(part)
            if nums is None:
                continue
            for n in nums:
                if n not in seen:
                    seen.append(n)
    return seen

def cmd_renumber(manuscript_path, bib_path, out_path):
    text = _read(manuscript_path)
    bib = _read_json(bib_path)
    entries = _entries_of(bib)
    # id_map: 旧 id -> 去重后规范 id（dedup.json 提供；缺省为恒等，兼容直接传 bibliography.json）
    raw_id_map = bib.get("id_map", {}) if isinstance(bib, dict) else {}
    id_map = {}
    for k, v in raw_id_map.items():
        ki, vi = _to_int(k), _to_int(v)
        if ki is not None and vi is not None:
            id_map[ki] = vi
    canon = {}  # 规范 id -> 条目
    for e in entries:
        cid = _to_int(e.get("id", e.get("num")))
        if cid is not None:
            canon[cid] = e
    # 旧编号 -> 规范编号，再按规范编号首次出现顺序排最终编号
    old_order = _citation_order(text)
    canon_order = []
    for old in old_order:
        c = id_map.get(old, old)
        if c not in canon_order:
            canon_order.append(c)
    for c in sorted(canon):
        if c not in canon_order:
            canon_order.append(c)
    final_map = {c: i for i, c in enumerate(canon_order, 1)}

    def repl(m):
        inner = m.group(1)
        out = []
        for part in re.split(r"[,，]", inner):
            part = part.strip()
            nums = _expand_range(part)
            if nums is None:
                out.append(part)  # 非法片段原样保留，交给 verify 报 FAIL
                continue
            mapped = []
            seen = set()
            for n in nums:
                c = id_map.get(n, n)
                f = final_map.get(c, c)
                if f not in seen:
                    seen.add(f)
                    mapped.append(f)
            out.append(_compress(mapped))
        return "[" + ",".join(out) + "]"

    new_text = CIT_NUM.sub(repl, text)
    # 重建文末列表（按最终编号），并产出规范条目（带最终 id）
    bib_entries = []
    bib_lines = []
    for i, c in enumerate(canon_order, 1):
        e = canon.get(c)
        if e is None:
            continue
        ne = dict(e)
        ne["id"] = i
        bib_entries.append(ne)
        bib_lines.append(f"[{i}] {e.get('title') or e.get('raw') or ''}")
    old_final = {}
    for old in old_order:
        old_final[old] = final_map.get(id_map.get(old, old), old)
    result = {"mapping": old_final, "id_map": id_map, "canonical_order": canon_order,
              "manuscript": new_text, "bibliography": bib_entries,
              "bibliography_text": bib_lines}
    if out_path:
        _write_json(out_path, result)
        d = os.path.dirname(os.path.abspath(out_path))
        io.open(os.path.join(d, "manuscript_final.txt"), "w", encoding="utf-8").write(new_text)
        _write_json(os.path.join(d, "bibliography_final.json"), {"entries": bib_entries})
    return result

# ----------------------------------------------------------------------------
# verify
# ----------------------------------------------------------------------------
def cmd_verify(manuscript_path, bib_path, out_path):
    text = _read(manuscript_path)
    bib = _read_json(bib_path)
    entries = _entries_of(bib)
    n_bib = len(entries)
    doi_checks = {}
    for base in (os.path.dirname(os.path.abspath(bib_path)), os.path.dirname(os.path.abspath(manuscript_path))):
        p = os.path.join(base, "doi_checks.json")
        if os.path.exists(p):
            doi_checks = _read_json(p) or {}
            break

    cited = set()
    malformed_ranges = []
    for m in CIT_NUM.finditer(text):
        for part in re.split(r"[,，]", m.group(1)):
            part = part.strip()
            if re.search(r"[-–—]", part):
                mm = re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)", part)
                if not mm:
                    malformed_ranges.append(part)
                else:
                    a, b = int(mm.group(1)), int(mm.group(2))
                    cited.add(a)
                    cited.add(b)
                    if a > b:
                        malformed_ranges.append(part)
                    else:
                        cited.update(range(a, b + 1))
            else:
                n = _to_int(part)
                if n is not None:
                    cited.add(n)

    findings = []
    out_of_range = sorted(n for n in cited if n < 1 or n > n_bib)
    findings.append({"level": "FAIL" if out_of_range else "PASS", "check": "citation_in_range",
                     "msg": f"正文引用 {sorted(cited)}；超出列表范围(1..{n_bib}): {out_of_range}"})

    bib_nums = sorted(_to_int(e.get("id", e.get("num"))) for e in entries)
    bib_nums = [x for x in bib_nums if x is not None]
    expected = list(range(1, n_bib + 1))
    gaps = [x for x in expected if x not in bib_nums]
    findings.append({"level": "FAIL" if gaps else "PASS", "check": "bibliography_continuous",
                     "msg": f"文末列表编号 {bib_nums}；缺失: {gaps}"})

    findings.append({"level": "FAIL" if malformed_ranges else "PASS", "check": "range_wellformed",
                     "msg": f"非法区间引用（a>b 或非整数）: {malformed_ranges}"})

    cited_valid = sorted(n for n in cited if 1 <= n <= n_bib)
    if cited_valid == expected and not out_of_range:
        bi_lvl, bi_msg = "PASS", "正文引用与文末列表逐一对应"
    else:
        bi_lvl = "FAIL"
        extra = sorted(set(cited) - set(expected))
        missing = sorted(set(expected) - set(cited))
        bi_msg = f"正文引用与文末列表不一致；正文多出: {extra}，列表缺失: {missing}"
    findings.append({"level": bi_lvl, "check": "intext_list_bijection", "msg": bi_msg})

    uncited = [n for n in expected if n not in cited]
    findings.append({"level": "WARN" if uncited else "PASS", "check": "uncited_entries",
                     "msg": f"未被正文引用的条目: {uncited}"})

    ay = AUTHOR_YEAR.findall(text)
    has_num = bool(CIT_NUM.search(text))
    mixed = has_num and len(ay) > 0
    findings.append({"level": "WARN" if mixed else "INFO", "check": "citation_style_consistency",
                     "msg": f"数字式引用 {len(CIT_NUM.findall(text))} 处，著者-出版年式 {len(ay)} 处" + ("；风格混用" if mixed else "")})
    findings.append({"level": "INFO", "check": "author_year_count",
                     "msg": f"检测到著者-出版年式引用 {len(ay)} 处（顺序编码制下可忽略）"})

    ds = _doi_status(entries, doi_checks)
    doi_lvl = "WARN" if ds["doi_not_checked"] > 0 else "PASS"
    findings.append({"level": doi_lvl, "check": "doi_verification",
                     "msg": f"DOI 现状: 共 {ds['doi_present']} 条，已核验 {ds['doi_verified']}，未核验 {ds['doi_not_checked']}",
                     "doi_status": ds["doi_status"]})

    fail = sum(1 for f in findings if f["level"] == "FAIL")
    warn = sum(1 for f in findings if f["level"] == "WARN")
    result = {"fail": fail, "warn": warn, "n_bib": n_bib, "n_cited": len(cited),
              "cited": sorted(cited), "findings": findings, "doi": ds}
    if out_path:
        _write_json(out_path, result)
    return result

# ----------------------------------------------------------------------------
# discover（S0 抽取：定位稿件 + 定位文献库）
# ----------------------------------------------------------------------------
DISCOVER_MS_EXTS = (".txt", ".md", ".tex", ".markdown", ".rst", ".docx", ".pdf")
DISCOVER_BIB_EXTS = (".bib", ".ris", ".json", ".csv", ".enl")
DISCOVER_SKIP = {"case.json", "task.md"}

def _preview_bytes(path, n=200):
    try:
        with io.open(path, "rb") as f:
            return f.read(n).decode("utf-8", errors="replace")
    except Exception:
        return ""

def _extract_docx(path):
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    except Exception:
        return ""
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return html.unescape(xml).strip()

def _extract_pdf(path):
    try:
        import fitz
        doc = fitz.open(path)
        parts = [page.get_text() for page in doc]
        doc.close()
        t = "\n".join(parts).strip()
        if t:
            return t
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        t = "\n".join((p.extract_text() or "") for p in PdfReader(path).pages).strip()
        if t:
            return t
    except Exception:
        pass
    try:
        import PyPDF2
        t = "\n".join((p.extract_text() or "") for p in PyPDF2.PdfReader(path).pages).strip()
        if t:
            return t
    except Exception:
        pass
    try:
        raw = io.open(path, "rb").read()
        chunks = re.findall(rb"[\x20-\x7e]{20,}", raw)
        return "\n".join(c.decode("ascii", errors="replace") for c in chunks)
    except Exception:
        return ""

def _parse_bibtex(text):
    entries = []
    for block in re.split(r"(?=@)", text):
        block = block.strip()
        if not block.startswith("@"):
            continue
        m = re.match(r"@(\w+)\s*[\(\{]\s*([^,\)\s]+)\s*,\s*(.*)$", block, re.S)
        if not m:
            continue
        etype, key, body = m.group(1).lower(), m.group(2), m.group(3).strip()
        if etype in ("comment", "string", "preamble"):
            continue
        if body.endswith("}") or body.endswith(")"):
            body = body[:-1].strip()
        entry = {"key": key, "entry_type": etype}
        for fm in re.finditer(r"(\w+)\s*=\s*(?:\{([^}]*)\}|\"([^\"]*)\")", body):
            fname = fm.group(1).lower()
            fval = (fm.group(2) if fm.group(2) is not None else fm.group(3)).strip()
            fval = re.sub(r"[{}]", "", fval).strip()
            entry[fname] = fval
        if not entry.get("doi") and entry.get("url"):
            dm = re.search(r"10\.\d{4,9}/[^\s\"'<>]+", entry.get("url", ""))
            if dm:
                entry["doi"] = dm.group(0).rstrip(".,;)}")
        entries.append(entry)
    return entries

def _parse_ris(text):
    entries = []
    cur = None
    keymap = {"TI": "title", "T1": "title", "AU": "author", "DO": "doi",
              "JO": "journal", "T2": "journal", "JF": "journal",
              "VL": "volume", "SP": "pages", "EP": "endpage", "PB": "publisher"}
    year_tags = {"PY", "Y1", "DA"}
    for line in text.splitlines():
        line = line.rstrip()
        if line.startswith("TY  -"):
            cur = {"_authors": []}
            continue
        if line.startswith("ER  -"):
            if cur:
                entries.append(cur)
            cur = None
            continue
        if cur is None:
            continue
        m = re.match(r"([A-Z0-9]{2})\s+-\s?(.*)", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "AU":
            cur["_authors"].append(val)
        elif tag in year_tags:
            ym = re.search(r"\d{4}", val)
            if ym and not cur.get("year"):
                cur["year"] = ym.group(0)
        elif tag in keymap:
            cur[keymap[tag]] = val
    if cur:
        entries.append(cur)
    for e in entries:
        if e.get("_authors"):
            e["author"] = " and ".join(e["_authors"])
            e.pop("_authors", None)
    return entries

def _parse_csv(text):
    entries = []
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except Exception:
        return []
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0]]
    for r in rows[1:]:
        if not any(c.strip() for c in r):
            continue
        e = {}
        for i, h in enumerate(header):
            if i < len(r) and h:
                e[h] = r[i].strip()
        if e:
            entries.append(e)
    return entries

def _parse_reflist(text):
    entries = []
    for m in re.finditer(r"\[\s*(\d+)\s*\]\s*(.*?)(?=\[\s*\d+\s*\]|\Z)", text, re.S):
        body = m.group(2).strip()
        if body:
            entries.append({"id": int(m.group(1)), "raw": body})
    return entries

def _parse_bib_by_ext(path):
    return _parse_bib_text(_read(path), os.path.splitext(path)[1].lower())

def _parse_bib_text(text, ext=""):
    text = (text or "").strip()
    if not text:
        return []
    if ext == ".json" or (not ext and text[:1] in "[{"):
        try:
            ent = _entries_of(json.loads(text))
            if ent:
                return ent
        except Exception:
            pass
    if ext == ".csv":
        ent = _parse_csv(text)
        if ent:
            return ent
    if ext in (".ris", ".enl") or text.lstrip().startswith("TY  -"):
        ent = _parse_ris(text)
        if ent:
            return ent
    if ext == ".bib" or "@" in text[:2000]:
        ent = _parse_bibtex(text)
        if ent:
            return ent
    return _parse_reflist(text)

def _discover_manuscript(input_dir, case, all_files):
    if isinstance(case, dict):
        for field in ("manuscript", "draft", "text", "source_text", "full_text", "content"):
            v = case.get(field)
            if not (isinstance(v, str) and v.strip()):
                continue
            hit = None
            for cand in (os.path.join(input_dir, v), v):
                if os.path.isfile(cand):
                    hit = cand
                    break
            if hit:
                return _read(hit), f"case.json.{field} -> {v}"
            return v, f"case.json.{field}（内嵌正文）"
    for rel, p, size, preview in all_files:
        base = os.path.basename(p).lower()
        if base in DISCOVER_SKIP:
            continue
        ext = os.path.splitext(base)[1].lower()
        if ext not in DISCOVER_MS_EXTS:
            continue
        if ext == ".docx":
            t = _extract_docx(p)
        elif ext == ".pdf":
            t = _extract_pdf(p)
        else:
            t = _read(p)
        if t.strip():
            return t, f"file {rel}"
    return "", ""

def _discover_bibliography(input_dir, case, all_files):
    if isinstance(case, dict):
        for field in ("bibliography", "references", "bib", "reference_list"):
            v = case.get(field)
            if v is None:
                continue
            if isinstance(v, list):
                return v, f"case.json.{field}（list）"
            if isinstance(v, dict):
                ent = _entries_of(v)
                if ent:
                    return ent, f"case.json.{field}（dict.entries）"
                return list(v.values()), f"case.json.{field}（dict）"
            if isinstance(v, str) and v.strip():
                for cand in (os.path.join(input_dir, v), v):
                    if os.path.isfile(cand):
                        return _parse_bib_by_ext(cand), f"case.json.{field} -> {v}"
                return _parse_bib_text(v), f"case.json.{field}（内嵌文本）"
    for rel, p, size, preview in all_files:
        base = os.path.basename(p).lower()
        if base in DISCOVER_SKIP:
            continue
        ext = os.path.splitext(base)[1].lower()
        if ext in DISCOVER_BIB_EXTS:
            ent = _parse_bib_by_ext(p)
            if ent:
                return ent, f"file {rel}"
    return [], ""

def _why_empty(input_dir, case, all_files, manuscript, entries, ms_src, bib_src):
    parts = []
    names = [a[0] for a in all_files]
    keys = sorted(case.keys()) if isinstance(case, dict) else []
    if not manuscript:
        parts.append("稿件未命中：/input 下文件 " + (", ".join(names) if names else "无") +
                     "；case.json 键 " + (", ".join(keys) if keys else "无") +
                     " 的 manuscript/draft/text/source_text/full_text/content 均无可用正文或路径，且无 .txt/.md/.tex/.markdown/.rst/.docx/.pdf 可解析文件")
    if not entries:
        parts.append("文献库未命中：case.json 的 bibliography/references/bib/reference_list 无可用数据，且无 .bib/.ris/.json/.csv/.enl 文件可解析出条目")
    return "；".join(parts)

def cmd_discover(input_dir, workdir):
    """S0 抽取：定位稿件与文献库，写 manuscript.txt / bibliography.json；
    无论是否命中都写 discover_report.json（saw 全文件清单 + why_empty）。"""
    os.makedirs(workdir, exist_ok=True)
    input_dir = os.path.abspath(input_dir)
    saw = []
    all_files = []
    for root, dirs, files in os.walk(input_dir):
        dirs.sort()
        for fn in sorted(files):
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, input_dir)
            try:
                size = os.path.getsize(p)
            except Exception:
                size = 0
            preview = _preview_bytes(p)
            all_files.append((rel, p, size, preview))
            saw.append({"name": rel, "type": "file", "size": size, "preview": preview[:200]})
    case = {}
    case_path = os.path.join(input_dir, "case.json")
    if not os.path.isfile(case_path):
        for rel, p, size, preview in all_files:
            if os.path.basename(p).lower() == "case.json":
                case_path = p
                break
    if os.path.isfile(case_path):
        try:
            case = _read_json(case_path) or {}
        except Exception:
            case = {}
    for s in saw:
        if s["name"] == os.path.relpath(case_path, input_dir) and isinstance(case, dict):
            s["keys"] = sorted(case.keys())
    # 把 case.json 的 case_id 与 output_contract 落到 work/，供 export 读取（避免漏写合同字段，让缺合同从静默变显式）
    if isinstance(case, dict):
        cid = case.get("case_id")
        if cid:
            io.open(os.path.join(workdir, "case_id.txt"), "w", encoding="utf-8").write(str(cid))
        oc = case.get("output_contract")
        if isinstance(oc, dict):
            _write_json(os.path.join(workdir, "output_contract.json"), oc)
    manuscript, ms_src = _discover_manuscript(input_dir, case, all_files)
    entries, bib_src = _discover_bibliography(input_dir, case, all_files)
    # 给条目赋位置序数字 id（1..N），供 dedup 建立 id_map 与 renumber 映射旧编号
    for i, e in enumerate(entries, 1):
        if isinstance(e, dict):
            e["id"] = i
    if manuscript:
        io.open(os.path.join(workdir, "manuscript.txt"), "w", encoding="utf-8").write(manuscript)
    if entries:
        _write_json(os.path.join(workdir, "bibliography.json"), {"entries": entries})
    report = {"manuscript_found": bool(manuscript), "bibliography_found": bool(entries),
              "input_dir": input_dir, "saw": saw,
              "why_empty": _why_empty(input_dir, case, all_files, manuscript, entries, ms_src, bib_src),
              "sources": {"manuscript": ms_src, "bibliography": bib_src}}
    _write_json(os.path.join(workdir, "discover_report.json"), report)
    return report

# ----------------------------------------------------------------------------
# export
# ----------------------------------------------------------------------------
def cmd_export(workdir, outdir):
    os.makedirs(outdir, exist_ok=True)
    case_id = "unknown"
    if os.path.exists(os.path.join(workdir, "case_id.txt")):
        case_id = _read(os.path.join(workdir, "case_id.txt")).strip()
    ms_path = os.path.join(workdir, "manuscript_final.txt")
    if not os.path.exists(ms_path):
        ms_path = os.path.join(workdir, "manuscript.txt")
    manuscript = _read(ms_path) if os.path.exists(ms_path) else ""
    bib_path = os.path.join(workdir, "bibliography_final.json")
    if not os.path.exists(bib_path):
        bib_path = os.path.join(workdir, "bibliography.json")
    bib = _read_json(bib_path) if os.path.exists(bib_path) else {"entries": []}
    dedup = _read_json(os.path.join(workdir, "dedup.json")) if os.path.exists(os.path.join(workdir, "dedup.json")) else {}
    verif = _read_json(os.path.join(workdir, "verification.json")) if os.path.exists(os.path.join(workdir, "verification.json")) else {}
    contract = _read_json(os.path.join(workdir, "contract.json")) if os.path.exists(os.path.join(workdir, "contract.json")) else {}
    output_contract = _read_json(os.path.join(workdir, "output_contract.json")) if os.path.exists(os.path.join(workdir, "output_contract.json")) else {}
    doi_checks = _read_json(os.path.join(workdir, "doi_checks.json")) if os.path.exists(os.path.join(workdir, "doi_checks.json")) else {}
    uncertainty = _read_json(os.path.join(workdir, "uncertainty.json")) if os.path.exists(os.path.join(workdir, "uncertainty.json")) else []
    change_records = _read_json(os.path.join(workdir, "change_records.json")) if os.path.exists(os.path.join(workdir, "change_records.json")) else []

    entries = _entries_of(bib)
    ds = _doi_status(entries, doi_checks)

    # 新增引用论断依据检查：added_citation 必须有 claim + basis
    added_bad = []
    if isinstance(change_records, list):
        for cr in change_records:
            if isinstance(cr, dict) and cr.get("type") == "added_citation":
                if not (cr.get("claim") or "").strip() or not (cr.get("basis") or "").strip():
                    added_bad.append(cr.get("citation") or cr.get("bibliography_id") or cr.get("doi") or "?")

    findings = list(verif.get("findings", [])) if isinstance(verif, dict) else []
    if added_bad:
        findings.append({"level": "FAIL", "check": "added_citation_claim_basis",
                         "msg": f"新加引用缺少论断依据(claim/basis): {added_bad}"})

    # 自动补 uncertainty：离线 DOI + 缺论断依据的新加引用
    unc = list(uncertainty) if isinstance(uncertainty, list) else []
    for st in ds["doi_status"]:
        if st.get("status") == "not_checked":
            unc.append({"type": "doi_not_checked", "doi": st.get("doi"), "entry_id": st.get("id"),
                        "note": "离线未调用受许可核验服务，DOI 真实性未联网确认"})
    if added_bad:
        unc.append({"type": "added_citation_no_basis", "citations": added_bad,
                    "note": "新增引用缺少论断依据（claim/basis），需人工补全"})

    # 输出文件
    io.open(os.path.join(outdir, "manuscript.md"), "w", encoding="utf-8").write(manuscript)
    with io.open(os.path.join(outdir, "bibliography.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "author", "year", "doi", "doi_status", "journal", "booktitle", "volume", "pages", "raw"])
        for i, e in enumerate(entries, 1):
            nd = _norm_doi(e.get("doi", ""))
            st = "no_doi"
            if nd:
                rec = (doi_checks.get(nd) if isinstance(doi_checks, dict) else None)
                if not rec and isinstance(doi_checks, dict):
                    rec = doi_checks.get(e.get("doi", ""))
                st = "verified" if (rec and rec.get("verified")) else "not_checked"
            w.writerow([e.get("id", i), e.get("title", ""), e.get("author", "") or e.get("authors", ""),
                        e.get("year", ""), e.get("doi", ""), st, e.get("journal", ""), e.get("booktitle", ""),
                        e.get("volume", ""), e.get("pages", ""), e.get("raw", "")])

    fail_total = (verif.get("fail", 0) if isinstance(verif, dict) else 0) + (1 if added_bad else 0)
    warn_total = (verif.get("warn", 0) if isinstance(verif, dict) else 0)
    lines = ["# 文献去重与一致性报告", "", f"- case_id: {case_id}",
             f"- 去重前: {dedup.get('before', 0)} 条，去重后: {dedup.get('after', 0)} 条",
             f"- 核验 fail: {fail_total}，warn: {warn_total}",
             f"- DOI: 共 {ds['doi_present']} 条，已核验 {ds['doi_verified']}，未核验 {ds['doi_not_checked']}", ""]
    if dedup.get("merge_records"):
        lines.append("## 合并记录")
        lines.append("")
        for m in dedup["merge_records"]:
            lines.append(f"- 合并：{m.get('kept')}（{m.get('basis')}，合并 {m.get('merged')} 条）")
        lines.append("")
    lines += ["## 核验", "", "| 检查项 | 级别 | 结果 |", "|-|-|-|"]
    for f_ in findings:
        lines.append(f"| {f_.get('check', '')} | {f_.get('level', '')} | {f_.get('msg', '')} |")
    io.open(os.path.join(outdir, "merge_report.md"), "w", encoding="utf-8").write("\n".join(lines))

    # result.json：output_contract schema 字段全进顶层，缺失显式 null
    result = {}
    if isinstance(contract, dict):
        result.update({k: v for k, v in contract.items() if k != "output_contract"})
    oc_schema = output_contract if isinstance(output_contract, dict) else (
        contract.get("output_contract", {}) if isinstance(contract, dict) else {})
    for field in (oc_schema if isinstance(oc_schema, dict) else {}):
        if field not in result:
            result[field] = None
    schema_fields = sorted(oc_schema.keys()) if isinstance(oc_schema, dict) else []
    contract_missing = [f for f in schema_fields if not isinstance(contract, dict) or f not in contract]

    discover_report = {}
    dr_path = os.path.join(workdir, "discover_report.json")
    if os.path.exists(dr_path):
        try:
            discover_report = _read_json(dr_path) or {}
        except Exception:
            discover_report = {}
    empty_manuscript = not (manuscript and manuscript.strip())
    empty_entries = not entries
    if empty_manuscript or empty_entries:
        status = "error"
    elif fail_total > 0:
        status = "partial"
    else:
        status = "ok"
    summary = {"bibliography_entries": len(entries),
               "merged": dedup.get("before", 0) - dedup.get("after", 0),
               "fail": fail_total, "warn": warn_total}
    if status == "error":
        empty_fields = []
        if empty_manuscript:
            empty_fields.append("manuscript")
        if empty_entries:
            empty_fields.append("bibliography")
        note = ("discover 已尽最大努力定位稿件/文献库，仍为空，详见 discover_report.json"
                if discover_report else
                "稿件或文献库为空，且未找到 discover_report.json")
        summary["empty"] = {"fields": empty_fields, "note": note}
        unc.append({"type": "empty_output", "fields": empty_fields, "note": note})
    result.update({
        "case_id": case_id,
        "status": status,
        "summary": summary,
        "uncertainty": unc,
        "change_records": change_records,
        "verification": findings,
        "verification_counts": {
            "bibliography_entries": len(entries),
            "merged": dedup.get("before", 0) - dedup.get("after", 0),
            "doi_present": ds["doi_present"],
            "doi_verified": ds["doi_verified"],
            "doi_not_checked": ds["doi_not_checked"],
            "fail": fail_total, "warn": warn_total,
        },
        "contract_check": {"contract_total": len(schema_fields),
                           "contract_covered": len(schema_fields) - len(contract_missing),
                           "contract_missing": contract_missing,
                           "note": "output_contract 字段已合并到 result.json 顶层，缺失字段显式 null"},
        "artifacts": {"manuscript": "manuscript.md", "bibliography": "bibliography.csv",
                      "merge_report": "merge_report.md"},
    })
    io.open(os.path.join(outdir, "result.json"), "w", encoding="utf-8").write(
        json.dumps(result, ensure_ascii=False, indent=2))
    return {"ok": True, "status": result["status"], "entries": len(entries),
            "outdir": outdir, "fail": fail_total}

# ----------------------------------------------------------------------------
# selftest
# ----------------------------------------------------------------------------
def cmd_selftest():
    tmp = tempfile.mkdtemp(prefix="citations_selftest_")
    bib = {"entries": [
        {"id": 1, "title": "Graph Attention Networks", "author": "Velickovic et al.", "year": 2018, "doi": "10.1234/gat", "raw": "[1] Velickovic et al. Graph Attention Networks. 2018. doi:10.1234/gat"},
        {"id": 2, "title": "Graph Attention Networks", "author": "Velickovic, P. et al.", "year": 2018, "doi": "10.1234/GAT", "raw": "[2] Velickovic, P. Graph Attention Networks. ICLR 2018. https://doi.org/10.1234/GAT"},
        {"id": 3, "title": "Semi-Supervised Classification with Graph Convolutional Networks", "author": "Kipf & Welling", "year": 2017, "doi": "10.1234/gcn", "raw": "[3] Kipf & Welling. GCN. 2017. doi:10.1234/gcn"},
        {"id": 4, "title": "Convolutional Networks on Graphs for Learning Molecular Fingerprints", "author": "Duvenaud et al.", "year": 2015, "doi": "10.1234/dup", "raw": "[4] Duvenaud. Molecular fingerprints. 2015. doi:10.1234/dup"},
        {"id": 5, "title": "Inductive Representation Learning on Large Graphs", "author": "Hamilton et al.", "year": 2017, "doi": "10.1234/ham", "raw": "[5] Hamilton. Inductive representation. 2017. doi:10.1234/ham"},
    ]}
    bibf = os.path.join(tmp, "bibliography.json")
    _write_json(bibf, bib)
    d = cmd_dedup(bibf, os.path.join(tmp, "dedup.json"))
    ms = "GNN [1]. Attention [2]. Spectral [3,4]. Multi-head [2-4]. Protocol [5] and [1,5]."
    msf = os.path.join(tmp, "manuscript.txt")
    io.open(msf, "w", encoding="utf-8").write(ms)
    r = cmd_renumber(msf, os.path.join(tmp, "dedup.json"), os.path.join(tmp, "renumber.json"))
    v = cmd_verify(os.path.join(tmp, "manuscript_final.txt"), os.path.join(tmp, "bibliography_final.json"), os.path.join(tmp, "verification.json"))

    checks = []
    def chk(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
    # T1 同 DOI 合并
    chk("T1_same_doi_merge",
        d["before"] == 5 and d["after"] == 4 and any(m.get("basis") == "相同 DOI" for m in d["merge_records"]),
        f"before={d['before']} after={d['after']} id_map={d['id_map']} merge_basis={[m.get('basis') for m in d['merge_records']]}")
    # T2 [2-4] 端点与中间项不丢：old{2,3,4} -> [1-3]，中间 2 保留，且离散 [3,4]->[2,3]
    chk("T2_range_endpoints_middle",
        "[1-3]" in r["manuscript"] and "[2,3]" in r["manuscript"] and "[2-4]" not in r["manuscript"],
        f"manuscript={r['manuscript']}")
    # T3 正文编号与列表逐一相同 + fail=0
    chk("T3_intext_list_bijection",
        v["fail"] == 0 and v["n_bib"] == 4 and v["cited"] == [1, 2, 3, 4] and
        any(f["check"] == "intext_list_bijection" and f["level"] == "PASS" for f in v["findings"]),
        f"fail={v['fail']} n_bib={v['n_bib']} cited={v['cited']}")
    # 离线 DOI 明确标 not_checked
    chk("DOI_offline_not_checked",
        v["doi"]["doi_present"] == 4 and v["doi"]["doi_verified"] == 0 and v["doi"]["doi_not_checked"] == 4,
        f"doi_present={v['doi']['doi_present']} doi_verified={v['doi']['doi_verified']} doi_not_checked={v['doi']['doi_not_checked']}")

    failed = [c for c in checks if not c["ok"]]
    out = {"ok": not failed, "fail_count": len(failed),
           "dedup": {"before": d["before"], "after": d["after"], "id_map": d["id_map"]},
           "renumbered": r["manuscript"], "mapping": r["mapping"],
           "verify": {"fail": v["fail"], "warn": v["warn"], "n_bib": v["n_bib"], "cited": v["cited"]},
           "doi": v["doi"], "checks": checks}
    _emit(out)
    if failed:
        print("SELFTEST FAILED", file=sys.stderr)
        return 1
    return 0

def _emit(obj):
    try:
        print(json.dumps(obj, ensure_ascii=False))
    except UnicodeEncodeError:
        print(json.dumps(obj, ensure_ascii=True))

def main():
    argv = sys.argv[1:]
    if not argv:
        print("usage: citations.py <discover|dedup|renumber|verify|export|selftest> ...")
        return 1
    cmd = argv[0]
    if cmd == "discover":
        _emit(cmd_discover(argv[1], argv[2] if len(argv) > 2 else "work"))
    elif cmd == "dedup":
        _emit(cmd_dedup(argv[1], argv[2] if len(argv) > 2 else None))
    elif cmd == "renumber":
        _emit(cmd_renumber(argv[1], argv[2], argv[3] if len(argv) > 3 else None))
    elif cmd == "verify":
        _emit(cmd_verify(argv[1], argv[2], argv[3] if len(argv) > 3 else None))
    elif cmd == "export":
        _emit(cmd_export(argv[1], argv[2]))
    elif cmd == "selftest":
        return cmd_selftest()
    else:
        print("unknown cmd")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
