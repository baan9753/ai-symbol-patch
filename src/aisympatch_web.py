import argparse, hashlib, json, os, re, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
docs = root / 'human'
src = root / 'src'
head = re.compile(r'^## ([FM]\d{3,}) ([\w.$]+)[ \t]*$', re.M)

def one(items):
    items = list(items)
    if len(items) != 1:
        raise ValueError('Ambiguous target' if items else 'Target not found')
    return items[0]

def entries(key=''):
    for p in sorted((docs / 'modules').rglob('*.md')):
        text = p.read_text(encoding='utf8')
        for m in head.finditer(text):
            end = text.find('\n## ',m.end())
            section = text[m.start():end if end >= 0 else None].strip()
            path = one(re.findall(r'^- Source: `(src/[^`]+)`$',section,re.M))
            if Path(path).suffix.lower() not in ('.html','.css','.js','.mjs','.cjs','.ts','.jsx','.tsx'):
                continue
            tag,name = m.groups()
            if key and key not in (tag,name,name.split('.')[-1]):
                continue
            yield tag,name,section,path

def mask(text):
    out = list(text)
    i,n,state = 0,len(text),'code'
    while i < n:
        c = text[i]
        d = text[i+1] if i+1 < n else ''
        if state == 'code':
            if c == '/' and d == '/': state = 'line'; out[i]=out[i+1]=' '; i+=2; continue
            if c == '/' and d == '*': state = 'block'; out[i]=out[i+1]=' '; i+=2; continue
            if c in "'\"`": state=c; out[i]=' '; i+=1; continue
        elif state == 'line':
            if c == '\n': state='code'
            else: out[i]=' '
            i+=1; continue
        elif state == 'block':
            if c == '*' and d == '/': out[i]=out[i+1]=' '; i+=2; state='code'; continue
            if c != '\n': out[i]=' '
            i+=1; continue
        else:
            if c == '\\':
                if c != '\n': out[i]=' '
                if i+1<n and text[i+1] != '\n': out[i+1]=' '
                i+=2; continue
            if c == state: out[i]=' '; state='code'; i+=1; continue
            if c != '\n': out[i]=' '
        i+=1
    if state in ('block',"'",'"','`'):
        raise ValueError('Unclosed literal or comment')
    return ''.join(out)

def close_brace(code,start):
    depth=0
    for i in range(start,len(code)):
        if code[i]=='{': depth+=1
        elif code[i]=='}':
            depth-=1
            if depth==0: return i+1
    raise ValueError('Unclosed block')

def symbols(text):
    code=mask(text)
    classes=[]
    for m in re.finditer(r'\bclass\s+([A-Za-z_$][\w$]*)[^{};]*\{',code):
        a=m.start(); b=close_brace(code,m.end()-1)
        classes.append((m.group(1),a,b))
    found=[]
    for name,a,b in classes:
        found.append(('C',name,a,b,''))
        body=code[a:b]
        off=a
        pat=re.compile(r'(?m)(?:^|[;{}\n])\s*(?:(?:static|async|get|set|public|private|protected|readonly|override)\s+)*([A-Za-z_$][\w$]*)\s*\([^;{}]*\)\s*(?::\s*[^{}]+)?\{')
        for m in pat.finditer(body):
            start=off+m.start()
            stop=off+m.start(1)
            start=max(code.rfind(c,start,stop)+1 for c in ';{}\n')
            while start<stop and code[start].isspace(): start+=1
            opening=off+m.end()-1; end=close_brace(code,opening)
            if end<=b and m.group(1) not in ('if','for','while','switch','catch'):
                found.append(('M',name+'.'+m.group(1),start,end,name))
    for m in re.finditer(r'\b(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(',code):
        opening=code.find('{',m.end())
        if opening<0: continue
        end=close_brace(code,opening)
        if not any(a<=m.start()<b for _,a,b in classes): found.append(('F',m.group(1),m.start(),end,''))
    for m in re.finditer(r'\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^;{}]*\)|[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+)?=>\s*\{',code):
        end=close_brace(code,m.end()-1)
        if not any(a<=m.start()<b for _,a,b in classes): found.append(('F',m.group(1),m.start(),end,''))
    return sorted(found,key=lambda x:x[2])

def target(key):
    row=one(entries(key))
    tag,name,section,rel=row
    path=root/rel
    if not path.resolve().is_relative_to(src.resolve()) or path.suffix.lower() not in ('.js','.mjs','.cjs','.ts','.jsx','.tsx','.html'):
        raise ValueError('Unsupported source path')
    raw=path.read_bytes(); text=raw.decode('utf8')
    kind='C' if tag.startswith('C') else 'M' if tag.startswith('M') else 'F'
    node=one(s for s in symbols(text) if s[0]==kind and s[1]==name)
    return path,raw,text,node,section

def main():
    p=argparse.ArgumentParser()
    p.add_argument('cmd',choices='list doc deps get sig find peek outline patch edit refs peek-file find-file patch-file'.split())
    p.add_argument('key',nargs='?',default='')
    p.add_argument('extra',nargs='*')
    p.add_argument('--rev')
    a=p.parse_args()
    if a.cmd=='list':
        rows=list(entries(a.key))
        if not rows: raise ValueError('No entries')
        for tag,name,_,_ in rows: print(tag,name)
        return
    if not a.key: p.error('Missing target')
    if a.cmd=='deps':
        row=json.loads((root/'ai/deps.json').read_text(encoding='utf8')).get(a.key)
        if row is None: raise ValueError('Dependencies not recorded')
        print('Depends on: '+(', '.join(row['depends']) or 'none'))
        print('Used by: '+(', '.join(row['used_by']) or 'none'))
        return
    if a.cmd in ('peek-file','find-file','patch-file'):
        path=(root/a.key).resolve()
        if not path.is_relative_to(src.resolve()) or path.suffix.lower() not in ('.html','.css','.js','.mjs','.cjs','.ts','.jsx','.tsx'):
            raise ValueError('Unsupported source path')
        raw=path.read_bytes(); text=raw.decode('utf8'); lines=text.splitlines(keepends=True)
        rev=hashlib.sha256(raw).hexdigest()[:16]
        if a.cmd=='peek-file' and len(a.extra) in (1,2):
            start,end=int(a.extra[0]),int(a.extra[-1])
            if start<1 or end<start or end>len(lines): raise ValueError('Invalid range')
            print('rev',rev,file=sys.stderr); sys.stdout.write(''.join(lines[start-1:end])); return
        if a.cmd=='find-file' and len(a.extra)==1 and a.extra[0]:
            hits=[i for i,line in enumerate(lines,1) if a.extra[0] in line]
            if not hits: raise ValueError('No match')
            print('rev',rev,file=sys.stderr)
            for i in hits: sys.stdout.write(f'{i}:{lines[i-1]}')
            return
        if a.cmd=='patch-file':
            if a.rev!=rev: raise ValueError('Stale revision')
            pair=json.loads(sys.stdin.read())
            if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(v,str) for v in pair): raise ValueError('Expected [old,new]')
            old,new=pair
            if not old or text.count(old)!=1: raise ValueError('Expected one match')
            updated=text.replace(old,new,1)
            if hashlib.sha256(path.read_bytes()).hexdigest()[:16]!=rev: raise ValueError('Source changed')
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                tmp=Path(f.name)
                try:
                    f.write(updated.encode('utf8')); f.close(); tmp.chmod(path.stat().st_mode&0o777); os.replace(tmp,path)
                finally: tmp.unlink(missing_ok=True)
            return
        raise ValueError('Invalid arguments')
    if a.cmd=='doc':
        print(one(entries(a.key))[2]); return
    path,raw,text,node,section=target(a.key)
    tag,name,start,end,owner=node
    lines=text.splitlines(keepends=True)
    a0=text.count('\n',0,start); b0=text.count('\n',0,end-1)+1
    part=lines[a0:b0]
    if a.cmd=='get': out=''.join(part)
    elif a.cmd=='sig':
        head=text[start:text.find('{',start)].strip()
        out=head+'\n'
    elif a.cmd=='outline':
        out=''.join(f'{i+1}:{line}' for i,line in enumerate(part) if re.match(r'\s*(?:class|function|(?:async\s+)?[\w$]+\s*\(|(?:const|let|var)\s+\w+\s*=)',line))
    elif a.cmd=='find' and len(a.extra)==1:
        hits=[i for i,line in enumerate(part) if a.extra[0] in line]
        if not hits: raise ValueError('No match')
        out=''.join(f'{i+1}:{part[i]}' for i in hits)
    elif a.cmd=='peek' and len(a.extra) in (1,2):
        i,j=int(a.extra[0]),int(a.extra[-1])
        if i<1 or j<i or j>len(part): raise ValueError('Invalid range')
        out=''.join(part[i-1:j])
    elif a.cmd in ('patch','edit'):
        if a.rev!=hashlib.sha256(raw).hexdigest()[:16]: raise ValueError('Stale revision')
        block=text[start:end]
        nl='\r\n' if '\r\n' in text else '\n'
        if a.cmd=='patch':
            pair=json.loads(sys.stdin.read())
            if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(v,str) for v in pair): raise ValueError('Expected [old,new]')
            old,new=(v.replace('\r\n','\n').replace('\n',nl) for v in pair)
            if not old or block.count(old)!=1: raise ValueError('Expected one match')
            block=block.replace(old,new,1)
        else: block=sys.stdin.read().replace('\r\n','\n').rstrip('\n').replace('\n',nl)
        updated=text[:start]+block+text[end:]
        fresh=one(s for s in symbols(updated) if s[0]==node[0] and s[1]==name)
        if fresh[2]!=start or fresh[3]!=start+len(block): raise ValueError('Expected one scoped definition')
        if hashlib.sha256(path.read_bytes()).hexdigest()[:16]!=a.rev: raise ValueError('Source changed')
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            try:
                f.write(updated.encode('utf8')); f.close(); tmp.chmod(path.stat().st_mode&0o777); os.replace(tmp,path)
            finally: tmp.unlink(missing_ok=True)
        return
    elif a.cmd=='refs':
        for q in sorted(src.rglob('*')):
            if q.suffix.lower() not in ('.js','.mjs','.cjs','.ts','.jsx','.tsx','.html'): continue
            for i,line in enumerate(q.read_text(encoding='utf8').splitlines(),1):
                if re.search(r'\b'+re.escape(name.split('.')[-1])+r'\b',line): print(f'{q.relative_to(root)}:{i}')
        return
    else: raise ValueError('Invalid arguments')
    print('rev',hashlib.sha256(raw).hexdigest()[:16],file=sys.stderr)
    sys.stdout.write(out)

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,SyntaxError,TypeError) as e: sys.exit(str(e))
