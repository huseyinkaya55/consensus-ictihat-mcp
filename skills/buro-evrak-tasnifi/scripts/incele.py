import sys,json,hashlib,collections,os,stat
from pathlib import Path
groups={"Dilekçe ve belge":"udf doc docx odt rtf","Belge ve tarama":"pdf tif tiff","Görsel":"png jpg jpeg heic","Hesap ve tablo":"csv xls xlsx ods","Ses ve video":"m4a wav mp3 mp4 mov","Arşiv":"zip rar 7z","Kurulum ve komut":"pkg exe msi bat sh dmg"}
root=Path(sys.argv[1])
if root.is_symlink() or not root.is_dir():sys.exit("Doğrudan klasör seçin")
sizes=collections.defaultdict(list)
out=[]
for p in sorted(root.iterdir()):
 if p.name.startswith("."):continue
 try:
  s=p.lstat()
  if not stat.S_ISREG(s.st_mode):continue
  ext=p.suffix.lower()[1:]
  item={"dosya":p.name,"tür":next((k for k,v in groups.items() if ext in v.split()),"İnceleme"),"bayt":s.st_size}
  out.append(item)
  if s.st_size:sizes[s.st_size].append((p,item,s))
  else:item["uyarı"]="Boş dosya"
 except OSError:out.append({"dosya":p.name,"uyarı":"Okunamadı"})
matches=collections.defaultdict(list)
for seq in sizes.values():
 if len(seq)<2:continue
 for p,item,s in seq:
  try:
   h=hashlib.sha256()
   with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),"rb") as f:
    for part in iter(lambda:f.read(1048576),b""):h.update(part)
    z=os.fstat(f.fileno())
   if (s.st_ino,s.st_size,s.st_mtime_ns)!=(z.st_ino,z.st_size,z.st_mtime_ns):raise OSError
   matches[h.hexdigest()].append(item)
  except OSError:item["uyarı"]="Karşılaştırılamadı"
for n,seq in enumerate((x for x in matches.values() if len(x)>1),1):
 for item in seq:item["eş grup"]=n
print(json.dumps(out,ensure_ascii=False))
