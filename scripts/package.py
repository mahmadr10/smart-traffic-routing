"""Builds the submission zip: code, results, report and slides. The dataset itself is not included."""
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.path.dirname(ROOT), "Smart_Traffic_Routing_Submission.zip")
SKIP_DIRS = {"__pycache__", "build", ".git"}
SKIP_EXT = {".pyc"}


def main():
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for top in ("Final_Project_Report.pdf", "Final_Project_Report.docx"):
            z.write(os.path.join(ROOT, "report", top), top)
        for top in ("Project_Presentation.pptx", "Project_Presentation.pdf"):
            z.write(os.path.join(ROOT, "presentation", top), top)
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                if os.path.splitext(f)[1] in SKIP_EXT or f.startswith("~$"):
                    continue
                full = os.path.join(base, f)
                rel = os.path.relpath(full, ROOT)
                z.write(full, os.path.join("SmartTrafficRouting", rel))
    print("wrote", OUT, round(os.path.getsize(OUT) / 2**20, 1), "MB")


if __name__ == "__main__":
    main()
