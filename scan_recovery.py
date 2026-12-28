"""Second pass for difficult, image-only invoices. Never grants approval."""
import re
import numpy as np
from PIL import Image, ImageFilter, ImageOps, ImageChops
from extraction import LABELS, render, ocr

def straighten(image):
    """Estimate small skew from text-line peaks in a downsampled image."""
    preview=image.copy()
    preview.thumbnail((870,1100))
    a=np.asarray(preview,dtype=np.float32)
    mask=Image.fromarray(((a<min(208,float(a.mean()-a.std())))*255).astype('uint8'))
    def score(angle):
        b=np.asarray(mask.rotate(angle))>0
        return sum(np.square(np.diff(b.sum(axis=k).astype(float))).sum() for k in (0,1))
    angle=max(range(-6,7), key=score)
    angle=max([angle+v/4 for v in (-2,-1,0,1,2)],key=score)
    if abs(angle)<.25 or score(angle)<score(0)*1.14:
        return image,0
    return image.rotate(angle,expand=True,fillcolor=255,resample=Image.Resampling.BICUBIC),angle

def clean(image):
    """Remove slow changes in lighting, boost faded text and suppress speckles."""
    im=image.convert('L')
    im.thumbnail((3200,3200))
    tiny=im.resize((max(1,im.width//14),max(1,im.height//14)))
    background=tiny.filter(ImageFilter.MaxFilter(5)).resize(im.size,Image.Resampling.BILINEAR)
    ink=ImageChops.subtract(background,im)
    sample=np.asarray(ink.resize((480,640)))
    peak=max(45,float(np.percentile(sample,99.8)))
    floor=min(30,max(6,float(np.percentile(sample,80))*1.6))
    boosted=ink.point([255-int(255*max(0,min(1,(v-floor)/(peak-floor)))) for v in range(256)])
    if peak<140:
        boosted=boosted.filter(ImageFilter.MedianFilter(3))
    return straighten(boosted.filter(ImageFilter.UnsharpMask(radius=1.2,percent=80,threshold=5)))

def quality(lines):
    text=' '.join(x['text'] for x in lines)
    return len(set(re.findall(r'\b(invoice|currency|amount|tax|quantity|qty|rate|total|price|vendor|supplier|date|po|bill|gst|charges|issued|order|payable)\b',text.lower())))

def recover(raw,page,classify):
    """Do not replace a known non-invoice or promote enhanced text to consensus."""
    from scan_table import grid
    import tesserocr as t
    from structured_table import LABEL, UNCERTAIN
    im=render(raw,0,3)
    if page.get('rotation'):
        im=im.rotate(page['rotation'],expand=True)
    image,angle=clean(im)
    lines=[dict(method='ocr',**line) for line in ocr(image)]
    if classify([dict(page,lines=lines)])=='uncertain' and image.width>image.height:
        for turn in (270,90):
            rotated=image.rotate(turn,expand=True)
            alt=[dict(method='ocr',**line) for line in ocr(rotated)]
            if classify([dict(page,lines=alt)])=='invoice':
                image,lines=rotated,alt
                page['recovery_rotation']=turn
                break
    cells=grid(image,3,t.PSM.SPARSE_TEXT,positions=True)
    labels={**{k.casefold():v for k,v in LABELS.items()},**LABEL}
    # Positions separate neighboring key/value pairs, even on a common baseline.
    pairs={}
    for idx,row in enumerate(cells):
        for word,confidence,x,y in row:
            label,sep,value=word.partition(':')
            key=labels.get(label.strip().casefold())
            if key not in UNCERTAIN and key not in ('Invoice','Vendor','Date','PO','Buyer','Currency','Bill to'):
                continue
            if not sep and idx+1<len(cells):
                nearby=[v for v in cells[idx+1] if abs(v[2]-x)<14 and 0<v[3]-y<=30]
                if len(nearby)!=1:
                    continue
                value,lower=nearby[0][:2]
                confidence=min(confidence,lower)
            value=value.removeprefix(' ')
            if not value or confidence<65 or ':' in value or len(value)>100:
                continue
            if key in ('Invoice','PO') and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./-]*',value):
                continue
            if key=='Currency' and not re.fullmatch('[A-Z]{3}',value):
                continue
            if key=='Date' and not re.fullmatch(r'\d{4}-\d\d-\d\d',value):
                continue
            pairs.setdefault('Buyer' if key=='Bill to' else key,set()).add(value)
    suggested={k:next(iter(v)) for k,v in pairs.items() if len(v)==1}
    references={k:suggested.pop(k) for k in sorted(UNCERTAIN) if k in suggested}
    # Store suggestions separately so conflicting or missing identifiers require a reviewer.
    page['recovery']={'angle':angle,'suggestions':suggested,'references':references}
    if classify([dict(page,lines=lines)])=='invoice' and quality(lines)>quality(page['lines']):
        page['original_lines']=page['lines']
        page['lines']=lines
    if classify([page])=='uncertain' and quality(lines)>=2 and len(suggested)>=2:
        # Keep the original classification unless the spatial pass sees an invoice title.
        if any(re.fullmatch(r'(?i)(commercial |tax )?invoice',s) for row in cells for s,c,_,_ in row if c>=80):
            page['lines']=[dict(text=s,method='ocr',confidence=c) for row in cells for s,c,_,_ in row]
    if classify([page])!='invoice':
        return
    result=[]
    adjacent='|'.join(re.escape(k) for k in sorted(labels,key=len,reverse=True))
    for line in page['lines']:
        text=line['text']
        # Never silently discard a neighboring value. Both become reviewable lines.
        pieces=re.split(r'\s+(?=(?:'+adjacent+r'):\s)',text,flags=re.I)
        if len(pieces)>1 and ':' in pieces[0]:
            result.extend(dict(line,text=s,layout='split') for s in pieces)
        else:
            result.append(line)
    page['lines']=result
