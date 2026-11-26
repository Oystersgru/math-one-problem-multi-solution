"""Initialize date archive; export PDF pages, manifest and complete ZIP."""
import argparse
import hashlib
import json
import re
import shutil
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', s).strip(' .') or '未命名题目'


def finish(case, cover, dpi):
    import fitz
    from PIL import Image
    case = case.resolve()
    meta = json.loads((case / 'case.json').read_text(encoding='utf-8'))
    pdf = case / 'source/main.pdf'
    if not pdf.is_file() or not (case / 'QA.md').is_file():
        raise ValueError('Requires source/main.pdf and completed QA.md')
    if (case / 'manifest.json').exists():
        raise FileExistsError('Already finalized; create a new revision')
    with Image.open(cover) as im:
        im.verify()
    shutil.copy2(pdf, case / (safe_name(meta['label']) + '.pdf'))
    dest = case / '公众号封面.png'
    if cover.resolve() != dest.resolve():
        with Image.open(cover) as im:
            im.convert('RGB').save(dest)
    pages = case / '讲义图片'
    pages.mkdir(exist_ok=True)
    if list(pages.glob('*.png')):
        raise FileExistsError('Page images exist; avoid mixing revisions')
    with fitz.open(pdf) as doc:
        count = len(doc)
        if not count:
            raise ValueError('Empty PDF')
        for i, p in enumerate(doc):
            p.get_pixmap(dpi=dpi, alpha=False).save(pages / f'page_{i+1:03}.png')
    files = sorted(p for p in case.rglob('*') if p.is_file() and p.suffix not in {'.aux','.log','.out','.gz'} and 'preview' not in p.relative_to(case).parts)
    manifest = dict(meta, pages=count, dpi=dpi, status='exported; see QA.md for review', files=[dict(path=p.relative_to(case).as_posix(), bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in files])
    (case / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    archive = case.parent / (case.name + '_完整交付.zip')
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as z:
        for p in files + [case / 'manifest.json']:
            z.write(p, Path(case.name) / p.relative_to(case))
    print(json.dumps(dict(case=str(case), pages=count, archive=str(archive)), ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init')
    init.add_argument('--root', type=Path, required=True)
    init.add_argument('--source', type=Path, required=True)
    init.add_argument('--label', required=True)
    init.add_argument('--date', help='YYYY-MM-DD; defaults to current Asia/Shanghai date')
    end = sub.add_parser('finish')
    end.add_argument('--case', type=Path, required=True)
    end.add_argument('--cover', type=Path, required=True)
    end.add_argument('--dpi', type=int, default=200)
    a = ap.parse_args()
    if a.command == 'finish':
        if not 120 <= a.dpi <= 600:
            ap.error('dpi must be 120..600')
        finish(a.case, a.cover, a.dpi)
        return
    if not a.source.is_file():
        ap.error('Source does not exist')
    date = a.date or datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d')
    datetime.strptime(date, '%Y-%m-%d')
    day = a.root.resolve() / date
    stem = safe_name(a.label)
    case = day / stem
    rev = 2
    while case.exists():
        case = day / f'{stem}_v{rev}'
        rev += 1
    (case / '原题').mkdir(parents=True)
    (case / 'source/figures').mkdir(parents=True)
    shutil.copy2(a.source, case / '原题' / a.source.name)
    meta = dict(label=a.label, date=date, timezone='Asia/Shanghai', original=a.source.name)
    (case / 'case.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(case)


if __name__ == '__main__':
    main()
