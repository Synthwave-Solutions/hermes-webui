"""Install the round-screen controls in native, administrator-selected frontend files."""
import argparse
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import stat
import subprocess
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
BEGIN = '/* BEGIN synthwave watch UI */'
END = '/* END synthwave watch UI */'


def docker(container, args, data=None, check=True):
    return subprocess.run(['docker','exec','-i','--user','0',container,*args],
                          input=data, capture_output=True, check=check)


def read(path, container=None):
    if container:
        result = docker(container,['cat',str(path)],check=False)
        if result.returncode:
            raise FileNotFoundError(path)
        return result.stdout
    return path.read_bytes()


def write(path, data, container=None):
    try:
        if read(path, container) == data:
            return
    except FileNotFoundError:
        pass
    if container:
        docker(container, ['sh','-ec','''tmp=$(mktemp "$1.sw-watch.XXXXXX")
trap 'rm -f "$tmp"' EXIT
if [ -f "$1" ]; then cp -p "$1" "$tmp"; else chmod 644 "$tmp"; fi
cat > "$tmp"
mv -f "$tmp" "$1"''','sh',str(path)],data)
    else:
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        temp = Path(tmp.name)
        try:
            temp.chmod(stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def css_only(css, kind):
    # A static stylesheet also works in an app with an intentionally script-free login.
    css = re.sub(r'html\[data-sw-watch="([^"]+)"\]',
                 lambda m: 'html' if m[1] == kind else 'html.__sw_unused_profile', css)
    css = css.replace('html[data-sw-watch]', 'html')
    return ('@media (shape:round), (max-width:500px) and (min-aspect-ratio:21/25) '
            'and (max-aspect-ratio:25/21) and (pointer:coarse){\n'+css+'\n}')


def block(original, addition):
    clean = re.sub(re.escape(BEGIN)+'.*?'+re.escape(END), '', original, flags=re.S)
    return clean.rstrip()+'\n'+BEGIN+'\n'+addition+'\n'+END+'\n'


def install(row):
    kind=row['kind']
    if not re.fullmatch('[a-z]+',kind):
        raise ValueError('Invalid app kind')
    container=row.get('container')
    path=Path(row['file']).expanduser()
    if "*" in path.name:
        if row.get("mode") != "css" or not container or "*" in str(path.parent):
            raise ValueError("Asset patterns are only supported for a single compiled stylesheet")
        listing=docker(container,["ls","-1",str(path.parent)]).stdout.decode().splitlines()
        names=[name for name in listing if fnmatchcase(name,path.name)]
        if len(names)!=1:
            raise ValueError("Expected one compiled stylesheet for this app")
        path=path.parent/names[0]
    raw=read(path,container).decode()
    css=(HERE/'watch.css').read_text()
    js=(HERE/'watch.js').read_text()
    mode=row.get('mode','html')
    if mode=='css':
        final=block(raw,css_only(css,kind))
    elif mode in ('js','inline'):
        script=js.replace('const app = script.dataset.app;', 'const app = '+json.dumps(kind)+';')
        start=script.index('  const style = ')
        marker='document.head.append(style);'
        end=script.index(marker,start)+len(marker)
        script=script[:start]+"""  const style=document.createElement('style');
  style.textContent="""+json.dumps(css)+""";document.head.append(style);
"""+script[end:]
        if mode=='js':
            final=block(raw,';'+script)
        else:
            opening='<!-- synthwave-watch:start -->';closing='<!-- synthwave-watch:end -->'
            clean=re.sub(re.escape(opening)+'.*?'+re.escape(closing),'',raw,flags=re.S)
            if clean.lower().count('</head>')!=1: raise ValueError('Expected one native HTML head')
            final=re.sub('</head>',lambda _:opening+'<script defer>'+script+'</script>'+closing+'</head>',clean,count=1,flags=re.I)
    else:
        if mode!='html' or raw.lower().count('</head>')!=1:
            raise ValueError('Expected one native HTML head')
        assets=Path(row.get('assets',str(path.parent))).expanduser()
        url=row.get('url','./synthwave-watch.js')
        if not re.fullmatch(r'[./a-zA-Z0-9_%-]+\.js',url):
            raise ValueError('Use a local asset URL')
        write(assets/'synthwave-watch.css',css.encode(),container)
        js=js.replace("new URL('watch.css',script.src)","new URL('synthwave-watch.css',script.src)")
        write(assets/'synthwave-watch.js',js.encode(),container)
        tag=f'<script defer data-sw-owner="watch" src="{url}" data-app="{kind}"></script>'
        clean=re.sub(r'<script defer data-sw-owner="watch"[^>]*></script>', '',raw)
        final=re.sub('</head>',lambda _:tag+'</head>',clean,count=1,flags=re.I)
    if final!=raw:
        write(path,final.encode(),container)
        print(row['name'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('manifest',type=Path)
    args=parser.parse_args()
    failures=[]
    for row in json.loads(args.manifest.read_text()):
        try:
            install(row)
        except (OSError,ValueError,subprocess.CalledProcessError) as exc:
            failures.append(row['name'])
            print(row['name'],type(exc).__name__,flush=True)
    raise SystemExit(bool(failures))
