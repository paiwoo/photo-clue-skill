"""Export the same investigation as a still, carousel, inspection sheet or film."""
import json
from pathlib import Path
import subprocess
import tempfile
from PIL import Image

from plan import FPS, choose_font, read_plan, strings, ease, tool
from composition import Page, proof, INK
from safe import Audit, Profile, require


def verify_video(movie, size, frames, sound):
    raw = subprocess.check_output([tool('ffprobe'),'-v','error','-count_frames',
        '-show_entries','stream=codec_type,codec_name,pix_fmt,width,height,avg_frame_rate,nb_read_frames,duration,color_range,color_space,color_transfer,color_primaries',
        '-of','json',str(movie)])
    streams = json.loads(raw)['streams']
    tracks = [s for s in streams if s['codec_type']=='audio']
    require(bool(tracks)==sound,'Incorrect audio mode')
    if sound:
        require(tracks[0]['codec_name']=='aac' and abs(float(tracks[0]['duration'])-frames/FPS)<.08,
                'Unexpected audio duration')
    v = next(x for x in streams if x['codec_type']=='video')
    require((v['width'],v['height'],int(v['nb_read_frames']),v['avg_frame_rate'],v['codec_name'],v['pix_fmt'])
            == (*size,frames,f'{FPS}/1','h264','yuv420p'), 'Video stream verification failed')
    require([v.get(k) for k in ('color_range','color_space','color_transfer','color_primaries')]
            == ['tv','bt709','bt709','bt709'], 'Unexpected output color information')
    return streams


def start_encoder(target, size, scenes, audio):
    ff = tool('ffmpeg')
    tool('ffprobe')
    sound = ['-an']
    if audio!='mute':
        from score import write_score
        wav = target.parent/'score.wav'
        write_score(scenes,FPS,wav,audio)
        sound = ['-i',str(wav),'-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','160k','-ar','48000']
    w,h = size
    cmd = [ff,'-nostdin','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}',
           '-r',str(FPS),'-i','pipe:0',*sound,'-map_metadata','-1','-c:v','libx264','-threads','4',
           '-preset','veryfast','-crf','17','-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,'
           'setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
           '-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
           '-pix_fmt','yuv420p','-movflags','+faststart',str(target)]
    return subprocess.Popen(cmd,stdin=subprocess.PIPE)


def close_encoder(proc):
    try:
        proc.stdin.close()
    finally:
        status = proc.wait()
    require(not status, 'FFmpeg encoding failed')


def save_image(image,target):
    if target.suffix.lower()=='.png':
        image.save(target,compress_level=6)
    else:
        image.save(target,quality=94,subsampling=0)
    with Image.open(target) as reread:
        require(reread.size==image.size,'Incorrect export dimensions')
        reread.verify()


def destination(path):
    path = path.absolute()
    require(not path.is_symlink() and not path.exists(),f'Output exists. Use a fresh path: {path}')
    require(path.parent.is_dir(),'Create the parent folder first: '+str(path.parent))
    return path


def publish_file(temp, final):
    # Exclusive file creation avoids a check/rename race on systems where rename overwrites.
    import shutil
    with temp.open('rb') as source, final.open('xb') as target:
        shutil.copyfileobj(source,target)


def storyboard(root, scenes, indices, profile, font, audit, task, file=None,
               encoder=None, overlay=False, selected=False, moving=False):
    if task=='preview':
        cols = min(len(indices),3 if len(indices)%4 else 4)
        w = 324 if len(indices)<=12 else 216
        h = round(w*profile.h/profile.w)
        count = (len(indices)+cols-1)//cols
        board = Image.new('RGB',((w+6)*cols-6,(h+6)*count-6),'#4c5354')
    elif task=='cards':
        file.mkdir()
    for index,i in enumerate(indices):
        s = scenes[i]
        try:
            page = Page(root,s,font,profile,i+1 if not selected else 1,
                        len(scenes) if not selected else 1)
            page.number = i+1
            n = s['frames'] if moving else 1
            audit.layouts.append(dict(scene=i+1, frames=n, first=audit.frames+1,
                                      view=[page.min_y,page.max_y]))
            if page.samples:
                audit.layouts[-1]['widths'] = page.samples
            for frame in range(n):
                phase = frame/(n-1) if n>1 else 1.
                fade = 0.
                if n>1:
                    # A short dip through dark preserves one set of captions at a time.
                    if index and frame<4:
                        fade = .46*(1-ease(frame/4))
                    if index<len(indices)-1 and frame>=n-3:
                        fade = .46*ease((frame-n+4)/3)
                pic = page.frame(audit,phase,task!='check',fade>0)
                if task=='video':
                    if fade:
                        # Fade the photo panel, keeping text at stable contrast.
                        a,b = page.min_y,page.max_y
                        region = (0,a,profile.w,b)
                        panel = pic.crop(region)
                        pic.paste(Image.blend(panel,Image.new('RGB',panel.size,INK),fade),(0,a))
                    encoder.stdin.write(pic.tobytes())
            if task=='preview':
                if overlay:
                    pic = proof(pic,profile)
                board.paste(pic.resize((w,h),Image.Resampling.LANCZOS),
                            ((index%cols)*(w+6),(index//cols)*(h+6)))
            elif task=='cards':
                save_image(pic,file/f'{i+1:02}.png')
            elif task=='image':
                save_image(pic,file)
        except (ValueError,TypeError,OSError) as exc:
            raise ValueError(f'Scene {i+1}: {exc}') from exc
    if task=='preview':
        save_image(board,file)


def export(args):
    task = args.command
    profile = Profile(args.profile or ('vertical' if task in ('video','check') else 'xhs'))
    path = args.plan.resolve(strict=True)
    scenes = read_plan(path)
    indices = list(range(len(scenes)))
    if args.scene is not None:
        require(1<=args.scene<=len(scenes),'Scene is 1-based')
        indices = [args.scene-1]
    if task=='image':
        require(len(indices)==1,'For a multi-page plan choose --scene N, or use cards')
    if task=='video':
        require(profile.vertical,'Use vertical, douyin or xhs-video for video')
    from evidence import read_case, review
    case = read_case(path)
    draft = task in ('video','cards') and (getattr(args,'draft',False) or args.scene is not None)
    strict = task in ('video','cards') or getattr(args,'evidence',False)
    if draft:
        for i in indices:
            scenes[i]['tag'] = 'DRAFT  /  待核对'
        result = {'status':'draft only'}
    elif strict or (case is not None and task=='check'):
        result = review(path.parent,scenes,case)
    else:
        result = {'status':'layout only'}
    font = choose_font(args.font,'PHOTO CLUE0123456789/'+''.join(t for i in indices for t in strings(scenes[i])))
    audit = Audit(profile)
    common = (path.parent,scenes,indices,profile,font,audit,task)
    moving = task=='video' or (task=='check' and profile.vertical and not args.still)
    streams = None
    report = destination(args.report) if args.report else None
    if report:
        require(report.suffix.lower()=='.json','Report must be .json')
    if task=='check':
        storyboard(*common,moving=moving)
    else:
        dest = destination(args.out)
        require(report!=dest,'Report and export paths must differ')
        if task=='video':
            require(dest.suffix.lower()=='.mp4','Video requires .mp4')
        elif task in ('image','preview'):
            require(dest.suffix.lower() in ('.jpg','.jpeg','.png'),'Choose .png or .jpg')
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            target = Path(temp)/('media' + (dest.suffix if task!='cards' else ''))
            proc = None
            if moving:
                proc = start_encoder(target,profile.size,[scenes[i] for i in indices],args.audio)
            try:
                storyboard(*common,target,proc,getattr(args,'overlay',False),
                           selected=(task=='image'),moving=moving)
            finally:
                if proc:
                    close_encoder(proc)
            if moving:
                streams = verify_video(target,profile.size,audit.frames,args.audio!='mute')
            if task=='cards':
                dest.mkdir()
                for f in sorted(target.glob('*.png')):
                    publish_file(f,dest/f.name)
            else:
                publish_file(target,dest)
    summary = audit.summary()
    summary['evidence'] = result
    if streams:
        summary['streams'] = streams
    if report:
        with report.open('x',encoding='utf8') as f:
            json.dump(summary,f,ensure_ascii=False,indent=2)
    print(f"{task} | {profile.name} | {len(indices)} scene(s) | {audit.frames} frame(s) | "
          f"{audit.count} placements | geometry OK | {result['status']}" + (f' | {dest}' if task!='check' else ''))
