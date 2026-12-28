CREATE TABLE IF NOT EXISTS vendors(id TEXT PRIMARY KEY,name TEXT UNIQUE, status TEXT);
CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY,name TEXT UNIQUE,unit TEXT);
CREATE TABLE IF NOT EXISTS vendor_skus(vendor TEXT REFERENCES vendors,sku TEXT,product TEXT REFERENCES products,PRIMARY KEY(vendor,sku));
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,vendor TEXT REFERENCES vendors,status TEXT,currency TEXT,limit_paise INTEGER,tax TEXT,charges TEXT);
CREATE TABLE IF NOT EXISTS po_lines(po TEXT REFERENCES orders,id TEXT,product TEXT REFERENCES products,ordered INTEGER,price TEXT,PRIMARY KEY(po,id));
CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,po TEXT REFERENCES orders,posted_on TEXT,status TEXT,UNIQUE(id,po));
CREATE TABLE IF NOT EXISTS receipt_lines(receipt TEXT,id TEXT,po TEXT,line TEXT,qty INTEGER CHECK(qty!=0),PRIMARY KEY(receipt,id),
 FOREIGN KEY(receipt,po) REFERENCES receipts(id,po),FOREIGN KEY(po,line) REFERENCES po_lines(po,id));
CREATE TABLE IF NOT EXISTS policies(id TEXT,version TEXT,description TEXT,PRIMARY KEY(id,version));
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,at TEXT,sha TEXT,original BLOB,parent INTEGER REFERENCES runs,result TEXT);
CREATE TABLE IF NOT EXISTS events(run INTEGER REFERENCES runs,seq INTEGER,at TEXT,stage TEXT,state TEXT,policy TEXT,version TEXT,evidence TEXT,PRIMARY KEY(run,seq),FOREIGN KEY(policy,version) REFERENCES policies(id,version));
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY,vendor TEXT REFERENCES vendors,number TEXT,po TEXT REFERENCES orders,issued TEXT,details TEXT,first_run INTEGER REFERENCES runs,UNIQUE(vendor,number));
CREATE TABLE IF NOT EXISTS invoice_lines(invoice INTEGER REFERENCES invoices,id INTEGER,product TEXT REFERENCES products,qty INTEGER,price TEXT,po_line TEXT,PRIMARY KEY(invoice,id));
CREATE TABLE IF NOT EXISTS allocations(id INTEGER PRIMARY KEY,invoice INTEGER,invoice_line INTEGER,po TEXT,line TEXT,qty INTEGER CHECK(qty>0),paise INTEGER CHECK(paise>0),run INTEGER REFERENCES runs,state TEXT,
 FOREIGN KEY(invoice,invoice_line) REFERENCES invoice_lines(invoice,id),FOREIGN KEY(po,line) REFERENCES po_lines(po,id),UNIQUE(run,invoice,invoice_line));
CREATE INDEX IF NOT EXISTS posted ON allocations(po,line,state);
