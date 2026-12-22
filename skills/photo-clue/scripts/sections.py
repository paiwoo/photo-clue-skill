"""Measure two unwarped cross-sections on two different photographs."""
import math
from PIL import Image, ImageDraw
from plan import ease, source, need, font_at


def sample(spec, wh, down):
    # The second row is positioned by the first width. Its endpoints never set scale.
    need(isinstance(spec,list) and len(spec)==5 and all(type(k) in (int,float) and 0<=k<=1 for k in spec),
         'span needs [left, upper_y, right, lower_left, lower_right] per image in 0..1')
    w,h=wh
    l,y,r,ll,rr=spec
    need(r-l>=.02 and rr-ll>=.02,'Measure each width left to right')
    width=(r-l)*w
    center=(l+r)*w/2
    y0=y*h
    y1=y0+down*width
    need(y1<h,'The lower sample must be inside the photograph')
    rel=((ll*w-center)/width,(rr*w-center)/width)
    return {'w':width,'x':center,'y':y0,'offset':down,'outer':rel,
            'row':y1/h,'ratio':(rr-ll)/(r-l)}


def arrange(page, first, y, bottom):
    s = page.s
    spec = s['span']
    need(isinstance(spec,dict) and type(spec.get('down')) in (float,int) and .22<=spec['down']<=1.5,
         'Set span.down to the common offset in units of the upper width')
    images = [first,source(page.root,s['other'])]
    views = [sample(spec[key],im.size,spec['down']) for key,im in zip(('a','b'),images)]
    left,_,right,_ = page.p.lane(y,bottom)
    row=(bottom-y-22)//2
    height=row-59
    gap=119
    width=right-left-gap-12
    radius=max(.5,*(abs(x) for v in views for x in v['outer']))
    span=min((width-40)/(radius*2), (height-30)/(.34+spec['down']))
    need(span>=116 and span*spec['down']>=69,'Allow more vertical room for measured sections')
    results=[]
    for j,(im,v) in enumerate(zip(images,views)):
        key=f'span{j+1}'
        line_y=y+j*(row+22)
        page.label(key+'.label', s['other_label' if j else 'label'],line_y)
        top=line_y+57
        x=left+6+width*.5
        upper=top+(height-span*spec['down'])/2 + .087*span
        z=span/v['w']
        dx=x-z*v['x']
        dy=upper-z*v['y']
        # Clip the picture to its band with a gutter reserved for the real measurements.
        l=max(0,math.ceil(dx));r=min(right-gap,math.floor(dx+im.width*z))
        u=max(top,math.ceil(dy));b=min(top+height,math.floor(dy+im.height*z))
        need(r>l and b>u,'Measured subject outside the photo')
        tile=im.transform((r-l,b-u),Image.Transform.AFFINE,(1/z,0,(l-dx)/z,0,1/z,(u-dy)/z),Image.Resampling.BILINEAR)
        page.sheet.paste(tile,(l,u))
        accent = ('#a7431b' if j==0 else '#076b70') if page.light else ('#ffca76' if j==0 else '#93e9e1')
        # Both pictures always use the same unrounded upper span in output pixels.
        for k,(a,c) in enumerate([(-.5,.5),v['outer']]):
            x1,x2=x+span*a,x+span*c
            yy=upper+k*span*spec['down']
            need(l-1<=x1<x2<=r+1 and u-1<=yy<=b+1,'Measurement does not fit in the visible source')
            n=100 if k==0 else round(100*v['ratio'])
            color='#fff7e5' if k==0 else ('#ffca76','#93e9e1')[j]
            number=page.type(str(n),gap-12,52,40,1,710)
            results.append((key+('.lower' if k else '.upper'),x1,yy,x2,k,color,
                            right-gap+10,number,accent if k else page.ink))
        page.layers.append((key+'.subject',(min(x-span/2,x+span*v['outer'][0])-6,upper-.22*span,
                           max(x+span/2,x+span*v['outer'][1])+6,upper+span*spec['down']+8),None))
        if spec.get('guide'):
            need(span*spec['down']>=130,'Shorten text to make space for the vertical ruler')
            num=page.type(f"{spec['down']*100:g}",100,42,39,1,600)
            results.append((key+'.depth',x-35,upper,x-35,2,color,span*spec['down'],num,'#ffffff'))
    return results,views


def display(out,audit,t,items):
    if not items:
        return
    draw=ImageDraw.Draw(out) if out else None
    for name,left,y,right,k,color,nx,text,fg in items:
        if k==2:
            depth=nx
            amt=ease((t-.26)/.23)
            if amt>0:
                start=y+10
                end=start+(depth-22)*amt
                audit.mark(name,(left-15,start-4,left+15,end+5))
                if draw:
                    for ink,thickness in [('#121820',9),('#fbf6eb',4)]:
                        draw.line((left,start,left,end),fill=ink,width=thickness)
                        if amt>.14:
                            draw.line([(left-10,end-12),(left,end),(left+10,end-12)],fill=ink,width=thickness)
            if amt>.7:
                font,rows,boxes,step,h=text
                l,u,r,b=boxes[0]
                x0,y0=left+17,round(y+depth/2-h/2)
                audit.mark(name+'.value',(x0-5,y0-5,x0+r-l+5,y0+b-u+5),font.size)
                if draw:
                    draw.text((x0-l,y0-u),rows[0],font=font,anchor='lt',fill=fg,stroke_width=5,stroke_fill='#121820')
            continue
        phase=ease((t-(.50 if k else .04))/.23)
        if not phase:
            continue
        end=left+(right-left)*phase
        audit.mark(name,(left-7,y-14,end+7,y+14))
        if draw:
            for line,thick in [('#0c161b',10),(color,5)]:
                draw.line((left,y,end,y),fill=line,width=thick)
                for x in [left,end]:
                    draw.line((x,y-12,x,y+12),fill=line,width=thick)
        if phase<.975:
            continue
        font,rows,boxes,step,height=text
        l,u,r,b=boxes[0]
        y0=round(y-height/2)
        audit.mark(name+'.number',(nx,y0,nx+r-l,y0+b-u),font.size)
        if draw:
            draw.text((nx-l,y0-u),rows[0],font=font,anchor='lt',fill=fg)


def overlay(page,first,y,bottom):
    """Move one real exposure over the other. Only translation and uniform scale are allowed."""
    s=page.s
    spec=s['span']
    lines=spec['outlines']
    need(isinstance(lines,list) and len(lines)==2, 'Supply one outline per source')
    images=[first,source(page.root,s['other'])]
    need(type(spec.get('down')) in (float,int) and .22<=spec['down']<=1.5, 'Invalid sample offset')
    views=[sample(spec[k],im.size,spec['down']) for k,im in zip(('a','b'),images)]
    left,_,right,_=page.p.lane(y,bottom)
    mid=(left+right)//2
    height=0
    for j,(text,color) in enumerate([(s['label'],page.accent),(s['other_label'],'#076b70' if page.light else '#93e9e1')]):
        label=page.type(text,mid-left-25,42,39,1,640)
        page.write(f'key{j}',label,mid+10 if j else left+9,y,color)
        height=max(height,label[-1])
    y+=height+18
    paths=[]
    for line,im,v in zip(lines,images,views):
        need(isinstance(line,list) and 3<=len(line)<=240,'Use 3..240 points in each silhouette')
        pts=[]
        for pt in line:
            need(isinstance(pt,list) and len(pt)==2 and all(type(x) in (int,float) and 0<=x<=1 for x in pt),
                 'Outlines must follow source coordinates')
            pts.append(((pt[0]*im.width-v['x'])/v['w'],(pt[1]*im.height-v['y'])/v['w']))
        paths.append(pts)
    xs,ys=zip(*(paths[0]+paths[1]))
    x0,x1=min(xs)-.08,max(xs)+.08
    y0,y1=min(ys)-.08,max(ys)+.08
    zoom=min((right-left-28)/(x1-x0),(bottom-y-10)/(y1-y0))
    width,h=round(zoom*(x1-x0)),round(zoom*(y1-y0))
    need(zoom>80 and min(width,h)>=140, 'Enlarge the shared outlines')
    x=mid-width//2
    y+=(bottom-y-h)//2
    # Do not fill a missing part of the source with invented scenery.
    tiles=[]
    for im,v in zip(images,views):
        scale=v['w']/zoom
        dx,dy=v['x']+x0*v['w'],v['y']+y0*v['w']
        need(dx>=0 and dy>=0 and dx+width*scale<=im.width and dy+h*scale<=im.height,
             'One image lacks margin around the comparison. Use two panels instead')
        tiles.append(im.transform((width,h),Image.Transform.AFFINE,(scale,0,dx,0,scale,dy),Image.Resampling.BILINEAR))
    page.wipe=(x,y,*tiles)
    page.samples=views
    page.outlines=[[(x+(xx-x0)*zoom, y+(yy-y0)*zoom) for xx,yy in line] for line in paths]
