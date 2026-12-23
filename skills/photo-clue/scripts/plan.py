#!/usr/bin/env python3
"""Read local authoring plans, select fonts and wrap short multilingual captions."""
import json
import functools
from pathlib import Path
import shutil
import sys
sys.dont_write_bytecode = True

try:
    from PIL import Image, ImageFont, ImageOps
except ImportError:
    sys.exit('Pillow is missing. Use the Python environment that provides Pillow >= 9.2.')

from safe import require as need

FPS = 30


def ease(t):
    x = max(0., min(1., t))
    return x*x*x*(x*(x*6-15)+10)


def mix(a, b, t):
    return a+(b-a)*t


def tool(name):
    path = shutil.which(name)
    need(path, f'{name} is not on PATH')
    return path


def choose_font(path, text):
    paths = [path] if path else [
        'NotoSansSC-VF.ttf', 'NotoSansCJK-Regular.ttc', 'msyh.ttc', 'simhei.ttf',
        '/System/Library/Fonts/PingFang.ttc', '/System/Library/Fonts/STHeiti Medium.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', 'DejaVuSans.ttf', 'Arial.ttf']
    for item in paths:
        try:
            f = ImageFont.truetype(str(item), 28)
            tofu = bytes(f.getmask(chr(0x10ffff)))
            if all(bytes(f.getmask(ch)) not in (tofu, b'') for ch in set(text) if not ch.isspace()):
                return str(item)
        except OSError:
            continue
    raise ValueError('No font covering all captions. Use --font with a local TrueType/OpenType font, or simplify unsupported symbols.')


def strings(scene):
    for key in ['title', 'caption', 'tag', 'label', 'other_label']:
        value = scene.get(key, '')
        need(isinstance(value, str) and len(value) <= 160, 'Expected short text for '+key)
        yield value
    for item in scene.get('marks',[]):
        yield item['text']
    for entry in scene.get('gallery',[]):
        yield entry['label']
    for item in scene.get("evidence",[]):
        yield item["name"]
        yield item["detail"]


def crop_box(box):
    need(isinstance(box, list) and len(box) == 4 and all(type(x) in (int,float) and 0 <= x <= 1 for x in box), 'Box requires [left,top,right,bottom] in 0..1')
    l,t,r,b = box
    need(r-l >= .005 and b-t >= .005, 'Box is reversed or too small')
    return box


def read_plan(path):
    need(path.stat().st_size <= 2000000, "Plan too large")
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    need(isinstance(data,dict), 'Plan must be a JSON object')
    scenes = data.get('scenes')
    need(isinstance(scenes, list) and 1 <= len(scenes) <= 40, 'Provide 1 to 40 scenes')
    for n, s in enumerate(scenes, 1):
        need(isinstance(s, dict) and s.get('title') and s.get('caption'), f'Scene {n}: missing title/caption')
        need(isinstance(s.get('image'),str) and s['image'].strip(), f'Scene {n}: missing image')
        for key in ['caption','title']:
            need(isinstance(s.get(key),str) and s[key].strip(), f'Scene {n}: missing {key}')
        need(s.get('theme','ink') in ('ink','paper'), 'Use theme ink or paper')
        if 'focus' in s:
            crop_box(s['focus'])
            need(not any(k in s for k in ('box','gallery','other')), 'focus is a single unmarked subject region')
        if 'keep_clear' in s:
            need('marks' in s and isinstance(s['keep_clear'],list) and len(s['keep_clear'])<=10,
                 'keep_clear is a list of protected rectangles for callouts')
            l,t,r,b = s.get('focus',[0,0,1,1])
            for area in s['keep_clear']:
                x,y,w,h = crop_box(area)
                need(l<=x<w<=r and t<=y<h<=b,'Protected details must be within the focus rectangle')
        if 'marks' in s:
            marks = s['marks']
            need(isinstance(marks,list) and 1<=len(marks)<=3 and not any(k in s for k in ('gallery','other','box')),
                 'Use one to three callouts with one unboxed photo')
            l,t,r,b = s.get('focus',[0,0,1,1])
            for m in marks:
                need(isinstance(m,dict) and isinstance(m.get('text'),str) and 1<=len(m['text'].strip())<=30,
                     'Use short callout labels')
                pt = m['at']
                need(isinstance(pt,list) and len(pt)==2 and all(type(x) in (int,float) for x in pt)
                     and l<=pt[0]<=r and t<=pt[1]<=b,'The marked detail must be within the focus rectangle')
        if 'other_box' in s or 'other_label' in s:
            need(s.get('other'), 'Second region requires a second image')
        evidence = s.get('evidence',[])
        need(isinstance(evidence,list) and len(evidence)<=3 and not (evidence and s.get('other')), 'Use 1-3 source rows or two views, not both')
        for a in evidence:
            need(isinstance(a,dict) and a.get('kind') in ('source','match','conflict','unknown'), 'Invalid evidence kind')
            for key in ('name','detail'):
                need(isinstance(a.get(key),str) and 0<len(a[key].strip())<=80,'Expected short evidence name/detail')
        if 'span' in s:
            need(s.get('other') and s.get('label') and s.get('other_label') and not any(
                 z in s for z in ('wipe','points','other_box','trace','other_trace','box')),
                 'span needs two labelled photographs without another comparison mode')
        if 'wipe' in s:
            need(s.get('wipe') is True and s.get('other') and not any(z in s for z in ('points','other_box','trace','other_trace','box')), 'wipe needs two full, previously matched views without crop or anchors')
        if 'gallery' in s:
            tiles = s['gallery']
            need(isinstance(tiles,list) and 2<=len(tiles)<=4 and not (s.get('other') or evidence or 'box' in s), 'Use gallery with two to four items, no other views')
            for ref in tiles:
                need(isinstance(ref,dict) and isinstance(ref.get('image'),str) and ref['image'] and isinstance(ref.get('label'),str) and 0<len(ref['label'].strip())<=80, 'Each candidate needs image and label')
                need(ref['image']!=s['image'],'Candidate must have a separate source')
            need(len({a['image'] for a in tiles})==len(tiles),'Duplicate candidate image')
            if 'select' in s:
                need(type(s['select']) is int and 1<=s['select']<=len(tiles),'select is 1-based, omit it for an inconclusive comparison')
        else:
            need('select' not in s,'select is for gallery only')
        list(strings(s))
        need(not s.get('other') or s.get('wipe') or s.get('span') or s.get('box') and s.get('other_box'), f'Scene {n}: select both regions')
        for key in ['box','other_box']:
            if key in s:
                crop_box(s[key])
        for key, end in [('from_box','box'),('other_from_box','other_box')]:
            if key in s:
                x,y,u,v = crop_box(s[key])
                need(end in s and not s.get('points'), 'Pull back into a marked region without calibrated anchors')
                l,t,r,b = s[end]
                need(l<=x<u<=r and t<=y<v<=b, 'Start inside the final frame')
        for line_key, box_key in [('trace','box'),('other_trace','other_box')]:
            if line_key in s:
                trace = s[line_key]
                need(box_key in s and 2<=len(trace)<=100, 'Trace needs 2..100 vertices and a crop box')
                l,t,r,b = s[box_key]
                for pt in trace:
                    need(isinstance(pt,list) and len(pt)==2 and all(type(x) in (int,float) for x in pt) and l<=pt[0]<=r and t<=pt[1]<=b,'Trace must lie inside crop box')
        if 'points' in s:
            pts = s['points']
            need(s.get('other') and 2 <= len(pts) <= 12, 'points need paired views')
            for pt in pts:
                need(len(pt)==2 and all(isinstance(x,(int,float)) and 0 <= x <= 1 for x in pt), 'Invalid pair')
            for side, key in enumerate(['box', 'other_box']):
                xs = [pt[side] for pt in pts]
                need(all(x < y for x,y in zip(xs,xs[1:])) and xs[-1]-xs[0] > .02, 'Points must increase left-to-right in both images')
                need(s[key][0] <= xs[0] and xs[-1] <= s[key][2], 'Points outside the selected region')
        default = (7 if s.get('other') else 4.6 if s.get('box') else 3.6)
        seconds = s.get('seconds', max(default, min(9, 1.5+len(s['caption'])/6)))
        need(type(seconds) in (int,float) and 1 <= seconds <= 30, 'Scene duration must be 1..30 seconds')
        if 'gallery' in s and 'seconds' not in s:
            seconds = max(7.,seconds)
        if evidence and 'seconds' not in s:
            seconds = max(5.5+len(evidence)*1.1,seconds)
        s['frames'] = round(FPS*seconds)
    return scenes


def local(root, name):
    need(isinstance(name,str) and name and not Path(name).anchor and '..' not in Path(name).parts,
         'Use a relative project image path')
    p = (root/name).resolve()
    need(p.is_relative_to(root) and p.is_file(), 'Use a file inside the plan folder: '+str(name))
    return p


def source(root, name):
    return working_image(local(root,name), 2800)


def working_image(path, limit):
    try:
        with Image.open(path,formats=('JPEG','PNG','WEBP')) as im:
            need(im.width*im.height < 60000000, 'Reduce very large working copies first')
            a = ImageOps.exif_transpose(im).convert('RGB')
    except Image.DecompressionBombError as exc:
        raise ValueError('Reduce very large working copies first') from exc
    a.thumbnail((limit,limit), Image.Resampling.LANCZOS)
    a.info.clear()
    return a



@functools.lru_cache(maxsize=56)
def font_at(path, size, weight=530):
    f = ImageFont.truetype(path,size)
    try:
        axes = f.get_variation_axes()
        f.set_variation_by_axes([max(a['minimum'],min(a['maximum'],weight))
                                 if a['name']==b'Weight' else a['default'] for a in axes])
    except (AttributeError, OSError):
        pass
    return f


def wrap(text,font,width,count):
    """Balanced lines with simple Chinese punctuation and Latin word boundaries."""
    import re
    result = []
    opening = '（《【「『“‘([{'
    closing = '、。！？：，；）》】」』”’…,.!?:;)]}'
    for raw in text.splitlines():
        if len(result)>=count and raw.strip():
            return []
        tokens = re.findall(r"[a-zA-Z0-9]+(?:['.\-][a-zA-Z0-9]+)*|\s+|.",raw.strip())
        if not tokens:
            continue
        prefix = [0]
        for token in tokens:
            prefix.append(prefix[-1]+font.getlength(token))
        @functools.lru_cache(None)
        def best(i, remain):
            if i>=len(tokens):
                return (0, [])
            if remain<=0:
                return float('inf'), []
            if tokens[i].isspace():
                return best(i+1,remain)
            value = float('inf'), []
            for j in range(i+1,len(tokens)+1):
                if prefix[j]-prefix[i]>width+font.size*.18:
                    break
                if tokens[j-1].isspace() or tokens[j-1] in opening:
                    continue
                if j<len(tokens) and tokens[j] in closing:
                    continue
                tail,rows = best(j,remain-1)
                if tail==float('inf'):
                    continue
                word = ''.join(tokens[i:j]); gap = width-(prefix[j]-prefix[i])
                score = tail + gap*gap + width**2*.32
                if tokens[j-1] in closing:
                    score -= font.size**2*3
                if len(word)==1 and len(raw)>3:
                    score += width**2
                if score<value[0]:
                    l,t,r,b = font.getbbox(word,anchor='lt')
                    if r-l<=width:
                        value = score,[word]+rows
            return value
        _,rows = best(0,count-len(result))
        if not rows:
            return []
        result.extend(rows)
    return result


def typeset(path,text,width,ideal,minimum,lines,weight=530):
    for size in range(ideal,minimum-1,-1):
        font = font_at(path,size,weight)
        rows = wrap(text,font,width,lines)
        if rows:
            boxes = [font.getbbox(row,anchor='lt') for row in rows]
            step = max(max(b[3]-b[1] for b in boxes),size)+round(size*.23)
            return font,rows,boxes,step,step*(len(rows)-1)+max(b[3]-b[1] for b in boxes)
    raise ValueError('Split or shorten text for this display: '+text[:52])
