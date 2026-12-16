"""Render with LibreOffice, or check a PDF actually exported by the target application."""
from pathlib import Path
import json,hashlib,subprocess,sys,tempfile,shutil
import pymupdf
from deck import verify,load,save,hashfile,need,flat
def compact(t):return ''.join(flat(t).split())
def run(plan,out,dest,external=None):
    verify(plan,out)
    meta=load(out/'evidence.json')
    source=out/'talk.pptx'
    from pptx import Presentation
    deck=Presentation(source)
    W,H=deck.slide_width/12700,deck.slide_height/12700
    dest.mkdir(parents=True,exist_ok=False)
    if external:
        pdf=external
        engine='supplied export: verify renderer and provenance separately'
    else:
        exe=shutil.which('libreoffice') or shutil.which('soffice')
        need(exe,'Office renderer absent; supply actual matching PDF as fourth argument')
        engine=subprocess.check_output([exe,'--version'],text=True,timeout=20).strip()
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run([exe,'-env:UserInstallation='+Path(profile).resolve().as_uri(),'--headless',
                '--convert-to','pdf:impress_pdf_Export','--outdir',str(dest.resolve()),str(source.resolve())],check=True,timeout=150)
        pdf=dest/(source.stem+'.pdf')
    report={'deck':meta['deck_sha256'],'pdf':hashfile(pdf),'renderer':engine,'pages':[],'visual_review':'required'}
    with pymupdf.open(pdf) as doc:
        need(len(doc)==len(meta['slides']),'export slide count mismatch')
        for i,(page,slide) in enumerate(zip(doc,meta['slides']),1):
            text=compact(page.get_text())
            flags=[]
            if abs(page.rect.width-W)>1 or abs(page.rect.height-H)>1:flags.append('page dimensions differ')
            if '\ufffd' in text:flags.append('replacement character')
            regions=[]
            for f in slide['fields']:
                x,y,w,h=slide['boxes_emu'][str(f['shape_id'])]
                box=pymupdf.Rect(x/12700-3,y/12700-3,(x+w)/12700+3,(y+h)/12700+3)
                section=page.get_text('dict',clip=box,flags=0)
                spans=[s for b in section['blocks'] for l in b.get('lines',[]) for s in l['spans']]
                if compact(f['actual']) not in compact(''.join(s['text'] for s in spans)):
                    flags.append('inspect text location '+f['slot'])
                if any(s['size']+0.5<f.get('pt',load(plan)['min_pt']) for s in spans):
                    flags.append('inspect small type '+f['slot'])
                regions.append(dict(slot=f['slot'],fonts=sorted({s['font'] for s in spans}),sizes=sorted({round(s['size'],2) for s in spans})))
            if slide['picture'] and not page.get_image_info():flags.append('no raster image found')
            miss=[f['slot'] for f in slide['fields'] if compact(f['actual']) not in text]
            pix=page.get_pixmap(matrix=pymupdf.Matrix(1.6,1.6),alpha=False)
            img=dest/f'slide-{i}.png';pix.save(img)
            report['pages'].append(dict(slide=i,preview=img.name,sha256=hashfile(img),text_not_found=miss,
                regions=regions,flags=flags,fonts=sorted({f[3] for f in page.get_fonts()}),size_pt=list(page.rect)))
    save(dest/'render.json',report)
    need(not any(x['text_not_found'] for x in report['pages']),'missing or outlined text: inspect render.json and PNGs')
    need(not any(x['flags'] for x in report['pages']),'review flags in render.json')
    print('Export text checked. Open every preview to check visibility and layout.')
if __name__=='__main__':run(*map(Path,sys.argv[1:]))

