"""
Report generator for Android Appium E2E tests.

Generates:
  Test Results/
    Excel/Automation_Test_Report.xlsx
    HTML/execution-report.html
    Screenshots/
    Logs/execution.log
    Summary/summary.md
"""

from __future__ import annotations

import html
import os
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape


def _col_letter(idx: int) -> str:
    res = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        res.append(chr(65 + rem))
    return "".join(reversed(res))


def _sheet_xml(rows: list[list], widths: list[float], freeze_row: int = 1) -> str:
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
    ]
    if freeze_row > 0:
        parts.append(
            f'<sheetViews><sheetView workbookViewId="0">'
            f'<pane ySplit="{freeze_row}" topLeftCell="A{freeze_row + 1}" activePane="bottomLeft" state="frozen"/>'
            f'</sheetView></sheetViews>'
        )
    parts.append("<cols>")
    for i, w in enumerate(widths, 1):
        parts.append(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>')
    parts.append("</cols><sheetData>")
    for r_idx, row in enumerate(rows, 1):
        parts.append(f'<row r="{r_idx}">')
        for c_idx, cell in enumerate(row, 1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            val, s = cell if isinstance(cell, tuple) else (cell, 0)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                parts.append(f'<c r="{ref}" s="{s}"><v>{val}</v></c>')
            else:
                parts.append(f'<c r="{ref}" s="{s}" t="inlineStr"><is><t>{escape(str(val or ""))}</t></is></c>')
        parts.append("</row>")
    parts.append("</sheetData></worksheet>")
    return "".join(parts)


def _write_excel(path: str, build_number: str, report_url: str, results: list[dict], summary: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    detail_rows = [[
        ("Test ID", 2), ("Test Name", 2), ("Status", 2), ("Duration (s)", 2), ("Failure Reason", 2), ("Screenshot", 2),
    ]]
    for idx, r in enumerate(results, 1):
        detail_rows.append([
            (f"MOB-{idx:02d}", 3),
            (r["name"], 0),
            (r["status"], 3),
            (round(r["duration"], 2), 0),
            (r.get("error", ""), 0),
            (r.get("screenshot", ""), 0),
        ])

    sum_rows = [
        [("Android Appium Test Summary", 1)],
        [("Build Number", 3), (build_number, 0)],
        [("Execution Date", 3), (summary["exec_date"], 0)],
        [("Total Tests", 3), (summary["total"], 0)],
        [("Passed", 3), (summary["passed"], 0)],
        [("Failed", 3), (summary["failed"], 0)],
        [("Pass Rate", 3), (f"{summary['pass_pct']:.1f}%", 3)],
        [("Report URL", 3), (report_url, 0)],
    ]

    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="4">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="14"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FF1E1E2F"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="4">'
        '<fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF0B241F"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF1E293B"/></patternFill></fill>'
        '</fills>'
        '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border><left style="thin"><color rgb="FFD0D0D0"/></left><right style="thin"><color rgb="FFD0D0D0"/></right>'
        '<top style="thin"><color rgb="FFD0D0D0"/></top><bottom style="thin"><color rgb="FFD0D0D0"/></bottom><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0"/>'
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0"/>'
        '<xf numFmtId="0" fontId="3" fillId="0" borderId="1" xfId="0"/>'
        '</cellXfs></styleSheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets>'
        '<sheet name="Execution Summary" sheetId="1" r:id="rId1"/>'
        '<sheet name="Test Cases" sheetId="2" r:id="rId2"/>'
        '</sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles)
        zf.writestr("xl/worksheets/sheet1.xml", _sheet_xml(sum_rows, [24, 54], 0))
        zf.writestr("xl/worksheets/sheet2.xml", _sheet_xml(detail_rows, [12, 36, 12, 14, 42, 36], 1))


def generate_appium_reports(
    root_dir: str,
    build_number: str,
    report_url: str,
    results: list[dict],
    log_lines: list[str],
) -> dict:
    out_root = os.path.join(root_dir, "Test Results")
    for sub in ("Excel", "HTML", "Screenshots", "Logs", "Summary"):
        os.makedirs(os.path.join(out_root, sub), exist_ok=True)

    exec_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASSED")
    failed = sum(1 for r in results if r["status"] == "FAILED")
    pass_pct = (passed / total * 100.0) if total else 0.0
    summary = {
        "exec_date": exec_date,
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_pct": pass_pct,
    }

    with open(os.path.join(out_root, "Logs", "execution.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")

    md = (
        "# Android Appium Test Summary\n\n"
        f"- **Build Number:** {build_number}\n"
        f"- **Execution Date:** {exec_date}\n\n"
        f"- **Total Tests:** {total}\n"
        f"- **Passed:** {passed}\n"
        f"- **Failed:** {failed}\n"
        f"- **Pass Rate:** {pass_pct:.1f}%\n\n"
        "**Report URL:**\n"
        f"{report_url}\n"
    )
    with open(os.path.join(out_root, "Summary", "summary.md"), "w", encoding="utf-8") as f:
        f.write(md)

    rows_html = "\n".join(
        f"<tr><td>{i}</td><td>{html.escape(r['name'])}</td>"
        f"<td class='{r['status'].lower()}'>{r['status']}</td>"
        f"<td>{r['duration']:.2f}s</td><td>{html.escape(r.get('error', ''))}</td>"
        f"<td>{('<a href=\"screenshots/' + html.escape(r['screenshot']) + '\">View</a>') if r.get('screenshot') else ''}</td></tr>"
        for i, r in enumerate(results, 1)
    )
    html_doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>PayPilot Android Appium Report (Build {html.escape(build_number)})</title>
<style>
body{{font-family:system-ui,sans-serif;background:#061A17;color:#F8FAFC;padding:24px;max-width:1000px;margin:auto}}
table{{width:100%;border-collapse:collapse;margin-top:16px}}
th,td{{padding:10px;border-bottom:1px solid rgba(255,255,255,0.1);text-align:left}}
a{{color:#F3D078}}
.passed{{color:#34D399;font-weight:700}}.failed{{color:#FB7185;font-weight:700}}
</style></head><body>
<h1>Android Appium Test Summary — Build {html.escape(build_number)}</h1>
<p><strong>Execution Date:</strong> {html.escape(exec_date)}</p>
<p>Total: {total} | Passed: {passed} | Failed: {failed} | Pass Rate: {pass_pct:.1f}%</p>
<p><a href="logs/execution.log">View Execution Logs</a> | <a href="summary.md">View Markdown Summary</a></p>
<table><thead><tr><th>#</th><th>Test Name</th><th>Status</th><th>Duration</th><th>Failure Reason</th><th>Screenshot</th></tr></thead>
<tbody>{rows_html}</tbody></table></body></html>"""
    with open(os.path.join(out_root, "HTML", "execution-report.html"), "w", encoding="utf-8") as f:
        f.write(html_doc)

    _write_excel(
        os.path.join(out_root, "Excel", "Automation_Test_Report.xlsx"),
        build_number,
        report_url,
        results,
        summary,
    )
    return summary
