"""Yalnız resmî siteden açılmış kararlar için yerel tam metin dizini."""
import json
import os
import re
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path

@contextmanager
def baglanti():
    root = Path(os.environ.get("CONSENSUS_ICTIHAT_DIZIN", Path.home()/".cache"/"consensus-ictihat"/"arama"))
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/"kararlar.sqlite",timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS karar (no INTEGER PRIMARY KEY, kaynak TEXT, kid TEXT, bilgi TEXT, UNIQUE(kaynak,kid))")
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pasaj USING fts5(metin, karar_no UNINDEXED)")
        yield db

def ekle(kaynak,k,metin):
    with baglanti() as db:
        row=db.execute("INSERT INTO karar(kaynak,kid,bilgi) VALUES(?,?,?) ON CONFLICT DO NOTHING RETURNING no",
                       (kaynak,k['id'],json.dumps(k,ensure_ascii=False))).fetchone()
        if row:
            parcalar=[p for p in metin.splitlines() if len(p.strip())>30]
            db.executemany("INSERT INTO pasaj VALUES(?,?)",((p,row[0]) for p in parcalar))

def ara(kaynak,kavram,limit=12):
    terms=[w[:6] for k in kavram for w in re.findall(r'[^\W\d_]{3,}',k)]
    if not terms:
        return []
    expr=" OR ".join('"'+w+'"*' for w in dict.fromkeys(terms))
    with baglanti() as db:
        rows=db.execute("SELECT k.bilgi FROM pasaj p JOIN karar k ON k.no=p.karar_no WHERE pasaj MATCH ? AND k.kaynak=? ORDER BY rank LIMIT 160",(expr,kaynak))
        out={}
        for (s,) in rows:
            k=json.loads(s)
            out.setdefault(k['id'],k)
            if len(out)>=limit:break
        return list(out.values())
