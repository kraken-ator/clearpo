"""Cross-check OCR on single-page, three- and four-column invoices. No PO data is used."""
import re
from extraction import render
from structured_table import read, HEAD


def grid(image,scale,mode,positions=False):
    import tesserocr as t
    from extraction import ROOT
    from ApproachB.layout import spatial
    words=[]
    with t.PyTessBaseAPI(path=str(ROOT/'tessdata'),lang='eng',psm=mode) as api:
        api.SetImage(image)
        api.Recognize()
        it=api.GetIterator()
        if not it:
            return []
        for obj in t.iterate_level(it,t.RIL.WORD):
            word=obj.GetUTF8Text(t.RIL.WORD)
            if not word or not word.strip():
                continue
            x,y,r,b=obj.BoundingBox(t.RIL.WORD)
            words.append((x/scale,(y+b)/(2*scale),(word,r/scale,int(obj.Confidence(t.RIL.WORD)))))
    result=[]
    for row in spatial(words,6):
        last=-100
        cells=[]
        for x,y,(word,right,confidence) in row:
            if x-last<11 and cells:
                cells[-1][0]+=' '+word
                cells[-1][1]=min(cells[-1][1],confidence)
            else:
                cells.append([word,confidence,x,y] if positions else [word,confidence])
            last=right
        result.append(cells)
    return result


def normalized(rows):
    if not rows:
        return []
    if rows[-1][0][0]=='SYNTHETIC DOCUMENT / NO PAYMENT DUE' and len(rows[-1])==2 and re.fullmatch('[0-9/]{1,4}',rows[-1][1][0]):
        rows=rows[:-1]
    for row in rows:
        for value,confidence in row:
            if confidence<85 and not value.startswith('Ship to: '):
                return []
    return [[s for s,_ in row] for row in rows]


def combine(sparse,block):
    # Sparse OCR separates headings but can miss isolated digits. Require a
    # printed quantity in block OCR and agreement on every other cell.
    heads=[i for i,row in enumerate(sparse) if len(row)==4 and
           {HEAD.get(c.lower()) for c in row}=={'q','price','item','amount'}]
    if len(heads)!=1 or not block:
        return
    i=heads[0]
    if len(block)==len(sparse)-1:
        block=block[:i]+[sparse[i]]+block[i:]
    if len(block)!=len(sparse) or block[i]!=sparse[i]:
        return
    q=[HEAD[c.lower()] for c in sparse[i]].index('q')
    for j,(a,b) in enumerate(zip(sparse,block)):
        if a!=b and not (j>i and len(b)==4 and a==b[:q]+b[q+1:]):
            return
    labels={'Invoice':'Invoice number','Date':'Invoice date','PO':'Purchase order'}
    cells=[]
    for row in block:
        for text in row:
            key,sep,value=text.partition(': ')
            cells.append(labels.get(key,key)+sep+value if sep else text)
    return read(cells)


THREE_HEADER=re.compile(r'(?:Description|Item|Product) (?:Qty|Quantity) (?:Rate|Unit price|Price)(?: INR)?',re.I)


def three_columns(raw,page):
    """Compare the full first reading to a second, spatially segmented reading."""
    import tesserocr as t
    first=page['lines']
    if not first or any(line.get('confidence',0)<85 for line in first):
        return
    texts=[line['text'] for line in first]
    heads=[i for i,x in enumerate(texts) if THREE_HEADER.fullmatch(x)]
    if len(heads)!=1:
        return
    image=render(raw,0,4)
    if page.get('rotation'):
        image=image.rotate(page['rotation'],expand=True)
    cells=grid(image,4,t.PSM.SINGLE_BLOCK)
    if any(conf<85 for row in cells for _,conf in row):
        return
    rows=[[x for x,_ in row] for row in cells]
    if [' '.join(row) for row in rows]!=texts:
        return
    i=heads[0]
    if len(rows[i])!=3 or rows[i][1].lower() not in ('qty','quantity'):
        return
    start=i+1
    from extraction import MONEY
    while start<len(rows) and len(rows[start])==3:
        item,q,price=rows[start]
        if not item or not re.fullmatch('[1-9][0-9]{0,7}',q) or not re.fullmatch(MONEY,price):
            return
        start+=1
    if start==i+1 or start==len(rows) or any(len(row)>2 for row in rows[start:]):
        return
    page['ocr_layout']='three-column'
    return texts


def consensus(raw,page):
    import tesserocr as t
    if any(THREE_HEADER.fullmatch(line["text"]) for line in page["lines"]):
        return three_columns(raw,page)
    results=[]
    for scale in (3,2):
        image=render(raw,0,scale)
        if page.get('rotation'):
            image=image.rotate(page['rotation'],expand=True)
        sparse=normalized(grid(image,scale,t.PSM.SPARSE_TEXT))
        if not any(len(row)==4 and all(k.lower() in HEAD for k in row) for row in sparse):
            return
        seq=combine(sparse,normalized(grid(image,scale,t.PSM.SINGLE_BLOCK)))
        if not seq:
            return
        results.append(seq)
    if results[0]==results[1]:
        return results[0]
