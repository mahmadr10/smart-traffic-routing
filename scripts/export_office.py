"""Uses Microsoft Word and PowerPoint (Windows) to refresh the table of contents and export PDFs."""
import os
import sys

import win32com.client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def export_report():
    src = os.path.join(ROOT, "report", "Final_Project_Report.docx")
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(src)
        for toc in doc.TablesOfContents:
            toc.Update()
        doc.Fields.Update()
        doc.Save()
        doc.SaveAs2(os.path.join(ROOT, "report", "Final_Project_Report.pdf"), FileFormat=17)
        pages = doc.ComputeStatistics(2)
        doc.Close(False)
        print("report pages:", pages)
    finally:
        word.Quit()


def export_slides(png_dir=None):
    src = os.path.join(ROOT, "presentation", "Project_Presentation.pptx")
    ppt = win32com.client.DispatchEx("PowerPoint.Application")
    try:
        pres = ppt.Presentations.Open(src, WithWindow=False)
        pres.SaveAs(os.path.join(ROOT, "presentation", "Project_Presentation.pdf"), 32)
        if png_dir:
            png_dir = os.path.normpath(png_dir)
            os.makedirs(png_dir, exist_ok=True)
            for i, slide in enumerate(pres.Slides, 1):
                slide.Export(os.path.join(png_dir, f"slide{i:02d}.png"), "PNG", 1600, 900)
        pres.Close()
    finally:
        ppt.Quit()


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "both"
    if what in ("report", "both"):
        export_report()
    if what in ("slides", "both"):
        export_slides(sys.argv[2] if len(sys.argv) > 2 else None)
