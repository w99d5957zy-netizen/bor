"""Verify final exports and independently reconcile selected source fields."""
from pathlib import Path
from collections import Counter
from decimal import Decimal,InvalidOperation
import tempfile,sys,sqlite3,csv,json
from PIL import Image,ImageChops
from draw import load,save,source,run,require,sha
from verify import verify

def parity(csvfile,dbfile,cfg,report):
    c=load(cfg)
    left,_=source(csvfile,{k:v for k,v in c.items() if k!='table'})
    right,meta=source(dbfile,c)
    axes=[c['y']]+([c['x']] if c["kind"] in ("scatter","trajectory") else [])
    cols=[c['id'],c['group']]+axes
    def key(row):
        vals=[]
        for col in cols:
            v=row[col]
            if col in axes:
                axis='y' if col==c['y'] else 'x'
                if v is None or str(v).strip() in c.get(axis+'missing',c['missing']):v=None
                else:
                    try:
                        z=Decimal(str(v))
                        if z.is_finite():v=z
                    except InvalidOperation:pass
            elif v is not None:v=str(v)
            vals.append(v)
        return tuple(vals)
    a,b=Counter(map(key,left)),Counter(map(key,right))
    def diff(rows,other):
        pool=other.copy();lost=[]
        for i,row in enumerate(rows,1):
            k=key(row)
            if pool[k]:pool[k]-=1
            else:lost.append(dict(record=i,fields={col:row[col] for col in cols}))
        return lost
    onlyA=diff(left,b);onlyB=diff(right,a)
    require(not report.exists(),'new report path required')
    save(report,dict(csv_sha=sha(csvfile),db_sha=sha(dbfile),config_sha=sha(cfg),database=meta,
        columns=cols,csv_n=len(left),sqlite_n=len(right),csv_only=onlyA,sqlite_only=onlyB,
        status='mismatch' if a!=b else 'empty' if not left else 'selected_fields_match'))
    require(a==b and left,'empty input or CSV/SQLite discrepancy')
    print('SOURCE MATCH',len(left))

def proof(src,out,report):
    import pymupdf as pdf
    verify(src,out)
    cfg=out/'figure.json'
    c=load(cfg);m=load(out/'mapping.json');rows=load(out/'rows.json')
    require(not report.exists(),'new report path required')
    with pdf.open(out/'figure.pdf') as doc:
        require(len(doc)==1,'PDF page count')
        page=doc[0]
        for pt,key in zip([page.rect.width,page.rect.height],['width_mm','height_mm']):
            require(abs(pt*25.4/72-c[key])<.03,'PDF dimensions')
        fonts=[]
        for ref,ext,kind,name,*_ in page.get_fonts(full=True):
            blob=doc.extract_font(ref)[3]
            require(blob and kind!='Type3','unembedded or Type3 font '+name)
            fonts.append(dict(name=name,bytes=len(blob)))
        require(fonts,'no embedded fonts')
        spans=[s for b in page.get_text('dict',flags=0)['blocks'] for l in b.get('lines',[]) for s in l['spans']]
        require(spans and min(s['size'] for s in spans)>=7.99,'type below 8pt')
        text=''.join(page.get_text().split())
        expected=[c['title'],c['ylabel'],c['yunit']]+list(map(str,c['groups']))
        if c["kind"] in ("scatter","trajectory"):expected.extend([c['xlabel'],c['xunit']])
        for label in expected:require(''.join(label.split()) in text,'PDF missing '+label)
        require('\ufffd' not in text,'replacement glyph')
        raster=page.get_pixmap(matrix=pdf.Matrix(2,2),alpha=False)
        image=Image.frombytes('RGB',(raster.width,raster.height),raster.samples)
    with Image.open(out/'figure.png') as png,Image.open(out/'gray.png') as gray:
        require(ImageChops.difference(png.convert('L'),gray.convert('L')).getbbox() is None,'grayscale mismatch')
        def thumb(im):return im.convert('L').resize((96,96),Image.Resampling.LANCZOS)
        hist=ImageChops.difference(thumb(image),thumb(png)).histogram()
        mae=sum(i*n for i,n in enumerate(hist))/(96*96)
        require(mae<=8,'large PDF/PNG discrepancy')
    checks=[]
    for g in m['groups']:
        selected=[rows[i-1] for i in g['rows']]
        pairs=Counter((t.get('plot_x'),t['y']) for t in selected)
        checks.append(dict(group=g['group'],n=len(selected),distinct_positions=len(pairs),
            coincident_excess=len(selected)-len(pairs),max_multiplicity=max(pairs.values()),
            iqr_review=[t['row'] for t in selected if 'IQR_keep' in t['flags']]))
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)/'replay'
        run(src,cfg,dest)
        for name in ['figure.svg','figure.png','gray.png','mapping.json','rows.json','fields.json','quality.json','caption.txt']:
            require(sha(dest/name)==sha(out/name),'replay differs '+name)
        with pdf.open(dest/'figure.pdf') as doc:
            require(doc[0].get_pixmap(matrix=pdf.Matrix(2,2),alpha=False).samples==raster.samples,'PDF replay differs')
    save(report,dict(source_hash=sha(src),config_hash=sha(cfg),fonts=fonts,minimum_pt=min(s['size'] for s in spans),
         pdf_png_gray_mae=mae,pages=1,group_checks=checks,counts=m['counts'],
         flags=Counter(f for row in rows for f in row['flags']),replay='matched',
         review='Check actual-size labels, overplotting, scientific meaning and grayscale by eye.'))
    print('EXPORT VERIFIED',len(fonts),'embedded fonts, MAE',round(mae,3))

if __name__=='__main__':
    args=list(map(Path,sys.argv[2:]))
    if sys.argv[1]=='match':parity(*args)
    elif sys.argv[1]=='check':proof(*args)
    else:raise ValueError('match CSV DB CONFIG NEW_REPORT | check SOURCE FIGURE_DIR NEW_REPORT')
