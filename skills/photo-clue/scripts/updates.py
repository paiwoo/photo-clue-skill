"""Opt-out reminders and explicit release updates. No photos or project paths in requests."""
import json
import os
from pathlib import Path
import time
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from bundle import NAME, REPO, MAX, digest, local_zip, unpack, verify, version, swap, snapshot, managed
from safe import require

PAGE = 'https://github.com/'+REPO+'/releases'
ENDPOINT = 'https://api.github.com/repos/'+REPO+'/releases/'
DAY = 86400


class AssetsOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlparse(newurl)
        require(parts.scheme=='https' and parts.netloc in (
            'github.com','objects.githubusercontent.com','release-assets.githubusercontent.com'),
            'Unexpected release redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url,limit,timeout):
    headers = {'User-Agent':'photo-clue-release-check','Accept':'application/vnd.github+json'}
    if url.startswith('https://github.com/'):
        headers['Accept'] = 'application/octet-stream'
    with build_opener(AssetsOnly()).open(Request(url,headers=headers), timeout=timeout) as page:
        data = page.read(limit+1)
    require(len(data)<=limit,'Oversized release response')
    return data


def release(target=None):
    if target:
        version(target)
    key = 'tags/v'+target if target else 'latest'
    obj = json.loads(fetch(ENDPOINT+key,512*1024,4))
    require(isinstance(obj,dict) and obj.get('draft') is False and obj.get('prerelease') is False,
            'No stable release metadata available')
    tag = obj.get('tag_name')
    require(isinstance(tag,str) and tag.startswith('v'),'No stable tag')
    v = tag[1:]
    version(v)
    require(not target or v==target,'Release changed before download')
    return v,obj


def download(v):
    version(v)
    _,obj = release(v)
    name = f'{NAME}-{v}.zip'
    assets = [a for a in obj['assets'] if a['name']==name]
    require(len(assets)==1,'No matching standalone release asset')
    asset = assets[0]
    link = PAGE+'/download/v'+v+'/'+name
    require(asset.get('browser_download_url')==link and 0<asset['size']<=MAX,'Unexpected release metadata')
    check = asset.get('digest','')
    require(isinstance(check,str) and check.startswith('sha256:'),'No GitHub artifact digest. Check the release manually.')
    raw = fetch(link,MAX,20)
    require(len(raw)==asset['size'] and check=='sha256:'+digest(raw),'Release digest mismatch')
    return unpack(raw)


def state_path(home):
    override = os.getenv('PHOTO_CLUE_STATE_DIR')
    folder = Path(override).expanduser() if override else Path.home()/'.cache'/'photo-clue'
    require(not folder.resolve().is_relative_to(home.resolve()),'Keep update state outside the skill')
    return folder/(digest(str(home.resolve()).encode('utf-8'))[:20]+'.json')


def load_state(path):
    if not path.is_file():
        return {}
    data = json.loads(path.read_text('utf8'))
    require(isinstance(data,dict),'Invalid reminder state')
    return data


def save_state(path,data):
    import tempfile
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,encoding='utf8',delete=False) as tmp:
        json.dump(data,tmp,ensure_ascii=False,indent=2)
    Path(tmp.name).replace(path)


def notify(home, quiet, now):
    current = (home/'VERSION').read_text('utf8').strip()
    path = state_path(home)
    state = load_state(path)
    if os.environ.get('PHOTO_CLUE_OFFLINE','').lower() in ('1','yes','true','on'):
        if not quiet:
            print('Offline. Local version:',current)
        return 0
    if quiet:
        last = int(state.get('checked',0))
        if state.get('disabled') or (last and 0<=now-last<DAY) or state.get('later',0)>now:
            return 0
        state['checked'] = now
        save_state(path,state)
    try:
        new,_ = release()
        if version(new)>version(current):
            if quiet:
                if new in (state.get('skip'),state.get('told')):
                    return 0
                state['told'] = new
                save_state(path,state)
            print(f'Photo Clue {current} → {new} | {PAGE}/tag/v{new}')
            print('有新版。可选择更新、稍后提醒、忽略这个版本或关闭提醒。')
        elif not quiet:
            print(f'Local {current} | latest stable {new} | No newer release')
    except (OSError,ValueError,KeyError,TypeError) as exc:
        if not quiet:
            print('Could not establish the latest release. The local version remains usable.',str(exc)[:100])
            return 1
    return 0


def register(commands):
    c = commands.add_parser('check-update',help='only read release metadata or inspect an offline ZIP')
    g = c.add_mutually_exclusive_group()
    g.add_argument('--quiet',action='store_true',help='consult the opt-out and 24-hour reminder cache')
    g.add_argument('--from-zip',type=Path)
    c = commands.add_parser('reminders',help='set local reminder preferences')
    c.add_argument('action',choices=['on','off','later','skip','status'])
    c.add_argument('release',nargs='?')
    c = commands.add_parser('update',help='replace a standalone release after explicit consent')
    c.add_argument('--to',required=True,help='exact stable version, e.g. 0.4.0')
    c.add_argument('--from-zip',type=Path,help='trusted local standalone release instead of GitHub')
    c.add_argument('--confirm',action='store_true')
    c = commands.add_parser('rollback',help='restore a trusted backup made by this installation')
    c.add_argument('backup',type=Path)
    c.add_argument('--confirm',action='store_true')


def run(args,home):
    now = int(time.time())
    if args.command=='reminders':
        path = state_path(home)
        state = load_state(path)
        if args.action=='status':
            print(json.dumps(state))
            return 0
        if args.action=='skip':
            version(args.release)
            state['skip'] = args.release
        elif args.action=='later':
            state.pop('told',None)
            state['later'] = now + DAY
        elif args.action=='on':
            state = {}
        else:
            state['disabled'] = True
        save_state(path,state)
        print('Reminders:',args.action)
        return 0
    if args.command=='check-update':
        if args.from_zip:
            v = verify(unpack(local_zip(args.from_zip)))
            old = (home/'VERSION').read_text('utf8').strip()
            print(f'Local {old} | bundle {v} | newer={version(v)>version(old)}')
            return 0
        try:
            return notify(home,args.quiet,now)
        except (OSError,ValueError,TypeError):
            if not args.quiet:
                raise
            return 0
    require(args.confirm,'No files changed. Get the user’s approval for the exact version before --confirm.')
    require(not managed(home), 'Managed install. Use its original manager for this skill only.')
    current = verify(snapshot(home))
    if args.command=='update':
        require(version(args.to)>version(current),'No upgrade to that version')
        if args.from_zip:
            incoming = unpack(local_zip(args.from_zip))
        else:
            require(os.getenv('PHOTO_CLUE_OFFLINE','').lower() not in ('1','true','on','yes'),
                    'Use --from-zip while offline')
            incoming = download(args.to)
        require(verify(incoming)==args.to,'Bundle version does not match --to')
        backup = swap(home,incoming)
    else:
        require(args.backup.resolve().parent==home.parent/'.photo-clue-history','Choose a backup from this installation')
        incoming = unpack(local_zip(args.backup))
        backup = swap(home,incoming,rollback=True)
    print('Installed',verify(incoming),'| previous version saved at',backup)
    return 0
