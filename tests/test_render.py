"""Exercise output contracts, mobile geometry and old plan compatibility offline."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from PIL import Image, ImageChops

BASE = Path(__file__).resolve().parents[1]
SCRIPTS = BASE/'skills/photo-clue/scripts'
sys.path.insert(0,str(SCRIPTS))
from composition import Page, proof
from plan import choose_font, read_plan, source, typeset
from safe import Profile, Audit, project

ARCH = BASE/'examples/arch'
RUN = SCRIPTS/'photo_clue.py'


class Rendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.font = choose_font(None,'图像线索 ABC 0123')

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.scene = {'image':'photo.jpg','title':'A place','caption':'Look at the arch.','seconds':1}
        shutil.copyfile(ARCH/'photo.jpg',self.work/'photo.jpg')

    def plan(self,*scenes):
        path = self.work/'plan.json'
        path.write_text(json.dumps({'scenes':scenes}),encoding='utf8')
        return path

    def run_cli(self,*args,success=True,legacy=False):
        cli = SCRIPTS/'render.py' if legacy else RUN
        result = subprocess.run([sys.executable,'-B',cli,*args],cwd=self.work,
                                encoding='utf8',capture_output=True)
        self.assertEqual(result.returncode==0,success,result.stderr+result.stdout)
        self.assertNotIn('Traceback',result.stderr)
        return result

    def test_viewport_projection(self):
        self.assertEqual(project(720,1280,[390,844,'fit'],[16,104,68,168]),(30,53,594,1108))
        self.assertEqual(project(720,1280,[390,844,'fill'],[16,104,68,168]),(89,158,552,1025))

    def test_body_of_every_page_not_just_first(self):
        original = (ARCH/'photo.jpg').read_bytes()
        for name in ['xhs','wechat','vertical','douyin']:
            profile = Profile(name)
            audit = Audit(profile)
            scenes = read_plan(ARCH/'plan.json')
            for i,s in enumerate(scenes,1):
                page = Page(ARCH,s,self.font,profile,i,len(scenes))
                for t in range(s['frames']):
                    page.frame(audit,t/(s['frames']-1),False)
                self.assertIn(f'{i:02}/caption.0',audit.elements)
                for key in ('title.0','section.0','page.0','caption.0'):
                    item = audit.elements[f'{i:02}/'+key]
                    self.assertEqual(item['count'],s['frames'])
                    self.assertGreaterEqual(item['font_px'],39)
            self.assertEqual(audit.frames,sum(v['frames'] for v in scenes))
        self.assertEqual(original,(ARCH/'photo.jpg').read_bytes())

    def test_full_view_moves_without_losing_either_image_edge(self):
        scene = read_plan(self.plan(self.scene))[0]
        profile = Profile('vertical')
        page = Page(self.work,scene,self.font,profile,1,1)
        lens = page.lenses[0]
        self.assertLess(lens.transform(0)[0],lens.transform(1)[0])
        for i in range(30):
            z,x,y = lens.transform(i/29)
            profile.assert_clear((x,y,x+z*lens.image.width,y+z*lens.image.height),'entire view')

    def test_vertical_photo_right_corner_and_long_text(self):
        with Image.new('RGB',(433,1200),'#275163') as im:
            im.save(self.work/'tall.png')
        s = dict(self.scene,image='tall.png',box=[.76,.006,.999,.21],trace=[[.78,.18],[.96,.014]])
        scene = read_plan(self.plan(s))[0]
        for name in ['vertical','xhs','wechat']:
            profile = Profile(name)
            page = Page(self.work,scene,self.font,profile,1,1)
            audit = Audit(profile)
            for i in range(76):
                page.frame(audit,i/75,False)
            self.assertEqual(audit.elements['01/image.subject']['count'],76)
        for extra in [dict(theme='white-paper'),dict(marks=[{'at':[.12,.4],'text':'side'}],
                        focus=[.4,.4,.6,.6]),dict(gallery=[{'image':'a','label':'Z'*100},
                        {'image':'b','label':'B'}])]:
            with self.assertRaises(ValueError):
                read_plan(self.plan(dict(self.scene,**extra)))
        with self.assertRaises(ValueError):
            typeset(self.font,'yes\nno\nyes',400,48,39,2)

    def test_guard_rejects_notch_controls_and_overlapping_text(self):
        audit = Audit(Profile('vertical')); audit.begin(1)
        for b in [(180,30,380,86),(650,710,882,815),(210,1380,700,1490)]:
            with self.assertRaises(ValueError):
                audit.mark('outside',b)
        audit.mark('first',(321,402,500,450),44)
        with self.assertRaises(ValueError):
            audit.mark('second',(330,406,512,461),44)
        with self.assertRaises(ValueError):
            audit.mark('too-small',(330,510,420,551),33)

    def test_markers_avoid_subject(self):
        scene = read_plan(ARCH/'one.json')[0]
        for name in ('xhs','wechat','vertical'):
            p = Profile(name)
            page = Page(ARCH,scene,self.font,p,1,1)
            a = Audit(p)
            img = page.frame(a,1)
            lens = page.lenses[0]
            z,x,y = lens.transform(1)
            self.assertEqual(len(page.notes),2)
            for box,wire,pin,end,spec in page.notes:
                for l,t,r,b in scene['keep_clear']:
                    left,top,right,bottom = (l*lens.image.width*z+x,t*lens.image.height*z+y,
                                             r*lens.image.width*z+x,b*lens.image.height*z+y)
                    self.assertTrue(box[2]<=left or box[0]>=right or box[3]<=top or box[1]>=bottom)
            annotated = proof(img,p)
            self.assertIsNotNone(ImageChops.difference(img,annotated).getbbox())
            self.assertEqual(img.getpixel((475,750)),annotated.getpixel((475,750)))

    def test_pair_preserves_middle_difference(self):
        shutil.copyfile(self.work/'photo.jpg',self.work/'b.jpg')
        s = dict(self.scene,other='b.jpg',box=[.1,.1,.8,.84],other_box=[.15,.1,.88,.89],
                 points=[[.13,.18],[.30,.66],[.68,.79]])
        p = Profile('vertical')
        page = Page(self.work,read_plan(self.plan(s))[0],self.font,p,1,1)
        a = Audit(p)
        for frame in range(30):
            page.frame(a,frame/29,False)
        positions=[]
        for lens in page.lenses:
            z,x,y = lens.transform(1.)
            positions.append([pt*z+x for pt in lens.points])
        self.assertAlmostEqual(positions[0][0],positions[1][0])
        self.assertAlmostEqual(positions[0][-1],positions[1][-1])
        self.assertGreater(abs(positions[0][1]-positions[1][1]),20)

    def test_wipe_gallery_and_old_preview(self):
        for name in ('a.jpg','b.jpg','c.jpg','d.jpg'):
            shutil.copyfile(self.work/'photo.jpg',self.work/name)
        compare = dict(self.scene,other='a.jpg',wipe=True,label='Input',other_label='美国国家公园管理局官网')
        candidates = [{'image':name+'.jpg','label':name} for name in 'abcd']
        choice = dict(self.scene,gallery=candidates,select=3)
        f = self.plan(compare,choice)
        self.run_cli(f,'--preview','--out','legacy.jpg',legacy=True)
        self.run_cli('check',f,'--report','audit.json')
        info = json.loads((self.work/'audit.json').read_text())
        self.assertIn('01/divider',info['elements'])
        self.assertIn('02/selection',info['elements'])
        self.assertEqual(info['transition_frames'],7)
        self.assertEqual(info['frames'],60)
        with Image.new('RGB',(60,70)) as im:
            im.save(self.work/'a.jpg')
        self.run_cli('check',f,success=False)

    def test_invalid_plan_or_unsafe_source_never_overwrites(self):
        target = self.work/'saved.png'
        target.write_bytes(b'private work')
        self.run_cli('image',ARCH/'one.json','--out',target,success=False)
        self.assertEqual(target.read_bytes(),b'private work')
        for extra in [dict(box=[.8,.1,.2,.9]),dict(keep_clear=[]),dict(select=1),
                      dict(gallery=[]),dict(marks=[{'at':[2,0],'text':'bad'}]),
                      dict(trace=[[0,0],[1,1]]),dict(seconds=300),dict(title='')]:
            with self.assertRaises(ValueError):
                read_plan(self.plan(dict(self.scene,**extra)))
        for path in ('../photo.jpg',str(ARCH/'photo.jpg')):
            with self.assertRaises(ValueError):
                source(self.work,path)
        with self.assertRaises(ValueError):
            typeset(self.font,'Too long for this space',62,46,39,1)

    def test_images_and_no_half_export(self):
        self.run_cli('image',ARCH/'one.json','--out','still.png')
        with Image.open(self.work/'still.png') as image:
            self.assertEqual(image.size,(1080,1440))
            self.assertFalse(image.getexif())
        self.run_cli('cards',self.plan(self.scene,dict(self.scene,image='missing.png')),
                     '--out','partial','--draft',success=False)
        self.assertFalse((self.work/'partial').exists())
        self.run_cli('cards',self.plan(self.scene,self.scene),'--out','out','--profile','wechat','--draft')
        self.assertEqual(sorted(f.name for f in (self.work/'out').iterdir()), ['01.png','02.png'])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
    def test_encode_and_probe_all_sound_modes(self):
        path = self.plan(dict(self.scene,box=[.02,.22,.42,.66]),self.scene)
        for mode in ('mute','effects','score'):
            self.run_cli('video',path,'--draft','--audio',mode,'--out',mode+'.mp4','--report',mode+'.json')
            data = json.loads((self.work/(mode+'.json')).read_text())
            self.assertEqual(data['evidence']['status'],'draft only')
            self.assertEqual(data['streams'][0]['color_space'],'bt709')
            self.assertEqual(data['frames'],60)
            self.assertEqual(data['transition_frames'],7)
            self.assertEqual(data['size'],[1080,1920])
            self.assertEqual(len(data['streams']),1 if mode=='mute' else 2)
            self.assertEqual(data['streams'][0]['nb_read_frames'],'60')


if __name__=='__main__':
    unittest.main()
