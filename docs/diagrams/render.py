"""Render docs/diagrams/*.mmd (Mermaid) to docs/img/*.png with headless Chromium.

Usage: python docs/diagrams/render.py   (needs chromium, Pillow and internet for mermaid.js)
"""
import html, pathlib, subprocess, sys
from PIL import Image, ImageChops

import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
OUT = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent / "img"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="diagrams-"))
TEMPLATE = """<!doctype html><html><head><meta charset="utf-8">
<style>body{{margin:0;background:#F8FAFD;font-family:'Liberation Sans',Arial,sans-serif}}#c{{padding:32px;display:inline-block}}</style>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script></head>
<body><div id="c"><pre class="mermaid">{src}</pre></div>
<script>
mermaid.initialize({{startOnLoad:true, theme:'base', securityLevel:'loose',
 themeVariables:{{primaryColor:'#D3E3FD', primaryTextColor:'#041E49', primaryBorderColor:'#0B57D0',
  lineColor:'#0B57D0', secondaryColor:'#E9EEF6', tertiaryColor:'#F8FAFD', fontFamily:'Liberation Sans, Arial, sans-serif',
  fontSize:'18px', clusterBkg:'#F0F4F9', clusterBorder:'#C4C7CF', actorBkg:'#D3E3FD', actorBorder:'#0B57D0',
  actorTextColor:'#041E49', signalColor:'#0B57D0', signalTextColor:'#191C20', labelBoxBkgColor:'#E9EEF6',
  noteBkgColor:'#C2E7FF', noteBorderColor:'#00639B', edgeLabelBackground:'#FFFFFF',
  attributeBackgroundColorOdd:'#FFFFFF', attributeBackgroundColorEven:'#F0F4F9'}},
 flowchart:{{htmlLabels:true, curve:'basis', nodeSpacing:45, rankSpacing:65, useMaxWidth:false, padding:18}},
 sequence:{{mirrorActors:false, actorMargin:50, messageFontSize:17, useMaxWidth:false}}, er:{{fontSize:16, useMaxWidth:false}} }});
</script></body></html>"""
for mmd in sorted(SRC.glob("*.mmd")):
    page = TMP / (mmd.stem + ".html")
    page.write_text(TEMPLATE.format(src=html.escape(mmd.read_text(encoding="utf-8"))), encoding="utf-8")
    shot = TMP / (mmd.stem + ".raw.png")
    subprocess.run(["chromium", "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    "--force-device-scale-factor=2", "--window-size=2600,2200", "--virtual-time-budget=10000",
                    f"--screenshot={shot}", page.as_uri()], check=True, capture_output=True, timeout=120)
    img = Image.open(shot).convert("RGB")
    bg = Image.new("RGB", img.size, (0xF8, 0xFA, 0xFD))
    box = ImageChops.difference(img, bg).getbbox()
    if not box:
        print("EMPTY", mmd.name); continue
    pad = 40
    box = (max(box[0]-pad,0), max(box[1]-pad,0), min(box[2]+pad,img.width), min(box[3]+pad,img.height))
    out = OUT / (mmd.stem + ".png")
    img.crop(box).save(out, optimize=True)
    edge = "  ⚠ упёрлось в край окна" if box[2] >= img.width or box[3] >= img.height else ""
    print(f"{out.name}: {box[2]-box[0]}x{box[3]-box[1]}{edge}")
