"""Offline concept alias search for PT-BR and English."""
import re,unicodedata
GROUPS=('rua street alley beco viela','água water rio river riacho','night noite noturno',
        'audio som sound sons','forest floresta mata','textura texture material','luz light lighting',
        'music musica trilha score','character personagem avatar','neve snow')
def norm(s):return re.findall(r'[^\W_]+',''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c)))
ALIASES={x:set(norm(group))-{x} for group in GROUPS for x in norm(group)}
def search(rows,query,limit=20):
    if type(query) is not str or not 1<=len(query)<=256 or not 1<=limit<=100:raise ValueError('Invalid query.')
    out=[]
    for row in rows:
        fields=[('tags',set(norm(' '.join(row['tags']))),12),('kind',set(norm(row['kind'])),10),('caption',set(norm(row['caption'])),8)]
        hits=[]
        for term in dict.fromkeys(norm(query)):
            options=[(k,r,term,'exact') for k,vs,r in fields if term in vs]
            if not options:options=[(k,r//2,min(found),'concept-alias') for k,vs,r in fields if (found:=ALIASES.get(term,set())&vs)]
            if options:
                field,points,matched,why=options[0];hits.append({'token':term,'field':field,'matched':matched,'reason':why,'points':points})
        if hits:out.append({'id':row['id'],'kind':row['kind'],'score':sum(h['points'] for h in hits),'matches':hits})
    return sorted(out,key=lambda r:(-len(r['matches']),-r['score'],r['id']))[:limit]
