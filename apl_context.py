"""Deterministic retrieval from source and explicitly linked evidence. No code execution."""
from pathlib import Path
import hashlib
import json
import re

FIELDS = ('functionality','architecture','intent','business')
WORD = re.compile(r'[a-z0-9]+')
STOP = set('a an the how where is in when which for of to and are do does why what'.split())


def words(s):
    return {w.removesuffix('s') for w in WORD.findall(s.lower()) if w not in STOP}


def locate(root, query, limit=1, offset=0, budget=4096):
    root = Path(root).resolve()
    files = {}
    invalid = {}
    def read(name):
        path = (root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Invalid context path '+name)
        if name not in files:
            files[name] = path.read_text(encoding='utf8')
        return files[name]

    manifest = 'apl.context.json'
    cards = json.loads(read(manifest)) if (root/manifest).exists() else {}
    for path in sorted(root.rglob('*.apl')):
        rel = path.relative_to(root)
        if any(p.startswith('.') or p in {'build','target','node_modules'} for p in rel.parts):
            continue
        name = rel.as_posix()
        lines = read(name).splitlines()
        meta = {k:[] for k in FIELDS}
        for line in lines:
            tag = re.match(r'\s*//\s*(functionality|architecture|intent|business)\s+(.+)',line)
            if tag:
                meta[tag[1]].append(tag[2])
        if any(line.strip().startswith('context') for line in lines):
            from apl import Parser, Error
            try:
                program = Parser(read(name)).program()
                fields = {key: ' '.join(fn.context[key] for fn in [*program.helpers.values(),program]
                                         if key in fn.context) for key in FIELDS}
            except Error as exc:
                invalid[name] = exc.info
                fields = {}
            for k,v in fields.items():
                if v:
                    meta[k] = [v]
        cards[name] = {k:' '.join(v) for k,v in meta.items()}
        cards[name]['anchors'] = {}
        cards[name]['source'] = name

    terms = words(query)
    ranked = []
    for key,card in cards.items():
        evidence = []
        missing = []
        if key in invalid:
            missing.append(invalid[key])
        if 'source' in card:
            name = card['source']
            for i,line in enumerate(read(name).splitlines(),1):
                if line.strip() and not line.strip().startswith('//') and not re.match(r'^\s*(context\s*\{|(?:architecture|intent|business|functionality)\s+")',line) and line.strip()!='}':
                    evidence.append([name,i,line.strip()])
        for name,anchors in card.get('anchors',{}).items():
            lines = read(name).splitlines()
            for needle in anchors:
                hits = [(i,line.strip()) for i,line in enumerate(lines,1) if needle in line]
                if len(hits)!=1:
                    missing.append([name,needle,len(hits)])
                else:
                    evidence.append([name,*hits[0]])
        fields = {k:card.get(k,'') for k in FIELDS}
        score = sum(len(terms & words(value))*weight for value,weight in
                    [(key,6),(' '.join(fields.values()),4),(' '.join(card.get('aliases',[])),3),
                     (' '.join(p+' '+s for p,i,s in evidence),1)])
        # Exact terms distinguish domain vocabulary from incidental plurals.
        exact=set(WORD.findall(query.lower()))-STOP
        vocab=' '.join([key,*fields.values(),*card.get('aliases',[])])
        score += 2*len(exact & set(WORD.findall(vocab.lower())))
        if key==query:
            score += 10000
        if score:
            ranked.append((-score,key,dict(id=key,**fields,code=evidence,unresolved=missing)))
    ranked.sort()
    digest = hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    if not (1<=limit<=20 and offset>=0 and 512<=budget<=65536):
        raise ValueError('Invalid limit, offset or byte budget')
    result = dict(schema=1,revision=digest,hits=len(ranked),items=[],next=None)
    for _,_,item in ranked[offset:offset+limit]:
        result['items'].append(item)
        if len(json.dumps(result,sort_keys=True,separators=(',',':')).encode())+16 > budget:
            result['items'].pop()
            if not result['items']:
                raise ValueError('Context exceeds budget. Increase --bytes or narrow the source.')
            break
    end = offset+len(result['items'])
    if end<len(ranked):
        result['next']=end
    return result
