#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数智小国医 · 静态页生成器【已停用】
============================================================================

⚠️ 本脚本已停用(2026-09-19)。

   数智小国医已独立成站:https://bucm-digital-xiaoguoyi.pages.dev
   医案数据改由微信云开发数据库提供,不再走「导出 JSON → 生成静态页」这套流程。
   本站的 xiaoguoyi.html 已删除,旧地址由 _redirects 做 301 跳转。

   保留本文件的原因:
     · data/cases.json 是历史数据资产,将来可能导入新站
     · 里面的隐私闸门逻辑(必须 published + consent 同时为 true)仍有参考价值

读取统一数据文件 data/cases.json，生成静态页面 xiaoguoyi.html。

设计原则
--------
1. 这个脚本是「小程序」与「网站」之间的接口：小程序导出 JSON，脚本生成页面。
2. 只有 published 和 consent **同时为 true** 的记录才会输出到页面。
   这是隐私闸门——未经同意或未经审核的内容不可能被误发布。
3. 正文支持两种轻量标记：**加粗** 和换行。数据里写纯文本即可。

用法
----
    python3 build.py                      # 用默认 data/cases.json 生成
    python3 build.py --data other.json    # 用小程序导出的 JSON 生成
    python3 build.py --out preview.html   # 指定输出文件
    python3 build.py --check              # 只做校验，不生成
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT / "data" / "cases.json"
DEFAULT_OUT = ROOT / "xiaoguoyi.html"


# ===========================================================================
# 正文标记转换
# ===========================================================================
def rich(text):
    """转义 HTML 后再把 **加粗** 和换行转成标签（先转义，避免注入）。"""
    if not text:
        return ""
    s = html.escape(str(text), quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s, flags=re.S)
    s = s.replace("\n", "<br>")
    return s


def plain(text):
    return html.escape(str(text or ""), quote=False)


# ===========================================================================
# 过滤与分组
# ===========================================================================
def visible(records, kind, require_consent=True):
    """筛出可公开的记录，并报告被跳过的条目。

    require_consent=True（医案）：
        published 与 consent 必须同时为真——涉及患者，必须有当事人同意。
    require_consent=False（札记 / 方法 / 提问等）：
        只检查 published；这类内容不涉及患者隐私，不需要 consent 字段。
    """
    kept, skipped = [], []
    for r in records or []:
        ok = bool(r.get("published"))
        if require_consent and ok and not r.get("consent"):
            ok = False
        if ok:
            kept.append(r)
            continue
        reason = []
        if not r.get("published"):
            reason.append("未标记公开")
        if require_consent and not r.get("consent"):
            reason.append("未获当事人同意")
        skipped.append((r.get("title") or r.get("id") or "未命名", "、".join(reason)))
    if skipped:
        print(f"  ⚠ {kind}：跳过 {len(skipped)} 条")
        for title, why in skipped:
            print(f"      · {title}（{why}）")
    return kept


def group_cases(cases, order):
    """按操作部位分组，保持 order 指定的顺序，未知部位排在后面。"""
    buckets = {}
    for c in cases:
        part = c.get("bodyPart") or "其他"
        buckets.setdefault(part, []).append(c)

    ordered = []
    for part in order:
        if part in buckets:
            ordered.append((part, buckets.pop(part)))
    for part in sorted(buckets):
        ordered.append((part, buckets[part]))
    return ordered


# ===========================================================================
# 片段渲染
# ===========================================================================
CN_NUM = "一二三四五六七八九十十一十二十三十四十五十六十七十八十九二十"


def cn_number(n):
    return CN_NUM[n - 1] if 1 <= n <= len(CN_NUM) else str(n)


# 病历字段(2026-12 起):顺序与小程序、网页端 AI 整理保持一致。
# 只输出有内容的行 —— 原文没提到的项留空,页面不显示空 dt/dd。
CASE_FIELDS = [
    ("chief", "主诉"),
    ("history", "现病史"),
    ("pastHistory", "既往史"),
    ("physical", "体格检查"),
    ("exam", "辅助检查"),
    ("dxTcm", "中医诊断"),
    ("dxWest", "西医诊断"),
    ("method", "治法"),
    ("prescription", "处方"),
    ("advice", "医嘱"),
]

# 旧版五段式字段:仅用于老医案(data/cases.json 里的历史数据只有 symptom/treatment)
# 只有在病历字段全空时才显示,标签标注「旧版」,免得和历史病历混淆。
LEGACY_CASE_FIELDS = [
    ("symptom", "症状描述（旧版）"),
    ("treatment", "处理方式（旧版）"),
]


def case_rows(c):
    """按病历结构生成医案正文的 dl 行;空字段整行跳过。"""
    has_clinical = any(str(c.get(k) or "").strip() for k, _ in CASE_FIELDS)

    fields = [("brief", "事例简介")] + CASE_FIELDS
    if not has_clinical:
        fields += LEGACY_CASE_FIELDS
    fields += [("effect", "预后效果"), ("summary", "总结")]

    rows = []
    for key, label in fields:
        value = str(c.get(key) or "").strip()
        if not value:
            continue
        # rich() 已把换行转成 <br>,处方这类多行文本不用额外处理
        cls = " summary" if key == "summary" else ""
        rows.append(
            f'          <div class="row{cls}"><dt>{plain(label)}</dt><dd>{rich(value)}</dd></div>'
        )
    return "\n".join(rows)


def render_case(c, index):
    """一则医案卡（临床病历结构,老数据按旧版五段式兜底）"""
    badges = []
    result = c.get("effectResult") or ""
    if result:
        cls = "fail" if result == "无效" else "ok"
        badges.append(f'<span class="badge {cls}">{plain(result)}</span>')
    if c.get("hasFailure"):
        badges.append('<span class="badge warn">含未取效案例</span>')
    badges_html = "".join(badges)

    patient_bits = []
    p = c.get("patient") or {}
    if p:
        if p.get("name"):
            patient_bits.append(f'患者 {plain(p["name"])}')
        if p.get("gender"):
            patient_bits.append(plain(p["gender"]))
        if p.get("age"):
            patient_bits.append(f'{plain(p["age"])} 岁')
    patient_html = f'<div class="patient">{" · ".join(patient_bits)}</div>' if patient_bits else ""

    tags = "".join(f"<span>{plain(t)}</span>" for t in (c.get("tags") or []))
    tags_html = f'<div class="tag-row">{tags}</div>' if tags else ""

    meta = "".join(f"<span>{plain(m)}</span>" for m in (c.get("meta") or []))
    meta_html = f'<footer class="case-foot">{meta}</footer>' if meta else ""

    return f'''      <article class="case" id="{plain(c.get("id", ""))}">
        <header class="case-head">
          <span class="case-no">医案 · {cn_number(index)}</span>
          <h2>{plain(c.get("title", ""))}</h2>
          <span class="case-date">{plain(c.get("date", ""))}</span>
          <div class="badges">{badges_html}</div>
        </header>
        {patient_html}
        <dl class="case-body">
{case_rows(c)}
        </dl>
        {tags_html}
        {meta_html}
      </article>
'''


def render_skill(s):
    steps = "".join(
        f'<li><b>{i}. {plain(st.get("t",""))}</b>{plain(st.get("d",""))}</li>'
        for i, st in enumerate(s.get("steps") or [], 1)
    )
    hint = f'<div class="hint">{rich(s.get("hint"))}</div>' if s.get("hint") else ""
    body = f"<ul>{steps}</ul>" if steps else ""
    return f'''    <article class="note-card">
      <h3>{plain(s.get("title",""))}</h3>
      {body}
      {hint}
    </article>
'''


def render_note(n):
    rows = "".join(
        f'<div class="trow"><dt>{plain(r.get("k",""))}</dt><dd>{rich(r.get("v",""))}</dd></div>'
        for r in (n.get("rows") or [])
    )
    return f'''    <article class="note-card">
      <h3>{plain(n.get("title",""))}</h3>
      <dl class="theory">{rows}</dl>
    </article>
'''


def render_method(m):
    levels = "".join(
        f'<li><b>{plain(x.get("k",""))}</b>{plain(x.get("v",""))}</li>' for x in (m.get("levels") or [])
    )
    cycle = "".join(
        f'<li><b>{plain(x.get("k",""))}</b>{plain(x.get("v",""))}</li>' for x in (m.get("cycle") or [])
    )
    return f'''    <article class="note-card">
      <h3>{plain(m.get("title",""))}</h3>
      <ul>{levels}</ul>
      <div class="hint">{rich(m.get("extra"))}</div>
      <ul style="margin-top:20px">{cycle}</ul>
      <p class="tail">{rich(m.get("tail"))}</p>
    </article>
'''


def render_question(q):
    answers = "".join(
        f'<li><b>{plain(a.get("k",""))}.</b>{rich(a.get("v",""))}</li>' for a in (q.get("answers") or [])
    )
    body = f'<ul style="margin-top:14px">{answers}</ul>' if answers else ""
    return f'''    <article class="note-card">
      <h3>{plain(q.get("title",""))}</h3>
      <p class="asker">{plain(q.get("asker",""))}</p>
      <p class="plain-body">{rich(q.get("body"))}</p>
      <div class="hint" style="margin-top:18px">已收到的思路</div>
      {body}
    </article>
'''


# ===========================================================================
# 页面模板
# ===========================================================================
CSS = """
:root {
  --blue: #01519A; --accent: #005AFF; --indigo: #1B3E63;
  --indigo-deep: #0A1E3C; --indigo-ink: #071528;
  --gold: #D0B27E; --gold-light: #F2D9A8; --cinnabar: #A33B2A;
  --line: rgba(0, 90, 255, .24); --gold-line: rgba(208, 178, 126, .38);
  --dim: #9BB7E1; --text: #D6E3F5; --head: #EAF2FF;
  --serif: "Songti SC", "STSong", "Noto Serif SC", "SimSun", Georgia, serif;
  --sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", Arial, sans-serif;
  --mono: "SF Mono", Menlo, Consolas, monospace;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  min-height: 100vh; color: var(--text); font-family: var(--sans); line-height: 1.8;
  background:
    radial-gradient(110% 50% at 82% 0%, rgba(0, 90, 255, .20), transparent 58%),
    radial-gradient(80% 45% at 8% 96%, rgba(208, 178, 126, .07), transparent 62%),
    linear-gradient(180deg, var(--indigo) 0%, var(--indigo-deep) 42%, var(--indigo-ink) 100%);
  background-attachment: fixed;
  -webkit-font-smoothing: antialiased;
}
.wrap { width: min(1080px, 92vw); margin: 0 auto; }
a { color: inherit; text-decoration: none; }

.topbar {
  position: sticky; top: 0; z-index: 30;
  background: rgba(10, 30, 60, .93); border-bottom: 1px solid var(--gold-line);
  -webkit-backdrop-filter: blur(12px); backdrop-filter: blur(12px);
}
.topbar .wrap { display: flex; align-items: center; gap: 18px; height: 60px; }
.back {
  display: inline-flex; align-items: center; gap: 7px; padding: 6px 16px;
  font-size: 13.5px; color: var(--head); border: 1px solid var(--gold-line);
  border-radius: 999px; transition: color .3s, border-color .3s, background .3s;
}
.back:hover { color: #FFF; border-color: var(--gold); background: rgba(208, 178, 126, .12); }
.crumb { font-family: var(--mono); font-size: 11.5px; letter-spacing: 1.5px; color: var(--dim); }
.crumb b { color: var(--gold); font-weight: 400; }

.page-head { position: relative; padding: 66px 0 44px; border-bottom: 1px solid var(--gold-line); overflow: hidden; }
.page-head::after {
  content: ""; position: absolute; right: -90px; top: 24px; width: 230px; height: 230px;
  border: 1px solid var(--gold-line); border-radius: 50%; opacity: .45; pointer-events: none;
}
.head-row { display: flex; align-items: flex-start; gap: 26px; }
.seal {
  flex: none; display: grid; place-items: center; width: 60px; height: 60px; margin-top: 6px;
  font-family: var(--serif); font-size: 22px; line-height: 1; color: #F6E3C8;
  background: linear-gradient(150deg, var(--cinnabar), #7E2A1D);
  border: 2px solid rgba(246, 227, 200, .55); border-radius: 8px;
  box-shadow: 0 6px 22px rgba(163, 59, 42, .35);
}
.kicker {
  display: inline-block; margin-bottom: 12px; font-family: var(--mono);
  font-size: 11px; letter-spacing: 4px; text-transform: uppercase; color: var(--gold);
}
.page-head h1 {
  font-family: var(--serif); font-size: clamp(29px, 4.4vw, 42px); font-weight: 400;
  letter-spacing: 9px; text-indent: 9px; line-height: 1.28; color: var(--head);
  text-shadow: 0 0 30px rgba(0, 90, 255, .4);
}
.page-head .lead { max-width: 54ch; margin-top: 16px; font-size: 14.5px; color: var(--dim); }

.facts {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(196px, 1fr)); gap: 1px;
  margin-top: 28px; background: var(--gold-line);
  border: 1px solid var(--gold-line); border-radius: 12px; overflow: hidden;
}
.facts div { padding: 15px 18px; background: rgba(7, 21, 40, .74); }
.facts dt { margin-bottom: 5px; font-family: var(--serif); font-size: 13px; letter-spacing: 2px; color: var(--gold); }
.facts dd { font-size: 13px; line-height: 1.7; color: var(--text); }
.count {
  display: inline-block; margin-top: 22px; padding: 5px 15px; font-family: var(--mono);
  font-size: 11.5px; letter-spacing: 1.5px; color: var(--gold-light);
  background: rgba(208, 178, 126, .10); border: 1px solid var(--gold-line); border-radius: 999px;
}

.sections {
  position: sticky; top: 60px; z-index: 20; display: flex; flex-wrap: wrap; gap: 8px;
  padding: 14px 0; margin-bottom: 6px; background: rgba(7, 21, 40, .88);
  border-bottom: 1px solid var(--line);
  -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px);
}
.sections a {
  padding: 5px 14px; font-size: 13px; color: var(--dim);
  border: 1px solid transparent; border-radius: 999px;
  transition: color .28s, border-color .28s, background .28s;
}
.sections a:hover { color: #FFF; border-color: var(--gold); background: rgba(208, 178, 126, .10); }

.block { padding: 46px 0 8px; scroll-margin-top: 118px; }
.block-title {
  display: flex; align-items: center; gap: 16px; margin-bottom: 26px;
  font-family: var(--serif); font-size: 21px; font-weight: 400;
  letter-spacing: 5px; color: var(--head);
}
.block-title::after { content: ""; flex: 1; height: 1px; background: linear-gradient(90deg, var(--gold-line), transparent); }
.block-title span { flex: none; font-family: var(--mono); font-size: 11px; letter-spacing: 2px; color: var(--gold); }

/* 部位分组 */
.group { margin-bottom: 34px; }
.group-title {
  display: flex; align-items: center; gap: 12px; margin-bottom: 18px;
  font-family: var(--serif); font-size: 16px; font-weight: 400;
  letter-spacing: 4px; color: var(--gold);
}
.group-title em {
  font-style: normal; font-family: var(--mono); font-size: 11px; letter-spacing: 1px;
  color: var(--dim); padding: 2px 9px;
  border: 1px solid var(--gold-line); border-radius: 999px;
}
.group-title::before {
  content: ""; width: 4px; height: 16px; border-radius: 2px;
  background: linear-gradient(180deg, var(--gold), var(--accent));
}

.cases { display: grid; gap: 28px; }
.case {
  position: relative; padding: 32px 34px 26px;
  background: linear-gradient(180deg, rgba(27, 62, 99, .55), rgba(7, 21, 40, .78));
  border: 1px solid var(--line); border-radius: 14px;
  -webkit-backdrop-filter: blur(6px); backdrop-filter: blur(6px);
  transition: border-color .35s, transform .35s cubic-bezier(.2, .7, .3, 1), box-shadow .35s;
}
.case:hover { border-color: rgba(208, 178, 126, .55); transform: translateY(-3px); box-shadow: 0 18px 44px rgba(0, 20, 50, .5); }
.case:target { border-color: var(--gold); box-shadow: 0 0 0 1px var(--gold), 0 18px 44px rgba(0, 20, 50, .55); }
.case::before, .case::after { content: ""; position: absolute; width: 15px; height: 15px; border: 1px solid var(--gold-line); pointer-events: none; }
.case::before { top: 11px; left: 11px; border-right: none; border-bottom: none; border-radius: 4px 0 0 0; }
.case::after { bottom: 11px; right: 11px; border-left: none; border-top: none; border-radius: 0 0 4px 0; }

.case-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px 16px; padding-bottom: 16px; border-bottom: 1px solid var(--gold-line); }
.case-no { flex: none; padding: 3px 12px; font-family: var(--serif); font-size: 13px; letter-spacing: 2px; color: #F6E3C8; background: rgba(163, 59, 42, .28); border: 1px solid rgba(163, 59, 42, .6); border-radius: 4px; }
.case-head h2 { flex: 1; font-family: var(--serif); font-size: clamp(18px, 2.3vw, 22px); font-weight: 400; letter-spacing: 2px; line-height: 1.5; color: var(--head); }
.case-date { flex: none; font-family: var(--mono); font-size: 11.5px; letter-spacing: 1px; color: var(--dim); }
.badges { flex: none; display: flex; gap: 6px; }
.badge { padding: 3px 11px; font-size: 11.5px; letter-spacing: .5px; border-radius: 4px; }
.badge.ok { color: var(--gold-light); background: rgba(208, 178, 126, .16); border: 1px solid rgba(208, 178, 126, .48); }
.badge.fail { color: #E8A8A8; background: rgba(163, 59, 42, .22); border: 1px solid rgba(163, 59, 42, .55); }
.badge.warn { color: #9BB7E1; background: rgba(0, 90, 255, .16); border: 1px solid var(--line); }

.patient { margin-top: 14px; font-size: 13px; color: var(--dim); }
.patient::before { content: "◈ "; color: var(--gold); }

.case-body { padding-top: 6px; }
.row { display: grid; grid-template-columns: 96px 1fr; gap: 20px; padding: 17px 0; border-bottom: 1px dashed rgba(208, 178, 126, .22); }
.row:last-child { border-bottom: none; }
.row dt { position: relative; padding-left: 14px; font-family: var(--serif); font-size: 14px; letter-spacing: 3px; line-height: 1.9; color: var(--gold); }
.row dt::before { content: ""; position: absolute; left: 0; top: 9px; width: 3px; height: 15px; background: linear-gradient(180deg, var(--gold), var(--accent)); border-radius: 2px; }
.row dd { font-size: 14.5px; line-height: 1.95; color: var(--text); }
.row dd b { color: #FFF; font-weight: 600; }
.row.summary dd { padding: 14px 16px; background: rgba(208, 178, 126, .08); border-left: 3px solid rgba(208, 178, 126, .5); border-radius: 0 8px 8px 0; font-size: 14px; color: #EBD9B4; }

.tag-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 16px; }
.tag-row span { padding: 2px 10px; font-size: 11px; color: #CFE4FF; background: rgba(0, 90, 255, .14); border-radius: 3px; }

.case-foot { display: flex; flex-wrap: wrap; gap: 8px 22px; margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line); font-size: 12px; color: var(--dim); }
.case-foot span::before { content: "· "; color: var(--gold); }

.note-card { position: relative; padding: 28px 30px 26px; margin-bottom: 20px; background: linear-gradient(180deg, rgba(27, 62, 99, .48), rgba(7, 21, 40, .72)); border: 1px solid var(--line); border-radius: 14px; }
.note-card h3 { margin-bottom: 16px; padding-bottom: 14px; font-family: var(--serif); font-size: 19px; font-weight: 400; letter-spacing: 2px; color: var(--head); border-bottom: 1px solid var(--gold-line); }
.note-card ul { list-style: none; }
.note-card li { position: relative; padding: 11px 0 11px 22px; font-size: 14.5px; line-height: 1.9; color: var(--text); border-bottom: 1px dashed rgba(208, 178, 126, .18); }
.note-card li:last-child { border-bottom: none; }
.note-card li::before { content: ""; position: absolute; left: 2px; top: 21px; width: 7px; height: 7px; background: var(--gold); border-radius: 50%; box-shadow: 0 0 9px rgba(208, 178, 126, .8); }
.note-card li b { color: var(--gold); font-weight: 600; margin-right: 8px; }
.plain-body { font-size: 14.5px; line-height: 1.95; color: var(--text); }

.theory { display: grid; gap: 16px; }
.trow { display: grid; grid-template-columns: 132px 1fr; gap: 20px; }
.trow dt { position: relative; padding-left: 14px; font-family: var(--serif); font-size: 14px; letter-spacing: 2px; color: var(--gold); line-height: 1.9; }
.trow dt::before { content: ""; position: absolute; left: 0; top: 9px; width: 3px; height: 15px; background: linear-gradient(180deg, var(--gold), var(--accent)); border-radius: 2px; }
.trow dd { font-size: 14.5px; line-height: 1.95; color: var(--text); }

.hint { margin-top: 16px; padding: 12px 16px; font-size: 13.5px; line-height: 1.85; color: #EBD9B4; background: rgba(208, 178, 126, .10); border-left: 3px solid rgba(208, 178, 126, .55); border-radius: 0 8px 8px 0; }
.tail { margin-top: 18px; padding-top: 16px; border-top: 1px dashed rgba(208, 178, 126, .25); font-family: var(--serif); font-size: 15px; letter-spacing: 1px; color: var(--gold); }
.asker { margin-bottom: 14px; font-family: var(--mono); font-size: 11.5px; letter-spacing: 1.5px; color: var(--dim); }

footer.site { padding: 40px 0 52px; border-top: 1px solid var(--gold-line); font-size: 12.5px; color: var(--dim); }
footer.site .wrap { display: flex; flex-wrap: wrap; gap: 12px 26px; align-items: center; justify-content: space-between; }
footer.site a:hover { color: var(--gold); }
footer.site .fine { width: 100%; margin-top: 10px; font-size: 12px; line-height: 1.8; color: rgba(155, 183, 225, .68); }
footer.site .fine b { color: var(--gold-light); font-weight: 600; }

@media (max-width: 760px) {
  .page-head { padding: 48px 0 34px; }
  .head-row { gap: 16px; }
  .seal { width: 50px; height: 50px; font-size: 18px; }
  .case, .note-card { padding: 24px 20px 20px; }
  .row, .trow { grid-template-columns: 1fr; gap: 8px; }
  .block { padding: 34px 0 4px; }
  .page-head::after { display: none; }
  .sections { overflow-x: auto; flex-wrap: nowrap; }
}
"""


# 小程序导出的数据不含 meta，这里提供网站侧的默认值
DEFAULT_META = {
    "title": "数智小国医",
    "subtitle": "Little Doctor \u00b7 Case Records",
    "lead": "记录「小国医计划」的实践医案。每一次手法讲解、每一次交流总结、每一次出门义诊，都留在这里——症状怎么问、手上怎么做、后来怎么样了。",
    "plan": [
        {"label": "对象", "value": "岐黄学院大一、大二学生"},
        {"label": "目的", "value": "教授简单、基础、易操作的治疗手法，让低年级学生也能掌握一些临床能力"},
        {"label": "活动内容", "value": "中成药讲座、手法讲解；与其他高校或公司对接，参与社会实践"},
        {"label": "频次", "value": "至少每月 1 次（也可能一两周一次）交流总结，分享经验"},
    ],
    "disclaimer": "本页医案均来自小国医计划成员的实践记录，按「事例简介 / 症状描述 / 处理方式 / 预后效果 / 总结」整理。所有操作均在指导老师带教下完成，属学习记录，不构成诊疗建议；身体不适应及时就医。",
}


def build(data):
    meta = data.get("meta") or DEFAULT_META
    order = data.get("bodyPartOrder") or []

    cases = visible(data.get("cases"), "医案", require_consent=True)
    skills = visible(data.get("skills"), "手法辑要", require_consent=False)
    notes = visible(data.get("notes"), "理论札记", require_consent=False)
    methods = visible(data.get("methods"), "学思践悟", require_consent=False)
    questions = visible(data.get("questions"), "悬而未解", require_consent=False)

    # ---- 医案：按部位分组 ----
    grouped = group_cases(cases, order)
    counter = 0
    groups_html = ""
    for part, items in grouped:
        cards = ""
        for c in items:
            counter += 1
            cards += render_case(c, counter)
        groups_html += f'''    <div class="group">
      <h3 class="group-title">{plain(part)}<em>{len(items)} 则</em></h3>
      <div class="cases">
{cards}      </div>
    </div>
'''

    plan_html = "".join(
        f'<div><dt>{plain(x.get("label",""))}</dt><dd>{plain(x.get("value",""))}</dd></div>'
        for x in (meta.get("plan") or [])
    )

    counts = []
    if cases:
        counts.append(f"{len(cases)} 则医案")
    if skills:
        counts.append(f"{len(skills)} 则手法")
    if notes:
        counts.append(f"{len(notes)} 篇札记")
    if methods:
        counts.append(f"{len(methods)} 篇方法")
    if questions:
        counts.append(f"{len(questions)} 则待解")

    # ---- 可选区块 ----
    sections, blocks = [], []
    if cases:
        sections.append('<a href="#cases">实践医案</a>')
        blocks.append(f'''  <section class="block wrap" id="cases">
    <h2 class="block-title">实践医案<span>CASE RECORDS</span></h2>
{groups_html}  </section>
''')
    if skills:
        sections.append('<a href="#skills">手法辑要</a>')
        body = "".join(render_skill(s) for s in skills)
        blocks.append(f'''  <section class="block wrap" id="skills">
    <h2 class="block-title">手法辑要<span>SKILLS</span></h2>
{body}  </section>
''')
    if notes:
        sections.append('<a href="#theory">理论札记</a>')
        body = "".join(render_note(n) for n in notes)
        blocks.append(f'''  <section class="block wrap" id="theory">
    <h2 class="block-title">理论札记<span>NOTES</span></h2>
{body}  </section>
''')
    if methods:
        sections.append('<a href="#method">学思践悟</a>')
        body = "".join(render_method(m) for m in methods)
        blocks.append(f'''  <section class="block wrap" id="method">
    <h2 class="block-title">学思践悟<span>METHOD</span></h2>
{body}  </section>
''')
    if questions:
        sections.append('<a href="#open">悬而未解</a>')
        body = "".join(render_question(q) for q in questions)
        blocks.append(f'''  <section class="block wrap" id="open">
    <h2 class="block-title">悬而未解<span>OPEN QUESTION</span></h2>
{body}  </section>
''')

    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="{plain(meta.get("title","数智小国医"))} · 小国医计划实践医案辑录：事例简介、症状描述、处理方式、预后效果、总结。">
<title>{plain(meta.get("title","数智小国医"))} · 医案辑录 — 数智空间</title>
<style>{CSS}</style>
</head>
<body id="top">

<header class="topbar">
  <div class="wrap">
    <a class="back" href="index.html">&larr; 返回主页</a>
    <span class="crumb">数智空间 / <b>{plain(meta.get("title","数智小国医"))}</b></span>
  </div>
</header>

<main>

  <section class="page-head">
    <div class="wrap">
      <div class="head-row">
        <span class="seal" aria-hidden="true">医</span>
        <div>
          <span class="kicker">{plain(meta.get("subtitle",""))}</span>
          <h1>{plain(meta.get("title","数智小国医"))}</h1>
          <p class="lead">{plain(meta.get("lead",""))}</p>
        </div>
      </div>

      <dl class="facts">{plan_html}</dl>

      <span class="count">共 {" · ".join(counts)}　|　数据更新于 {plain(data.get("updatedAt",""))}</span>
    </div>
  </section>

  <nav class="sections wrap">
    {"".join(sections)}
  </nav>

{"".join(blocks)}
</main>

<footer class="site">
  <div class="wrap">
    <span>© 2026 岐黄数智 · 北京中医药大学</span>
    <span><a href="index.html">返回主页</a> · <a href="index.html#tech">数智空间</a> · <a href="#top">回到顶部</a></span>
    <p class="fine">{rich(meta.get("disclaimer",""))}</p>
  </div>
</footer>

</body>
</html>
'''


# ===========================================================================
# 入口
# ===========================================================================
def main():
    ap = argparse.ArgumentParser(description="数智小国医静态页生成器")
    ap.add_argument("--data", default=str(DEFAULT_DATA), help="数据文件（默认 data/cases.json）")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="输出文件（默认 xiaoguoyi.html）")
    ap.add_argument("--check", action="store_true", help="只校验，不生成页面")
    args = ap.parse_args()

    data_path = Path(args.data)
    if not data_path.exists():
        print(f"✗ 找不到数据文件：{data_path}", file=sys.stderr)
        return 1

    try:
        data = json.loads(data_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"✗ JSON 解析失败：{e}", file=sys.stderr)
        return 1

    print(f"读取 {data_path}")
    page = build(data)

    if args.check:
        print("✓ 校验通过（未生成文件）")
        return 0

    out_path = Path(args.out)
    out_path.write_text(page, encoding="utf-8")
    print(f"✓ 已生成 {out_path}（{len(page.encode()):,} 字节）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
