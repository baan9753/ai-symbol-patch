import argparse, ast, hashlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
docs = root / 'human'
src = root / 'src'
fn = (ast.FunctionDef, ast.AsyncFunctionDef)
head = re.compile(r'^(#{1,2}) ([CMF]\d{3,}) ([\w.]+)[ \t]*$', re.M)

def one(items):
    items = list(items)
    if len(items) != 1:
        raise ValueError('Ambiguous target' if items else 'Target not found')
    return items[0]

def entries(key, group=False):
    owner = key.split('-')[0]
    if re.fullmatch(r'C\d{3,}', owner):
        paths = [one((docs / 'classes').glob(owner + '-*.md'))]
    else:
        paths = sorted(p for d in ('classes','modules') for p in (docs / d).rglob('*.md'))
    for p in paths:
        if not p.resolve().is_relative_to(docs.resolve()):
            raise ValueError('Invalid document path')
        text = p.read_text(encoding='utf8')
        top = text.split('\n## ',1)[0]
        if p.parent == docs / 'modules' and not re.search(r'`src/[^`]+\.py`',top):
            continue
        parent = p.name.split('-')[0] if p.parent == docs / 'classes' else ''
        if parent:
            mapping = re.findall(r'^- ' + re.escape(parent) + r': `(src/[^`]+)`$', (docs / 'index.md').read_text(encoding='utf8'), re.M)
            top = '# ' + parent + ' ' + p.stem[len(parent)+1:] + '\n`' + one(mapping) + '`'
            if not text.startswith('# ' + parent + ' ' + p.stem[len(parent)+1:] + '\n'):
                raise ValueError('Class heading mismatch')
        for m in head.finditer(text):
            level, tag, name = m.groups()
            full = parent + '-' + tag if parent and level == '##' else tag
            if key and not group and key not in (full, tag, name, name.split('.')[-1]):
                continue
            end = text.find('\n## ',m.end())
            yield full, name, top, text[m.start():end if end >= 0 else None].strip()

def locate(tree, tag, name):
    body = tree.body
    kind = ast.ClassDef if tag.startswith('C') else fn
    if tag.startswith('M'):
        cls, name = name.split('.')
        body = one(n for n in body if isinstance(n,ast.ClassDef) and n.name == cls).body
    return body, one(i for i,n in enumerate(body) if isinstance(n,kind) and n.name == name.split('.')[-1])

def span(node):
    return min([node.lineno] + [d.lineno for d in node.decorator_list])-1, node.end_lineno

def edit(path, raw, tree, body, index, lines, rev, patch=False):
    if rev != hashlib.sha256(raw).hexdigest()[:16]:
        raise ValueError('Stale revision')
    old = body[index]
    a,b = span(old)
    nl = '\r\n' if lines[a].endswith('\r\n') else '\n'
    data = sys.stdin.read()
    if patch:
        import json
        pair = json.loads(data)
        if not isinstance(pair,list) or len(pair)!=2 or not all(isinstance(x,str) for x in pair):
            raise ValueError('Expected [old,new]')
        start,end = (x.replace('\r\n','\n').replace('\n',nl) for x in pair)
        code = ''.join(lines[a:b]).removesuffix(nl)
        if not start or start not in code or code.find(start)!=code.rfind(start):
            raise ValueError('Expected one match')
        code = code.replace(start,end,1)
    else:
        code = data.replace('\r\n','\n').rstrip('\n').replace('\n',nl)
    new = ''.join(lines[:a]) + code + nl * lines[b-1].endswith('\n') + ''.join(lines[b:])
    fresh = ast.parse(new)
    compile(fresh,str(path),'exec')
    target = one(n for n in ast.walk(fresh) if type(n) is type(old) and n.name == old.name and span(n)[0] == a)
    if span(target)[1] != a + code.count('\n') + 1:
        raise ValueError('Expected exactly one definition')
    body[index] = target
    if ast.dump(tree) != ast.dump(fresh):
        raise ValueError('Outside target')
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(new.encode())
            f.close()
            tmp.chmod(path.stat().st_mode & 0o777)
            if path.read_bytes() != raw:
                raise ValueError('Source changed')
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)

def create_class(name,source):
    if not re.fullmatch(r'[A-Z][A-Za-z0-9_]*',name):
        raise ValueError('Invalid class name')
    if not re.fullmatch(r'src/(?:[A-Za-z_]\w*/)*[A-Za-z_]\w*\.py',source):
        raise ValueError('Invalid source path')
    path = root / source
    if not path.is_file() or not path.resolve().is_relative_to(src.resolve()):
        raise ValueError('Source file not found')
    if any(isinstance(n,ast.ClassDef) and n.name == name for n in ast.walk(ast.parse(path.read_text(encoding='utf8')))):
        raise ValueError('Class already exists')
    files = [p for d in (docs / 'classes',docs / 'modules',docs / 'archive') if d.exists() for p in d.rglob('*.md')]
    ids = [int(x) for p in files for x in re.findall(r'\bC(\d+)\b',p.read_text(encoding='utf8'))]
    tag = f'C{max(ids,default=0)+1:03}'
    doc = docs / 'classes' / f'{tag}-{name}.md'
    index = docs / 'index.md'
    text = path.read_text(encoding='utf8')
    if doc.exists():
        raise ValueError('Class document exists')
    new = text.rstrip() + f'\n\n\nclass {name}:\n    pass\n'
    ast.parse(new)
    doc.parent.mkdir(parents=True,exist_ok=True)
    doc.write_text(f'# {tag} {name}\n\n',encoding='utf8')
    index.write_text(index.read_text(encoding='utf8').rstrip() + f'\n- {tag}: `{source}`\n',encoding='utf8')
    graph = root / 'ai/deps.json'
    if graph.exists():
        data = json.loads(graph.read_text(encoding='utf8'))
        data[tag] = {'depends':[],'used_by':[]}
        graph.write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='utf8')
    path.write_text(new,encoding='utf8')
    print(tag)

def delete_class(tag):
    if not re.fullmatch(r'C\d{3,}',tag):
        raise ValueError('Expected class ID')
    doc = one((docs / 'classes').glob(tag + '-*.md'))
    name = doc.stem[len(tag)+1:]
    index = docs / 'index.md'
    text = index.read_text(encoding='utf8')
    source = one(re.findall(r'^- ' + re.escape(tag) + r': `(src/[^`]+)`$',text,re.M))
    path = root / source
    if not path.resolve().is_relative_to(src.resolve()):
        raise ValueError('Invalid source path')
    raw = path.read_bytes()
    body = one(n for n in ast.parse(raw).body if isinstance(n,ast.ClassDef) and n.name == name)
    lines = re.findall(r'[^\n]*\n|[^\n]+$',raw.decode())
    a,b = span(body)
    new = ''.join(lines[:a]+lines[b:])
    ast.parse(new)
    archive = docs / 'archive' / 'classes' / doc.name
    archive.parent.mkdir(parents=True,exist_ok=True)
    if archive.exists():
        raise ValueError('Archived class exists')
    path.write_text(new,encoding='utf8')
    os.replace(doc,archive)
    index.write_text(re.sub(r'^- ' + re.escape(tag) + r': `src/[^`]+`\n?','',text,flags=re.M),encoding='utf8')
    print(tag)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cmd',choices='list doc deps get sig find peek outline edit patch refs test create-class delete-class'.split())
    parser.add_argument('key',nargs='?',default='')
    parser.add_argument('extra',nargs='*')
    parser.add_argument('--rev')
    args = parser.parse_args()
    cmd,key = args.cmd,args.key
    if cmd == 'create-class':
        if len(args.extra) != 1:
            parser.error('Usage: create-class NAME src/file.py')
        create_class(key,args.extra[0])
        return
    if cmd == 'delete-class':
        if args.extra:
            parser.error('Unexpected arguments')
        delete_class(key)
        return
    if args.extra and cmd not in ('peek','find'):
        parser.error('Unexpected arguments')
    if cmd == 'deps':
        data = json.loads((root / 'ai/deps.json').read_text(encoding='utf8'))
        row = data.get(key)
        if row is None:
            raise ValueError('Dependencies not recorded')
        print('Depends on: ' + (', '.join(row['depends']) or 'none'))
        print('Used by: ' + (', '.join(row['used_by']) or 'none'))
        return
    if cmd == 'list':
        rows = entries(key,True)
        matches = [(k,n) for k,n,_,_ in rows if not key or k.split('-')[0] == key or k == key]
        if not matches:
            raise ValueError('No entries')
        for k,n in matches:
            print(k,n)
        return
    if not key:
        parser.error('Missing target')
    full,name,top,section = one(entries(key))
    if cmd == 'doc':
        print(section)
        return
    path = root / one(re.findall(r'`(src/[^`\n]+\.py)`',top))
    if path.resolve() != path or not path.is_relative_to(src):
        raise ValueError('Invalid source path')
    tag = full.split('-')[-1]
    if tag.startswith('M') and not top.startswith('# ' + full.split('-')[0] + ' ' + name.split('.')[0] + '\n'):
        raise ValueError('Wrong class')
    raw = path.read_bytes()
    text = raw.decode()
    tree = ast.parse(text)
    body,i = locate(tree,tag,name)
    lines = re.findall(r'[^\n]*\n|[^\n]+$',text)
    a,b = span(body[i])
    if body[i].decorator_list and not lines[a].lstrip().startswith('@'):
        raise ValueError('Unsupported decorator layout')
    if cmd in ('get','sig','find','peek','outline'):
        out = view(body[i],lines,cmd,args.extra)
        print('rev',hashlib.sha256(raw).hexdigest()[:16],file=sys.stderr)
        sys.stdout.write(out)
    elif cmd in ('edit','patch'):
        edit(path,raw,tree,body,i,lines,args.rev,cmd=='patch')
    elif cmd == 'refs':
        for p in sorted(src.rglob('*.py')):
            if p.resolve() != p:
                continue
            for n in ast.walk(ast.parse(p.read_bytes())):
                if isinstance(n,(ast.Name,ast.Attribute)) and getattr(n,'id',getattr(n,'attr',None)) == body[i].name:
                    print(f'{p.relative_to(root)}:{n.lineno}')
    else:
        test = one(re.findall(r'^Test: ([A-Za-z_]\w*(?:\.\w+)+)$',section,re.M))
        sys.exit(subprocess.call([sys.executable,'-B','-m','unittest',test],cwd=root))

def view(node,lines,cmd,args):
    a,b = span(node)
    part = lines[a:b]
    if cmd == 'peek' and len(args) in (1,2):
        i,j = int(args[0]),int(args[-1])
        if 1 <= i <= j <= len(part):
            return ''.join(part[i-1:j])
    if cmd == 'find' and len(args) == 1 and args[0]:
        hits = [i for i,s in enumerate(part) if args[0] in s]
        if not hits:
            raise ValueError('No match')
    elif args:
        raise ValueError('Invalid arguments or range')
    elif cmd == 'sig':
        import tokenize
        rows = lines[node.lineno-1:b]
        depth = 0
        for t in tokenize.generate_tokens(iter(rows).__next__):
            if t.type != tokenize.OP:
                continue
            if not depth and t.string == ':':
                i,j = t.end
                return ''.join(rows[:i-1])+rows[i-1][:j]+'\n'
            depth += (t.string in '([{')-(t.string in ')]}')
        raise ValueError('Missing signature')
    elif cmd == 'outline':
        hits = sorted({n.lineno-a-1 for n in ast.walk(node) if hasattr(n,'lineno') and isinstance(getattr(n,'body',None),list)})
    elif cmd == 'get':
        return ''.join(part)
    else:
        raise ValueError('Missing arguments')
    return ''.join(f'{i+1}:{part[i]}' for i in hits)

if __name__ == '__main__':
    try:
        main()
    except (ValueError,OSError,SyntaxError,TypeError) as e:
        sys.exit(str(e))
