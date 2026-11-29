"""Splice the designer's sources into warroom/web/index.html (no build step for the page itself: it stays one file).

  design/site.css   -> the <style> block (with the two fonts from design/fonts/ embedded, so the demo works offline)
  design/body.html  -> the static markup between <body> and the page's own <script>
  design/chart.js   -> one extra <script id="rchart"> after the page's scripts (display only)

The page's own script (API calls, Play / Replay / brief logic) is left exactly as it is.
Run: python atenos-strategy/design/apply.py
"""
import base64
import pathlib
import re

D = pathlib.Path(__file__).parent
P = D.parent / "warroom" / "web" / "index.html"
h = P.read_text(encoding="utf-8")


def font(family, file, weight):
    b = base64.b64encode((D / "fonts" / file).read_bytes()).decode()
    return f'@font-face{{font-family:"{family}";font-style:normal;font-weight:{weight};font-display:swap;src:url(data:font/woff2;base64,{b}) format("woff2")}}\n'


css = font("Sofia Sans", "sofia-sans-latin.woff2", "400 800") + font("Sofia Sans Extra Condensed", "sofia-sans-extra-condensed-800-latin.woff2", "800") + (D / "site.css").read_text(encoding="utf-8")
a, b = h.index("<style>"), h.index("<script>")
h = h[:a] + "<style>\n" + css + "</style></head><body>\n" + (D / "body.html").read_text(encoding="utf-8") + h[b:]
chart = '<script id="rchart">\n' + (D / "chart.js").read_text(encoding="utf-8") + "</script>"
if '<script id="rchart">' in h:
    h = re.sub(r'<script id="rchart">.*?</script>', lambda m: chart, h, flags=re.S)
else:
    i = h.rindex("</script>") + len("</script>")
    h = h[:i] + chart + h[i:]
P.write_text(h, encoding="utf-8", newline="\n")
print("applied:", P, len(h), "bytes")
