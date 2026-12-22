"""Find non-overlapping in-photo notes without requiring manual text coordinates."""
import math
from PIL import ImageDraw
from safe import inside, intersect, require
from plan import ease, typeset


def touches(a,b,pad=0):
    x,y,r,s = a
    l,t,u,v = intersect((x-pad,y-pad,r+pad,s+pad),b)
    return l<u and t<v


def allocate(lens, labels, font, keep_clear):
    # This shot holds the crop and reveals points sequentially, so captions never chase the camera.
    lens.z0 = lens.z1
    z,dx,dy = lens.transform(1.)
    w,h = lens.image.size
    protected = [(l*w*z+dx,t*h*z+dy,r*w*z+dx,b*h*z+dy) for l,t,r,b in keep_clear]
    anchors = [(round(x*z*w+dx),round(y*z*h+dy)) for x,y in [i['at'] for i in labels]]
    left,top,right,bottom = lens.band
    lane = left+6,top+5,right-6,bottom-5
    dots = [(x-15,y-15,x+16,y+16) for x,y in anchors]
    require(all(not touches(d,p,8) for i,d in enumerate(dots) for p in dots[:i]),
            'Clues too close. Narrow the focus or put them on separate pages.')
    choices = []
    for i,((x,y),item) in enumerate(zip(anchors,labels)):
        f,rows,boxes,_,size = typeset(font,item['text'],(right-left)*.47,43,39,1,640)
        l,t,r,b = boxes[0]
        width,height = r-l+42,size+28
        options = []
        for ox,oy in [(1,-1),(-1,-1),(1,1),(-1,1),(0,-1),(0,1),(1,0),(-1,0)]:
            for gap in (48,87,128):
                xx = x+gap if ox>0 else x-gap-width if ox<0 else x-width//2
                yy = y+gap if oy>0 else y-gap-height if oy<0 else y-height//2
                xx = max(lane[0],min(xx,lane[2]-width))
                yy = max(lane[1],min(yy,lane[3]-height))
                box = (xx,yy,xx+width,yy+height)
                ex,ey = max(xx,min(x,xx+width)),max(yy,min(y,yy+height))
                wire = min(x,ex)-4,min(y,ey)-4,max(x,ex)+5,max(y,ey)+5
                length = math.dist((x,y),(ex,ey))
                if (not inside(box,lens.band) or length<42 or any(touches(box,d,12) for d in dots)
                        or any(touches(box,area,10) for area in protected)
                        or any(touches(wire,d,6) for j,d in enumerate(dots) if i!=j)):
                    continue
                options.append((abs(length-72)+(0 if ox and oy else 10)+(0 if (x<(left+right)/2)==(ox>0) else 16),box,wire,(ex,ey)))
        choices.append((sorted(options), (f,rows[0],l,t)))

    def choose(i,prior):
        if i==len(choices):
            return prior
        options,spec = choices[i]
        for _,box,wire,endpoint in options:
            if any(touches(a,b,12) for a in (box,wire) for p in prior for b in p[:2]):
                continue
            found = choose(i+1,prior+[(box,wire,anchors[i],endpoint,spec)])
            if found:
                return found
        return None
    solution = choose(0,[])
    require(solution,'No room for these callouts. Shorten labels, reframe or split the page.')
    return solution


def display(out,audit,t,notes):
    for i,(rect,wire,point,end,spec) in enumerate(notes):
        start = .035+i*.52/len(notes)
        amt = ease((t-start)/.115)
        if not amt:
            continue
        k = f'note{i+1}'
        x,y = point
        u,v = end
        name = '#ffd388'
        audit.mark(k+'.pin',(x-15,y-15,x+16,y+16))
        audit.mark(k+'.wire',wire)
        if out is not None:
            draw = ImageDraw.Draw(out)
            line = (x,y,round(x+(u-x)*amt),round(y+(v-y)*amt))
            draw.line(line,fill='#141a1f',width=8)
            draw.line(line,fill=name,width=4)
            draw.ellipse((x-15,y-15,x+15,y+15),fill='#141a1f',outline=name,width=3)
            draw.ellipse((x-7,y-7,x+7,y+7),fill=name)
        if amt>=.98:
            f,text,l,top = spec
            audit.mark(k+'.label',rect,f.size)
            if out is not None:
                a,b,c,d = rect
                draw.rounded_rectangle((a,b,c-1,d-1),radius=12,fill='#141a1f',outline=name,width=2)
                draw.text((a+21-l,b+14-top),text,font=f,anchor='lt',fill='#fff9ec')
