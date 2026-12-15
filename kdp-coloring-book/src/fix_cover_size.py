# Chromium rounds PDF page sizes; trim the cover's page box to the exact KDP size.
import sys
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
src, w_in, h_in = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
r = PdfReader(src); w = PdfWriter()
p = r.pages[0]
top = float(p.mediabox.top)
box = RectangleObject([0, top - h_in * 72, w_in * 72, top])
p.mediabox = box; p.cropbox = box; p.trimbox = box; p.bleedbox = box
w.add_page(p); w.write(src)
print('set', w_in, 'x', h_in)
