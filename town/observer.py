"""Day-bounded projections for the local observer. No simulation decisions here."""
import json
import re

from town import projects
from town.record import NOT_IN_COMMUNITY, pack, read_town, unpack

COLLECTIONS = {
    "laws": ("law", "proposal", "result","count","vote"),
    "elections": ("election_call","election","rally","recall","vote","ruling","alliance"),
    "justice": ("theft","accusation","trial","defence","verdict","ruling","truth","vote","speech"),
    "contracts": ("pledge","trade","refusal"),
    "institutions": ("project","built","tax","royal_pay","appeal","culture","alliance"),
    "factions": ("alliance","election","rally","recall"),
    "timeline": ("birth","death","home","arrival","law","election","recall","theft","verdict","trial","pledge","project","built","fire","appeal","culture","alliance","weather","warning","illness","sudden","guests","threat","raid","peace"),
    "abroad": ("guests","guest_talk","threat","raid","peace"),
}
PRIVATE = {"notes","instructions","ties","thefts","mood","connections","items","start_items","given"}


def archive(db,town):
    # Keep enough state for historical profiles without duplicating event diaries.
    s = town.society
    community = {k:v for k,v in s.items() if k not in NOT_IN_COMMUNITY}
    community["lineage"] = town.lineage
    rows = [("",community)]
    for name,m in s.get("minds",{}).items():
        if m.get("ended",town.day) != town.day:
            continue
        rows.append((name,{k:v for k,v in m.items() if k not in ("decisions","episodes","history")}))
    db.executemany("INSERT OR REPLACE INTO portraits VALUES(?,?,?)",
        [(town.day,n,pack(data)) for n,data in rows])


def frame(db,day,name):
    row=db.execute("SELECT payload FROM portraits WHERE day=? AND name=?",(day,name)).fetchone()
    return unpack(row[0]) if row else {}


def visible(p,viewer):
    if viewer in ("*",p["name"]):
        return p
    return {k:v for k,v in p.items() if k not in PRIVATE}


SHARED="(kind='evening' AND json_type(data)='array' AND EXISTS (SELECT 1 FROM json_each(events.data) WHERE value=?))"      # an evening belongs to both

def events(record,viewer,day,*,first=0,kinds=(),query="",speaker="",limit=500,offset=0,ids=(),section="",without=""):
    clauses=["day BETWEEN ? AND ?"]
    args=[first,day]
    if viewer!="*":
        if not viewer:
            clauses.append("private=0")
        else:
            clauses.append(f"""(private=0 OR (kind NOT IN ('truth','secret','trouble','thinking') AND
                (speaker=? OR (kind='whisper' AND json_extract(data,'$')=?) OR {SHARED})))""")
            args.extend([viewer,viewer,viewer])
    if kinds:
        clauses.append("kind IN (SELECT value FROM json_each(?))")
        args.append(json.dumps(kinds))
    if section in ("justice","laws","elections"):
        # The engine stores trial votes as verdict strings and office ballots as lists of posts.
        trial = "(json_extract(data,'$')='not guilty' OR json_extract(data,'$') LIKE 'guilty,%')"
        office = "(json_type(data)='object' OR (json_type(data)='text' AND instr(json_extract(data,'$'), ': ')) OR json_extract(data,'$') IN ('remove them','keep them'))"
        ballot = {"justice":trial,"elections":office,"laws":f"NOT ({trial} OR {office})"}[section]
        clauses.append(f"(kind!='vote' OR {ballot})")
        if section=="justice":
            clauses.append("""(kind!='speech' OR (SELECT prior.kind FROM events prior
                WHERE prior.day=events.day AND prior.id<events.id AND prior.kind!='thinking' ORDER BY prior.id DESC LIMIT 1)='trial')""")
    if ids:
        clauses.append("id IN (SELECT value FROM json_each(?))")
        args.append(json.dumps(ids))
    if without:
        clauses.append("kind!=?")
        args.append(without)
    if query:
        clauses.append("(instr(lower(text),lower(?)) OR instr(lower(speaker),lower(?)))")
        args.extend([query,query])
    if speaker:
        clauses.append(f"(speaker=? OR {SHARED})")
        args.extend([speaker,speaker])
    rows=record._rows("SELECT * FROM events WHERE "+" AND ".join(clauses)+" ORDER BY id DESC LIMIT ? OFFSET ?",(*args,limit,offset))
    for r in rows:
        r["data"]=json.loads(r["data"])
    return rows


def market(record,viewer,day):
    """The latest night market up to `day`: everything between its opening and its closing, and the days of every market."""
    marks=record._rows("SELECT id,day FROM events WHERE kind='night_market' ORDER BY id")
    days=sorted({m["day"] for m in marks})
    shown=max((d for d in days if d<=day),default=None)
    if shown is None:
        return dict(day=None,days=days,rows=[],open=False)
    ids=[m["id"] for m in marks if m["day"]==shown]
    closed=len(ids)>1
    rows=[e for e in events(record,viewer,shown,first=shown,limit=-1)[::-1] if e["id"]>=ids[0] and (not closed or e["id"]<=ids[-1])]
    return dict(day=shown,days=days,rows=rows,open=not closed)


def read(record,params):
    def arg(key,default=""):
        return params.get(key,[default])[0][:160]
    def number(key,default):
        value=arg(key)
        return int(value) if re.fullmatch("[0-9]{1,9}",value) else default
    db=record.db
    db.execute("BEGIN")
    selected=record.day(number("day",None))
    if not selected:
        return None
    day=selected["day"]
    town=selected["town"]
    viewer=arg("viewer","*")
    names=[p["name"] for p in town["people"]]
    if viewer!="*" and viewer not in names:
        viewer=""
    scope=day if selected["done"] else max(0,day-1)
    community=frame(db,scope,"")
    saved_minds={}
    if not community and scope==record.finished_day():
        row=db.execute("SELECT town FROM state").fetchone()
        if row:
            state=read_town(row[0])
            saved_minds=state.get("society",{}).get("minds",{})
            community={k:v for k,v in state.get("society",{}).items() if k not in NOT_IN_COMMUNITY}
            community["lineage"]=state.get("lineage",{})
    if community:
        community["buildings"]=projects.overview(community)
    if viewer!="*":
        community["treasury"]={}
        community.pop("cases",None)
        town.pop("last_theft",None)
    section=arg("section","overview")
    focus=arg("name")
    target=town
    last_seen=day
    if section=="profile":
        person=next((p for p in town["people"] if p["name"]==focus),None)
        if not person:
            found=record._last_snapshot_of(focus,day)
            if not found:
                return None
            person=found["person"]
            scope=min(scope,found["day"]+1)
            target=found["town"]
            last_seen=found["day"]
        m=frame(db,scope,focus) if viewer in ("*",focus) else {}
        if not m and viewer in ("*",focus):
            if scope==record.finished_day():
                m=saved_minds.get(focus,{})
            if not m and focus not in names:
                row=db.execute("SELECT archive FROM lives WHERE name=? AND day<=? AND archive IS NOT NULL ORDER BY day DESC LIMIT 1",(focus,scope)).fetchone()
                if row:
                    m=unpack(row[0])
        if m:
            for key in ("resources","customs","discoveries","movements","alliances","land","projects","treasury"):
                community.setdefault(key,{})
            community.setdefault("contracts",[])
        bio=dict(person=visible(person,viewer),name=focus,current_day=day,last_seen=last_seen,psychology=None,
                 alive=focus in names,as_of=scope,law=target["law"])
        if m:
            peers={}
            if viewer=="*":
                for n in names:
                    v=frame(db,scope,n) or saved_minds.get(n)
                    if v:
                        peers[n]=dict(mood=v["emotions"],opinion=v["bonds"].get(focus),reputation=v["reputation"].get(focus))
            samples=[dict(day=d,**unpack(sample)) for d,sample in db.execute(
                "SELECT day,sample FROM lives WHERE name=? AND day<=? ORDER BY day",(focus,scope))]
            bio["psychology"]=dict(mind=m,peers=peers,timeline=samples,community=community,lineage=community.get("lineage",{}),
                observer_links=record._incident_followups(focus,scope) if viewer=="*" else {},
                facts=events(record,viewer,scope,kinds=["truth"]) if viewer=="*" else [])
        bio["entries"]=events(record,viewer,day,speaker=focus,limit=min(2000,number("limit",150)),without="thinking")
        return bio
    if section=="market":
        return market(record,viewer,day)
    if section=="households":
        return record.past_townsfolk(until=day)
    if section=="statistics":
        rows=[]
        start=number("start",max(0,day-90))
        for d,data in db.execute("SELECT day,town FROM days WHERE day BETWEEN ? AND ? ORDER BY day",(start,day)):
            t=read_town(data)
            rows.append(dict(day=d,store=t["store"],people={p["name"]:dict(visible(p,viewer).get("items",{}),health=p["health"]) for p in t["people"]},resources=t.get("environment",{})))
        return dict(series=rows,markers=events(record,viewer,day,first=start,kinds=COLLECTIONS["timeline"]))
    if section in COLLECTIONS or section=="search":
        kinds=[arg("kind")] if arg("kind") else COLLECTIONS.get(section,())
        ids=[int(i) for i in params.get("ids",[""])[0].split(",") if i.isdigit() and len(i)<14]
        return dict(rows=events(record,viewer,day,kinds=kinds,query=arg("q"),speaker=arg("speaker"),
                      first=number("start",0),limit=101,offset=number("offset",0),ids=ids,section=section))
    town["people"]=[visible(p,viewer) for p in town["people"]]
    compare=record.day(min(day,number("compare",max(0,day-1))))
    previous={p["name"]:visible(p,viewer) for p in compare["town"]["people"]} if compare else {}
    selected["phases"]=dict(db.execute("SELECT phase,first_id FROM phases WHERE day=?", (day,)))
    selected.update(viewer=viewer,community=community,previous=previous,previous_law=compare["town"]["law"] if compare else {},previous_realm={"realm":compare["town"].get("realm"),"people":[{"name":p["name"]} for p in compare["town"]["people"]]} if compare else {},scope=scope,
                    events=events(record,viewer,day,first=day,limit=-1)[::-1])
    return selected
