"""Portable release layout, file checks and reversible swaps for standalone installs."""
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import uuid
import zipfile
from safe import require

REPO = 'paiwoo/photo-clue-skill'
NAME = 'photo-clue'
MANIFEST = 'FILES.json'
MAX = 8*1024*1024
INVESTIGATION = {'scripts/investigation.py','references/investigation.md'}
RANKING = {'scripts/ranking.py','scripts/review_sheet.py','references/ranking.md'}
REQUIRED = RANKING | INVESTIGATION | {'SKILL.md','VERSION','LICENSE','agents/openai.yaml','scripts/photo_clue.py',
            'scripts/updates.py','scripts/bundle.py','scripts/safe.py','scripts/composition.py',
            'scripts/sections.py','scripts/evidence.py','scripts/plan.py','scripts/callouts.py','scripts/export.py','scripts/score.py','references/making.md',
            'references/evidence.md','references/updates.md','profiles/vertical.json','profiles/xhs.json','profiles/wechat.json'}


def version(value):
    require(isinstance(value,str) and re.fullmatch(r'(0|[1-9][0-9]{0,7})(\.(0|[1-9][0-9]{0,7})){2}',value),
            'Expected a stable version such as 0.3.0')
    return tuple(map(int,value.split('.')))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_./-]*', name) and
            all(p not in ('','.','..') and not p.endswith('.') for p in name.split('/')),
            'Unexpected bundle path')
    for part in PurePosixPath(name).parts:
        require(not re.fullmatch(r'(?i)(con|aux|prn|nul|com[0-9]|lpt[0-9])',part.split('.')[0]),
                'Unexpected reserved name')


def inventory(files):
    return {k:digest(v) for k,v in sorted(files.items()) if k!=MANIFEST}


def manifest(files):
    val = files['VERSION'].decode('utf8').strip()
    version(val)
    return {'name':NAME,'repo':REPO,'version':val,'sha256':inventory(files)}


def verify(files):
    mandatory=REQUIRED
    # Keep previous layouts restorable without relaxing the current package layout.
    previous = files.get('VERSION',b'').strip()
    pre_record = (b'0.3.0',b'0.4.0',b'0.5.0',b'0.5.1')
    if previous in (*pre_record,b'0.6.0'):
        mandatory=mandatory-RANKING
    if previous in pre_record:
        mandatory=mandatory-INVESTIGATION
    if previous==b'0.3.0':
        # That release predates evidence checking. Keep its original backup restorable.
        mandatory=mandatory-{'scripts/evidence.py','scripts/sections.py','references/evidence.md'}
    require(mandatory|{MANIFEST} <= files.keys(), 'Incomplete standalone release')
    expected = json.loads(files[MANIFEST].decode('utf8'))
    require(expected==manifest(files),'Modified or incomplete files. Preserve this copy and compare before upgrading.')
    require('name: '+NAME+'\n' in files['SKILL.md'].decode('utf8').replace('\r\n','\n'), 'Wrong skill name')
    for path,content in files.items():
        safe_name(path)
        if path.endswith('.py'):
            compile(content,path,'exec')
        if path.endswith('.json'):
            json.loads(content.decode('utf8'))
    return expected['version']


def snapshot(folder):
    require(not folder.is_symlink() and folder.is_dir() and (folder/MANIFEST).is_file(),
            'Only an unmodified standalone release can be replaced. Use the original manager or your repository.')
    result = {}
    total = 0
    for path in folder.rglob('*'):
        name = path.relative_to(folder).as_posix()
        attrs = getattr(path.lstat(),'st_file_attributes',0)
        require(not path.is_symlink() and not attrs & 1024, 'Linked paths require manual review')
        if path.is_dir():
            require(any(path.iterdir()),'Unexpected empty directory in the installed skill')
            continue
        require(path.is_file(),'Unexpected special file in skill')
        total += path.stat().st_size
        require(total<=MAX and len(result)<150,'Unexpected files in skill')
        result[name] = path.read_bytes()
    verify(result)
    return result


def pack(files):
    verify(files)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        for name,data in sorted(files.items()):
            item = zipfile.ZipInfo(NAME+'/'+name, date_time=(2026,1,1,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item,data,compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()


def unpack(data):
    require(len(data)<=MAX,'Unexpected bundle size')
    result = {}
    seen = set()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(len(z.infolist())<=150 and sum(i.file_size for i in z.infolist())<=MAX,
                    'Bundle exceeds the file limit')
            for item in z.infolist():
                require(item.filename.startswith(NAME+'/') and not item.is_dir() and
                        not stat.S_ISLNK(item.external_attr>>16) and not item.flag_bits & 1,
                        'Not a Photo Clue release file')
                name = item.filename[len(NAME)+1:]
                safe_name(name)
                require(name.casefold() not in seen,'Duplicate file')
                seen.add(name.casefold())
                result[name] = z.read(item)
    except (zipfile.BadZipFile,RuntimeError) as exc:
        raise ValueError('Invalid release archive') from exc
    verify(result)
    return result


def local_zip(path):
    require(path.is_file() and path.stat().st_size<=MAX,'Missing or oversized release file')
    return path.read_bytes()


def managed(home):
    if home.is_symlink() or home.resolve()!=home.absolute():
        return True
    if home.parent.name=='skills' and (home.parent.parent/'.git').exists():
        return True
    if home.parent.name=='skills' and home.parent.parent.name=='.agents':
        for lock in [home.parent.parent.parent/'skills-lock.json', home.parent.parent/'.skill-lock.json']:
            if lock.is_file():
                info = json.loads(lock.read_text('utf-8-sig'))
                if NAME in info.get('skills', {}):
                    return True
    return False


def swap(home, incoming, *, rollback=False):
    require(home.name==NAME and not managed(home),'Use the original package manager for this installation')
    previous = snapshot(home)
    old,new = verify(previous),verify(incoming)
    require((version(new)<version(old)) if rollback else (version(new)>version(old)),
            'Target release must be older for rollback or newer for update')
    parent = home.parent.resolve(strict=True)
    require(home.resolve()==parent/NAME,'Invalid installation root')
    # Keep recovery archives outside the skill. Only temporary staged trees contain SKILL.md.
    history = parent/'.photo-clue-history'
    require(not history.is_symlink() and history.resolve()==parent/history.name,'Check recovery path')
    history.mkdir(exist_ok=True)
    token = uuid.uuid4().hex
    backup = history/f'{NAME}-{old}-{token}.zip'
    with backup.open('xb') as f:
        f.write(pack(previous))
    require(unpack(local_zip(backup))==previous,'Backup verification failed')
    with tempfile.TemporaryDirectory(prefix='.candidate-',dir=history) as tmp:
        staging = Path(tmp).resolve()
        require(staging.parent==history,'Invalid staging location')
        for name,content in incoming.items():
            target = staging/name
            target.parent.mkdir(exist_ok=True,parents=True)
            target.write_bytes(content)
        require(snapshot(staging)==incoming and snapshot(home)==previous,'Recheck local changes')
        saved = history/('previous-'+token)
        require(saved.resolve().parent==history and not saved.exists(),'Invalid backup path')
        home.rename(saved)
        try:
            staging.rename(home)
            require(snapshot(home)==incoming, 'Reopen verification failed')
        except BaseException:
            if home.exists():
                home.rename(staging)
            saved.rename(home)
            raise
        # Remove only the exact, verified duplicate whose recovery ZIP has already been verified.
        if saved.resolve()==history/saved.name and snapshot(saved)==previous:
            for name in previous:
                (saved/name).unlink()
            for folder in sorted((x for x in saved.rglob('*') if x.is_dir()),key=lambda p:len(p.parts),reverse=True):
                folder.rmdir()
            saved.rmdir()
    return backup
