"""Exercise local reference triage through the same command the agent uses."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageOps

try:
    import cv2
    HAS_SIFT = hasattr(cv2, 'SIFT_create')
except (ImportError, OSError):
    HAS_SIFT = False

BASE = Path(__file__).resolve().parents[1]
CLI = BASE/'skills/photo-clue/scripts/photo_clue.py'
BRIDGE = BASE/'examples/bridge'
ARCH = BASE/'examples/arch'


class Rank(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.photo = BRIDGE/'photo.png'
        self.other = BRIDGE/'near.jpg'

    def run_cli(self, *args, ok=True, env=None, flags=(), stdin=None):
        p = subprocess.run([sys.executable, '-B', *flags, CLI, *args], cwd=self.root,
                           capture_output=True, encoding='utf8', env=env, input=stdin)
        self.assertNotIn('Traceback', p.stderr)
        self.assertEqual(p.returncode == 0, ok, p.stderr+p.stdout)
        return p.stdout if ok else p.stderr

    def test_basic_screen_groups_copies_retains_every_source_and_preserves_order(self):
        with Image.open(self.photo) as im:
            ImageOps.mirror(im.convert('RGB')).resize((560, 370)).save(self.root/'翻转.jpg', quality=90)
        shutil.copyfile(self.other, self.root/'again.jpg')
        out = json.loads(self.run_cli('rank', self.photo, self.photo, self.other, '翻转.jpg',
                                     'again.jpg', BRIDGE/'day.jpg', '--basic', '--report', 'triage.json'))
        self.assertEqual(out, json.loads((self.root/'triage.json').read_text('utf8')))
        self.assertNotIn(str(BASE), str(out))
        self.assertEqual(out['method'], 'thumbnails')
        self.assertEqual(out['input']['sha256'], sha256(self.photo.read_bytes()).hexdigest())
        rows = out['results']
        self.assertEqual([r['index'] for r in rows], [2, 5, 1, 3, 4])
        self.assertEqual([r['copy_of'] for r in rows], [None, None, 0, 0, 2])
        self.assertEqual([r['copy_reason'] for r in rows[2:]], ['same_file','similar_thumbnail','same_file'])
        self.assertTrue(rows[3]['mirrored'])
        for row in rows:
            for key in ('inliers', 'matches', 'coverage', 'priority', 'corner_inliers', 'review_inliers'):
                self.assertIsNone(row[key])
            self.assertNotIn('probability', row)

    def test_no_opencv_keeps_the_queue_and_no_pillow_gives_a_clear_message(self):
        (self.root/'cv2.py').write_text('raise ImportError("no native library")', 'utf8')
        env = dict(os.environ, PYTHONPATH=str(self.root))
        out = json.loads(self.run_cli('rank', self.photo, self.other, '--report', 'review.json', env=env))
        self.assertEqual(out['method'], 'thumbnails')
        self.assertIsNone(out['results'][0]['inliers'])
        self.assertIn('OpenCV', out['notice'])
        err = self.run_cli('rank', self.photo, self.other, flags=['-S'], ok=False)
        self.assertIn('Pillow', err)
        self.assertIn('vision-enabled', self.run_cli('doctor','analysis',flags=['-S']))

    def test_invalid_media_and_existing_outputs_never_overwrite_files(self):
        target = self.root/'keep.json'
        target.write_bytes(b'untouched')
        self.assertIn('exists', self.run_cli('rank', self.photo, self.other, '--report', target, ok=False))
        self.assertEqual(target.read_bytes(), b'untouched')
        for bad in [target, 'https://example.org/image.png', self.root]:
            self.run_cli('rank', self.photo, self.other, bad, '--report', 'review.json', ok=False)
            self.assertFalse((self.root/'review.json').exists())
        self.run_cli('rank', self.photo, self.other, '--report', 'report.jpg', ok=False)
        self.assertFalse((self.root/'report.jpg').exists())

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_transformed_copies_are_not_extra_votes_and_a_flat_image_stays_in_the_queue(self):
        with Image.open(self.photo) as im:
            crop = im.convert('RGB').rotate(3, Image.Resampling.BICUBIC).crop((190, 148, 875, 612))
            crop.thumbnail((425, 390))
            crop.save(self.root/'crop.jpg', quality=74)
            ImageOps.mirror(crop).save(self.root/'flip.png')
        Image.new('RGB', (200, 180), '#474747').save(self.root/'flat.png')
        data = json.loads(self.run_cli('rank', self.photo, 'flat.png', 'crop.jpg', self.other, 'flip.png'))
        self.assertEqual(data['method'], 'sift')
        rows = data['results']
        self.assertEqual({r['index'] for r in rows}, {1, 2, 3, 4})
        copies = {r['index']:r for r in rows if r['copy_of'] is not None}
        self.assertEqual(set(copies), {2, 4})
        for index, item in copies.items():
            self.assertEqual(item['copy_of'], 0)
            self.assertEqual(item['copy_reason'], 'aligned_pixels')
            self.assertEqual(item['mirrored'], index == 4)
            self.assertFalse(item['priority'])
            self.assertGreater(item['inliers'], 15)
            self.assertLess(item['alignment']['mae'], 6)
        blank = next(r for r in rows if r['index']==1)
        self.assertEqual(blank['inliers'], 0)
        self.assertFalse(blank['priority'])

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_shared_corner_artwork_cannot_outrank_the_actual_scene(self):
        import random
        rng = random.Random(58)
        # Textured patches model a common publisher graphic and three scene details.
        # No third-party images or fonts are necessary to reproduce the failure.
        def patch(w,h):
            return Image.frombytes('L',(w,h),rng.randbytes(w*h)).resize((2*w,2*h),Image.Resampling.BICUBIC)
        logo = patch(78,49)
        details = [patch(21,21) for i in range(3)]
        def fixture(name, color, corner=None, scene=False):
            photo=Image.new('L',(720,480),color)
            if corner:
                photo.paste(logo,corner)
            if scene:
                for xy,detail in zip([(155,173),(314,358),(518,231)],details):
                    photo.paste(detail,xy)
            photo.save(self.root/name)
        fixture('input.png',40,(551,369),True)
        fixture('bottom.png',105,(551,369))
        fixture('top.png',153,(12,12))
        fixture('scene.png',198,scene=True)
        brief=json.loads(self.run_cli('rank','input.png','bottom.png','top.png','scene.png',
                                     '--sheet','private.png','--report','full.json','--brief'))
        rows=json.loads((self.root/'full.json').read_text('utf8'))['results']
        self.assertEqual(brief['review_first'][0],3)
        self.assertEqual(brief['corner_flags'],2)
        self.assertEqual(brief['marked'],1)
        self.assertEqual(set(brief['review_first']),{1,2,3})
        best=rows[0]
        self.assertEqual(best['review_inliers'],best['inliers'])
        self.assertGreaterEqual(len(best['points']),2)
        for row in rows[1:]:
            self.assertGreater(row['inliers'],best['inliers'])
            self.assertGreater(row['corner_inliers'],0)
            self.assertEqual(row['review_inliers'],row['inliers']-row['corner_inliers'])
            self.assertIsNone(row['copy_of'])
            self.assertFalse(row['priority'])
            self.assertEqual(row['points'],[])

        # A local detail moving into the middle of the other view is not a shared corner.
        fixture('middle.png',125,(278,200))
        other=json.loads(self.run_cli('rank','input.png','middle.png'))['results'][0]
        self.assertEqual(other['corner_inliers'],0)
        self.assertGreater(other['review_inliers'],best['inliers'])
        self.assertEqual(other['inliers'],other['review_inliers'])

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_changed_scene_requires_review_even_when_geometry_agrees(self):
        with Image.open(self.photo) as im, Image.open(self.other) as replacement:
            edited = im.convert('RGB')
            # Simulate changed surroundings with a controlled patch, not a new real-world capture.
            edited.paste(replacement.resize((580, 720)), (0, 0))
            edited.save(self.root/'different.png')
        data = json.loads(self.run_cli('rank', self.photo, self.other, 'different.png'))
        best, second = data['results']
        self.assertEqual(best['index'], 2)
        self.assertTrue(best['priority'])
        self.assertIsNone(best['copy_of'])
        self.assertGreater(best['inliers'], second['inliers'])
        self.assertGreater(best['alignment']['mae'], 10)
        self.assertNotIn('independent', best)

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_a_simple_exposure_shift_is_still_a_copy(self):
        with Image.open(self.photo) as im:
            im.convert('RGB').point(lambda v: min(255, v+22)).save(self.root/'lighter.png')
        data = json.loads(self.run_cli('rank', self.photo, 'lighter.png'))
        self.assertEqual(data['results'][0]['copy_of'], 0)

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_cross_check_spots_a_crop_of_another_reference_by_argument_number(self):
        with Image.open(self.other) as im:
            im.crop((220,190,980,680)).save(self.root/'detail.png')
        data = json.loads(self.run_cli('rank', self.photo, self.other, 'detail.png', '--cross-check'))
        self.assertEqual(data['results'][1]['copy_of'], 1)
        self.assertEqual(data['results'][1]['copy_reason'], 'aligned_pixels')
        self.assertFalse(data['results'][1]['priority'])

    def bridge_plan(self, new_source):
        plan = json.loads((BRIDGE/'plan.json').read_text('utf8'))
        for name in ['photo.png', *plan['case']['sources']]:
            if name != 'day.jpg':
                shutil.copyfile(BRIDGE/name, self.root/name)
        path = self.root/'day.jpg'
        new_source.save(path, quality=87)
        plan['case']['sources']['day.jpg']['sha256'] = sha256(path.read_bytes()).hexdigest()
        (self.root/'plan.json').write_text(json.dumps(plan), 'utf8')

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_export_rechecks_the_actual_crop_even_if_the_catalog_calls_it_independent(self):
        with Image.open(self.photo) as photo:
            self.bridge_plan(photo.convert('RGB').crop((180,110,895,560)))
        msg = self.run_cli('cards', 'plan.json', '--out', 'pages', ok=False)
        self.assertIn('day.jpg', msg)
        self.assertIn('aligned_pixels', msg)
        self.assertFalse((self.root/'pages').exists())

    def test_two_renamed_views_cannot_serve_as_both_confirmation_and_counterexample(self):
        with Image.open(self.other) as photo:
            self.bridge_plan(photo.convert('RGB'))
        msg = self.run_cli('check', 'plan.json', '--evidence', ok=False)
        self.assertIn('independent view', msg)
        self.assertIn('near.jpg', msg)
        self.assertIn('day.jpg', msg)

    def test_evidence_audit_says_how_far_copy_screening_went(self):
        self.run_cli('check', BRIDGE/'plan.json', '--evidence', '--report', 'report.json')
        audit = json.loads((self.root/'report.json').read_text('utf8'))['evidence']['copy_screen']
        self.assertEqual(audit['method'], 'sift' if HAS_SIFT else 'thumbnails')
        self.assertEqual(audit['cross_check'], HAS_SIFT)
        self.assertEqual(audit['references'], 3)
        self.assertNotIn(str(BRIDGE), str(audit))

    def test_review_sheet_uses_argument_ids_and_never_writes_into_a_source(self):
        with Image.open(self.photo) as im:
            im.save(self.root/'keep.png')
        before = (self.root/'keep.png').read_bytes()
        self.run_cli('rank', self.photo, 'keep.png', '--sheet', 'keep.png', '--report', 'report.json', ok=False)
        self.assertEqual((self.root/'keep.png').read_bytes(), before)
        self.assertFalse((self.root/'report.json').exists())
        self.run_cli('rank', self.photo, 'keep.png', '--sheet', 'proof.jpg', ok=False)
        self.assertFalse((self.root/'proof.jpg').exists())
        data = json.loads(self.run_cli('rank', self.photo, 'keep.png', self.other, '--basic',
                                      '--sheet', 'sheet.png', '--report', 'report.json'))
        self.assertEqual(data['sheet_order'], [2, 1])
        with Image.open(self.root/'sheet.png') as proof:
            self.assertEqual(proof.size, (1040, 796))
            self.assertFalse(proof.getexif())
            self.assertGreater(len(proof.convert('L').getcolors(256)), 128)
        for row in data['results']:
            self.assertEqual(row['points'], [])

    @unittest.skipUnless(HAS_SIFT, 'optional OpenCV')
    def test_mirrored_crop_marks_are_in_the_unflipped_files_coordinates(self):
        with Image.open(self.photo) as im:
            ImageOps.mirror(im.crop((200, 90, 900, 630))).save(self.root/'flip.png')
        data = json.loads(self.run_cli('rank', self.photo, 'flip.png', '--sheet', 'proof.png'))
        row = data['results'][0]
        self.assertTrue(row['mirrored'])
        self.assertEqual(len(row['points']), 3)
        for (x, y), (u, v) in row['points']:
            for z in [x, y, u, v]:
                self.assertTrue(0 < z < 1)
            self.assertAlmostEqual(1100*x, 900-700*u, delta=4)
            self.assertAlmostEqual(720*y, 90+540*v, delta=4)

    def test_no_locations_or_ambiguous_filenames_leak_into_the_sheet(self):
        d = self.root/'sibling'
        d.mkdir()
        shutil.copyfile(self.other, d/'image.jpg')
        shutil.copyfile(BRIDGE/'day.jpg', self.root/'image.jpg')
        data = json.loads(self.run_cli('rank', self.photo, 'image.jpg', d/'image.jpg', '--basic',
                                      '--sheet', 'proof.png'))
        self.assertNotIn('sibling', str(data))
        self.assertEqual(data['sheet_order'], [1, 2])
        self.assertNotEqual(data['results'][0]['sha256'], data['results'][1]['sha256'])

    def test_tiny_source_images_and_a_small_native_library_do_not_crash(self):
        Image.new('RGB',(1,2),'orange').save(self.root/'tiny.png')
        data = json.loads(self.run_cli('rank', self.photo, 'tiny.png'))
        self.assertFalse(data['results'][0]['priority'])
        self.assertEqual(data['results'][0]['points'], [])
        (self.root/'cv2.py').write_text('class error(Exception): pass\ndef SIFT_create(**kwargs): raise error("no SIFT here")', 'utf8')
        env = dict(os.environ, PYTHONPATH=str(self.root))
        data = json.loads(self.run_cli('rank', self.photo, self.other, env=env))
        self.assertEqual(data['method'], 'thumbnails')

    def test_large_batches_keep_results_but_sheet_and_pairwise_modes_request_a_shortlist(self):
        refs = [self.other]*17
        data = json.loads(self.run_cli('rank', self.photo, *refs, '--basic'))
        self.assertEqual(len(data['results']), 17)
        self.assertTrue(all(r['copy_of']==1 for r in data['results'][1:]))
        for flags in (['--cross-check'], ['--sheet', 'sheet.png']):
            self.assertIn('shortlist', self.run_cli('rank', self.photo, *refs, *flags, ok=False))
            self.assertFalse((self.root/'sheet.png').exists())

    def test_local_list_matches_direct_arguments_even_outside_its_directory(self):
        folder = self.root/'local sources'
        folder.mkdir()
        for path, name in [(self.other, 'ref 01.jpg'), (self.photo, '镜像检查.png')]:
            shutil.copyfile(path, folder/name)
        names = 'ref 01.jpg\r\n镜像检查.png\r\nref 01.jpg\r\n'
        (folder/'refs.txt').write_bytes(names.encode('utf-8-sig'))
        direct = self.run_cli('rank', self.photo, *[folder/n for n in names.splitlines()], '--basic')
        listed = self.run_cli('rank', self.photo, '--list', folder/'refs.txt', '--basic')
        streamed = self.run_cli('rank', self.photo, '--list', '-', '--basic',
                                stdin=''.join('local sources/'+n+'\n' for n in names.splitlines()))
        self.assertEqual(json.loads(direct), json.loads(listed))
        self.assertEqual(json.loads(listed), json.loads(streamed))
        self.assertEqual([r['copy_of'] for r in json.loads(listed)['results']], [None, 0, 1])

    def test_list_rejects_unrequested_paths_or_ambiguous_sources_before_writing(self):
        folder = self.root/'local'
        folder.mkdir()
        shutil.copyfile(self.other, self.root/'outside.jpg')
        shutil.copyfile(self.other, folder/'ok.jpg')
        for line in ['../outside.jpg', 'https://example.org/photo.jpg', '/absolute.png',
                     str(self.photo), r'C:\fake.jpg', r'..\outside.jpg', 'missing.jpg']:
            (folder/'refs.txt').write_text('ok.jpg\n'+line, 'utf8')
            err = self.run_cli('rank', self.photo, '--list', folder/'refs.txt', '--report', 'bad.json', ok=False)
            self.assertIn('line 2', err)
            self.assertFalse((self.root/'bad.json').exists())
        self.assertIn('one or more', self.run_cli('rank', self.photo, '--list', '-', stdin='\n  ', ok=False))
        self.assertIn('one or more', self.run_cli('rank', self.photo, ok=False))
        self.assertIn('either', self.run_cli('rank', self.photo, self.other, '--list', '-', stdin='', ok=False))

    def test_list_handles_paths_longer_than_a_windows_command_line(self):
        label = '一段比较长的名称 '*5 + 'a.jpg'
        Image.new('RGB', (18, 20), '#ddeeff').save(self.root/label)
        lines = (label+'\n')*800
        self.assertGreater(len(lines), 32767)
        data = json.loads(self.run_cli('rank', self.photo, '--basic', '--list', '-', stdin=lines))
        self.assertEqual(len(data['results']), 800)
        self.assertEqual(data['results'][-1]['copy_of'], 1)

    def test_short_summary_leaves_a_complete_reusable_report(self):
        for name in ('one','two'):
            shutil.copyfile(self.other, self.root/(name+'.jpg'))
        raw = 'one.jpg\ntwo.jpg\n'*12
        info = json.loads(self.run_cli('rank', self.photo, '--basic', '--list', '-', '--brief',
                                      '--report', 'all.json', stdin=raw))
        data = json.loads((self.root/'all.json').read_text('utf8'))
        self.assertEqual(len(data['results']), 24)
        self.assertEqual(info['total'], 24)
        self.assertEqual(info['copy_flags'], {'same_file':23})
        self.assertEqual(info['review_first'], [1])
        self.assertEqual(info['source_first'], [])
        self.assertIsNone(info['marked'])
        self.assertNotIn('results', info)
        self.assertNotIn('one.jpg', str(info))
        self.assertIn('--report', self.run_cli('rank', self.photo, self.other, '--brief', ok=False))

    def test_source_leads_are_visible_separately_from_potentially_independent_views(self):
        with Image.open(self.photo) as im:
            ImageOps.mirror(im).save(self.root/'mirror.png')
        args=['rank', self.photo, self.other, self.other, BRIDGE/'wide.jpg', 'mirror.png',
              'mirror.png', self.photo, self.photo, BRIDGE/'day.jpg', '--basic']
        full=json.loads(self.run_cli(*args))
        brief=json.loads(self.run_cli(*args,'--brief','--report','list.json'))
        self.assertEqual(brief['review_first'],[1,3,8])
        self.assertEqual(brief['source_first'],[6,4])  # The byte-identical file precedes the mirror.
        self.assertNotIn('mirror.png',str(brief))
        self.assertNotIn(full['input']['sha256'],str(brief))
        self.assertEqual(full,json.loads((self.root/'list.json').read_text('utf8')))

    def test_short_report_keeps_only_five_distinct_input_variants_with_no_other_views(self):
        names=[]
        with Image.open(self.photo) as im:
            for i in range(7):
                names.append(f'one-{i}.png')
                im.convert('RGB').resize((460+i,270)).save(self.root/names[-1])
        brief=json.loads(self.run_cli('rank',self.photo,*names,'--basic','--brief','--report','list.json'))
        self.assertEqual(brief['source_first'],[1,2,3,4,5])
        self.assertEqual(brief['review_first'],[])
        self.assertEqual(brief['total'],7)
        self.assertEqual(len(json.loads((self.root/'list.json').read_text('utf8'))['results']),7)
        exact=json.loads(self.run_cli('rank',self.photo,*names,self.photo,'--basic','--brief','--report','exact.json'))
        self.assertEqual(exact['source_first'],[8,1,2,3,4])

    def test_long_list_draws_the_short_report_with_original_ids_and_keeps_all_rows(self):
        for src,name in [(self.photo,'original.png'),(self.other,'one.jpg'),(BRIDGE/'day.jpg','two.jpg')]:
            shutil.copyfile(src,self.root/name)
        paths='one.jpg\n'*21+'original.png\n'+'two.jpg\n'*9
        brief=json.loads(self.run_cli('rank',self.photo,'--list','-','--basic','--brief','--sheet','short.png',
                                     '--report','all.json',stdin=paths))
        full=json.loads((self.root/'all.json').read_text('utf8'))
        self.assertEqual(brief['review_first'],[1,23])
        self.assertEqual(brief['source_first'],[22])
        self.assertEqual(brief['sheet_order'],[1,23,22])
        self.assertEqual(full['sheet_order'],brief['sheet_order'])
        self.assertEqual(len(full['results']),31)
        with Image.open(self.root/'short.png') as im:
            self.assertEqual(im.height,56+370*3)
        self.assertIn('shortlist',self.run_cli('rank',self.photo,'--list','-','--cross-check','--brief',
                                             '--report','denied.json','--sheet','denied.png',stdin=paths,ok=False))
        self.assertFalse((self.root/'denied.png').exists())
        self.assertFalse((self.root/'denied.json').exists())

    def test_short_reports_preserve_small_sheets_and_long_all_copy_lists(self):
        for k in (4,20):
            info=json.loads(self.run_cli('rank',self.photo,*([self.photo]*k),'--basic','--brief',
                                         '--sheet',f'{k}.png','--report',f'{k}.json'))
            self.assertEqual(info['sheet_order'],list(range(1,k+1)) if k==4 else [1])
            self.assertEqual(info['source_first'],[1])
            self.assertEqual(info['review_first'],[])

    @unittest.skipUnless(HAS_SIFT, 'needs local OpenCV')
    def test_a_crop_and_another_encoding_of_its_full_photo_stay_in_the_source_queue(self):
        with Image.open(BRIDGE/'day.jpg') as im:
            w,h=im.size
            im.crop((w//5,h//5,w*4//5,h*4//5)).save(self.root/'input.png')
            im.convert('RGB').save(self.root/'print.jpg',quality=95)
        brief=json.loads(self.run_cli('rank','input.png',self.other,BRIDGE/'day.jpg','print.jpg',
                                     self.other,'--brief','--report','list.json'))
        self.assertEqual(brief['source_first'],[2,3])
        self.assertEqual(brief['review_first'],[1])
        full=json.loads((self.root/'list.json').read_text('utf8'))
        self.assertEqual(brief['marked'],sum(bool(r['points']) and r['copy_of'] is None for r in full['results']))

    def test_non_image_diagnostic_identifies_the_corrupt_item_without_leaving_a_partial_report(self):
        shutil.copyfile(self.other, self.root/'ok.jpg')
        (self.root/'unavailable.jpg').write_bytes(b'Not an image')
        err = self.run_cli('rank', self.photo, '--list', '-', '--report', 'result.json', ok=False,
                           stdin='ok.jpg\nunavailable.jpg\n')
        self.assertIn('Reference 2', err)
        self.assertFalse((self.root/'result.json').exists())

    def test_batch_preserves_the_original_when_an_earlier_file_is_itself_an_input_copy(self):
        with Image.open(self.photo) as im:
            ImageOps.mirror(im).save(self.root/'ref.png')
        shutil.copyfile(self.root/'ref.png', self.root/'copy.png')
        rows = json.loads(self.run_cli('rank', self.photo, 'ref.png', 'copy.png', '--basic'))['results']
        self.assertEqual([r['copy_of'] for r in rows], [0, 1])
        self.assertEqual([r['copy_reason'] for r in rows], ['similar_thumbnail','same_file'])
