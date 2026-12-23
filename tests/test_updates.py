"""Standalone release tests. All remote responses are local fixtures."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'tools'))
from release import standalone
import bundle
import updates


class Releases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v,cls.data = standalone()
        cls.files = bundle.unpack(cls.data)
        cls.next = '4.10.0'
        cls.candidate = dict(cls.files)
        cls.candidate['VERSION'] = (cls.next+'\n').encode()
        cls.candidate['SKILL.md'] = cls.candidate['SKILL.md'].replace(cls.v.encode(),cls.next.encode())
        cls.candidate['FILES.json'] = json.dumps(bundle.manifest(cls.candidate)).encode()
        cls.payload = bundle.pack(cls.candidate)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root/'项目'/'photo-clue'
        with zipfile.ZipFile(io.BytesIO(self.data)) as z:
            z.extractall(self.home.parent)
        self.new = self.root/'new.zip'
        self.new.write_bytes(self.payload)
        self.state = self.root/'state'
        env = patch.dict(os.environ,PHOTO_CLUE_OFFLINE='0',PHOTO_CLUE_STATE_DIR=str(self.state))
        env.start()
        self.addCleanup(env.stop)

    def cli(self,*args,success=True):
        result = subprocess.run([sys.executable,'-S',self.home/'scripts/photo_clue.py',*args],
                                cwd=self.root,capture_output=True,encoding='utf8')
        self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
        self.assertNotIn('Traceback',result.stderr)
        return result.stdout+result.stderr

    def test_deterministic_minimal_release(self):
        self.assertEqual(self.data,standalone()[1])
        self.assertEqual(bundle.snapshot(self.home), self.files)
        self.assertFalse(any(p.endswith(('.jpg','.png','.mp4','.wav')) for p in self.files))
        self.assertIn('vision-enabled',self.cli('doctor','analysis'))

    def test_ranking_files_are_mandatory_without_breaking_06_backups(self):
        for key in ('scripts/ranking.py','scripts/review_sheet.py','references/ranking.md'):
            self.assertIn(key, self.files)
            broken = dict(self.files)
            del broken[key]
            broken['FILES.json'] = json.dumps(bundle.manifest(broken)).encode()
            with self.assertRaisesRegex(ValueError,'Incomplete'):
                bundle.verify(broken)
        previous = {k:v for k,v in self.files.items() if k not in bundle.RANKING}
        previous['VERSION'] = b'0.6.0\n'
        previous['SKILL.md'] = previous['SKILL.md'].replace(self.v.encode(), b'0.6.0')
        previous['FILES.json'] = json.dumps(bundle.manifest(previous)).encode()
        self.assertEqual(bundle.unpack(bundle.pack(previous)), previous)

    def test_investigation_is_required_only_for_new_standalone_bundles(self):
        self.assertIn('scripts/investigation.py',self.files)
        self.assertIn('references/investigation.md',self.files)
        for release in ('0.5.1','0.6.0'):
            older=dict(self.files)
            older['VERSION']=(release+'\n').encode()
            older['SKILL.md']=older['SKILL.md'].replace(self.v.encode(),release.encode())
            del older['scripts/investigation.py'],older['references/investigation.md']
            older['FILES.json']=json.dumps(bundle.manifest(older)).encode()
            if release=='0.5.1':
                self.assertEqual(bundle.unpack(bundle.pack(older)),older)
            else:
                with self.assertRaisesRegex(ValueError,'Incomplete'):
                    bundle.verify(older)

    def test_a_pre_evidence_backup_remains_restorable(self):
        old=dict(self.files)
        for key in ['scripts/evidence.py','scripts/sections.py','references/evidence.md']:
            old.pop(key)
        with self.assertRaises(ValueError):bundle.verify(old)
        old['VERSION']=b'0.3.0\n'
        old['SKILL.md']=old['SKILL.md'].replace(self.v.encode(),b'0.3.0')
        old['FILES.json']=json.dumps(bundle.manifest(old)).encode()
        self.assertEqual(bundle.unpack(bundle.pack(old)),old)
        old.pop('scripts/plan.py')
        with self.assertRaises(ValueError):bundle.verify(old)

    def test_offline_upgrade_and_rollback(self):
        os.environ['PHOTO_CLUE_OFFLINE']='1'
        self.assertIn('newer=True',self.cli('check-update','--from-zip',self.new))
        self.cli('update','--to',self.next,'--from-zip',self.new,success=False)
        self.assertEqual(bundle.snapshot(self.home),self.files)
        self.cli('update','--to',self.next,'--from-zip',self.new,'--confirm')
        self.assertEqual(bundle.snapshot(self.home),self.candidate)
        self.assertEqual(self.cli('version').strip(),self.next)
        backup = next((self.home.parent/'.photo-clue-history').glob('*.zip'))
        self.cli('rollback',backup,success=False)
        self.cli('rollback',backup,'--confirm')
        self.assertEqual(bundle.snapshot(self.home),self.files)
        self.assertEqual(self.cli('version').strip(),self.v)

    def test_abort_and_restore(self):
        original = Path.rename
        def failing(path,to):
            if path.name.startswith('.candidate-'):
                raise OSError('switch failed')
            return original(path,to)
        with patch.object(Path,'rename',failing),self.assertRaises(OSError):
            bundle.swap(self.home,self.candidate)
        self.assertEqual(bundle.snapshot(self.home),self.files)

    def test_no_local_modifications_lost(self):
        (self.home/'SKILL.md').write_text('my local notes',encoding='utf8')
        with self.assertRaises(ValueError):
            bundle.swap(self.home,self.candidate)
        self.assertEqual((self.home/'SKILL.md').read_text(),'my local notes')
        (self.home/'SKILL.md').write_bytes(self.files['SKILL.md'])
        (self.home/'project.jpg').write_bytes(b'keep')
        self.cli('update','--to',self.next,'--from-zip',self.new,'--confirm',success=False)
        self.assertEqual((self.home/'project.jpg').read_bytes(),b'keep')

    def test_version_and_payload(self):
        self.assertGreater(bundle.version('0.10.0'),bundle.version('0.9.9'))
        for s in ('2.0','x','1.0.0-beta','1.1.01'):
            with self.assertRaises(ValueError):
                bundle.version(s)
        with self.assertRaises(ValueError):
            bundle.verify(dict(self.files,VERSION=b'2.0.0'))
        self.cli('update','--to','2.0.0','--from-zip',self.new,'--confirm',success=False)
        self.assertEqual(bundle.snapshot(self.home),self.files)

    def test_managed_install_and_snapshot_rejection(self):
        other = self.root/'project'/'.agents'/'skills'/bundle.NAME
        other.parent.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(self.data)) as z:
            z.extractall(other.parent)
        (self.root/'project'/'skills-lock.json').write_text(json.dumps({'skills':{bundle.NAME:{}}}),encoding='utf8')
        self.assertTrue(bundle.managed(other))
        with self.assertRaises(ValueError):
            bundle.swap(other,self.candidate)
        self.assertEqual(bundle.snapshot(other),self.files)
        with self.assertRaises(ValueError):
            bundle.swap(self.home,self.files)

    def test_reject_bad_archives(self):
        for name in ('photo-clue/../extra','photo-clue/C:/tmp','photo-clue/AUX','other/a.txt'):
            f = io.BytesIO()
            with zipfile.ZipFile(f,'w') as z:
                z.writestr(name,b'file')
            with self.assertRaises(ValueError):
                bundle.unpack(f.getvalue())
        with self.assertRaises(ValueError):
            bundle.unpack(b'not a zip')

    def test_update_check_does_not_download_behind_user(self):
        state = updates.state_path(self.home)
        output = io.StringIO()
        with redirect_stdout(output),patch.object(updates,'release',return_value=(self.next,{})) as network:
            updates.notify(self.home,True,100000)
            updates.notify(self.home,True,100010)
            self.assertEqual(network.call_count,1)
            updates.notify(self.home,True,200000)
            self.assertEqual(network.call_count,2)
            self.assertEqual(output.getvalue().count('→ '+self.next),1)
            self.cli('reminders','later')
            after = json.loads(state.read_text())['later']
            updates.notify(self.home,True,after-1)
            self.assertEqual(network.call_count,2)
            updates.notify(self.home,True,after+1)
            self.assertEqual(output.getvalue().count('→ '+self.next),2)
            self.cli('reminders','on')
            self.cli('reminders','skip',self.next)
            updates.notify(self.home,True,after+11)
            self.assertEqual(output.getvalue().count('→ '+self.next),2)
            self.cli('reminders','off')
            updates.notify(self.home,True,after+200000)
            self.assertEqual(network.call_count,4)
            updates.notify(self.home,False,after+200000)
            self.assertEqual(network.call_count,5)
        self.assertEqual(bundle.snapshot(self.home),self.files)

    def test_offline_and_network_failure(self):
        with patch.object(updates,'fetch',side_effect=TimeoutError()) as network:
            os.environ['PHOTO_CLUE_OFFLINE']='1'
            self.assertEqual(updates.notify(self.home,True,100000),0)
            network.assert_not_called()
            os.environ['PHOTO_CLUE_OFFLINE']='0'
            self.assertEqual(updates.notify(self.home,True,100001),0)
            self.assertEqual(updates.notify(self.home,True,100002),0)
            self.assertEqual(network.call_count,1)
        self.assertEqual(bundle.snapshot(self.home),self.files)

    def test_online_fixture_checks_digest_and_target(self):
        name = f'photo-clue-{self.next}.zip'
        url = updates.PAGE+f'/download/v{self.next}/'+name
        asset = {'name':name,'size':len(self.payload),'browser_download_url':url,
                 'digest':'sha256:'+bundle.digest(self.payload)}
        data = {'tag_name':'v'+self.next,'draft':False,'prerelease':False,'assets':[asset]}
        with patch.object(updates,'fetch',side_effect=[json.dumps(data).encode(),self.payload]) as mock:
            self.assertEqual(updates.download(self.next),self.candidate)
            self.assertEqual(mock.call_args.args[0],url)
        asset['digest']='sha256:missing'
        with patch.object(updates,'fetch',side_effect=[json.dumps(data).encode(),self.payload]):
            with self.assertRaises(ValueError):
                updates.download(self.next)
        data['prerelease']=True
        with patch.object(updates,'fetch',return_value=json.dumps(data).encode()):
            with self.assertRaises(ValueError):
                updates.release()


if __name__=='__main__':
    unittest.main()
