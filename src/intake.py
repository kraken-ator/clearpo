"""Local, conservative document screening before invoice field parsing."""
import re
from extraction import LocalReader

def classify(pages):
    if not pages:
        return 'unreadable'
    for page in pages:
        text='\n'.join(line['text'] for line in page['lines']).lower()
        if len(re.sub(r'\W','',text))<8:
            return 'unreadable'
        resume=sum(bool(re.search(pattern,text)) for pattern in (
            r'\b(?:résumé|resume|curriculum vitae)\b',r'\beduca\s*tion\b',
            r'\b(?:work |professional )?experience\b',r'\b(?:technical )?skills\b',
            r'\bprojects\b',r'\blinkedin\b',r'\bgithub\b'))
        if resume>=3 or (resume>=2 and re.search(r'\b(?:résumé|resume|curriculum vitae)\b',text)):
            return 'unrelated'
        title=re.search(r'(?im)^\s*(?:tax |commercial |sales |vat |gst )?(invoice|purchase order|goods receipt(?: note)?|delivery (?:note|receipt|challan)|packing slip|quotation|bank statement|credit note|pro forma invoice)\s*$',text)
        if title and title[1]!='invoice':
            return {'purchase order':'order','goods receipt':'receipt','goods receipt note':'receipt','delivery note':'receipt','delivery receipt':'receipt','delivery challan':'receipt','packing slip':'receipt'}.get(title[1],'unrelated')
    text='\n'.join(line['text'] for p in pages for line in p['lines']).lower()
    signals=sum(bool(re.search(p,text)) for p in (
        r'\b(?:supplier|vendor|bill to|sold to|gstin)\b',
        r'\b(?:total|amount due|payable|balance due|subtotal)\b',
        r'\b(?:qty|quantity|unit price|rate|line item)\b',
        r'\b(?:tax|gst|vat|igst|cgst)\b'))
    if re.search(r'\binvoice\b',text) and signals>=1:
        return 'invoice'
    if signals>=3:
        return 'invoice'
    if re.search(r'(?m)^\s*purchase order\b',text):
        return 'order'
    if re.search(r'(?m)^\s*(goods receipt|delivery note|grn)\b',text):
        return 'receipt'
    return 'uncertain'

class ScreenedReader:
    def __init__(self,data):
        try:
            self.pages=LocalReader().read(data)
            self.kind=classify(self.pages)
            # Orientation only changes the reading direction. Evidence gates still apply.
            if (self.kind == 'uncertain' and len(self.pages)==1
                    and self.pages[0]['kind']=='scan' and not self.pages[0].get('error')):
                from extraction import render, ocr
                image=render(data,0)
                for angle in (270,90,180):
                    lines=[dict(method="ocr",**line) for line in ocr(image.rotate(angle,expand=True))]
                    candidate=dict(self.pages[0],lines=lines,rotation=angle)
                    if classify([candidate])=='invoice':
                        self.pages=[candidate]
                        self.kind='invoice'
                        break
            if self.kind in ('uncertain','unreadable') and len(self.pages)==1 and self.pages[0]['kind']=='scan':
                self.recover(data)
                self.kind=classify(self.pages)
        except Exception:
            self.kind='unreadable'
    def recover(self,raw):
        from scan_recovery import recover
        page=self.pages[0]
        if not page.get("error") and not page.get("recovery"):
            try:
                recover(raw,page,classify)
            except Exception:
                page['recovery_unavailable']=True

    def read(self,raw):
        if getattr(self,'prepared',False):
            return self.pages
        self.prepared=True
        if (self.kind=='invoice' and len(self.pages)==1 and self.pages[0]['kind']=='scan'
                and not any(self.pages[0].get(k) for k in ('annotated','error','ocr_consensus','recovery'))
                and not getattr(self,'azure',None)):
            page=self.pages[0]
            try:
                from scan_table import consensus
                seq=consensus(raw,page)
            except Exception:
                page['consensus_unavailable']=True
                seq=None
            if seq:
                page['original_lines']=page['lines']
                page['lines']=[dict(text=s,method='ocr',layout=page.get('ocr_layout','four-column')) for s in seq]
                page['ocr_consensus']=True
        if self.kind=='invoice' and len(self.pages)==1 and self.pages[0]['kind']=='scan' and not self.pages[0].get('ocr_consensus'):
            self.recover(raw)
        return self.pages

def clean(result):
    if isinstance(result,list):
        return [clean(x) for x in result]
    if isinstance(result,dict):
        return {k:clean(v) for k,v in result.items()}
    if isinstance(result,str) and result.startswith('Unparsed line:'):
        return 'Some text could not be mapped. Check the source invoice.'
    return result
