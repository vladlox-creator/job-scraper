"""Save the jobs as an Excel file, a CSV file and a web page."""
import csv
import json
import re
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

from storage import FIELDS

WIDTHS = {"title": 55, "company": 28, "location": 30, "skills": 40, "tags": 40, "url": 60}
TEMPLATE = Path(__file__).with_name("report_template.html")


def excel_safe(value):
    """Put ' before = + - @ so Excel shows the text instead of running a formula.

    Also after ";", because Excel splits cells there in some countries.
    """
    if isinstance(value, str):
        return re.sub(r"(^|;\s*)(?=[=+\-@])", r"\1'", value)
    return value


def save_csv(jobs, path):
    # utf-8-sig tells Excel that the file is UTF-8
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, FIELDS)
        writer.writeheader()
        writer.writerows({key: excel_safe(value) for key, value in job.items()} for job in jobs)


def add_table(sheet, header, rows):
    """Write rows of plain values. Text is always saved as text, never as a formula."""
    sheet.append(header)
    for number, row in enumerate(rows, start=2):
        for column, value in enumerate(row, start=1):
            if isinstance(value, str):
                value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell = sheet.cell(number, column, value)
            cell.font = Font(name="Arial", size=10)
            if isinstance(value, str):
                cell.data_type = "s"
            elif isinstance(value, datetime):
                cell.number_format = "yyyy-mm-dd"
            elif isinstance(value, int) and not isinstance(value, bool):
                cell.number_format = "#,##0"
            if isinstance(value, str) and value.startswith("https://"):
                cell.hyperlink = value
                cell.font = Font(name="Arial", size=10, color="0563C1", underline="single")
    for cell in sheet[1]:
        cell.font = Font(name="Arial", size=10, bold=True)
    sheet.freeze_panes = "A2"  # the header stays visible


def excel_value(job, field):
    if field in ("posted_at", "first_seen", "last_seen") and job[field]:
        return datetime.fromisoformat(job[field]).replace(tzinfo=None)  # Excel has no time zones
    return job[field]


def save_excel(jobs, summary, path):
    book = Workbook()
    sheet = book.active
    sheet.title = "Jobs"
    add_table(sheet, FIELDS, [[excel_value(job, field) for field in FIELDS] for job in jobs])
    for cell in sheet[1]:
        sheet.column_dimensions[cell.column_letter].width = WIDTHS.get(cell.value, 13)
    sheet.auto_filter.ref = sheet.dimensions

    sheet = book.create_sheet("Summary")
    add_table(sheet, ["What", "Name", "Number"],
              [["Jobs", "All", summary["jobs"]], ["Jobs", "Remote", summary["remote"]],
               ["Jobs", "With a yearly salary", summary["with_salary"]]]
              + [["Source", name, count] for name, count in summary["sources"]]
              + [["Skill", name, count] for name, count in summary["skills"]]
              + [["Median salary", f"{currency}, {count} jobs", middle]
                 for currency, middle, count in summary["salaries"]])
    for letter, width in zip("ABC", (16, 28, 12)):
        sheet.column_dimensions[letter].width = width
    book.save(path)


def save_html(jobs, summary, path):
    """One file that works without the internet. The page builds itself from the data inside."""
    shown = ["source", "title", "company", "location", "remote", "salary_min", "salary_max",
             "currency", "skills", "posted_at", "still_listed", "url"]
    data = {"summary": summary, "jobs": [{key: job[key] for key in shown} for job in jobs]}
    # "<" could end the script block early, so a title like "</script>" would break the page
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = TEMPLATE.read_text(encoding="utf-8").replace("{{DATA}}", text)
    Path(path).write_text(page, encoding="utf-8")
