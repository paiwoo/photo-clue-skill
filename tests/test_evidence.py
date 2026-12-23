"""Regression tests for the gap between a plausible guess and a supported film."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageOps
BASE=Path(__file__).resolve().parents[1]
SCRIPTS=BASE/'skills/photo-clue/scripts'
sys.path.insert(0,str(SCRIPTS))
from evidence import review, read_case, distance
from plan import read_plan, choose_font
from safe import Profile, Audit
from composition import Page
from sections import sample

ARCH=BASE/'examples/arch'
CLI=SCRIPTS/'photo_clue.py'


class Evidence(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.file=self.root/'plan.json'
        self.plan=json.loads((ARCH/'plan.json').read_text('utf8'))
        self.case=self.plan['case']
        self.scenes=self.plan['scenes']
        for name in ['photo.jpg',*self.case['sources']]:
            shutil.copyfile(ARCH/name,self.root/name)

    def check(self):
        self.file.write_text(json.dumps(self.plan),'utf8')
        return review(self.root,read_plan(self.file),read_case(self.file))

    def cli(self,*args,ok=True):
        p=subprocess.run([sys.executable,'-B',CLI,*args],cwd=self.root,capture_output=True,encoding='utf8')
        self.assertNotIn('Traceback',p.stderr)
        self.assertEqual(p.returncode==0,ok,p.stderr+p.stdout)
        return p.stdout if ok else p.stderr

    def test_no_reveal_from_three_clues_or_a_credit_line(self):
        # Five shots, three details and an answer. No real comparison.
        self.plan={'scenes':[dict(image='photo.jpg',title=title,caption='Look here',seconds=3.72)
                             for title in ['Question','Top','Wall','Grass','A confident guess']]}
        self.plan['scenes'][-1]['evidence']=[dict(kind='source',name='A park',detail='Name only')]
        self.file.write_text(json.dumps(self.plan),'utf8')
        for kind,out in [('video','fail.mp4'),('cards','fail')]:
            self.assertIn('Missing case',self.cli(kind,self.file,'--out',out,ok=False))
            self.assertFalse((self.root/out).exists())
        self.cli('check',self.file,'--evidence',ok=False)
        self.assertIn('layout only',self.cli('check',self.file))
        self.assertIn('layout only',self.cli('image',self.file,'--scene','2','--out','one.png'))

    def link_record(self):
        from hashlib import sha256
        records=self.case['research']
        for row in records:
            row['finding']='unclear'
        for scene in self.scenes:
            if 'test' not in scene:
                continue
            test=scene['test']
            ref=self.case['sources'][scene['other']]['ref']
            row=next(r for r in records if r['ref']==ref)
            finding=test['finding']
            row.update(relation='independent',feature=test['feature'],
                       candidate='另一座石拱' if finding=='contrast' else '精致拱门',
                       finding='exclude' if finding=='contrast' else finding)
        self.case['investigation']=dict(scope='天然石拱', answer='精致拱门', candidates={'精致拱门':'','另一座石拱':''},
            input_sha256=sha256((self.root/self.case['input']).read_bytes()).hexdigest(),
            rounds=[dict(question='两只拱脚和顶部的形状是否相符？',through=len(records))])

    def test_a_different_input_cannot_inherit_a_landmark_claim_with_the_same_filename(self):
        self.link_record()
        self.assertEqual(self.check()['claims'][0]['text'],'精致拱门')
        self.case['investigation']['input_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'input photo'):
            self.check()

    def test_unresolved_conflict_blocks_a_definitive_video_or_carousel_before_export(self):
        self.link_record()
        self.case['research'].append(dict(route='核对异年实拍',candidate='精致拱门',feature='拱顶',
            finding='conflict',relation='independent',ref='local:second',result='拱顶突出方向相反'))
        self.case['investigation']['rounds'][0]['through']+=1
        self.file.write_text(json.dumps(self.plan),'utf8')
        for kind,dest in [('cards','pages'),('video','film.mp4')]:
            self.assertIn('disputed',self.cli(kind,self.file,'--out',dest,ok=False))
            self.assertFalse((self.root/dest).exists())

    def test_one_candidates_photo_cannot_prove_a_different_candidate(self):
        self.link_record()
        wrong=next(r for r in self.case['research'] if r.get('feature')=='左脚先收窄')
        # Already excluded, so the failure must be about the shot, not a tie between valid places.
        wrong['candidate']='另一座石拱'
        with self.assertRaisesRegex(ValueError,'same candidate'):
            self.check()
        wrong['candidate']='精致拱门'
        wrong['feature']='只有天空颜色相似'
        with self.assertRaisesRegex(ValueError,'same candidate'):
            self.check()

    def test_shared_or_unclear_features_cannot_be_the_second_decisive_check(self):
        self.link_record()
        self.case['claims'][0]['from']=[4,5]
        with self.assertRaisesRegex(ValueError,'second'):
            self.check()
        self.case['claims'][0]['from']=[3,5]
        self.assertEqual(len(self.check()['claims']),1)

    def test_a_blocked_page_cannot_stand_in_for_reviewing_an_alternative(self):
        self.link_record()
        row=next(r for r in self.case['research'] if r['ref']==self.case['sources']['turret.jpg']['ref'])
        row['finding']='blocked'
        with self.assertRaisesRegex(ValueError,'source'):
            self.check()
        row['finding']='shared'
        with self.assertRaisesRegex(ValueError,'alternative'):
            self.check()

    def test_a_recorded_but_open_gap_prevents_a_reveal_and_allows_an_open_report(self):
        self.link_record()
        self.case['investigation']['candidates']['精致拱门']='拱顶无法看清'
        with self.assertRaisesRegex(ValueError,'remaining'):
            self.check()
        del self.case['investigation']['answer']
        self.case['claims']=[{'scope':'open','text':'两处仍难区分','from':[3,4]}]
        self.case['limit']='拱顶无法看清'
        self.scenes[-1]=dict(image='photo.jpg',title='两处仍难区分',caption=self.case['limit'])
        self.assertEqual(self.check()['claims'][0]['scope'],'open')

    def test_a_helper_warning_is_also_checked_for_older_plans_without_an_investigation(self):
        for section in (self.plan,self.case):
            section['board']={'main_mismatch':'Different results'}
            with self.assertRaisesRegex(ValueError,'main_mismatch'):
                self.check()
            del section['board']
        self.assertEqual(self.check()['claims'][0]['scope'],'landmark')

    def test_distinct_bridges_can_disagree_on_the_same_detail(self):
        example=BASE/'examples/bridge/plan.json'
        case=read_case(example)
        case['investigation'].pop('same_view',None)  # Legacy plans can use a genuine contrast.
        case['claims'][0]['from']=[3,5]
        result=review(example.parent,read_plan(example),case)
        self.assertEqual(result['claims'][0]['text'],'贝济耶老桥')

    def test_a_verified_layout_must_be_cited_together_before_the_answer(self):
        plan=BASE/'examples/bridge/plan.json'
        case=read_case(plan)
        case['investigation']['same_view']=['小拱孔','长楼尽头']
        scenes=read_plan(plan)
        case['claims'][0]['from']=[3,5]
        with self.assertRaisesRegex(ValueError,'same_view'):
            review(plan.parent,scenes,case)
        case['claims'][0]['from']=[5,6]
        proof=review(plan.parent,scenes,case)['investigation']['same_view']
        self.assertEqual(proof,dict(reference='day.jpg',scenes=[5,6],features=['小拱孔','长楼尽头']))

    def test_a_film_must_show_the_actual_frame_checked_in_research(self):
        plan=BASE/'examples/bridge/plan.json'
        case=read_case(plan)
        case['investigation']['same_view']=['小拱孔','长楼尽头']
        source=case['sources']['day.jpg']
        for row in case['research']:
            if row['ref']==source['ref']:
                row.update(view='clip-2',frame_seconds=4.007)
        scenes=read_plan(plan)
        for clip,sec in [('clip-2',4.041),('clip-1',4.007)]:
            source.update(view=clip,frame_seconds=sec)
            with self.assertRaisesRegex(ValueError,'reference'):
                review(plan.parent,scenes,case)
        source.update(view='clip-2',frame_seconds=4.007)
        self.assertEqual(review(plan.parent,scenes,case)['investigation']['same_view']['scenes'],[5,6])

    def test_the_answer_waits_for_the_whole_layout_and_the_reviewed_photo(self):
        plan=BASE/'examples/bridge/plan.json'
        case=read_case(plan)
        scenes=read_plan(plan)
        scenes[4]['title']+='，这是贝济耶老桥'
        with self.assertRaisesRegex(ValueError,'reveal'):
            review(plan.parent,scenes,case)
        scenes=read_plan(plan)
        del case['sources']['day.jpg']['sha256']
        with self.assertRaisesRegex(ValueError,'sha256'):
            review(plan.parent,scenes,case)

    def test_two_files_under_one_link_cannot_substitute_for_a_single_photo(self):
        plan=BASE/'examples/bridge/plan.json'
        case=read_case(plan)
        case['investigation']['same_view']=['小拱孔','长楼尽头']
        scenes=read_plan(plan)
        scenes[3]=scenes[1]  # Retire the old comparison before reusing its file.
        scenes[5]['other']='wide.jpg'
        case['claims'][0]['from']=[5,6]
        case['sources']['wide.jpg']['ref']=case['sources']['day.jpg']['ref']
        case['sources']['wide.jpg']['view']=case['sources']['day.jpg']['view']
        with self.assertRaisesRegex(ValueError,'same_view'):
            review(plan.parent,scenes,case)

    def linked_bridge(self):
        path=BASE/'examples/bridge/plan.json'
        case=read_case(path)
        scenes=read_plan(path)
        full=['桥墩上方的小拱孔与大拱的相对位置','长楼尽头与右侧矮方塔的连接']
        for i,text in enumerate(full):
            case['research'][8+i]['feature']=text
            scenes[4+i]['test']['research_row']=9+i
        case['investigation']['same_view']=full
        return path.parent,scenes,case

    def test_long_observations_survive_short_subtitles_without_rewriting_research(self):
        root,scenes,case=self.linked_bridge()
        scenes[2]['test']['research_row']=7  # A contrast on another bridge.
        orig=copy.deepcopy(case)
        data=review(root,scenes,case)
        self.assertEqual(case,orig)
        self.assertEqual(data['investigation']['same_view']['features'],case['investigation']['same_view'])
        self.assertEqual(data['investigation']['same_view']['scenes'],[5,6])
        self.assertEqual(data['tests'][5]['feature'],'小拱孔')
        self.assertEqual(data['tests'][5]['research_row'],9)
        self.assertEqual(data['tests'][3]['research_row'],7)
        self.assertEqual(data['research'],case['research'])

    def test_a_short_cue_must_cite_its_own_observation_and_source(self):
        root,scenes,case=self.linked_bridge()
        for n in (0,True,'9',9.0,100,1,3,7,10,11):
            scenes[4]['test']['research_row']=n
            with self.subTest(n=n),self.assertRaisesRegex(ValueError,'research_row'):
                review(root,scenes,case)
        scenes[4]['test']['research_row']=9
        scenes[4]['test']['feature']='白天'
        with self.assertRaisesRegex(ValueError,'research_row'):
            review(root,scenes,case)
        scenes[4]['test']['feature']='小拱孔'
        scenes[4]['title']='先看这里'
        scenes[4]['caption']='桥墩上方'
        with self.assertRaisesRegex(ValueError,'actual title or caption'):
            review(root,scenes,case)

    def test_a_record_link_cannot_reuse_one_observation_as_two_features(self):
        root,scenes,case=self.linked_bridge()
        del case['investigation']['same_view']
        case['claims'][0]['from']=[5,6]
        scenes[5]['test']=dict(research_row=9,feature='桥墩',finding='match')
        scenes[5]['title']='看桥墩上方'
        with self.assertRaisesRegex(ValueError,'second|distinct'):
            review(root,scenes,case)

    def test_a_record_link_cannot_borrow_a_different_candidates_matching_row(self):
        root,scenes,case=self.linked_bridge()
        row=dict(case['research'][8],candidate='阿尔比老桥')
        case['research'].append(row)
        case['investigation']['rounds'][-1]['through']=12
        scenes[4]['test']['research_row']=12
        with self.assertRaisesRegex(ValueError,'candidate'):
            review(root,scenes,case)

    def test_a_linked_reveal_cannot_call_two_details_by_a_single_visible_name(self):
        root,scenes,case=self.linked_bridge()
        for offset in (0,1):
            scenes[4+offset]['test']['feature']='位置'
            scenes[4+offset]['title']='核对位置'
        case['research'][9]['feature']+='位置'
        case['investigation']['same_view'][1]+='位置'
        with self.assertRaisesRegex(ValueError,'distinct'):
            review(root,scenes,case)

    def test_short_cues_work_in_the_export_command_but_cannot_revive_old_counterevidence(self):
        root,scenes,case=self.linked_bridge()
        data=json.loads((root/'plan.json').read_text('utf8'))
        data['case']=case
        for name in [case['input'],*case['sources']]:
            shutil.copyfile(root/name,self.root/name)
        for n in (5,6):
            data['scenes'][n-1]['test']=scenes[n-1]['test']
        data['scenes'][2]['test']['research_row']=7
        self.file.write_text(json.dumps(data),'utf8')
        self.cli('check',self.file,'--evidence','--still','--report','audit.json')
        audit=json.loads((self.root/'audit.json').read_text('utf8'))['evidence']
        self.assertEqual(audit['research'],case['research'])
        self.assertEqual(audit['tests']['6']['research_row'],10)
        # A second copy of the finding is still active, but the cited one was resolved.
        issue=case['research'][6]
        case['research'].extend([dict(issue,ref='local:new-survey',finding='resolve',result='旧图的角度有遮挡'),
                                 dict(issue)])
        case['investigation']['rounds'][-1]['through']=13
        case['claims'][0]['from']=[5,6]  # The old comparison is still visible in scene 3.
        self.file.write_text(json.dumps(data),'utf8')
        self.assertIn('alternative',self.cli('cards',self.file,'--out','bad-pages',ok=False))
        self.assertFalse((self.root/'bad-pages').exists())

    def test_research_row_needs_a_record_and_cannot_substitute_a_new_frame(self):
        self.scenes[2]['test']['research_row']=1
        with self.assertRaisesRegex(ValueError,'investigation'):
            self.check()
        root,scenes,case=self.linked_bridge()
        case['sources']['day.jpg']['frame_seconds']=0
        with self.assertRaisesRegex(ValueError,'research_row'):
            review(root,scenes,case)
        del case['sources']['day.jpg']['frame_seconds']
        scenes[4]['test']['feature']='孔'
        with self.assertRaisesRegex(ValueError,'research_row'):
            review(root,scenes,case)

    def test_reveal_waits_for_the_cited_checks_in_screen_order(self):
        self.case['claims'][0]['from']=[6,5]
        self.scenes[5]['tag']='答案 · 精致拱门'
        with self.assertRaisesRegex(ValueError,'reveal.*6'):
            self.check()
        # With the contrast in scene 3, the match in 5 is enough.
        self.case['claims'][0]['from']=[6,5,3]
        self.check()

    def test_review_reports_decisions_without_copying_unrelated_notes(self):
        path=BASE/'examples/bridge/plan.json'
        case=read_case(path)
        case['prior']='Private clue, do not include in render audit'
        report=review(path.parent,read_plan(path),case)
        self.assertEqual(report['investigation']['answer'],'贝济耶老桥')
        self.assertEqual(report['investigation']['statuses']['阿尔比老桥'],'excluded')
        self.assertNotIn(case['prior'],json.dumps(report,ensure_ascii=False))

    def test_an_unfinished_investigation_does_not_become_a_reveal_at_render_time(self):
        plan=BASE/'examples/bridge/plan.json'
        case=read_case(plan)
        del case['investigation']['answer']
        case['investigation']['rounds'][-1]['stop']='exhausted'
        case['investigation']['next']='回看尚未核实的同向照片'
        with self.assertRaisesRegex(ValueError,'explicit answer'):
            review(plan.parent,read_plan(plan),case)

    def test_real_demo(self):
        data=self.check()
        self.assertEqual({t['finding'] for t in data['tests'].values()},{'match','unclear','contrast'})
        self.assertEqual(data['sources']['sunset.png']['frame_seconds'],4.007)
        self.assertEqual(data['sha256']['sunset.png'],self.case['sources']['sunset.png']['sha256'])

    def test_known_related_captures_cannot_be_relabelled_in_an_older_plan(self):
        item = self.case['sources']['joyce.jpg']
        record = next(row for row in self.case['research'] if row.get('ref')==item['ref'])
        for relation in ('same_series','same_photo'):
            record['relation'] = relation
            with self.assertRaisesRegex(ValueError, 'related capture'):
                self.check()

    def test_two_urls_from_one_capture_group_cannot_substitute_for_a_contrast(self):
        self.case['claims'][0]['from'] = [3, 5]
        refs = {self.case['sources'][self.scenes[n-1]['other']]['ref'] for n in (3, 5)}
        for row in self.case['research']:
            if row.get('ref') in refs:
                row['group'] = 'same-burst'
        with self.assertRaisesRegex(ValueError, 'second discriminating detail'):
            self.check()

    def test_references_do_not_substitute_for_investigation(self):
        initial=self.case['research']
        for log in ([],[dict(route='Opening the guide',ref='local:guide',result='')],initial[:1]):
            self.case['research']=log
            with self.assertRaisesRegex(ValueError,'research|Research'):self.check()

    def test_no_unseen_or_misidentified_sources(self):
        for key in ['ref','credit','use','relation','sha256']:
            log=self.case['sources']['carpenter.jpg']
            old=log[key]
            log[key]=''
            with self.assertRaises(ValueError):self.check()
            log[key]=old
        self.case['sources']['extra.jpg']=dict(log)
        with self.assertRaisesRegex(ValueError,'on screen'):self.check()

    def test_renamed_recompressed_and_flipped_photos_are_not_new_witnesses(self):
        path=self.root/'carpenter.jpg'
        self.case['sources']['carpenter.jpg'].pop('sha256')
        with Image.open(self.root/'photo.jpg') as im:
            for variant in ('copy','re-encode','mirror'):
                if variant=='copy':shutil.copyfile(self.root/'photo.jpg',path)
                elif variant=='mirror':ImageOps.mirror(im).save(path,quality=75)
                else:im.save(path,quality=69)
                with self.assertRaisesRegex(ValueError,'independent view'):self.check()

    def test_same_photo_confirms_only_what_the_caption_says(self):
        shutil.copyfile(self.root/'photo.jpg',self.root/'other.jpg')
        self.scenes[:]=[self.scenes[0],dict(title='Same cloud',caption='Check the thin cloud',
             image='photo.jpg',other='other.jpg',label='Input',other_label='Archive',wipe=True,
             test=dict(finding='same',feature='cloud')),
             dict(image='photo.jpg',title='The Arch from Hill Trail',caption='Exact spot unknown')]
        info=dict(relation='same_photo',ref='local:family-album-2005',credit='Archive',use='Private',
                  original_caption='The Arch from Hill Trail')
        self.case['research']=[dict(route='Read source',ref=info['ref'],result='Archive contains this exact photo')]
        self.case.update(sources={'other.jpg':info},claims=[{'text':'Hill Trail','scope':'caption','from':[2]}],
                         limit='Exact spot unknown')
        self.assertEqual(self.check()['tests'][2]['finding'],'same')
        self.case['claims'][0]['scope']='landmark'
        with self.assertRaisesRegex(ValueError,'independent'):self.check()
        self.case['claims'][0]['scope']='caption'
        info['original_caption']='The Arch'
        with self.assertRaisesRegex(ValueError,'caption'):self.check()
        info['original_caption']='The Arch from Hill Trail'
        self.scenes[1]['test']['finding']='match'
        with self.assertRaisesRegex(ValueError,'independent'):self.check()

    def test_wrong_order_or_absent_check(self):
        claim=self.case['claims'][0]
        for ids in ([3,4],[1,5],[5],[5,5],[5,999],[-1,5]):
            claim['from']=ids
            with self.assertRaises(ValueError):self.check()
        claim['from']=[3,4,5,6]
        self.scenes[0]['title']=claim['text']
        with self.assertRaisesRegex(ValueError,'Scene 1.*reveal'):self.check()

    def test_require_two_visible_regions_and_respect_a_declared_limit(self):
        original=self.scenes[4]
        for patch in [dict(other_label=''),dict(other_label=original['label']),dict(seconds=1.2),
                      dict(test=dict(finding='match',feature='offscreen'))]:
            self.scenes[4]=dict(original,**patch)
            with self.assertRaises(ValueError):self.check()
        self.scenes[4]=dict(original)
        self.scenes[4].pop('other_trace')
        with self.assertRaisesRegex(ValueError,'both sides'):self.check()
        self.scenes[4]=original
        self.case['limit']='This caveat was left out of the film'
        with self.assertRaisesRegex(ValueError,'limit'):self.check()

    def test_unresolved_story_stops_short_of_naming_a_place(self):
        self.case.update(claims=[{'text':'Still uncertain','scope':'open','from':[3,4]}],limit='No matching viewpoint')
        self.scenes[-1]=dict(image='photo.jpg',title='Still uncertain',caption='No matching viewpoint')
        self.assertEqual(self.check()['claims'][0]['scope'],'open')

    def test_verified_landmark_needs_no_unrelated_disclaimer(self):
        self.case.pop('limit',None)
        self.scenes[-1]['caption']='The arch matches on both sides.'
        self.assertIsNone(self.check()['limit'])
        self.case['claims'][0]['from']=[3,4]
        with self.assertRaisesRegex(ValueError,'independent'):
            self.check()

    def test_unresolved_claim_needs_a_visible_reason(self):
        self.case['claims']=[{'scope':'open','text':'Undecided','from':[3,4]}]
        self.scenes[-1]=dict(image='photo.jpg',title='Undecided',caption='The structures differ.')
        self.case.pop('limit',None)
        with self.assertRaisesRegex(ValueError,'limit'):
            self.check()
        self.case['limit']='The structures differ.'
        self.assertEqual(self.check()['limit'],self.case['limit'])

    def test_bridge_example_closes_on_the_confirmed_landmark(self):
        plan=BASE/'examples/bridge/plan.json'
        with Image.open(plan.parent/'photo.png') as photo:
            exif = photo.getexif()
            self.assertNotIn(270, exif)  # ImageDescription gives away the landmark.
            self.assertNotIn(34853, exif)  # GPSInfo
            self.assertEqual(exif.get(315), 'Christian Ferrer')
            self.assertIn('CC BY 4.0', exif.get(33432, ''))
        report=review(plan.parent,read_plan(plan),read_case(plan))
        self.assertEqual(report['claims'][0]['scope'],'landmark')
        self.assertIsNone(report['limit'])
        self.assertEqual(len(report['tests']),4)

    def test_two_rows_use_a_shared_scale_and_preserve_disagreement(self):
        a=[.4,.3,.6,.36,.64];b=[.4,.3,.6,.34,.66]
        self.assertAlmostEqual(sample(a,(800,800),.8)['ratio'],1.4)
        self.assertAlmostEqual(sample(b,(800,800),.8)['ratio'],1.6)
        with self.assertRaises(ValueError):sample([.1,.9,.9,.2,.8],(800,800),.8)
        original=dict(image='photo.jpg',other='joyce.jpg',label='First',other_label='Second',
                      title='Compare',caption='Preserve the difference',span=dict(a=a,b=b,down=.8,guide=True))
        profile=Profile('vertical');font=choose_font(None,'ABC 123')
        for overlay in (False,True):
            s=copy.deepcopy(original)
            if overlay:
                s['span']['outlines']=[[[.36,.49],[.4,.3],[.6,.3],[.64,.49]],
                                      [[.34,.49],[.4,.3],[.6,.3],[.66,.49]]]
            page=Page(self.root,s,font,profile,1,1);audit=Audit(profile)
            for j in range(31):page.frame(audit,j/30,j in [0,15,30])
            self.assertIn('01/outline1' if overlay else '01/span1.depth.value',audit.elements)
            if not overlay:
                upper=[c[3]-c[1] for c in page.measures if c[4]==0]
                lower=[c[3]-c[1] for c in page.measures if c[4]==1]
                self.assertAlmostEqual(*upper)
                self.assertGreater(lower[1],lower[0]+20)

    def test_gallery_is_not_a_comparison(self):
        scene=dict(image='photo.jpg',title='Some candidates',caption='Does not establish a match',
                   gallery=[dict(image=name,label=name) for name in self.case['sources']])
        self.scenes[:]=[self.scenes[0],scene,self.scenes[-1]]
        with self.assertRaisesRegex(ValueError,'No on-screen comparison'):self.check()

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
    def test_frame_uses_a_real_timestamp_and_never_substitutes_the_last_frame(self):
        self.file.write_text(json.dumps({'scenes':[dict(image='photo.jpg',title='Zoom',caption='Test',seconds=1)]}),'utf8')
        self.cli('video',self.file,'--draft','--out','short.mp4','--audio','mute')
        self.cli('frame','short.mp4','--at','.403','--out','still.png','--report','stamp.json')
        stamp=json.loads((self.root/'stamp.json').read_text())
        self.assertAlmostEqual(stamp['frame_seconds'],13/30,places=5)
        self.cli('frame','short.mp4','--at','2','--out','missing.png',ok=False)
        self.assertFalse((self.root/'missing.png').exists())
        self.cli('frame','short.mp4','--at','0','--out','still.png',ok=False)

    def test_rgb_difference_does_not_rescale_or_turn_into_confidence(self):
        a=Image.new('RGB',(3,2),(20,10,0));b=Image.new('RGB',(3,2),(23,10,0))
        self.assertEqual(distance(a,b),1.)
        a.save(self.root/'a.png');b.save(self.root/'b.png')
        self.assertEqual(json.loads(self.cli('compare','a.png','b.png'))['rgb_mae_0_255'],1.)
        self.cli('compare','a.png','photo.jpg',ok=False)


class CheckpointTests(unittest.TestCase):
    def call(self,*args,ok=True):
        result=subprocess.run([sys.executable,'-B','-S',str(CLI),'checkpoint',*args],
                              text=True,capture_output=True,encoding='utf8')
        self.assertNotIn('Traceback',result.stderr)
        self.assertEqual(result.returncode==0,ok,result.stderr)
        if ok:
            return json.loads(result.stdout)

    def test_one_round_is_not_stagnation(self):
        self.assertEqual(self.call('--rounds','flat','--elapsed','299')['action'],'continue')

    def test_busy_source_spends_time_but_is_neither_progress_nor_a_completed_round(self):
        self.assertEqual(self.call('--rounds','flat','blocked')['stalled'],1)
        self.assertEqual(self.call('--rounds','flat','blocked','flat')['reasons'],['two_stalled_rounds'])
        self.assertEqual(self.call('--rounds','blocked','--elapsed','300')['reasons'],['five_minutes_without_candidate'])

    def test_pause_without_clock_even_with_candidate(self):
        status=self.call('--rounds','gain','flat','flat','--candidate')
        self.assertEqual(status['action'],'pause')
        self.assertEqual(status['reasons'],['two_stalled_rounds'])
        self.assertIsNone(status['elapsed_seconds'])

    def test_time_threshold_and_candidate(self):
        self.assertEqual(self.call('--elapsed','300')['reasons'],['five_minutes_without_candidate'])
        self.assertEqual(self.call('--elapsed','301','--candidate','--rounds','gain')['action'],'continue')

    def test_both_triggers_and_restart(self):
        self.assertEqual(len(self.call('--rounds','flat','flat','--elapsed','320')['reasons']),2)
        self.assertEqual(self.call('--elapsed','0')['action'],'continue')

    def test_gain_resets_only_stalled_count(self):
        prior=['--rounds','flat','gain','flat']
        self.assertEqual(self.call(*prior)['stalled'],1)
        self.assertEqual(self.call(*prior,'--elapsed','300')['action'],'pause')

    def test_invalid_history_is_rejected(self):
        self.call(ok=False)
        self.call('--elapsed','-1',ok=False)
        self.call('--rounds','guess',ok=False)


if __name__=='__main__':
    unittest.main()
