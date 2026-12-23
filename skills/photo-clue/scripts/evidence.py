"""Check what the viewer can inspect. This does not decide where a photo was taken."""
from hashlib import sha256
from pathlib import Path
import json
import math
from PIL import Image, ImageOps

from plan import local, source, need, FPS
from ranking import distance, small, repeat_score, triage
from investigation import case_from, check_ref, evaluate, feature_key, normalized, origin, reported_conflict, view_key


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def visible(s):
    words = [s.get(k, '') for k in ('title', 'caption', 'label', 'other_label', 'tag')]
    words.extend(v[k] for v in s.get('evidence', []) for k in ('name', 'detail'))
    return '\n'.join(words)


def read_case(path):
    data = json.loads(path.read_text('utf-8-sig'))
    return case_from(data) if 'case' in data else None


def check_source(name,s):
    need(isinstance(s,dict) and s.get('relation') in ('independent','same_photo'),
         f'{name}: state whether this is another capture or the original photo')
    for key in ['ref','credit','use']:
        need(nonempty(s.get(key)),f'{name}: add {key} to the source log')
    check_ref(s['ref'])
    view_key(s)


def check_research_row(test, log, src, scene):
    """Cite an existing observation without rewriting a long feature for subtitles."""
    n = test['research_row']
    issue = f'Scene {scene}: research_row must point to the checked observation, source and visible detail'
    need(type(n) is int and 1<=n<=len(log), issue)
    row = log[n-1]
    finding, cue = test['finding'], test['feature']
    allowed = {'contrast':('conflict','exclude'), 'same':('match',)}.get(finding,(finding,))
    need(row.get('finding') in allowed and row.get('relation')==src['relation']
         and view_key(row)==view_key(src) and nonempty(row.get('feature')), issue)
    need(cue==row['feature'] or (sum(c.isalnum() for c in cue)>=2 and
         (cue in row['feature'] or cue in row['result'])), issue)
    return row


def check_landmark(record, name, ids, tests, catalog, linked):
    places = record['candidates']
    # evaluate() has already checked the proposed answer against active conflicts and gaps.
    need(record.get('answer')==name, 'A landmark claim needs the same explicit answer in the investigation')
    candidate = places[name]
    joint = candidate.get('same_view')
    shown, cues = {}, {}
    for index in ids:
        test = tests[index]
        src = catalog[test['reference']]
        cited = linked.get(index)

        def corresponds(row):
            if cited is not None:
                # evaluate keeps the original rows. Only the cited row can satisfy this scene.
                return row is cited
            # Old plans may have timestamps in the catalog only. A joint check needs both sides.
            exact = joint or 'view' in row or 'frame_seconds' in row
            return (row['relation']=='independent' and row['ref']==src['ref']
                    and (not exact or view_key(row)==view_key(src))
                    and feature_key(row)==feature_key(test))

        if test['finding']=='match':
            need(any(corresponds(row) for row in candidate['support']),
                 'Use the same candidate, reference and tested feature in the record and on screen')
            key = feature_key(cited or test)
            cue = feature_key(test)
            need(cues.setdefault(cue,key)==key, 'Give distinct observations distinct visible cues')
            shown.setdefault(test['reference'],{}).setdefault(key,index)
        elif test['finding']=='contrast':
            need(any(corresponds(row) and origin(row) not in candidate['groups']
                     for other,place in places.items() if other!=name
                     for row in place['excluded_by']+place['conflicts']),
                 'Show a checked difference for a real alternative using a separate capture')
    if joint:
        keys = [normalized(n) for n in joint['matched']]
        for filename, frames in shown.items():
            if all(key in frames for key in keys):
                need('sha256' in catalog[filename], 'Include the reviewed same_view file sha256 before export')
                return dict(reference=filename,scenes=[frames[key] for key in keys],features=joint['matched'])
        raise ValueError('Cite all same_view details on one reference image or frame before the reveal')


def review(root, scenes, case):
    need(isinstance(case,dict), 'Missing case. A location story needs visible source comparisons before the answer. '
         'Look up real-world sources, test alternatives and verify the reference views first.')
    original = case.get('input')
    need(nonempty(original) and scenes[0]['image']==original and not scenes[0].get('other'),
         'Start with the actual input photograph')
    need(nonempty(case.get('prior')), 'Record the initial context or hypothesis in case.prior')
    catalog = case.get('sources')
    need(isinstance(catalog,dict) and catalog and original not in catalog, 'Log the visual sources separately from the input')
    used = {s['image'] for s in scenes} | {s['other'] for s in scenes if 'other' in s}
    used.update(t['image'] for s in scenes for t in s.get('gallery',[]))
    need(set(catalog)==used-{original}, 'Every reference must be on screen and in case.sources')
    previews, hashes = {}, {}
    for name in [original,*sorted(catalog)]:
        path = local(root,name)
        if name!=original:
            check_source(name,catalog[name])
        previews[name] = small(source(root,name))
        hashes[name] = sha256(path.read_bytes()).hexdigest()
        if name in catalog and 'sha256' in catalog[name]:
            need(hashes[name]==catalog[name]['sha256'], f'{name}: this is not the file recorded at review')
    log = case.get('research')
    need(isinstance(log,list) and log,
         'Research missing. Investigate outside the input, try alternative views and record the results before rendering')
    record = evaluate(case) if 'investigation' in case else None
    if record is not None:
        need(case['investigation'].get('input_sha256')==hashes[original],
             'Link the record to this exact input photo with investigation.input_sha256')
    visited, groups, related = set(), {}, set()
    if 'original_ref' in case:
        check_ref(case['original_ref'])
        related.add(case['original_ref'].split('#')[0])
    for row in log:
        if isinstance(row,dict) and row.get('finding')=='blocked':
            continue
        need(isinstance(row,dict) and all(nonempty(row.get(k)) for k in ('route','ref','result')),
             'Each research entry needs the actual route, source and finding')
        check_ref(row['ref'])
        visited.add(row['ref'])
        ref = row['ref'].split('#')[0]
        if 'group' in row:
            group = origin(row)
            need(nonempty(group) and groups.setdefault(ref,group)==group,
                 'Use one capture group per visual source')
        if row.get('relation') in ('same_photo','same_series'):
            related.add(ref)
    need(all(src['ref'] in visited for src in catalog.values()),
         'Each on-screen source must have a finding in the research record. Reopen unreviewed sources')
    related.update(groups[ref] for ref in list(related) if ref in groups)
    captures = {}
    for name, entry in catalog.items():
        ref = entry['ref'].split('#')[0]
        captures[name] = groups.get(ref, ref)
        score = repeat_score(previews[original],previews[name])
        if entry['relation']=='independent':
            need(score>=4, f'{name}: probable copy, mirror or re-encode. Do not count it as an independent view')
            need(ref not in related and captures[name] not in related,
                 f'{name}: a related capture cannot count as an independent view')
    tests, linked = {}, {}
    for i, s in enumerate(scenes,1):
        test = s.get('test')
        if 'other' not in s and 'test' not in s:
            continue
        need(1<i<len(scenes) and s['image']==original and s.get('other') in catalog,
             f'Scene {i}: compare the input against a separate reference before the conclusion')
        need(isinstance(test,dict) and test.get('finding') in ('match','contrast','shared','unclear','same'),
             f'Scene {i}: record the result of this visible test')
        finding, feature = test['finding'],test.get('feature')
        need(nonempty(feature) and feature in s['caption']+'\n'+s['title'],
             f'Scene {i}: name the tested detail in the actual title or caption')
        need(nonempty(s.get('label')) and nonempty(s.get('other_label')) and s['label']!=s['other_label'],
             f'Scene {i}: viewers need distinct labels for both views')
        need(s['frames']>=3*FPS, f'Scene {i}: leave time to inspect both views')
        name = s['other']
        same = catalog[name]['relation']=='same_photo'
        need(same==(finding=='same'), f'Scene {i}: photo attribution and independent support are different')
        if s.get('wipe'):
            need(same and distance(previews[original],previews[name])<6,
                 f'Scene {i}: use a wipe only for registered copies. Compare other views in separate panels')
        else:
            need(s.get('span') or (s.get('box') and s.get('other_box')),
                 f'Scene {i}: show the two details together')
        if finding=='match':
            need(s.get('span') or (s.get('trace') and s.get('other_trace')) or len(s.get('points',[]))>=3,
                 f'Scene {i}: show corresponding detail on both sides. Two alignment endpoints alone do not test a match')
        tests[i] = dict(finding=finding,feature=feature,reference=name,caption=s['caption'],
                        start_frame=sum(z['frames'] for z in scenes[:i-1]))
        if 'research_row' in test:
            need(record is not None, f'Scene {i}: research_row needs an investigation')
            linked[i] = check_research_row(test,log,catalog[name],i)
            tests[i]['research_row'] = test['research_row']
    need(tests,'No on-screen comparison. A gallery, source label or repeated crop alone cannot support a reveal')
    claims = case.get('claims')
    need(isinstance(claims,list) and claims, 'Link the final claims to the earlier comparison scenes')
    close = visible(scenes[-1])
    # A resolved question needs no invented caveat. An open claim must say why it is open.
    unresolved = any(isinstance(row,dict) and row.get('scope')=='open' for row in claims)
    limit = case.get('limit')
    if unresolved or 'limit' in case:
        need(nonempty(limit) and limit in close,'Show the relevant limit in the final scene')
    proof = None
    for c in claims:
        need(isinstance(c,dict) and nonempty(c.get('text')) and c['text'] in close,
             'The final scene must display each claim')
        ids = c.get('from')
        need(isinstance(ids,list) and ids and all(type(j) is int and j in tests for j in ids)
             and len(set(ids))==len(ids),'Cite distinct earlier test scenes by number')
        checks = [tests[j] for j in ids]
        findings = {x['finding'] for x in checks}
        scope = c.get('scope')
        if scope=='landmark':
            need(not reported_conflict(case), 'Review main_mismatch before a landmark reveal')
            if record is not None:
                proof = check_landmark(record,c['text'],ids,tests,catalog,linked)
            need('match' in findings, 'A landmark claim needs a matched independent real-world view')
            first=min(j for j in ids if tests[j]['finding']=='match')
            before_reveal = max(proof['scenes']) if proof else first-1
            for previous in scenes[:before_reveal]:
                need(c['text'] not in previous['title']+'\n'+previous['caption'],
                     'Put candidate names in reference labels. Save the reveal until after an on-screen comparison is complete')
            details = {feature_key(linked.get(i,tests[i])) for i in ids if tests[i]['finding']=='match'}
            contrast = any(captures[x['reference']]!=captures[y['reference']]
                           for x in checks if x['finding']=='contrast' for y in checks if y['finding']=='match')
            need(len(details)>=2 or contrast,
                 'Show a second discriminating detail or test a real alternative. Otherwise report the source or uncertainty only')
        elif scope=='caption':
            need(findings=={'same'}, 'Only a comparison with the original can support this source-caption claim')
            need(all(c['text'] not in visible(scene) for scene in scenes[:min(ids)-1]),
                 'Check the original before revealing its caption')
            for row in checks:
                label = catalog[row['reference']].get('original_caption')
                need(distance(previews[original],previews[row['reference']])<6,
                     'Use registered copies for an original-caption claim. A different view cannot establish the source')
                need(nonempty(label) and c['text'] in label and label in close,
                     'Show the quoted original caption and do not infer a narrower location')
        elif scope=='open':
            need(bool(findings & {'unclear','shared','contrast'}),'Show what remains ambiguous')
        else:
            raise ValueError('Use landmark, caption or open for the scope. Do not infer camera coordinates')
    # Work from the actual files after checking the claims. A stored rank receipt is never proof.
    names = [original, *sorted(catalog)]
    screening = triage([local(root,name) for name in names], cross_check=len(catalog) <= 16)
    for row in screening['results']:
        name = names[row['index']]
        need(hashes[name] == row['sha256'], f'{name}: media changed during evidence review')
        if row['copy_of'] is not None and catalog[name]['relation']=='independent':
            earlier = names[row['copy_of']]
            raise ValueError(f"{name} resembles {earlier} ({row['copy_reason']}). Check the source and use an independent view")
    need(screening['input']['sha256'] == hashes[original], 'Input changed during evidence review')
    screen = dict(method=screening['method'], cross_check=screening['cross_check'], references=len(catalog))
    report = {'status':'structure checked, visual and source review required','input':original,'copy_screen':screen,
              'research':log,'tests':tests,'claims':claims,'limit':limit,'sources':catalog,'sha256':hashes}
    if record is not None:
        report['investigation'] = dict(answer=record.get('answer'), segment=record['segment'],
                                       statuses={k:p['status'] for k,p in record['candidates'].items()},
                                       blocked=len(record['blocked']), external_conflict=record['external_conflict'])
        if proof:
            report['investigation']['same_view'] = proof
    return report


def capture(args):
    """Keep the first decoded video frame at or after a local playback timestamp."""
    import re
    import subprocess
    from tempfile import TemporaryDirectory
    from plan import tool
    from export import destination, publish_file
    movie = args.movie.resolve(strict=True)
    need(movie.is_file() and movie.suffix.lower() in ('.mp4','.mov','.webm','.mkv','.m4v'), 'Use a local video file')
    at=args.at
    need(math.isfinite(at) and 0<=at<86400, 'Use playback seconds from the start of the file')
    dest=destination(args.out)
    need(dest.suffix.lower()=='.png','Frame output must be a new .png')
    report=destination(args.report) if args.report else None
    need(not report or report.suffix.lower()=='.json','Write the receipt to a new .json file')
    with TemporaryDirectory(dir=dest.parent) as folder:
        temp=Path(folder)/'frame.png'
        cmd=[tool('ffmpeg'),'-nostdin','-hide_banner','-nostats','-loglevel','info',
             '-protocol_whitelist','file,pipe','-i',str(movie),'-map','0:v:0','-an','-sn',
             '-vf',f"select='gte(t,{at:.9f})',showinfo",'-frames:v','1','-map_metadata','-1',str(temp)]
        result=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        match=re.search(rb'\[Parsed_showinfo[^\]]*\]\s+n:\s+0\s+pts:\s*[-0-9]+\s+pts_time:\s*([0-9.eE+-]+)',result.stderr)
        need(result.returncode==0 and match and temp.is_file(),'No readable frame at or after this timestamp')
        with Image.open(temp) as im:
            receipt=dict(requested_seconds=at,frame_seconds=float(match[1]),size=im.size,
                         sha256=sha256(temp.read_bytes()).hexdigest())
            im.verify()
        publish_file(temp,dest)
    out=json.dumps(receipt,indent=2)
    if report:
        with report.open('x',encoding='utf8') as f:
            f.write(out+'\n')
    print(out)


def compare_inputs(paths):
    """Report native RGB differences for same-size copies, never a geolocation probability."""
    def get(path):
        with Image.open(path,formats=('JPEG','PNG','WEBP')) as im:
            need(im.width*im.height<60000000,'Use smaller working files')
            return ImageOps.exif_transpose(im).convert('RGB')
    a=get(paths[0])
    for path in paths[1:]:
        b=get(path)
        need(a.size==b.size,'Compare registered images at identical dimensions. Do not stretch different views')
        print(json.dumps(dict(file=path.name,size=a.size,rgb_mae_0_255=distance(a,b)), ensure_ascii=False))
