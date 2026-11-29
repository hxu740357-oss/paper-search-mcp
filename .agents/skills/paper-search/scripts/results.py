"""Deduplicate raw MCP search results or export screened records to Excel."""

import argparse
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote


def identifiers(record):
    doi = unquote(record.get("doi") or "").strip().casefold()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi)
    paper_id = str(record.get("paper_id") or "")
    pmid = ""
    if paper_id.upper().startswith("PMID:"):
        pmid = paper_id[5:]
    elif record.get("source") == "pubmed":
        pmid = paper_id
    title = unicodedata.normalize("NFKC", record.get("title") or "").casefold()
    title = " ".join(re.findall(r"\w+", title))
    return doi, pmid, title


def deduplicate(log):
    candidates = []
    for call in log:
        records = call.get("records")
        if not call["tool"].startswith("search_") or not isinstance(records, list):
            continue
        for record in records:
            doi, pmid, title = identifiers(record)
            source = record.get("source") or call["tool"]
            matches = []
            for candidate in candidates:
                other_doi, other_pmid, other_title = identifiers(candidate)
                if doi and other_doi and doi != other_doi:
                    continue
                if (
                    (doi and doi == other_doi)
                    or (pmid and pmid == other_pmid)
                    or (title and title == other_title)
                ):
                    matches.append(candidate)
            if len(matches) != 1:
                candidates.append({**record, "sources": [source]})
                continue
            candidate = matches[0]
            for field, value in record.items():
                if not candidate.get(field) and value:
                    candidate[field] = value
            if source not in candidate["sources"]:
                candidate["sources"].append(source)
    return candidates


def export_excel(records, destination):
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Papers"
    headers = list(dict.fromkeys(key for record in records for key in record))
    rows = [headers, *([record.get(key) for key in headers] for record in records)]
    for row_number, row in enumerate(rows, 1):
        for column, value in enumerate(row, 1):
            if isinstance(value, (list, dict)):
                value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str):
                value = ILLEGAL_CHARACTERS_RE.sub("", value)
                cell = sheet.cell(row_number, column)
                cell.value = value
                cell.data_type = "s"
            else:
                sheet.cell(row_number, column, value)
    sheet.freeze_panes = "A2"
    if headers:
        sheet.auto_filter.ref = sheet.dimensions
    workbook.save(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["dedup", "xlsx"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = json.loads(args.input.read_text(encoding="utf-8"))
    if args.operation == "dedup":
        args.output.write_text(
            json.dumps(deduplicate(records), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    else:
        export_excel(records, args.output)


if __name__ == "__main__":
    main()
