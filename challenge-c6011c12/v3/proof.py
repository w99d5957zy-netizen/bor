"""Independent source checklist, raster proof and non-linear SVG slot edits."""
from pathlib import Path
import io,sys,tempfile,copy
from collections import Counter
from PIL import Image,ImageChops,ImageColor
from series import E,need,read,put,digest,render,master,safe,verify

def inside(base,name):
    p=(base/name).resolve()
    need(p.is_relative_to(base.resolve()) and p.is_file(),'file outside package or absent '+name)
    return p

def picture(data):
    with Image.open(io.BytesIO(data)) as im:
        need(im.width*im.height<=40000000,'oversize preview')
        return im.convert('RGBA')

def delta(a,b):
    need(a.size==b.size,'canvas changed')
    return ImageChops.difference(a,b).getbbox(alpha_only=False)

def raster(svg):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'page.svg'
        p.write_bytes(svg)
        dest=p.with_suffix('.png')
        engine=render(p,dest)
        return picture(dest.read_bytes()),engine

def audit(folder,truth):
    verify(folder)
    reg=read(folder/'registry.json')
    need(reg['case_id']==truth['case_id'] and reg['profile']['style']==truth['style'],'case/style changed')
    need(set(reg['index'])==set(truth['pages']),'figure coverage')
    counts={}
    for k,v in reg['index'].items():
        f=v['plan']
        gold=truth['pages'][k]
        need(gold['source'].strip() and all(f[t]==gold[t] for t in ['direction','canvas','edges']),'source layout '+k)
        actual=[[m[x] for x in ['id','role','asset','label']] for m in v['mapping']]
        need(actual==gold['rows'],'source stage/label '+k)
        counts[k]=dict(Counter(item['asset'] for r in v['mapping'] for item in [r]+r.get('extras',[])))
        extras={r['id']:[[z['role'],z['asset']] for z in r['extras']] for r in v['mapping'] if r.get('extras')}
        need(extras==gold.get('extras',{}),'stage object order '+k)
        if extras or 'counts' in gold:
            need(f['counts']==gold['counts'],'source asset counts '+k)
            for items in extras.values():
                for role,key in items:
                    need(reg['profile']['roles'][role]['sha256']==truth['masters'][key],'wrong extra master')

        for row in v['mapping']:
            need(row['sha256']==truth['masters'][row['asset']],'unapproved master')
        data=(folder/(k+'.svg')).read_bytes()
        pic,engine=raster(data)
        need('png' in v and not delta(pic,picture((folder/(k+'.png')).read_bytes())),'preview mismatch '+k)
        root=E.fromstring(data)
        seen=set()
        W,H=pic.size
        for el in list(root)[1:]:
            key=el.get('id')
            need(key and key not in seen,'duplicate layer')
            seen.add(key)
            for part in (list(el) if key.startswith('node-') else [el]):
                parent=el if part is not el else root
                index=list(parent).index(part)
                parent.remove(part)
                masked,_=raster(E.tostring(root,encoding='utf-8'))
                parent.insert(index,part)
                box=delta(pic,masked)
                need(box and box[0]>0 and box[1]>0 and box[2]<W and box[3]<H,'invisible or clipped '+key)
                if key.startswith('node-'):
                    j=[r[0] for r in actual].index(key[5:])
                    x,y=v['mapping'][j]['center']
                    dx,dy=(W/len(actual),H) if f['direction'] in ('LR','RL') else (W,H/len(actual))
                    need(x-dx/2<box[0] and box[2]<x+dx/2 and y-dy/2<box[1] and box[3]<y+dy/2,'cell overflow '+key)
    print('SOURCE AND PIXEL MATCH',counts)

def slots(spec,out):
    cfg=read(spec)
    base=spec.parent
    need(cfg['case_id'] and cfg['style'] and cfg['pages'] and cfg['masters'],'empty config')
    lib={}
    for key,v in cfg['masters'].items():
        data=inside(base,v['file']).read_bytes()
        need(v['source'].strip() and digest(data)==v['sha256'],'master drift '+key)
        lib[safe(key)]=data
    out.mkdir(parents=True,exist_ok=False)
    report={}
    for name,f in cfg['pages'].items():
        safe(name)
        need(name.lower() not in [n.lower() for n in report],'filename collision')
        data=inside(base,f['file']).read_bytes()
        need(digest(data)==f['sha256'] and b'<!' not in data,'source changed or declarations')
        root=E.fromstring(data)
        ns='{http://www.w3.org/2000/svg}'
        need(root.tag==ns+'svg','use namespaced SVG')
        ids={}
        for el in root.iter():
            need(el.tag in {ns+t for t in 'svg g path circle ellipse rect polygon polyline line text tspan title desc'.split()},'flatten unsupported layer')
            need(all(not a.lower().startswith('on') and a not in ('style','class') and 'url(' not in b.lower() and not a.endswith('href') for a,b in el.attrib.items()),'external or styled content')
            if 'id' in el.attrib:
                key=el.get('id')
                need(key not in ids,'duplicate id')
                ids[key]=el
        pic,engine=raster(data)
        W,H=pic.size
        need(list(map(float,root.get('viewBox').replace(',',' ').split()))==[0,0,W,H],'pixel coordinates required')
        before=pic.copy()
        boxes=[]
        need(f['slots'] and dict(Counter(x['asset'] for x in f['slots'].values()))==f['counts'],'inventory')
        for key,r in f['slots'].items():
            el=ids[key]
            need(el in list(root) and el.tag==ns+'g' and set(el.attrib)=={'id'},'use plain root group '+key)
            need(not any(t.tag in [ns+'text',ns+'tspan'] for t in el.iter()),'protected label inside slot')
            x,y,w,h=r['box']
            need(all(type(i)==int for i in (x,y,w,h)) and 0<=x<x+w<=W and 0<=y<y+h<=H,'bounds')
            box=(x,y,x+w,y+h)
            need(all(a>=x+w or b>=y+h or c<=x or d<=y for a,b,c,d in boxes),'slot overlap')
            boxes.append(box)
            asset=r['asset']
            need(cfg['roles'][r['role']]==asset and r['evidence'].strip(),'role mismatch')
            el.clear()
            el.set('id',key)
            blank,_=raster(E.tostring(root,encoding='utf-8'))
            master(lib[asset],el,x+w/2,y+h/2,w,h)
            for child in list(el.iter())[1:]:child.tag=ns+child.tag
            svg=E.tostring(root,encoding='utf-8')
            after,_=raster(svg)
            for im in (before,after):
                diff=delta(im,blank)
                if im is after:need(diff,'invisible placement '+key)
                if diff:need(x<=diff[0] and y<=diff[1] and diff[2]<=x+w and diff[3]<=y+h,'outside slot '+key)
            before=after
        mask=after.copy()
        for box in boxes:mask.paste(pic.crop(box),box)
        need(not delta(pic,mask),'protected pixels changed')
        (out/(name+'.svg')).write_bytes(svg)
        png=out/(name+'.png')
        after.save(png)
        need(not delta(after,picture(png.read_bytes())),'export drift')
        report[name]=dict(svg=digest(svg),png=digest(png.read_bytes()),engine=engine,protected_changes=0,counts=f['counts'])
    put(out/'proof.json',dict(plan=cfg,results=report,config_sha256=digest(spec.read_bytes())))
    print('SLOTS VERIFIED',list(report))

if __name__=='__main__':
    mode,p,q=sys.argv[1:]
    if mode=='audit':audit(Path(p),read(Path(q)))
    elif mode=='slots':slots(Path(p),Path(q))
    else:raise SystemExit('audit BUILD TRUTH | slots SPEC NEW_DIR')
