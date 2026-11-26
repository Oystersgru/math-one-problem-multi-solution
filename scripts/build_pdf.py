#!/usr/bin/env python3
"""Compile a Chinese math handout (XeLaTeX, twice) and render every page.

Usage: python <skill>/scripts/build_pdf.py <case>/main.tex
Requires xelatex and (PyMuPDF OR pdfinfo+pdftoppm).
Pillow enables a contact sheet. This script checks technical issues only.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path


def render_pages(pdf: Path, target: Path, dpi: int) -> int:
    """Prefer PyMuPDF for Windows/Linux portability; fall back to Poppler."""
    try:
        import fitz
        doc = fitz.open(str(pdf))
        total = len(doc)
        scale = dpi / 72
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            pix.save(str(target / f'page-{i+1}.png'))
        doc.close()
        return total
    except ImportError:
        if not shutil.which('pdfinfo') or not shutil.which('pdftoppm'):
            raise RuntimeError('Install PyMuPDF (`pip install pymupdf`) or Poppler (pdfinfo, pdftoppm) for mandatory PDF page checks.')
        info = subprocess.run(['pdfinfo', str(pdf)], text=True, capture_output=True, check=True).stdout
        match = re.search(r'(?m)^Pages:\s*(\d+)', info)
        if not match:
            raise RuntimeError('pdfinfo did not return PDF page count')
        pages = int(match.group(1))
        subprocess.run(['pdftoppm','-r',str(dpi),'-png',str(pdf),str(target/'page')], check=True)
        return pages


def build_contact_sheet(files: list[Path], target: Path) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print('[WARN] Pillow unavailable; page PNGs rendered, contact sheet omitted.')
        return
    cells=[]
    for f in files:
        im=Image.open(f).convert('RGB')
        im.thumbnail((540,780))
        cells.append(im)
    cols = 2 if len(cells)>1 else 1
    rows = (len(cells)+cols-1)//cols
    canvas = Image.new('RGB',(cols*560+30,rows*820+25),'#e1e1e1')
    draw=ImageDraw.Draw(canvas)
    for i,im in enumerate(cells):
        x=15+(i%cols)*560
        y=15+(i//cols)*820
        canvas.paste(im,(x,y))
        draw.text((x+8,y+im.height+5),f'Page {i+1}',fill='#333333')
    canvas.save(target)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('tex', type=Path)
    ap.add_argument('--dpi', type=int, default=120)
    ns = ap.parse_args()
    tex = ns.tex.resolve()
    if not tex.is_file():
        print(f'[ERROR] TeX source missing: {tex}',file=sys.stderr)
        return 2
    if shutil.which('xelatex') is None:
        print('[ERROR] XeLaTeX missing (install a TeX distribution).',file=sys.stderr)
        return 2
    source = tex.read_text(encoding='utf-8')
    if '【待替换' in source or 'TODO' in source:
        print('[ERROR] Source still has placeholders (【待替换】 or TODO).',file=sys.stderr)
        return 2
    for run_idx in (1,2):
        cmd=['xelatex','-interaction=nonstopmode','-halt-on-error','-file-line-error',tex.name]
        p=subprocess.run(cmd,cwd=tex.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if p.returncode:
            print(f'[ERROR] XeLaTeX pass {run_idx} failed:',file=sys.stderr)
            print('\n'.join(p.stdout.splitlines()[-70:]),file=sys.stderr)
            return p.returncode
    pdf=tex.with_suffix('.pdf')
    if not pdf.is_file():
        print('[ERROR] PDF missing after compilation.',file=sys.stderr)
        return 2
    preview=tex.parent/'preview'
    preview.mkdir(exist_ok=True)
    for f in preview.glob('page-*.png'):
        f.unlink()
    try:
        pages=render_pages(pdf,preview,ns.dpi)
    except Exception as exc:
        print(f'[ERROR] PDF render/verification failed: {exc}',file=sys.stderr)
        return 2
    files=sorted(preview.glob('page-*.png'),key=lambda x:int(x.stem.split('-')[-1]))
    if pages<1 or len(files)!=pages:
        print(f'[ERROR] PDF has {pages} pages, rendered {len(files)}.',file=sys.stderr)
        return 2
    build_contact_sheet(files,preview/'contact_sheet.png')
    log=tex.with_suffix('.log')
    if log.exists():
        s=log.read_text(encoding='utf-8',errors='ignore')
        n_overfull=len(re.findall(r'Overfull \\hbox',s))
        missing=len(re.findall(r'Missing character:',s))
        if n_overfull or missing:
            print(f'[WARN] TeX warnings: overfull hbox={n_overfull}; missing glyph={missing}.')
    print(f'[OK] {pdf} ({pages} pages)')
    print(f'[OK] Preview: {preview}')
    print('[NOTE] Technical check only; mathematical proofs/figures need review and QA.md.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
