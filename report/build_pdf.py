"""Build report/validation-report.pdf from report/validation-report.md.

    python report/build_pdf.py

Converts the Markdown to HTML with the `markdown` package, renders the
LaTeX formulas ($...$ inline, $$...$$ on their own lines) with KaTeX, and
prints the page to PDF with Playwright's Chromium. None of this is needed to
reproduce the analysis, only to rebuild the PDF, so it is not in
requirements.txt:

    pip install markdown playwright
    playwright install chromium

The text is set in Computer Modern, the LaTeX typeface, so that it matches
the formulas. KaTeX and the fonts are loaded from the jsDelivr CDN. To build
offline, point KATEX_DIR to a local copy of katex/dist and CMU_DIR to a local
copy of the `computer-modern` npm package.
"""

import html
import os
import re
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "validation-report.md"
TARGET = HERE / "validation-report.pdf"
KATEX_VERSION = "0.16.11"
KATEX = (Path(os.environ["KATEX_DIR"]).resolve().as_uri() if "KATEX_DIR" in os.environ
         else f"https://cdn.jsdelivr.net/npm/katex@{KATEX_VERSION}/dist")
CMU_VERSION = "0.1.3"
CMU = (Path(os.environ["CMU_DIR"]).resolve().as_uri() if "CMU_DIR" in os.environ
       else f"https://cdn.jsdelivr.net/npm/computer-modern@{CMU_VERSION}")

MATH = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)
RENDER = """
<script>
document.querySelectorAll('.tex').forEach(function (el) {
  katex.render(el.textContent, el, {displayMode: el.dataset.display === '1', throwOnError: true});
});
window.mathDone = true;
</script>
"""

CSS = """
@page { size: Letter; margin: 0.8in; }
body { font-family: 'CMU Serif', Georgia, serif; font-size: 10.5pt;
       line-height: 1.42; color: #111; }
h1 { font-size: 18pt; font-weight: 700; text-align: center; margin: 6pt 0 10pt 0; }
h1 + p { text-align: center; font-size: 11pt; margin-bottom: 16pt; }
h1 + p em { font-style: normal; }
h2 { font-size: 12.5pt; font-weight: 700; margin: 16pt 0 6pt 0; page-break-after: avoid; }
p, li { text-align: justify; hyphens: auto; }
p { margin: 0 0 7pt 0; }
hr { display: none; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 10pt 0;
        font-size: 9pt; page-break-inside: avoid; }
th, td { border-bottom: 1px solid #ddd; padding: 3pt 5pt; text-align: left;
         vertical-align: top; }
th { border-bottom: 1.5px solid #555; }
td:not(:first-child), th:not(:first-child) { text-align: right; }
table.text td, table.text th { text-align: left !important; }
div.figure { break-inside: avoid; page-break-inside: avoid; }
th { white-space: nowrap; }
div.keep { break-inside: avoid; page-break-inside: avoid; }
img { display: block; width: 88%; margin: 6pt auto 2pt auto; }
p.caption { font-size: 8.5pt; color: #444; text-align: center; margin-bottom: 10pt; }
div.tex { margin: 4pt 0 8pt 0; }
.katex { font-size: 1.05em; }
code { font-family: 'CMU Typewriter Text', Consolas, monospace; font-size: 10pt; }
"""


def to_html(md_text: str) -> str:
    # take the formulas out before Markdown sees them, so underscores and
    # backslashes are not read as emphasis or escapes
    formulas = []

    def stash(match):
        display = match.group(1) is not None
        formulas.append((display, (match.group(1) or match.group(2)).strip()))
        return f"MATH{len(formulas) - 1}X"

    body = markdown.markdown(MATH.sub(stash, md_text), extensions=["tables"])
    body = re.sub(r"<p>(MATH\d+X)</p>", r"\1", body)
    for k, (display, tex) in enumerate(formulas):
        tag = "div" if display else "span"
        body = body.replace(f"MATH{k}X",
                            f'<{tag} class="tex" data-display="{int(display)}">{html.escape(tex)}</{tag}>')
    # images: put the alt text under the figure as a caption
    body = re.sub(r'<p><img alt="([^"]*)" src="([^"]*)" /></p>',
                  r'<div class="figure"><img alt="\1" src="\2" /><p class="caption">\1</p></div>', body)
    # tables whose cells are mostly words keep left alignment
    def mark(match):
        table = match.group(0)
        words = len(re.findall(r"[A-Za-z]{4,}", table))
        digits = len(re.findall(r"\d", table))
        return table.replace("<table>", '<table class="text">') if words > digits else table
    body = re.sub(r"<table>.*?</table>", mark, body, flags=re.S)
    # a paragraph that introduces a table stays on the same page as the table,
    # and so does a section heading right before it
    body = re.sub(r"((?:<h2>(?:(?!</h2>).)*</h2>\s*)?<p>(?:(?!</p>).)*</p>\s*<table[^>]*>.*?</table>)",
                  r'<div class="keep">\1</div>', body, flags=re.S)
    head = (f"<meta charset='utf-8'><title>An Independent Validation of the ERC Portfolio</title>"
            f"<link rel='stylesheet' href='{CMU}/cmu-serif.css'>"
            f"<link rel='stylesheet' href='{CMU}/cmu-typewriter-text.css'>"
            f"<link rel='stylesheet' href='{KATEX}/katex.min.css'>"
            f"<script src='{KATEX}/katex.min.js'></script><style>{CSS}</style>")
    return f"<!doctype html><html><head>{head}</head><body>{body}{RENDER}</body></html>"


def main() -> None:
    html_path = HERE / "_report.html"
    html_path.write_text(to_html(SOURCE.read_text(encoding="utf-8")), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="networkidle")
        if not page.evaluate("window.mathDone === true"):
            raise RuntimeError("KaTeX did not render the formulas")
        page.evaluate("document.fonts.ready")
        page.pdf(path=str(TARGET), format="Letter", print_background=True,
                 display_header_footer=True,
                 header_template="<span></span>",
                 footer_template="<div style='font-family:serif;font-size:8pt;width:100%;text-align:center;color:#666'>"
                                 "<span class='pageNumber'></span></div>",
                 margin={"top": "0.8in", "bottom": "0.8in", "left": "0.85in", "right": "0.85in"})
        browser.close()
    html_path.unlink()
    print("wrote", TARGET.name)


if __name__ == "__main__":
    main()
