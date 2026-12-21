"""Local G2 ledger. Only insert simulated checks, never send media or access accounts."""
import argparse,contextlib,datetime as dt,json,sqlite3,tempfile,time,uuid
from pathlib import Path
from . import offline_draft as d
from .offline_draft import require,Halt
DDL="""
CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY,topic TEXT NOT NULL,parent TEXT,source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS heads(topic TEXT PRIMARY KEY,version TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(op TEXT PRIMARY KEY,version TEXT UNIQUE,status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS effects(op TEXT PRIMARY KEY,payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT,op TEXT,event TEXT,detail TEXT);
CREATE TABLE IF NOT EXISTS restrictions(version TEXT PRIMARY KEY,state TEXT,expires TEXT);
"""
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def operation(ident):return d.key(['G2','offline-check',ident])
def payload(doc):
    return dict(format='simulated-local-check-v1',operation=operation(doc['id']),input=doc['id'],
            source=doc['source']['files'][doc['topic']+'/report.json'],realPlatform=False,simulated=True,
            submission=False,platformReceipt=None,externalUse='blocked',rights='blocked',
            authorization='not-granted',human='pending',feeFen=0)
def documents(doc,assets):
    return {'draft.json':d.dump(doc),'blockers.json':d.dump(doc['gates']),
            'copy.txt':(doc['title']+'\n\n'+doc['description']+'\n').encode('utf8'),**assets}

class Ledger:
    def __init__(self,root=d.ROOT,source=d.G1):
        self.root=Path(root)
        self.source=Path(source)
        self.snap=self.root/'snapshots'
        self.snap.mkdir(parents=True,exist_ok=True)
        self.db=self.root/'offline.sqlite'
        with contextlib.closing(sqlite3.connect(self.db,timeout=20)) as con:con.executescript(DDL)
    @contextlib.contextmanager
    def transaction(self):
        with contextlib.closing(sqlite3.connect(self.db,timeout=20)) as db:
            db.row_factory=sqlite3.Row
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
    def event(self,db,op,event,detail=''):
        db.execute('INSERT INTO history(at,op,event,detail) VALUES(?,?,?,?)',(now(),op,event,detail))
    def head(self,topic):
        with self.transaction() as db:
            row=db.execute('SELECT version FROM heads WHERE topic=?',(topic,)).fetchone()
            return row[0] if row else None
    def register(self,topic,title=None,parent=None):
        doc,assets=d.draft(topic,self.source,title)
        ident=doc['id'];dest=self.snap/ident
        with self.transaction() as db:
            head=db.execute('SELECT version FROM heads WHERE topic=?',(topic,)).fetchone()
            before=head[0] if head else None
            if before==ident:
                self._check(db,ident)
                return ident
            require(parent==before,'底稿已改变，不能用旧版本覆盖当前草稿')
            require(not db.execute('SELECT 1 FROM versions WHERE id=?',(ident,)).fetchone(),'已退役版本，不能隐式回退')
            if not dest.exists():
                with tempfile.TemporaryDirectory(dir=self.snap) as work:
                    stage=Path(work)/'draft';stage.mkdir()
                    for name,raw in documents(doc,assets).items():(stage/name).write_bytes(raw)
                    stage.rename(dest)
            db.execute('INSERT INTO versions VALUES(?,?,?,?)',(ident,topic,before,d.key(doc['source'])))
            db.execute('INSERT OR REPLACE INTO heads VALUES(?,?)',(topic,ident))
            self._check(db,ident)
            self.event(db,operation(ident),'registered',before or '')
        return ident
    def _check(self,db,ident):
        row=db.execute('SELECT v.topic,v.source,h.version FROM versions v JOIN heads h ON h.topic=v.topic WHERE v.id=?',(ident,)).fetchone()
        require(row is not None and row['version']==ident,'错版或草稿已被替换')
        folder=self.snap/ident
        require(folder.resolve().is_relative_to(self.snap.resolve()) and folder.is_dir(),'缺失本机草稿')
        path=folder/'draft.json'
        require(path.is_file() and path.resolve().parent==folder.resolve(),'缺失草稿清单')
        record=json.loads(path.read_bytes())
        require(isinstance(record,dict) and isinstance(record.get('title'),str),'无效草稿')
        expected,assets=d.draft(row['topic'],self.source,record['title'])
        require(d.key(expected['source'])==row['source'] and expected['id']==ident and record==expected,'草稿、视频或证据指纹错版')
        files=documents(expected,assets)
        require({p.name for p in folder.iterdir()}==set(files),'草稿附件缺失或有额外文件')
        for name,raw in files.items():
            d.pinned(folder,name,d.sha(raw),'G2 草稿文件')
        rule=db.execute('SELECT * FROM restrictions WHERE version=?',(ident,)).fetchone()
        if rule:
            require(rule['state']=='deadline','证据撤回或状态无效')
            deadline=dt.datetime.fromisoformat(rule['expires'])
            require(deadline.tzinfo is not None and dt.datetime.now(dt.timezone.utc)<deadline,'证据已过期')
        return expected
    def inspect(self,ident):
        with self.transaction() as db:return self._check(db,ident)
    def _existing(self,db,doc):
        op=operation(doc['id'])
        row=db.execute('SELECT status FROM attempts WHERE op=? AND version=?',(op,doc['id'])).fetchone()
        saved=db.execute('SELECT payload FROM effects WHERE op=?',(op,)).fetchone()
        if saved:
            require(row and row['status']=='simulated' and saved[0]==d.encode(payload(doc)),'本机模拟记录异常')
            return json.loads(saved[0])
        require(not row or row['status']!='simulated','模拟记录缺失，需先核查')
    def simulate(self,ident,checkpoint=None):
        """One deterministic local effect, even across independent processes.
        checkpoint is test-only and receives just a stage name, no draft or connection.
        """
        op=operation(ident)
        try:
            with self.transaction() as db:
                doc=self._check(db,ident)
                result=self._existing(db,doc)
                if result:
                    self.event(db,op,'reused')
                    return result
                old=db.execute('SELECT status FROM attempts WHERE op=?',(op,)).fetchone()
                if old:
                    db.execute("UPDATE attempts SET status='reserved' WHERE op=?",(op,))
                    self.event(db,op,'resume',old[0])
                else:
                    db.execute("INSERT INTO attempts VALUES(?,?,'reserved')",(op,ident))
                    self.event(db,op,'reserved')
            if checkpoint:checkpoint('reserved')
            with self.transaction() as db:
                doc=self._check(db,ident)
                result=self._existing(db,doc)
                if result:
                    self.event(db,op,'reused')
                    return result
                result=payload(doc)
                db.execute('INSERT INTO effects VALUES(?,?)',(op,d.encode(result)))
                if checkpoint:checkpoint('uncommitted')
                self._check(db,ident)
                db.execute("UPDATE attempts SET status='simulated' WHERE op=?",(op,))
                self.event(db,op,'simulated','离线校验，无平台请求或真实回执')
            if checkpoint:checkpoint('committed')
            return result
        except (Halt,OSError,ValueError,sqlite3.Error) as exc:
            with self.transaction() as db:
                db.execute("UPDATE attempts SET status='failed' WHERE op=? AND status='reserved'",(op,))
                self.event(db,op,'blocked' if isinstance(exc,Halt) else 'failed',str(exc)[:180])
            raise
    def trace(self,ident):
        op=operation(ident)
        with self.transaction() as db:
            rows=db.execute('SELECT * FROM history WHERE op=? ORDER BY seq',(op,)).fetchall()
            effects=db.execute('SELECT count(*) FROM effects WHERE op=?',(op,)).fetchone()[0]
            return dict(version=ident,operation=op,effects=effects,events=[dict(x) for x in rows])
    def current(self,ident):
        with self.transaction() as db:
            doc=self._check(db,ident)
            result=self._existing(db,doc)
            require(result is not None,'本机演练未完成')
            return dict(draft=doc,simulation=result)
def main():
    parser=argparse.ArgumentParser(description='G2 offline only')
    parser.add_argument('--topic',choices=d.TOPICS)
    args=parser.parse_args()
    ledger=Ledger()
    for topic in ([args.topic] if args.topic else d.TOPICS):
        ident=ledger.head(topic) or ledger.register(topic)
        result=ledger.simulate(ident)
        print(topic,ident,result['format'],result['externalUse'])
if __name__=='__main__':main()

