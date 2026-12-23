"""Replay factual observations supplied by the agent. Does not read images or use a network."""
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from safe import require


def check_ref(value):
    require(text(value) and value==value.strip(), 'Expected a source URL or local:archive-id')
    ref = urlsplit(value)
    require((ref.scheme in ('http','https') and ref.hostname) or
            (ref.scheme=='local' and ref.path.strip('/ ')), 'Use the actual source URL or local:archive-id')
    require(not (ref.username or ref.password), 'Keep private source credentials out of plans')


def checkpoint(rounds, elapsed=None, candidate=False):
    """Check an unresolved search segment. The agent supplies evidence judgments."""
    if elapsed is not None and (type(elapsed) is not int or elapsed < 0):
        raise ValueError('Elapsed seconds must be a non-negative integer')
    flat = 0
    for item in rounds:
        if item == 'blocked':
            continue  # A failed request spends time but says nothing about the scene.
        if item not in ('gain', 'flat'):
            raise ValueError('Use gain, flat or blocked')
        flat = flat + 1 if item == 'flat' else 0
    reasons = []
    if flat >= 2:
        reasons.append('two_stalled_rounds')
    if elapsed is not None and elapsed >= 300 and not candidate:
        reasons.append('five_minutes_without_candidate')
    return dict(action='pause' if reasons else 'continue', reasons=reasons,
                stalled=flat, elapsed_seconds=elapsed, candidate=candidate)


def read_record(name):
    if name == '-':
        raw = sys.stdin.buffer.read(2_000_001)
    else:
        with Path(name).open('rb') as src:
            raw = src.read(2_000_001)
    require(len(raw) <= 2_000_000, 'Record too large')
    data = json.loads(raw.decode('utf-8-sig'))
    require(isinstance(data,dict), 'Expected a case or a plan containing case')
    return evaluate(case_from(data))


def case_from(data):
    """Forward only a conflict signal from any attached report, never paths or coordinates."""
    case = data.get('case',data)
    if isinstance(case,dict) and data is not case and reported_conflict(data):
        case = dict(case,board={'main_mismatch':True})
    return case


def reported_conflict(data):
    board = data.get('board')
    return isinstance(board,dict) and bool(board.get('main_mismatch'))


def text(value):
    return isinstance(value,str) and bool(value.strip())


def feature_key(row):
    return ' '.join(row['feature'].split()).casefold()


def origin(row):
    return row.get('group',row['ref'].split('#')[0])


def check_origins(case, log):
    """Cross-check supplied provenance. A repeated crop need not have the same URL."""
    groups, independence = {}, {}
    if 'original_ref' in case:
        check_ref(case['original_ref'])
        original = case['original_ref'].split('#')[0]
        independence[original] = False
    else:
        original = None
    for row in log:
        require(isinstance(row,dict) and text(row.get('route')) and text(row.get('result')),
                'Record the route and its result')
        if row.get('finding')=='blocked' and 'ref' not in row:
            continue
        check_ref(row.get('ref'))
        relation = row.get('relation')
        if relation not in ('same_photo','same_series','independent') or row.get('finding')=='blocked':
            continue
        ref, group = row['ref'].split('#')[0], origin(row)
        require(text(group) and groups.setdefault(ref,group)==group,
                'Use one capture group per source. Cite separate media directly')
        independent = relation=='independent'
        require(not (ref==original and independent) and independence.setdefault(group,independent)==independent,
                'The input and its related captures cannot become independent by changing links')


def observe(row, places, seen):
    require(text(row.get('candidate')) and row['candidate'] in places, 'Unknown candidate')
    require(row.get('relation') in ('independent','same_photo','same_series','context'),
            'Describe the source relationship to the input')
    place = places[row['candidate']]
    finding = row.get('finding')
    require(finding in ('match','shared','unclear','conflict','exclude','resolve'), 'Unknown finding')
    require(text(row.get('feature')), 'Identify the tested feature')
    key = feature_key(row)
    group = origin(row)
    event = (row['candidate'],finding,key)
    if finding=='match' and row['relation']=='independent':
        fresh = True
        if group not in place['groups']:
            place['groups'].append(group)
        place['support'].append(row)
    elif finding=='conflict':
        fresh = row['relation']=='independent'
        place['conflicts'].append(row)
    elif finding=='exclude':
        require(row['relation']=='independent', 'Exclusion needs independent counterevidence')
        fresh = not place['excluded_by']
        place['excluded_by'].append(row)
    elif finding=='resolve':
        pending = [r for r in place['conflicts']+place['excluded_by'] if feature_key(r)==key]
        require(pending and row['relation']=='independent' and all(origin(r)!=group for r in pending),
                'Resolve an existing conflict on the same feature with a separate source')
        place['conflicts'] = [r for r in place['conflicts'] if feature_key(r)!=key]
        place['excluded_by'] = [r for r in place['excluded_by'] if feature_key(r)!=key]
        place['resolutions'].append(dict(row, addresses=pending))
        fresh = True
    else:
        place['leads'].append(row)
        return False
    if place['excluded_by']:
        place['status'] = 'excluded'
    elif place['conflicts']:
        place['status'] = 'disputed'
    else:
        place['status'] = 'supported' if place['support'] else 'lead'
    if not fresh or event in seen:
        return False
    seen.add(event)
    return True


def check_answer(places, name):
    require(text(name) and name in places, 'Link the exact landmark name to a recorded candidate')
    place = places[name]
    require(place['status']=='supported',
            f"Candidate is {place['status']}. Check competing evidence before a landmark reveal")
    require(not place['missing'].strip(), 'Address the remaining question before closing this candidate')
    require(not any(p['status']=='supported' for other,p in places.items() if other!=name),
            'Distinguish the proposed answer from another supported candidate')
    features = {feature_key(r) for r in place['support']}
    alternative = any(r['relation']=='independent' and origin(r) not in place['groups']
                      for other, p in places.items() if other!=name
                      for r in p['excluded_by']+p['conflicts'])
    require(len(features)>=2 or alternative, 'Check a second detail or a real alternative before answering')


def evaluate(case):
    require(isinstance(case,dict) and text(case.get('input')) and text(case.get('prior')),
            'Record an input identifier and prior context for this photo')
    info = case.get('investigation')
    require(isinstance(info,dict) and text(info.get('scope')), 'Record the initial scope')
    gaps = info.get('candidates',{})
    require(isinstance(gaps,dict) and all(text(k) and isinstance(v,str) for k,v in gaps.items()),
            'Map candidate names to the remaining questions')
    places = {k:dict(status='lead', missing=v, support=[], leads=[], groups=[], conflicts=[],
                     resolutions=[], excluded_by=[])
              for k,v in gaps.items()}
    log, rounds = case.get('research'), info.get('rounds')
    require(isinstance(log,list) and isinstance(rounds,list) and rounds, 'Supply research and rounds')
    check_origins(case,log)
    external_conflict = reported_conflict(case)
    outcomes, blocked, ranges, unassigned = [], [], [], []
    tried, hints, pauses = [], [], []
    segment = 1
    elapsed = None
    result = checkpoint([])
    scope = info['scope']
    seen_scopes = {scope.strip().casefold()}
    seen_checks, examined = set(), {}
    start = 0
    for index,step in enumerate(rounds):
        require(isinstance(step,dict), 'Invalid round')
        if 'resume' in step:
            if result['action']!='pause' and (external_conflict or step.get('external_conflict') is True):
                result = checkpoint(outcomes,elapsed,False)
            require(result['action']=='pause' and step['resume'] is True and
                    set(step)<={'resume','hint','external_conflict'},
                    'Use resume only after a pause and explicit consent')
            # A hint may add new candidate names to the shared list later.
            pauses.append(dict(segment=segment, through=start, scope=scope, reasons=result['reasons'],
                               elapsed_seconds=elapsed, statuses=examined.copy()))
            segment += 1
            if 'hint' in step:
                require(text(step['hint']), 'Record the new hint separately')
                hints.append(dict(segment=segment,hint=step['hint']))
            outcomes, elapsed = [], None
            result = checkpoint([],candidate='supported' in examined.values() and not external_conflict)
            continue
        require(result['action']!='pause', 'Pause reached. Wait for consent and record resume before searching again')
        require(text(step.get('question')), 'Record a question per round')
        tried.append(step['question'])
        if 'elapsed' in step:
            require(type(step['elapsed']) is int and step['elapsed'] >= (elapsed or 0),
                    'Elapsed seconds cannot decrease within a segment')
            elapsed = step['elapsed']
        end = step.get('through',len(log))
        require(type(end) is int and start < end <= len(log), 'Check round boundaries')
        gain = checked = False
        for row in log[start:end]:
            if row.get('finding')=='blocked':
                blocked.append(row)
                continue
            checked = True
            if row.get('finding')=='range':
                require(text(row.get('scope')), 'State the narrower scope')
                scope = row['scope'].strip()
                if scope.casefold() not in seen_scopes:
                    gain = True
                    seen_scopes.add(scope.casefold())
                ranges.append(row)
            elif 'candidate' not in row and row.get('finding') in ('unclear','shared'):
                unassigned.append(row)
            else:
                if observe(row,places,seen_checks):
                    gain = True
                name = row['candidate']
                examined[name] = places[name]['status']
        start = end
        outcomes.append('gain' if gain else ('flat' if checked else 'blocked'))
        # An undated warning on an attached report describes the current state only.
        supported = 'supported' in examined.values() and not (external_conflict and index==len(rounds)-1)
        result = checkpoint(outcomes,elapsed,supported)
        if 'stop' in step:
            stop = step['stop']
            require(stop=='exhausted' or (stop=='blocked' and not checked),
                    'Use blocked if all routes failed or exhausted if no further check is available')
            result['reasons'].append('sources_blocked' if stop=='blocked' else 'routes_exhausted')
            result['action'] = 'pause'
    require(start==len(log), 'Unassigned research entries')
    if 'answer' in info:
        require(not external_conflict, 'Review main_mismatch against the original sources before answering')
        check_answer(places,info['answer'])
        result.update(action='answered',answer=info['answer'],reasons=[])
    elif result['action']=='pause':
        require(text(info.get('next')), 'Record the next useful check or why further work is unlikely to help')
    result.update(input=case['input'],prior=case['prior'],scope=scope,blocked=blocked,ranges=ranges,
                  unassigned=unassigned,pauses=pauses,external_conflict=external_conflict,
                  next=info.get('next'),candidates=places,rounds=outcomes,tried=tried,hints=hints,segment=segment)
    return result
