"""Check the public record workflow without a renderer, network or user photos."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


BASE = Path(__file__).resolve().parents[1]
CLI = BASE/'skills/photo-clue/scripts/photo_clue.py'


def observation(ref='local:view', finding='match', relation='independent', **extra):
    row = dict(route='查对岸实拍', ref=ref, result='两侧岸角之间有一座长岛',
               candidate='甲湖', feature='岛与两岸的位置', finding=finding, relation=relation)
    row.update(extra)
    return row


class Investigation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = dict(scope='山地湖泊', next='从高处的冬季实拍核对山脊',
                          candidates={'甲湖':'山脊走向', '乙湖':'岛的形状'},
                          rounds=[dict(question='岛在两个岸角之间吗？', through=1, elapsed=300)])
        self.case = dict(input='lake-01', prior='无地名提示', investigation=self.state,
                         research=[observation()])

    def check(self, *args, ok=True, path='-'):
        result = subprocess.run([sys.executable,'-B','-S',CLI,'checkpoint','--record',path,*args],
                                input=json.dumps(self.case,ensure_ascii=False),cwd=self.root,
                                capture_output=True,encoding='utf8')
        self.assertNotIn('Traceback',result.stderr)
        self.assertEqual(result.returncode==0,ok,result.stderr+result.stdout)
        return json.loads(result.stdout) if ok else result.stderr

    def test_supported_candidate_carries_evidence_and_gap_but_the_other_is_only_a_lead(self):
        status = self.check()
        self.assertEqual(status['action'],'continue')
        self.assertTrue(status['candidate'])
        self.assertEqual(status['scope'],'山地湖泊')
        self.assertEqual(status['next'],'从高处的冬季实拍核对山脊')
        lake = status['candidates']['甲湖']
        self.assertEqual(lake['status'],'supported')
        self.assertEqual(lake['missing'],'山脊走向')
        self.assertEqual(lake['support'][0]['ref'],'local:view')
        self.assertEqual(status['candidates']['乙湖']['status'],'lead')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_copies_and_same_session_views_are_leads_and_do_not_extend_the_budget(self):
        for kind in ('same_photo','same_series','context'):
            with self.subTest(kind=kind):
                self.case['research']=[observation(relation=kind)]
                status = self.check()
                self.assertEqual(status['reasons'],['five_minutes_without_candidate'])
                self.assertEqual(status['candidates']['甲湖']['leads'][0]['relation'],kind)
                self.assertFalse(status['candidates']['甲湖']['support'])

    def test_new_links_to_the_same_feature_do_not_keep_a_search_alive(self):
        self.case['research']=[observation(group='one'),observation('local:copy',group='one'),
                               observation('local:unrelated-camera',group='two')]
        self.state['rounds']=[dict(question=q,through=n) for n,q in enumerate(
            ['从南岸看岛','从另一侧看岛','从卫星图看岸线'],1)]
        s=self.check()
        self.assertEqual(s['rounds'],['gain','flat','flat'])
        self.assertEqual(s['action'],'pause')
        self.assertEqual(s['candidates']['甲湖']['groups'],['one','two'])
        self.case['research'][-1].update(feature='山脊轮廓',result='左高右低的山脊只有一道窄谷口')
        self.assertEqual(self.check()['stalled'],0)

    def test_contradiction_remains_visible_even_when_a_later_photo_matches(self):
        problem=observation('local:other','conflict',feature='山脊',result='谷口朝向相反')
        self.case['research'] += [problem,observation('local:another')]
        self.state['rounds'][0]['through']=3
        s=self.check()
        self.assertEqual(s['action'],'pause')
        self.assertFalse(s['candidate'])
        self.assertEqual(s['candidates']['甲湖']['status'],'disputed')
        self.assertEqual(s['candidates']['甲湖']['conflicts'],[problem])
        self.case['research'].append(observation('local:survey','resolve',feature='山脊',result='图例表明两张分别朝南北'))
        self.state['rounds'][0]['through']=4
        s=self.check()
        self.assertEqual(s['candidates']['甲湖']['status'],'supported')
        self.assertEqual(s['candidates']['甲湖']['resolutions'][0]['ref'],'local:survey')
        self.assertTrue(s['candidate'])

    def test_an_exclusion_needs_independent_counterevidence_and_stays_after_a_generic_match(self):
        refutation=observation('local:full','exclude','same_photo',result='两岸完整入镜，岛位于最北侧岸角之外')
        self.case['research']=[refutation,observation()]
        self.state['rounds'][0].update(through=2)
        self.assertIn('independent',self.check(ok=False))
        refutation['relation']='independent'
        s=self.check()
        self.assertEqual(s['candidates']['甲湖']['status'],'excluded')
        self.assertEqual(s['candidates']['甲湖']['excluded_by'],[refutation])
        self.assertFalse(s['candidate'])

    def test_failed_route_keeps_scope_and_does_not_erase_or_add_a_stalled_round(self):
        self.case['research']=[
            dict(route='查湖区地图',ref='local:atlas',finding='range',scope='北部湖区',result='湖口与河道交汇'),
            observation('local:coast','shared'),
            dict(route='地方档案馆',finding='blocked',result='服务繁忙'),
            observation('local:hill','unclear')]
        self.state['rounds']=[dict(question=q,through=n) for n,q in enumerate(
            ['哪片区域','有无长岛','山脊缺口','湖岸方向'],1)]
        s=self.check()
        self.assertEqual(s['scope'],'北部湖区')
        self.assertEqual(s['rounds'],['gain','flat','blocked','flat'])
        self.assertEqual(s['blocked'][0]['route'],'地方档案馆')
        self.assertEqual(s['reasons'],['two_stalled_rounds'])
        self.assertFalse(s['candidate'])

    def test_only_consent_restarts_the_budget_while_retaining_evidence_and_separating_hints(self):
        self.case['research']=[observation(), observation('local:same','shared'),
                               observation('local:hill','unclear'),observation('local:map','shared')]
        self.state['rounds']=[dict(question=q,through=n,elapsed=90*n) for n,q in enumerate(
            ['岸角','岛形','山脊','岸线旧图'],1)]
        self.assertIn('resume',self.check(ok=False))
        self.state['rounds'].insert(3,dict(resume=True,hint='用户提示北部'))
        self.state['rounds'][-1]['elapsed']=15
        s=self.check()
        self.assertEqual((s['action'],s['stalled'],s['elapsed_seconds']),('continue',1,15))
        self.assertEqual(s['hints'],[{'segment':2,'hint':'用户提示北部'}])
        self.assertEqual(s['candidates']['甲湖']['support'][0]['ref'],'local:view')
        self.assertEqual(s['rounds'],['flat'])
        self.assertEqual(s['tried'],['岸角','岛形','山脊','岸线旧图'])

    def test_no_place_or_working_route_is_a_valid_interim_result(self):
        self.case['research']=[dict(route='地方图库',result='繁忙',finding='blocked'),
                               dict(route='档案检索',result='连接超时',finding='blocked')]
        self.state['candidates']={}
        self.state['rounds']=[dict(question='远处是哪条山脊？',through=2,stop='blocked')]
        s=self.check()
        self.assertEqual((s['action'],s['stalled'],s['scope']),('pause',0,'山地湖泊'))
        self.assertEqual(s['reasons'],['sources_blocked'])
        self.assertEqual(len(s['blocked']),2)
        self.assertEqual(s['candidates'],{})

    def test_a_search_can_stall_before_any_location_can_be_named(self):
        self.state['candidates']={}
        self.case['research']=[dict(route='查无字湖岸图片',ref='local:archive',finding='unclear',result='只有不同季节的近景')]
        s=self.check()
        self.assertEqual(s['reasons'],['five_minutes_without_candidate'])
        self.assertEqual(s['unassigned'][0]['result'],'只有不同季节的近景')
        self.assertEqual(s['stalled'],1)
        self.assertFalse(s['candidate'])

    def test_known_source_or_capture_group_cannot_be_relabeled_as_a_new_witness(self):
        self.case['original_ref']='local:view'
        self.assertIn('independent',self.check(ok=False))
        self.case['research']=[observation('local:printed',relation='same_photo',group='first'),
                               observation('local:mirror',group='first')]
        self.state['rounds'][0]['through']=2
        self.assertIn('independent',self.check(ok=False))
        self.case['research'][1]=observation('local:printed#detail',group='different')
        self.assertIn('group',self.check(ok=False))

    def test_an_agent_can_close_the_question_only_after_two_decisive_checks(self):
        self.state.update(answer='甲湖',next=None)
        self.state['candidates']['甲湖']=''
        self.assertIn('second',self.check(ok=False))
        self.case['research'].append(observation('local:snow',feature='对岸山脊',result='缺口位于长岛的右上方'))
        self.state['rounds'][0]['through']=2
        s=self.check()
        self.assertEqual(s['action'],'answered')
        self.assertEqual(s['answer'],'甲湖')
        del self.state['answer']
        self.assertEqual(self.check()['action'],'continue')

    def test_a_real_alternative_can_supply_the_second_check_but_a_repost_cannot(self):
        self.state['answer']='甲湖'
        self.state['candidates']['甲湖']=''
        self.case['research'].append(observation('local:other','conflict','same_series',candidate='乙湖'))
        self.state['rounds'][0]['through']=2
        self.assertIn('second',self.check(ok=False))
        self.case['research'][-1]['relation']='independent'
        self.assertEqual(self.check()['answer'],'甲湖')
        self.case['research'][-1]['candidate']='甲湖'
        self.assertIn('disputed',self.check(ok=False))

    def joint(self, *rows):
        self.state.update(same_view=['岛与两岸的位置','山脊缺口'])
        self.state['candidates']['甲湖']=''
        self.state['rounds'][0]['through']=len(rows)
        self.case['research']=list(rows)

    def test_two_partial_views_and_a_rejected_alternative_cannot_prove_the_layout(self):
        self.joint(observation('local:left',group='trip'),
                   observation('local:right',group='trip',feature='山脊缺口'),
                   observation('local:other','exclude',candidate='乙湖'))
        s=self.check()
        self.assertEqual(s['reasons'],['five_minutes_without_candidate'])
        lake=s['candidates']['甲湖']
        self.assertEqual((lake['status'],len(lake['support'])),('lead',2))
        self.assertEqual(lake['same_view'],dict(verified=False,best={'ref':'local:left'},
                                              matched=['岛与两岸的位置'],missing=['山脊缺口']))
        self.state['answer']='甲湖'
        self.assertIn('same_view',self.check(ok=False))

    def test_separate_frames_photos_and_places_do_not_combine(self):
        for a,b in [({'frame_seconds':1.5},{'frame_seconds':1.6}), ({'view':'A'},{'view':'B'}),
                    ({'view':'A','frame_seconds':4},{'view':'B','frame_seconds':4}),
                    ({},{'candidate':'乙湖'}), ({},{'ref':'local:view#another'}),
                    ({},{'finding':'shared'}), ({},{'finding':'unclear'})]:
            with self.subTest(a=a,b=b):
                self.joint(observation(**a),observation(feature='山脊缺口',**b))
                self.assertFalse(self.check()['candidate'])
        for relation in ['same_series','same_photo','context']:
            self.joint(observation(),observation('local:other',relation=relation),
                       observation('local:other',feature='山脊缺口',relation=relation))
            self.assertFalse(self.check()['candidate'])

    def test_only_first_joint_observation_is_a_gain_even_after_partial_views(self):
        pair=[observation('local:film',view='north',frame_seconds=27),
              observation('local:film',view='north',frame_seconds=27.0,feature=' 山脊缺口 ')]
        self.joint(observation(),observation('local:b',feature='山脊缺口'),*pair,*pair)
        self.state['rounds']=[dict(question='两处是否同时可见',through=i) for i in (2,4,6)]
        s=self.check()
        self.assertEqual(s['rounds'],['flat','gain','flat'])
        self.assertEqual(s['candidates']['甲湖']['same_view'],dict(verified=True,
            best=dict(ref='local:film',view='north',frame_seconds=27),matched=self.state['same_view'],missing=[]))
        self.state['answer']='甲湖'
        self.assertEqual(self.check()['answer'],'甲湖')

    def test_partial_views_preserve_pause_history_and_the_best_remaining_question(self):
        self.joint(observation(),observation('local:b',feature='山脊缺口'),
                   observation('local:b'),observation('local:b',feature='双岬角'))
        self.state['same_view'].append('双岬角')
        self.state['rounds']=[dict(question='长岛',through=1),dict(question='山脊',through=2),
                              dict(resume=True,hint='看远景'),dict(question='缺口下方',through=3,elapsed=20)]
        tail=self.case['research'].pop()
        s=self.check()
        self.assertEqual(s['pauses'][0]['statuses'],{'甲湖':'lead'})
        self.assertEqual(s['pauses'][0]['reasons'],['two_stalled_rounds'])
        self.assertEqual(s['candidates']['甲湖']['same_view']['missing'],['双岬角'])
        self.case['research'].append(tail)
        self.state['rounds'].append(dict(question='核对两个岬角',through=4,elapsed=45))
        s=self.check()
        self.assertTrue(s['candidate'])
        self.assertEqual(s['pauses'][0]['statuses'],{'甲湖':'lead'})

    def test_same_view_is_not_a_substitute_for_resolving_conflicts_or_a_tie(self):
        self.joint(observation(),observation(feature='山脊缺口'),observation('local:c','conflict'))
        self.state['answer']='甲湖'
        self.assertIn('disputed',self.check(ok=False))
        self.joint(observation(),observation(feature='山脊缺口'),observation('local:d',candidate='乙湖'),
                   observation('local:d',candidate='乙湖',feature='山脊缺口'))
        self.assertIn('another supported candidate',self.check(ok=False))

    def test_a_web_page_can_hold_many_pictures(self):
        page='https://example.org/album'
        self.joint(observation(page),observation(page,feature='山脊缺口'))
        self.assertIn('view',self.check(ok=False))
        for row in self.case['research']:
            row['view']='north-photo-03'
        self.assertTrue(self.check()['candidate'])
        for row in self.case['research']:
            del row['view']
            row['frame_seconds']=0
        self.assertTrue(self.check()['candidate'])
        for link in ('https://example.org/section/facade.JPEG?width=1080',
                     'https://commons.wikimedia.org/wiki/File:Panorama.png'):
            self.joint(observation(link),observation(link,feature='山脊缺口'))
            self.assertTrue(self.check()['candidate'])
        self.joint(observation(page+'?title=road.jpg'),observation(page+'?title=road.jpg',feature='山脊缺口'))
        self.assertIn('view',self.check(ok=False))

    def test_reject_malformed_layout_and_ambiguous_image_ids(self):
        for invalid in [None,[],['a'],['A  B',' a b '],['a', ' '],['a',2],'ab',{}]:
            self.state['same_view']=invalid
            self.assertIn('same_view',self.check(ok=False))
        for key,value in [('frame_seconds',-1),('frame_seconds',True),('frame_seconds',float('nan')),
                          ('frame_seconds','0'),('view',''),('view',None),('view',42)]:
            self.joint(observation(**{key:value}))
            self.assertIn(key,self.check(ok=False))

    def test_the_saved_bridge_record_closes_on_reproducible_evidence_without_opening_images(self):
        s=self.check(path=BASE/'examples/bridge/plan.json')
        self.assertEqual((s['action'],s['answer']),('answered','贝济耶老桥'))
        self.assertEqual(s['candidates']['卡尔卡松老桥']['status'],'excluded')
        self.assertEqual(s['candidates']['阿尔比老桥']['status'],'excluded')
        self.assertEqual(s['candidates']['贝济耶老桥']['leads'][-1]['relation'],'same_photo')
        self.assertIsNone(s['elapsed_seconds'])

    def test_after_a_hint_the_pre_hint_result_can_be_reconstructed_from_the_summary(self):
        self.case['research']=[observation(relation='same_photo'),
                               observation('local:after',feature='山脊',result='缺口在长岛东侧')]
        self.state['rounds'] += [dict(resume=True,hint='向北查'),dict(question='冬季远景',through=2,elapsed=24)]
        s=self.check()
        previous=s['pauses'][0]
        self.assertEqual(previous['through'],1)
        self.assertEqual(previous['reasons'],['five_minutes_without_candidate'])
        self.assertEqual(previous['statuses']['甲湖'],'lead')
        self.assertEqual(s['candidates']['甲湖']['status'],'supported')
        self.assertEqual(s['hints'][0]['segment'],2)

    def test_missing_next_check_or_stale_counter_cannot_silently_replace_a_pause(self):
        self.case['research']=[observation(relation='context')]
        self.state.pop('next')
        self.assertIn('next',self.check(ok=False))
        self.state['next']='查旧航拍'
        self.assertIn('alone',self.check('--candidate',ok=False))
        self.state['rounds'].append(dict(resume=True))
        self.assertEqual(self.check()['stalled'],0)
        self.state['rounds'].insert(0,dict(resume=True))
        self.assertIn('after a pause',self.check(ok=False))

    def test_two_viable_locations_do_not_collapse_to_the_first_supporting_name(self):
        self.state['candidates']['甲湖']=''
        self.state['answer']='甲湖'
        self.case['research'] += [observation('local:ridge', feature='远处山脊'),
                                  observation('local:other', candidate='乙湖')]
        self.state['rounds'][0]['through']=3
        self.assertIn('another supported candidate',self.check(ok=False))
        self.case['research'].append(observation('local:mismatch','exclude',candidate='乙湖',
                                               result='岸角与长岛顺序相反'))
        self.state['rounds'][0]['through']=4
        self.assertEqual(self.check()['answer'],'甲湖')

    def test_explicitly_blocked_lookups_do_not_resolve_a_conflict_or_reuse_a_source(self):
        self.state['rounds'][0]['through']=3
        self.case['research'] += [observation('local:archive','conflict',feature='高塔'),
                                  observation('local:archive#copy','resolve',feature='高塔')]
        self.assertIn('separate source',self.check(ok=False))
        self.case['research'][-1].update(ref='local:timeout',finding='blocked')
        self.assertEqual(self.check()['candidates']['甲湖']['status'],'disputed')
        self.case['research'][-1].update(finding='resolve',feature='另一个角度')
        self.assertIn('same feature',self.check(ok=False))

    def test_invalid_elapsed_time_boundary_or_finding_is_rejected(self):
        self.state['rounds']=[dict(question='长岛',through=1,elapsed=60),
                              dict(question='旧图',through=2,elapsed=45)]
        self.case['research'].append(dict(route='图库',finding='blocked',result='超时'))
        self.assertIn('cannot decrease',self.check(ok=False))
        self.state['rounds'][1].update(elapsed=120,through=3)
        self.assertIn('boundaries',self.check(ok=False))
        self.state['rounds'][1].update(through=2)
        self.case['research'][0].update(finding='unknown')
        self.assertIn('finding',self.check(ok=False))

    def test_standalone_answer_rejects_an_unresolved_conflict_reported_by_a_helper(self):
        self.state.update(answer='甲湖')
        self.state['candidates']['甲湖']=''
        self.case['research'].append(observation('local:snow',feature='山脊'))
        self.state['rounds'][0].update(through=2)
        self.case['board']={'main_mismatch':'主候选与外部定位不一致'}
        self.assertIn('main_mismatch',self.check(ok=False))
        del self.state['answer']
        s=self.check()
        self.assertIs(s['external_conflict'],True)
        self.assertNotIn('主候选与外部定位不一致',json.dumps(s,ensure_ascii=False))
        self.assertEqual(s['action'],'pause')

    def test_example_in_the_skill_can_be_replayed_and_resumed_without_files(self):
        guide=(CLI.parents[1]/'references/investigation.md').read_text('utf8')
        self.case=json.loads(guide.split('~~~json',1)[1].split('~~~',1)[0])
        s=self.check()
        self.assertEqual(s['action'],'pause')
        self.assertEqual(s['reasons'],['two_stalled_rounds','five_minutes_without_candidate'])
        self.assertEqual(s['rounds'],['flat','flat'])
        self.assertEqual(len(s['blocked']),1)
        self.case['investigation']['rounds'].append({'resume':True})
        self.assertEqual(self.check()['action'],'continue')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_no_gain_by_revisiting_a_previous_range(self):
        self.case['research']=[dict(route='地图',ref='local:a',finding='range',scope='北岸',result='高坡在北岸'),
                               dict(route='旧图',ref='local:b',finding='range',scope='山地湖泊',result='仍在山区'),
                               dict(route='地图',ref='local:c',finding='range',scope='北岸',result='同一处高坡')]
        self.state['rounds']=[dict(question='地图复核',through=i) for i in (1,2,3)]
        self.assertEqual(self.check()['rounds'],['gain','flat','flat'])

    def test_replaying_an_explained_conflict_cannot_reset_the_stall_counter(self):
        issue=observation('local:map','conflict',feature='岛的朝向',result='岛的方向不一致')
        fix=observation('local:survey','resolve',feature='岛的朝向',result='旧图朝向西边')
        self.case['research']=[issue,fix,issue,fix]
        self.state['rounds']=[dict(question='核实朝向',through=i) for i in (1,2,3,4)]
        self.assertEqual(self.check()['rounds'],['gain','gain','flat','flat'])

    def test_the_only_alternative_cannot_reuse_the_positive_capture_as_a_counterexample(self):
        self.state.update(answer='甲湖')
        self.state['candidates']['甲湖']=''
        self.case['research']=[observation(group='one'),observation('local:mirror','exclude',candidate='乙湖',group='one')]
        self.state['rounds'][0]['through']=2
        self.assertIn('second',self.check(ok=False))

    def test_candidates_only_discovered_after_a_hint_do_not_appear_in_the_blind_result(self):
        self.case['research']=[observation(relation='same_photo'),
                               observation('local:new',candidate='乙湖')]
        self.state['rounds'] += [dict(resume=True,hint='沿北侧半岛查'),dict(question='岸线',through=2)]
        s=self.check()
        self.assertEqual(s['pauses'][0]['statuses'],{'甲湖':'lead'})
        self.assertEqual(s['candidates']['乙湖']['status'],'supported')

    def test_new_conflict_report_cannot_rewrite_a_past_pause_or_spend_the_fresh_budget(self):
        self.case['research'] += [observation('local:copy','shared'),observation('local:other','unclear')]
        self.state['rounds'] += [dict(question='新角度',through=2,elapsed=310),
                                 dict(question='冬景',through=3,elapsed=335),dict(resume=True)]
        self.case['board']={'main_mismatch':'unexpected place'}
        s=self.check()
        self.assertEqual(s['action'],'continue')
        self.assertEqual(s['pauses'][0]['reasons'],['two_stalled_rounds'])
        self.assertFalse(s['candidate'])
        self.assertTrue(s['external_conflict'])

    def test_an_external_warning_is_not_a_permanent_pause(self):
        self.case['board']={'main_mismatch':'different location'}
        self.assertEqual(self.check()['action'],'pause')
        self.state['rounds'].append(dict(resume=True))
        s=self.check()
        self.assertEqual(s['action'],'continue')
        self.assertFalse(s['candidate'])
        self.assertTrue(s['external_conflict'])
        self.state['rounds'][-1]['external_conflict']=True
        del self.case['board']
        s=self.check()
        self.assertTrue(s['candidate'])
        self.assertEqual(s['pauses'][0]['reasons'],['five_minutes_without_candidate'])


if __name__ == '__main__':
    unittest.main()
