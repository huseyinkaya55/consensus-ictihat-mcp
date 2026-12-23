import sys,csv,json,collections,unicodedata
from pathlib import Path
f=Path(sys.argv[1])
def norm(v):
 return ' '.join(unicodedata.normalize('NFC',str(v if v is not None else '')).replace('İ','i').replace('I','ı').lower().split())
if f.suffix.lower()=='.xlsx':
 import openpyxl
 wb=openpyxl.load_workbook(f,read_only=True,keep_links=False,data_only=False)
 if len(wb.sheetnames)>1 and len(sys.argv)<3:raise ValueError('Sayfa adı gerekli')
 ws=wb[sys.argv[2]] if len(sys.argv)>2 else wb.active
 data=ws.iter_rows(values_only=True)
elif f.suffix.lower()=='.csv':
 fp=f.open(encoding='utf-8-sig',newline='')
 line=fp.readline();fp.seek(0)
 data=csv.reader(fp,delimiter=max(',;\t',key=line.count))
else:raise ValueError('CSV veya XLSX gerekli')
h=list(map(norm,next(data)))
fields=['kod','görev','durum','sorumlu','kanıt']
if any(h.count(k)!=1 for k in fields):raise ValueError('Tekil başlıklar gerekli — '+', '.join(fields))
idx=[h.index(k) for k in fields];seen={};issues=[];counts=collections.Counter()
filled_closed = []
empty_closed = []
for n,row in enumerate(data,2):
 vals=[norm(row[i]) if i<len(row) else '' for i in idx]
 if not any(vals):continue
 k,g,s,r,b=vals
 a=[v+' eksik' for v,w in zip(fields[:4],vals[:4]) if not w]
 if any(v.startswith('=') for v in vals):a.append('formül incele')
 if k in seen:a.append('aynı kod satır '+str(seen[k]))
 elif k:seen[k]=n
 status='kapalı' if s in ['tamamlandı','bitti','kapalı','true','evet','✓'] else 'açık' if s in ['açık','bekliyor','devam ediyor','false','hayır','yapılacak'] else 'belirsiz'
 counts[status]+=1
 if status=='kapalı':
  if b:
   filled_closed.append(n)
  else:
   empty_closed.append(n)
   a.append('kanıt eksik')
 if status=='belirsiz' and s:a.append('durum doğrula')
 if a:issues.append([n,a])
# Bu araç yalnızca tabloyu okur. Kanıt hücresinin içeriğini takip etmez.
closure = {
 'kapali_isaretli': counts['kapalı'],
 'kanit_alani_dolu': len(filled_closed),
 'kanit_alani_bos': len(empty_closed),
 'inceleme_bekleyen_dolu_satirlar': filled_closed,
 'kanit_eksik_satirlar': empty_closed,
 'betigin_dogruladigi_kapanis': 0,
 'aciklama': 'Dayanak belgeleri incelenmedi. Dolu kanıt alanı kapanışı doğrulamaz.'
}
print(json.dumps(dict(satirlar=counts,sorunlar=issues,kapanis=closure),ensure_ascii=False))
