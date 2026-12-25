#!/usr/bin/env python3
"""Convert the two build guides from Markdown to HTML for Drive import.

Only the subset used by docs/BUILD.*.md is handled: headings, fenced code,
GFM tables, bullet and numbered lists, paragraphs, bold, inline code and links.
"""
import html
import re
import sys

RTL = "--rtl" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
src, dst = args[0], args[1]

lines = open(src, encoding="utf-8").read().split("\n")

inline_re = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))")


def inline(text):
    out = []
    for part in inline_re.split(text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`") and len(part) > 2:
            # A leading left-to-right mark keeps a flag such as --edition in one
            # piece inside an Arabic paragraph, where the neutral hyphens would
            # otherwise be reordered to the end of the word.
            mark = "&#8206;" if RTL else ""
            out.append("<code>%s%s</code>" % (mark, html.escape(part[1:-1])))
        elif part.startswith("**") and part.endswith("**"):
            out.append("<strong>%s</strong>" % html.escape(part[2:-2]))
        elif part.startswith("["):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)
            out.append('<a href="%s">%s</a>' % (html.escape(m.group(2)), html.escape(m.group(1))))
        else:
            out.append(html.escape(part))
    return "".join(out)


blocks = []
i = 0
para = []


def cells(row):
    """Split a GFM table row on unescaped pipes, and drop the escapes."""
    inner = row.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def flush_para():
    global para
    if para:
        text = " ".join(para).strip()
        if text:
            blocks.append("<p>%s</p>" % inline(text))
        para = []


while i < len(lines):
    line = lines[i]
    stripped = line.strip()

    if stripped.startswith("```"):
        flush_para()
        i += 1
        code = []
        while i < len(lines) and not lines[i].strip().startswith("```"):
            code.append(lines[i])
            i += 1
        i += 1
        blocks.append('<pre dir="ltr">%s</pre>' % html.escape("\n".join(code)))
        continue

    if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
        flush_para()
        rows = []
        header = cells(stripped)
        i += 2
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append(cells(lines[i].strip()))
            i += 1
        table = ['<table border="1" cellspacing="0" cellpadding="4">']
        table.append("<tr>%s</tr>" % "".join("<th>%s</th>" % inline(c) for c in header))
        for row in rows:
            table.append("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in row))
        table.append("</table>")
        blocks.append("".join(table))
        continue

    m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
    if m:
        flush_para()
        level = len(m.group(1))
        blocks.append("<h%d>%s</h%d>" % (level, inline(m.group(2)), level))
        i += 1
        continue

    if re.match(r"^[-*]\s+", stripped):
        flush_para()
        items = []
        while i < len(lines) and re.match(r"^[-*]\s+", lines[i].strip()):
            items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
            i += 1
        blocks.append("<ul>%s</ul>" % "".join("<li>%s</li>" % inline(t) for t in items))
        continue

    if re.match(r"^\d+\.\s+", stripped):
        flush_para()
        items = []
        while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
            items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
            i += 1
        blocks.append("<ol>%s</ol>" % "".join("<li>%s</li>" % inline(t) for t in items))
        continue

    if stripped in ("---", "***", "___"):
        flush_para()
        blocks.append("<hr>")
        i += 1
        continue

    if not stripped:
        flush_para()
        i += 1
        continue

    para.append(stripped)
    i += 1

flush_para()

direction = ' dir="rtl"' if RTL else ""
body = "\n".join(blocks)
doc = '<html><head><meta charset="utf-8"></head><body%s>\n%s\n</body></html>\n' % (direction, body)
open(dst, "w", encoding="utf-8").write(doc)
print(dst, len(doc), "bytes,", body.count("<table"), "tables,", body.count("<pre"), "code blocks,", body.count("<h2"), "h2")
