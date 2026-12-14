"""Single unified execution report and offline exports."""
from io import BytesIO
from html import escape
from . import db


def report_data(run_id):
    run = db.one("SELECT * FROM runs WHERE id=?", (run_id,))
    if not run:
        return None
    app = db.one("SELECT * FROM applications WHERE id=?", (run["application_id"],))
    rows = db.many(
        "SELECT r.*,t.title,t.feature,t.page_url,t.expected,t.steps_json "
        "FROM case_results r JOIN test_cases t ON t.id=r.case_id WHERE r.run_id=? "
        "ORDER BY t.page_url,t.title", (run_id,)
    )
    results = []
    for row in rows:
        row["actual"] = db.loads(row.pop("actual_json"), {})
        row["evidence"] = db.loads(row.pop("evidence_json"), {})
        row["steps"] = db.loads(row.pop("steps_json"), [])
        results.append(row)
    defects = db.many("SELECT * FROM defects WHERE application_id=? AND run_id=?",
                      (run["application_id"], run_id))
    for defect in defects:
        defect["details"] = db.loads(defect.pop("details_json"), {})
    summary = db.loads(run["summary_json"], {})
    all_cases = db.one("SELECT COUNT(*) AS n FROM test_cases WHERE application_id=?",
                       (run["application_id"],))["n"]
    approved = db.one("SELECT COUNT(*) AS n FROM test_cases WHERE application_id=? AND status='approved'",
                      (run["application_id"],))["n"]
    return {
        "run": {**run, "summary": summary}, "application": app,
        "results": results, "defects": defects,
        "ai_analysis": db.loads((db.one("SELECT content_json FROM ai_reports WHERE run_id=?", (run_id,)) or {}).get("content_json"), None),
        "coverage": {"defined_cases": all_cases, "approved_cases": approved,
                     "executed_cases": len(results), "not_executed": max(0, approved-len(results))},
        "interpretation": [
            "A failed deterministic assertion indicates a confirmed test failure, not necessarily a root cause.",
            "Metric changes are reported separately; values are not defects without an approved rule.",
            "Suggested fixes are diagnostic recommendations and require engineering verification."
        ]
    }


def recommended_fix(actual):
    error = str(actual.get("error", "")).lower()
    if "timeout" in error:
        return "Check locator stability, network latency, and whether the element becomes visible; reproduce with trace."
    if "http status" in error:
        return "Inspect the failing route, server logs, reverse-proxy rules, and authentication state."
    if "visible" in error or "not found" in error:
        return "Verify page content, selector, permissions, and design changes before adjusting the assertion."
    if error:
        return "Reproduce with the recorded trace and screenshot; inspect relevant application logs."
    return "No repair needed for this passing assertion."


def html_report(data):
    app, run, summary = data["application"], data["run"], data["run"]["summary"]
    parts = [
        "<!doctype html><html><head><meta charset='utf-8'><title>QA execution report</title>",
        "<style>body{font-family:system-ui,sans-serif;max-width:1100px;margin:30px auto;color:#1c293b}"
        "table{width:100%;border-collapse:collapse}td,th{border:1px solid #ddd;padding:9px;text-align:left}"
        "th{background:#e9eef6}h1{color:#173b65}.fail{color:#a6192e}.pass{color:#176b43}"
        "small{color:#526071}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style></head><body>",
        "<h1>Unified QA execution report</h1>",
        "<p><strong>Application:</strong> " + escape(app["name"]) + " · " + escape(app["base_url"]) + "</p>",
        "<p><strong>Build:</strong> " + escape(run["build_label"]) + " · "
        + escape(run["started_at"]) + " · Status: " + escape(run["status"]) + "</p>",
        "<p><strong>Results:</strong> " + str(summary.get("passed", 0)) + " passed, "
        + str(summary.get("failed", 0)) + " failed, " + str(summary.get("total", 0)) + " executed</p>",
        "<h2>Evidence and execution details</h2><table><tr><th>Case</th><th>Path</th><th>Outcome</th>"
        "<th>Expected / Actual</th><th>Recommendation</th></tr>"
    ]
    for item in data["results"]:
        actual = item["actual"]
        parts.append("<tr><td>" + escape(item["title"]) + "</td><td>" + escape(item["page_url"])
                     + "</td><td class='" + ("pass" if item["status"] == "passed" else "fail") + "'>"
                     + escape(item["status"]) + "</td><td><strong>Expected:</strong> "
                     + escape(item["expected"]) + "<pre>" + escape(str(actual)) + "</pre></td><td>"
                     + escape(recommended_fix(actual)) + "</td></tr>")
    parts.append("</table><h2>Historical comparison</h2><pre>" +
                 escape(str(summary.get("comparison", {}))) + "</pre><h2>Coverage</h2><pre>" +
                 escape(str(data["coverage"])) + "</pre><h2>Interpretation rules</h2>")
    parts.extend("<p>" + escape(note) + "</p>" for note in data["interpretation"])
    if data.get("ai_analysis"):
        parts.append("<h2>AI analysis (unverified recommendations)</h2><pre>" + escape(data["ai_analysis"]["text"]) + "</pre>")
    parts.append("</body></html>")
    return "\n".join(parts)


def excel_report(data):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    workbook = Workbook()
    overview = workbook.active
    overview.title = "Overview"
    run = data["run"]
    for key, value in [
        ("Application", data["application"]["name"]), ("Build", run["build_label"]),
        ("Started", run["started_at"]), ("Status", run["status"]),
        ("Summary", db.dumps(run["summary"])), ("Coverage", db.dumps(data["coverage"]))
    ]:
        overview.append([key, str(value)])
    sheet = workbook.create_sheet("Case Results")
    sheet.append(["Case", "Feature", "URL", "Status", "Expected", "Actual", "Duration (ms)", "Recommendation"])
    for item in data["results"]:
        sheet.append([
            item["title"], item["feature"], item["page_url"], item["status"],
            item["expected"], db.dumps(item["actual"]), item["duration_ms"],
            recommended_fix(item["actual"])
        ])
    changes = workbook.create_sheet("Changed Values")
    changes.append(["Case ID", "Metric", "Previous", "Current", "Classification"])
    for change in run["summary"].get("comparison", {}).get("changed_metrics", []):
        changes.append([change.get(k, "") for k in
                        ("case_id", "metric", "previous", "current", "classification")])
    if data.get("ai_analysis"):
        ai = workbook.create_sheet("AI Analysis")
        ai.append(["AI analysis (unverified recommendations)"])
        for line in data["ai_analysis"]["text"].splitlines():
            ai.append([line])
            ai.cell(ai.max_row, 1).data_type = "s"
    for tab in workbook:
        tab.freeze_panes = "A2"
        for cell in tab[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="24466E")
        for column in tab.columns:
            letter = column[0].column_letter
            tab.column_dimensions[letter].width = 25 if letter != "F" else 55
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def pdf_report(data):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    styles = getSampleStyleSheet()
    normal = ParagraphStyle("BodyQA", parent=styles["BodyText"], fontSize=9,
                            leading=13, alignment=TA_LEFT, spaceAfter=6)
    title = styles["Title"]
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=(595, 842), topMargin=35, bottomMargin=35)
    flow = [Paragraph("Unified QA Execution Report", title), Spacer(1, 12)]
    flow.append(Paragraph("Application: " + escape(data["application"]["name"]), normal))
    flow.append(Paragraph("Build: " + escape(data["run"]["build_label"]), normal))
    flow.append(Paragraph("Run status: " + escape(data["run"]["status"]), normal))
    flow.append(Paragraph("Summary: " + escape(db.dumps(data["run"]["summary"].get("total", 0))) +
                          " executed", normal))
    rows = [[Paragraph(x, normal) for x in ("Test case", "Outcome", "Actual / recommendation")]]
    for item in data["results"]:
        detail = item["actual"].get("error") or "Passed deterministic checks"
        rows.append([
            Paragraph(escape(item["title"][:80]), normal),
            Paragraph(escape(item["status"]), normal),
            Paragraph(escape(str(detail)[:350]), normal)
        ])
    table = Table(rows, colWidths=[185, 68, 270], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e1e9f2")),
                               ("GRID", (0, 0), (-1, -1), .35, colors.grey),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    flow.append(table)
    flow.append(Spacer(1, 10))
    flow.append(Paragraph("Historical comparison", styles["Heading2"]))
    comparison = data["run"]["summary"].get("comparison", {})
    flow.append(Paragraph(escape(str(comparison)[:1800]), normal))
    flow.append(Paragraph("Value changes require review before being classified as defects.", normal))
    if data.get("ai_analysis"):
        flow.append(Paragraph("AI analysis (unverified recommendations)", styles["Heading2"]))
        for line in data["ai_analysis"]["text"].splitlines():
            flow.append(Paragraph(escape(line), normal))
    doc.build(flow)
    return out.getvalue()
