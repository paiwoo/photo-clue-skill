"""Geometry shared by stills, motion, review overlays and per-frame reports.
Coordinates are continuous pixels. A right/bottom edge is exclusive.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inside(box, outer):
    l, t, r, b = box
    x, y, u, v = outer
    return x <= l < r <= u and y <= t < b <= v


def intersect(*boxes):
    l, t, r, b = zip(*boxes)
    return max(l), max(t), min(r), min(b)


def project(width, height, screen, insets):
    """Map screen chrome back into the fitted or cropped media plane."""
    w, h, fit = screen
    require(w > 0 and h > 0 and fit in ('fit', 'fill'), 'Invalid screen')
    ratio = (min if fit == 'fit' else max)(w/width, h/height)
    dx, dy = (w-width*ratio)/2, (h-height*ratio)/2
    left, top, right, bottom = insets
    return (max(0, math.ceil((left-dx)/ratio)), max(0, math.ceil((top-dy)/ratio)),
            min(width, math.floor((w-right-dx)/ratio)), min(height, math.floor((h-bottom-dy)/ratio)))


class Profile:
    def __init__(self, name):
        aliases = {'douyin': 'vertical', 'xhs-video': 'vertical', 'rednote': 'xhs'}
        n = aliases.get(name, name)
        path = HERE/'profiles'/(n+'.json') if n in ('vertical','xhs','wechat') else Path(n)
        raw = json.loads(path.read_text('utf-8-sig'))
        self.name = raw['name']
        self.w, self.h = raw['width'], raw['height']
        require(self.w == 1080 and self.h in (1440,1920), 'Use 1080x1440 or 1080x1920')
        self.size = self.w, self.h
        self.vertical = self.h == 1920
        rect = raw['content']
        require(inside(rect, (0, 0, *self.size)), 'Invalid content area')
        rail = raw.get('right_rail')
        if rail:
            require(rect[1] <= rail[0] < rail[1] <= rect[3] and rect[0] < rail[2] <= rect[2],
                    'Invalid right rail')
        self.screens = raw.get('screens', [])
        insets = raw.get('insets', [0]*4)
        require(len(insets)==4 and min(insets)>=0, 'Invalid insets')
        projections = [project(*self.size, device, insets) for device in self.screens]
        # The right-side controls occupy only their specified height band.
        outer = intersect(tuple(rect), *((l,t,self.w if rail else r,b) for l,t,r,b in projections))
        l,t,r,b = outer
        require(r-l >= 480 and b-t >= 700, 'No usable content area for these screens')
        self.bounds = outer
        self.top, self.bottom = t,b
        self.bands = []
        if not rail:
            self.bands.append(outer)
        else:
            y0, y1, edge = rail
            edge = min([edge,r]+[x[2] for x in projections])
            require(edge-l >= 480, 'Interaction rail leaves too little room')
            for band in [(l,t,r,min(y0,b)), (l,max(y0,t),edge,min(y1,b)), (l,max(y1,t),r,b)]:
                if band[1]<band[3]:
                    self.bands.append(band)

    def lane(self, y0, y1):
        require(self.top <= y0 < y1 <= self.bottom, f'Outside vertical reading bounds at {y0}..{y1}')
        return intersect(*[(l,y0,r,y1) for l,t,r,b in self.bands if y1>t and y0<b])

    def assert_clear(self, rect, label):
        l,t,r,b = rect
        require(inside(rect,self.bounds), f'{label} outside reading bounds {self.bounds}: {rect}')
        require(inside(rect,self.lane(t,b)), f'{label} intersects the controls: {rect}')


class Audit:
    """Keep bounding envelopes for review, validate each real placement before encoding."""
    def __init__(self, profile):
        self.profile = profile
        self.frames = 0
        self.transitions = 0
        self.elements = {}
        self.layouts = []
        self.scene = 0
        self.count = 0

    def begin(self, scene, transition=False):
        self.frames += 1
        self.scene = scene
        self.transitions += int(transition)
        self.text_boxes = []

    def mark(self, name, box, text_px=None):
        label = f'{self.scene:02}/{name}'
        self.profile.assert_clear(box, f'{label} frame {self.frames}')
        if text_px:
            require(text_px >= 39, f'{name} below the secondary type floor')
            for other, rect in self.text_boxes:
                x,y,r,b = intersect(box,rect)
                require(x>=r or y>=b, f'{name} overlaps {other} on scene {self.scene}')
            self.text_boxes.append((name,box))
        self.count += 1
        if label not in self.elements:
            self.elements[label] = dict(first=self.frames, last=self.frames, count=0,
                                        envelope=list(box), font_px=text_px)
        row = self.elements[label]
        row['last'] = self.frames
        row['count'] += 1
        row['envelope'] = [f(a,b) for a,b,f in zip(row['envelope'],box,[min,min,max,max])]

    def summary(self):
        p = self.profile
        return {'check':'geometry only; device visibility and meaning require review',
                'profile':p.name,'size':p.size,'clear_bands':p.bands,'screens':p.screens,
                'frames':self.frames,'transition_frames':self.transitions,
                'placements_checked':self.count,'issues':[], 'layouts':self.layouts,
                'elements':self.elements}
