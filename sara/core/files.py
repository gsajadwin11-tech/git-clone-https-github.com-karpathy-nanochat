from pathlib import Path

TEXT_EXTENSIONS = {".txt", ".md", ".py", ".json", ".yaml", ".yml", ".csv", ".xml", ".ini", ".log"}

class FileIntake:
    def inspect(self, path):
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(p)
        return {"name": p.name, "suffix": p.suffix.lower(), "bytes": p.stat().st_size}

    def extract_text(self, path):
        p = Path(path)
        ext = p.suffix.lower()
        if ext in TEXT_EXTENSIONS:
            return p.read_text(encoding="utf-8", errors="replace")
        if ext == ".pdf":
            from pypdf import PdfReader
            return "\n".join(page.extract_text() or "" for page in PdfReader(str(p)).pages)
        if ext == ".docx":
            from docx import Document
            return "\n".join(x.text for x in Document(str(p)).paragraphs)
        if ext == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(p, data_only=False, read_only=True)
            lines = []
            for ws in wb.worksheets:
                lines.append(f"[SHEET] {ws.title}")
                for row in ws.iter_rows(values_only=True):
                    lines.append(" | ".join("" if v is None else str(v) for v in row))
            return "\n".join(lines)
        raise ValueError(f"Extractor for {ext} is not implemented yet.")
