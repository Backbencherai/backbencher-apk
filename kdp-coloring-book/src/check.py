import sys, os, glob
from PIL import Image, ImageFilter
import numpy as np
D = sys.argv[1]
names = None
def mask(f, grow=0):
    a = np.array(Image.open(f).convert('L')) < 128
    if grow:
        a = np.array(Image.fromarray(a.astype('uint8')*255).filter(ImageFilter.MaxFilter(grow))) > 0
    return a
bad = 0
for nf in sorted(glob.glob(D + '/*.n'), key=lambda x: int(os.path.basename(x)[:-2])):
    i = int(os.path.basename(nf)[:-2]); n = int(open(nf).read())
    props = mask(f'{D}/{i}-props.png')
    heroes = [mask(f'{D}/{i}-hero{h}.png', 9) for h in range(n)]
    issues = []
    for h, hm in enumerate(heroes):
        ov = (hm & props).sum()
        if ov > 120:
            ys, xs = np.nonzero(hm & props)
            issues.append(f'hero{h} covers props {ov}px around x{xs.min()}-{xs.max()} y{ys.min()}-{ys.max()}')
        for k in range(h + 1, n):
            ov = (hm & heroes[k]).sum()
            if ov > 120: issues.append(f'hero{h} overlaps hero{k} {ov}px')
    a = mask(f'{D}/{i}-all.png')
    m = 40
    edge = a.copy(); edge[m:1100 - m, m:850 - m] = False
    edge[1030:, :] = False  # caption zone handled separately
    if edge.sum() > 0:
        ys, xs = np.nonzero(edge); issues.append(f'outside margin {edge.sum()}px x{xs.min()}-{xs.max()} y{ys.min()}-{ys.max()}')
    if a[1020:1035].sum() > 0: issues.append('art too close to caption')
    if issues:
        bad += 1; print(i, '; '.join(issues))
print('pages with issues:', bad)
