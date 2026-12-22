"""Compose explanatory pages. Every annotated point uses the same transform as its image."""
import math
from PIL import Image, ImageDraw, ImageFilter, ImageOps
import callouts
import sections
from plan import ease, mix, need, source, typeset

INK, PAPER, FOAM = '#10171b', '#f8f3e9', '#cdd4d4'
GOLD, SKY = '#ffca76', '#93e9e1'


def paper(image, size, light):
    # An unfocused wash is decoration. Evidence is always original, unpainted pixels.
    view = ImageOps.fit(image,(360,round(360*size[1]/size[0])))
    tint = view.filter(ImageFilter.GaussianBlur(5)).resize(size)
    base = Image.new('RGB',size,PAPER if light else INK)
    # Visible edge texture fills the unused device margins, without adding information.
    ambient = Image.blend(base,tint,.07 if light else .126)
    if light:
        return ambient
    fade = Image.new('L',(1,size[1]))
    fade.putdata([round(98*max(0,1-y/(size[1]*.241))**1.6+
                        101*max(0,1-(size[1]-y)/(size[1]*.325))**1.7)
                  for y in range(size[1])])
    return Image.composite(view.filter(ImageFilter.GaussianBlur(1.6)).resize(size),
                           ambient,fade.resize(size))


def trace(draw, vertices, fraction, color):
    segments = [(a,b,math.dist(a,b)) for a,b in zip(vertices,vertices[1:])]
    remaining = sum(c for _,_,c in segments)*fraction
    if remaining<=0:
        return
    line = [vertices[0]]
    for a,b,length in segments:
        if length>remaining:
            line.append(tuple(mix(m,n,remaining/length) for m,n in zip(a,b)))
            break
        line.append(b)
        remaining -= length
    draw.line(line,fill=INK,width=9,joint='curve')
    draw.line(line,fill=color,width=5,joint='curve')
    xx,yy = line[-1]
    draw.ellipse((xx-7,yy-7,xx+7,yy+7),fill=color,outline=INK,width=2)


def axis(span, target, start, end, a, b, scale):
    # Prefer the unshifted full view. Shift the camera, never the evidence alone.
    desired = (start+end)/2 - scale*(a+b)/2
    if span*scale >= target:
        desired = min(0,max(target-span*scale,desired))
    else:
        desired = (target-span*scale)/2
    return max(start-a*scale,min(end-b*scale,desired))


class Lens:
    def __init__(self, image, band, region, visible_box, path, points, name, notes=False):
        self.image, self.band, self.name = image,band,name
        left, top, right, bottom = band
        w, h = image.size
        l,t,r,b = region or [0,0,1,1]
        self.x0,self.y0,self.x1,self.y1 = l*w,t*h,r*w,b*h
        self.points = [w*x for x in points]
        self.marked, self.path = visible_box, [(w*x,h*y) for x,y in path]
        margin = 23 if visible_box or notes else 5
        self.inner = left+margin, top+margin, right-margin, bottom-margin
        maxw,maxh = right-left-2*margin,bottom-top-2*margin
        self.start = None
        self.full = not region or (not visible_box and not notes)
        self.z0 = min(maxw/w,maxh/h)
        self.z1 = min(maxw/((r-l)*w), maxh/((b-t)*h))
        if self.points:
            self.center = (self.points[0]+self.points[-1])/2
            radius = max(self.center-self.x0,self.x1-self.center)
            self.z1 = min(self.z1, maxw/(2*radius))
        if region:
            self.z0 = min(self.z1, max(self.z0,min(1080/w, (bottom-top)/h)))
        if region:
            # Leave motion headroom also for a wide selection near a photo edge.
            self.z0 = min(self.z0,self.z1*.90)
        else:
            self.z0 = .923*self.z1

    def transform(self, t):
        k = ease(t) if self.full else ease((t-.15)/.50)
        z = mix(self.z0,self.z1,k)
        l,u,r,b = self.inner
        x = axis(self.image.width,1080,l,r,self.x0,self.x1,z)
        y = axis(self.image.height,self.band[3]-self.band[1],u-self.band[1],b-self.band[1],
                 self.y0,self.y1,z)+self.band[1]
        if self.name in ('first','second') and not self.points:
            x = (l+r-(self.x0+self.x1)*z)/2
            y = (u+b-(self.y0+self.y1)*z)/2
        if self.points:
            x = mix(x, (l+r)/2-z*self.center,k)
        return z,x,y

    def paint(self, out, audit, t, side=0):
        z,x,y = self.transform(1 if self.start else t)
        l,u,r,b = x+self.x0*z, y+self.y0*z, x+self.x1*z, y+self.y1*z
        if self.start:
            # Interpolate screen-space bounds, keeping the active detail inside the safe lane.
            a = self.start
            k = ease((t-.035)/.45)
            p,q,v = a.transform(1)
            l,u = mix(q+p*a.x0,l,k),mix(v+p*a.y0,u,k)
            r,b = mix(q+p*a.x1,r,k),mix(v+p*a.y1,b,k)
            z,x,y = mix(p,z,k),mix(q,x,k),mix(v,y,k)
        audit.mark(self.name+'.subject',(l,u,r,b))
        if out is not None:
            left = max(0,math.ceil(x)); top = max(self.band[1],math.ceil(y))
            right = min(out.width,math.floor(x+self.image.width*z))
            bottom = min(self.band[3],math.floor(y+self.image.height*z))
            if right>left and bottom>top:
                tile = self.image.transform((right-left,bottom-top), Image.Transform.AFFINE,
                                            (1/z,0,(left-x)/z,0,1/z,(top-y)/z),Image.Resampling.BILINEAR)
                out.paste(tile,(left,top))
            draw = ImageDraw.Draw(out)
        if not self.marked:
            return
        color = SKY if side else GOLD
        arm = min(44,(r-l)*.26,(b-u)*.26)*ease((t-.014)/.115)
        if arm>1:
            audit.mark(self.name+'.brackets',(l-6,u-6,r+6,b+6))
            if out is not None:
                for xx,dx in ((l,arm),(r,-arm)):
                    for yy,dy in ((u,arm),(b,-arm)):
                        path = [(xx+dx,yy),(xx,yy),(xx,yy+dy)]
                        draw.line(path,fill=INK,width=10)
                        draw.line(path,fill=color,width=6)
        f = ease((t-.51)/.34)
        if self.path and f:
            v = [(x+a*z,y+c*z) for a,c in self.path]
            xs,ys = zip(*v)
            audit.mark(self.name+'.trace',(min(xs)-8,min(ys)-8,max(xs)+8,max(ys)+8))
            if out is not None:
                trace(draw,v,f,color)
        if self.points:
            for j,a in enumerate([self.points[0],self.points[-1],*self.points[1:-1]]):
                growth = ease((t-.65-.22*j/len(self.points))/.115)
                if not growth:
                    continue
                sx = a*z+x
                audit.mark(f'{self.name}.anchor{j}',(sx-8,b-(b-u)*growth-6,sx+8,b+8))
                if out is not None:
                    end = b-(b-u)*growth
                    draw.line((sx,b,sx,end),fill=INK,width=8)
                    draw.line((sx,b,sx,end),fill=color,width=4)
                    draw.ellipse((sx-7,b-7,sx+7,b+7),fill=color,outline=INK,width=2)


class Page:
    def __init__(self, root, scene, font_path, profile, number, total):
        self.root,self.s,self.font,self.p = root,scene,font_path,profile
        self.number = number
        self.layers,self.lenses,self.gallery = [],[],[]
        self.wipe = None
        self.outlines = []
        self.notes = []
        self.measures, self.samples = [],[]
        first = source(root,scene['image'])
        self.light = scene.get('theme','ink')=='paper'
        self.ink = '#192222' if self.light else PAPER
        self.muted = '#3b4745' if self.light else FOAM
        self.accent = '#994119' if self.light else GOLD
        self.sheet = paper(first,profile.size,self.light)
        self.draw = ImageDraw.Draw(self.sheet)
        top = profile.top+5
        l,_,r,_ = profile.lane(top,top+55)
        l+=8; r-=8
        index = self.type(f'{number:02} / {total:02}',180,41,39,1,600)
        idxw = max(v[2]-v[0] for v in index[2])
        if total>1:
            self.write('page',index,r-idxw,top+2,self.muted)
        tag = scene.get('tag') or 'PHOTO CLUE'
        label = self.type(tag,r-l-56-(idxw+35 if total>1 else 0),42,39,1,650)
        self.draw.rectangle((l,top+5,l+26,top+31),fill=self.accent)
        self.layers.append(('index-mark',(l,top+5,l+27,top+32),None))
        self.write('section',label,l+46,top,self.accent)
        y = top+73
        l,_,r,_ = profile.lane(y,y+185)
        title = self.type(scene['title'],r-l-16,76,53,2,790)
        self.write('title',title,l+8,y,self.ink)
        y += title[-1]+40
        self.min_y = y
        end = profile.bottom-10
        ll,_,rr,_ = profile.lane(end-275,end)
        caption = self.type(scene['caption'],rr-ll-16,54,48,4,540)
        cy = end-caption[-1]
        self.write('caption',caption,ll+8,cy,self.ink)
        self.draw.rectangle((ll+9,cy-30,ll+85,cy-24),fill=self.accent)
        self.layers.append(('caption-rule',(ll+9,cy-30,ll+86,cy-23),None))
        end = cy-54
        if scene.get('evidence'):
            end = self.evidence(end)
        self.max_y = end
        need(end-y>=178, f'Scene {number} is too dense. Split evidence or shorten the caption.')
        if scene.get('gallery'):
            self.arrange_gallery(y,end)
        elif scene.get('span'):
            if 'outlines' in scene['span']:
                sections.overlay(self,first,y,end)
            else:
                self.measures,self.samples = sections.arrange(self,first,y,end)
        elif scene.get('wipe'):
            self.arrange_wipe(first,y,end)
        elif scene.get('other'):
            self.pair(first,y,end)
        else:
            if scene.get('label'):
                y = self.label('image-label',scene['label'],y)
            need(end-y>=146,'Shorten the image label or split evidence')
            self.lenses.append(Lens(first,profile.lane(y,end),scene.get('box') or scene.get('focus'),
                                    'box' in scene, scene.get('trace',[]), [],'image', bool(scene.get('marks'))))
            if scene.get('from_box'):
                self.lenses[0].start = Lens(first,profile.lane(y,end),scene['from_box'],True,[],[],'image')
            if scene.get('marks'):
                self.notes = callouts.allocate(self.lenses[0],scene['marks'],self.font,scene.get('keep_clear',[]))

    def type(self,text,width,ideal,minimum,lines,weight=530):
        return typeset(self.font,text,width,ideal,minimum,lines,weight)

    def write(self,name,types,x,y,color):
        font,rows,boxes,step,height = types
        for i,(line,(l,t,r,b)) in enumerate(zip(rows,boxes)):
            y0 = y+i*step
            self.draw.text((x-l,y0-t),line,anchor='lt',font=font,fill=color)
            self.layers.append((name+'.'+str(i),(x,y0,x+r-l,y0+b-t),font.size))

    def label(self,key,text,y):
        l,_,r,_ = self.p.lane(y,y+56)
        line = self.type(text,r-l-16,42,39,1,600)
        self.write(key,line,l+8,y,self.muted)
        return y+line[-1]+14

    def evidence(self,end):
        s = self.s
        # Evidence stays readable during the shot, even with muted playback.
        for i,item in reversed(list(enumerate(s['evidence']))):
            l,_,r,_ = self.p.lane(self.min_y,end)
            a = self.type(item['name'],r-l-56,42,39,2,640)
            b = self.type(item['detail'],r-l-56,41,39,2,490)
            y = end-a[-1]-b[-1]-15
            key = f'evidence{i+1}'
            self.write(key+'.name',a,l+38,y,self.accent)
            self.write(key+'.detail',b,l+38,y+a[-1]+15,self.muted)
            self.draw.rectangle((l+8,y+2,l+15,end-1), fill=self.accent)
            self.layers.append((key+'.rule',(l+8,y+2,l+16,end),None))
            end = y-30
        return end

    def pair(self,first,y,end):
        s = self.s
        middle = (end+y)//2
        left,_,right,_ = self.p.lane(y,end)
        for side,img,top,bottom in [(0,first,y,middle-12),(1,source(self.root,s['other']),middle+12,end)]:
            prefix = 'other_' if side else ''
            name = 'second' if side else 'first'
            if s.get(prefix+'label'):
                top = self.label(name+'.name',s[prefix+'label'],top)
            need(bottom-top>140,'Give the comparison more room by shortening the caption')
            self.lenses.append(Lens(img, (left,top,right,bottom), s[prefix+'box'],True,
                                    s.get(prefix+'trace',[]), [x[side] for x in s.get('points',[])],name))
            if prefix+'from_box' in s:
                self.lenses[-1].start = Lens(img,(left,top,right,bottom),s[prefix+'from_box'],True,[],[],name)
        if s.get('points'):
            span = min((v.points[-1]-v.points[0])*v.z1 for v in self.lenses)
            for v in self.lenses:
                v.z1 = span/(v.points[-1]-v.points[0])
                v.z0 = min(v.z0,v.z1)

    def arrange_wipe(self,first,y,end):
        l,_,r,_ = self.p.lane(y,end)
        mid = (l+r)//2
        height = 0
        for i,label in enumerate([self.s.get('label') or 'A',self.s.get('other_label') or 'B']):
            a = self.type(label,mid-l-24,42,39,2,630)
            height = max(height,a[-1])
            self.write(f'wipe{i}',a,mid+12 if i else l+8,y,self.muted if i else self.accent)
        second = source(self.root,self.s['other'])
        need(first.size==second.size, 'Wipe needs equal dimensions and pre-aligned views')
        y+=height+20
        a = ImageOps.contain(first,(r-l-24,end-y-4),Image.Resampling.LANCZOS)
        b = second.resize(a.size,Image.Resampling.LANCZOS)
        x = mid-a.width//2
        self.wipe = (x,(y+end-a.height)//2,a,b)

    def arrange_gallery(self,y,end):
        tiles = self.s['gallery']
        if self.s.get('label'):
            y = self.label('gallery-label', self.s['label'], y)
        l,_,r,_ = self.p.lane(y,end)
        rows = math.ceil(len(tiles)/2)
        w = (r-l-52)//2
        h = (end-y-14)//rows
        labels = [self.type(item['label'],w,41,39,2,560) for item in tiles]
        textheight = max(a[-1] for a in labels)
        imgheight = h-textheight-44
        need(imgheight>=92,'Shorten gallery labels or split candidates into two pages')
        for i,(ref,lab) in enumerate(zip(tiles,labels)):
            x0 = l+12+(w+26)*(i%2)
            if i==2 and len(tiles)==3:
                x0 = (l+r-w)//2
            y0 = y+10+(i//2)*h
            im = ImageOps.contain(source(self.root,ref['image']),(w,imgheight),Image.Resampling.LANCZOS)
            self.gallery.append((x0+(w-im.width)//2,y0+(imgheight-im.height)//2,im))
            self.write(f'candidate{i+1}.label',lab,x0,y0+imgheight+17,self.ink)

    def frame(self, audit, t, paint=True, transition=False):
        audit.begin(self.number, transition)
        for item in self.layers:
            audit.mark(*item)
        out = self.sheet.copy() if paint else None
        for i,lens in enumerate(self.lenses):
            lens.paint(out,audit,t,i)
        callouts.display(out,audit,t,self.notes)
        sections.display(out,audit,t,self.measures)
        for i,(x,y,img) in enumerate(self.gallery):
            show = ease((t-.4*i/len(self.gallery))/.14)
            w,h = img.size
            audit.mark(f'candidate{i+1}',(x,y,x+w,y+h))
            if paint:
                out.paste(Image.blend(out.crop((x,y,x+w,y+h)),img,show),(x,y))
            if self.s.get('select')==i+1 and t>.62:
                audit.mark('selection',(x-11,y-11,x+w+11,y+h+11))
                if paint:
                    trace(ImageDraw.Draw(out),[(x-3,y-3),(x+w+2,y-3),(x+w+2,y+h+2),
                                                (x-3,y+h+2),(x-3,y-3)],ease((t-.62)/.24),self.accent)
        if self.wipe:
            x,y,a,b = self.wipe
            w,h = a.size
            audit.mark('both-sources',(x,y,x+w,y+h))
            cut = round(w*(1-ease((t-.06)/.54)+.5*ease((t-.68)/.24)))
            if self.outlines:
                cut = round(w*(1-ease((t-.28)/.39)))
            if 0<cut<w:
                audit.mark('divider',(x+cut-10,y,x+cut+11,y+h))
            if paint:
                out.paste(a,(x,y))
                if cut<w:
                    out.paste(b.crop((cut,0,w,h)),(x+cut,y))
                if 0<cut<w:
                    draw = ImageDraw.Draw(out)
                    c = x+cut
                    draw.line((c,y,c,y+h-1),fill=INK,width=8)
                    draw.line((c,y,c,y+h-1),fill=PAPER,width=4)
                    draw.polygon([(c-10,y),(c+10,y),(c,y+17)],fill=PAPER)
        for j,line in enumerate(self.outlines):
            amt=ease((t-(.025 if not j else .39))/.32)
            if not amt:
                continue
            xs,ys=zip(*line)
            audit.mark(f'outline{j}',(min(xs)-8,min(ys)-8,max(xs)+8,max(ys)+8))
            if paint:
                trace(ImageDraw.Draw(out),line,amt,SKY if j else GOLD)
        return out


def proof(image,profile):
    """Paint a separate diagnostic image. Never call on the exported media path."""
    mask = Image.new('L',profile.size,116)
    for l,t,r,b in profile.bands:
        ImageDraw.Draw(mask).rectangle((l,t,r-1,b-1),fill=0)
    result = Image.composite(Image.new('RGB',profile.size,'#b52032'),image,mask)
    draw = ImageDraw.Draw(result)
    for l,t,r,b in profile.bands:
        for x in (l,r-1):
            draw.line((x,t,x,b-1),fill=SKY,width=4)
    for i,(l,t,r,b) in enumerate([profile.bands[0],profile.bands[-1]]):
        y=t if i==0 else b-1
        draw.line((l,y,r-1,y),fill=SKY,width=4)
    return result
