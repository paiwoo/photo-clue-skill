#!/usr/bin/env python3
"""Build a self-contained standalone skill, an optional source archive and their checksums."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import sys
import zipfile
sys.dont_write_bytecode = True
BASE = Path(__file__).resolve().parents[1]
SKILL = BASE/'skills/photo-clue'
sys.path.insert(0,str(SKILL/'scripts'))
from bundle import NAME, MANIFEST, REQUIRED, digest, manifest, pack, unpack


SKILL_FILES = sorted(REQUIRED | {'scripts/render.py'})
REPO_FILES = [
    '.gitignore','.gitattributes','README.md','README.en.md','LICENSE','CHANGELOG.md','CONTRIBUTING.md',
    'SECURITY.md','requirements.txt','docs/install.md','docs/screens.md','docs/verification.md',
    'docs/maintainers.md','docs/recipes.md','examples/arch/CREDITS.md','examples/arch/photo.jpg',
    'examples/arch/joyce.jpg','examples/arch/carpenter.jpg','examples/arch/sunset.png','examples/arch/turret.jpg',
    'examples/arch/plan.json','examples/arch/one.json','examples/arch/clue.png','examples/arch/pages.jpg',
    'examples/arch/check.jpg','examples/arch/preview.gif','examples/arch/demo.mp4','tools/release.py','tools/demo.py',
    'examples/bridge/README.md','examples/bridge/CREDITS.md','examples/bridge/photo.png',
    'examples/bridge/day.jpg','examples/bridge/near.jpg','examples/bridge/wide.jpg',
    'examples/bridge/one.json','examples/bridge/plan.json',
    'tests/test_evidence.py','tests/test_investigation.py','tests/test_rank.py','tests/test_render.py','tests/test_updates.py','tests/behavior.md',
    '.github/ISSUE_TEMPLATE/issue.yml','.github/ISSUE_TEMPLATE/feature.yml',
    '.github/PULL_REQUEST_TEMPLATE.md','.github/workflows/check.yml'
]


def read(root,name):
    p = root/name
    if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError('Missing or linked release input: '+name)
    data = p.read_bytes()
    if p.suffix.lower() not in ('.png','.jpg','.mp4','.gif'):
        data = data.decode('utf-8-sig').replace('\r\n','\n').encode('utf8')
    return data


def standalone():
    files = {name:read(SKILL,name) for name in SKILL_FILES}
    metadata = manifest(files)
    if 'version: "'+metadata['version']+'"' not in files['SKILL.md'].decode('utf8'):
        raise ValueError('Check metadata.version in SKILL.md')
    if files['LICENSE']!=read(BASE,'LICENSE'):
        raise ValueError('LICENSE and skills/photo-clue/LICENSE differ')
    files[MANIFEST] = (json.dumps(metadata,indent=2,sort_keys=True)+'\n').encode('utf8')
    raw = pack(files)
    if unpack(raw)!=files:
        raise ValueError('Reopen test failed')
    return metadata['version'],raw


def repo_archive():
    handle = BytesIO()
    paths = REPO_FILES+['skills/photo-clue/'+name for name in SKILL_FILES]
    with zipfile.ZipFile(handle,'w') as z:
        for file in sorted(paths):
            data = read(BASE,file)
            item = zipfile.ZipInfo(NAME+'-skill/'+file,date_time=(2026,1,1,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644<<16
            z.writestr(item,data,compress_type=zipfile.ZIP_DEFLATED)
    archive = handle.getvalue()
    with zipfile.ZipFile(BytesIO(archive)) as z:
        if z.testzip() or len(z.infolist())!=len(set(paths)):
            raise ValueError('Source archive verification failed')
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path,help='new distribution directory outside the skill')
    parser.add_argument('--standalone-only',action='store_true')
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(SKILL.resolve()):
        parser.error('Keep artifacts outside the installed skill')
    v,data = standalone()
    outputs = {f'{NAME}-{v}.zip':data}
    if not args.standalone_only:
        outputs[f'{NAME}-skill-{v}.zip'] = repo_archive()
    checksums = ''.join(digest(v)+'  '+k+'\n' for k,v in outputs.items())
    outputs['SHA256SUMS'] = checksums.encode('ascii')
    args.out.mkdir(exist_ok=False,parents=True)
    for file,data in outputs.items():
        with (args.out/file).open('xb') as f:
            f.write(data)
    print(checksums,end='')


if __name__=='__main__':
    main()
