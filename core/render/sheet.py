"""Contact sheet (check many frames in one image): python core/render/sheet.py out.jpg img1 img2 ... [--cols 4] [--w 480]"""
import sys
from PIL import Image, ImageDraw, ImageOps
args = sys.argv[1:]; cols = 4; w = 480
if '--cols' in args: i = args.index('--cols'); cols = int(args[i + 1]); del args[i:i + 2]
if '--w' in args: i = args.index('--w'); w = int(args[i + 1]); del args[i:i + 2]
out, files = args[0], args[1:]
with Image.open(files[0]) as im0:
    h = max(1, w * im0.height // im0.width)
rows = (len(files) + cols - 1) // cols
S = Image.new('RGB', (cols * w, rows * (h + 22)), (20, 20, 24)); d = ImageDraw.Draw(S)
for k, f in enumerate(files):
    with Image.open(f) as source:
        im = ImageOps.contain(source.convert('RGB'), (w, h))
    x, y = (k % cols) * w, (k // cols) * (h + 22)
    S.paste(im, (x + (w - im.width) // 2, y + 22 + (h - im.height) // 2))
    d.text((x + 6, y + 5), f.split('/')[-1], fill=(230, 230, 230))
S.save(out, quality=88); print(out, S.size)
