import re,sys,json,zipfile,xml.etree.ElementTree as ET
w='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
out=[]
with zipfile.ZipFile(sys.argv[1]) as z:
 for f in z.infolist():
  if not re.fullmatch(r'word/(document|header\d+|footer\d+|footnotes|endnotes)\.xml',f.filename):continue
  if f.file_size>40000000:raise ValueError('XML inceleme sınırını aşıyor')
  root=ET.fromstring(z.read(f))
  table={p for t in root.iter(w+'tbl') for p in t.iter(w+'p')}
  for n,p in enumerate(root.iter(w+'p'),1):
   s=''.join((e.text or '') if e.tag==w+'t' else '\t' if e.tag==w+'tab' else '\n' if e.tag in (w+'br',w+'cr') else '' for e in p.iter())
   tags=[k for k in ('fldChar','instrText','del','ins','drawing','hyperlink','fldSimple') if p.find('.//'+w+k)!=None]
   if p in table:tags.append('tablo')
   normal=[m.start()+1 for m in re.finditer(' {2,}',s)]
   if normal or '\t' in s or '\xa0' in s:
    out.append(dict(parca=f.filename,paragraf=n,bosluk_konumu=normal,sekme=s.count('\t'),ayrilmaz=s.count('\xa0'),koru=tags))
print(json.dumps(out,ensure_ascii=False))
