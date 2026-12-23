#!/usr/bin/env python3
"""Local Photo Clue exports and maintenance. The visual agent interprets the photo."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
from investigation import checkpoint, read_record

HOME = Path(__file__).resolve().parent.parent
VERSION = (HOME/'VERSION').read_text('utf8').strip()


def doctor(args):
    print('Photo Clue',VERSION,'| Python',sys.version.split()[0])
    if args.mode=='analysis':
        print('Use a vision-enabled agent. No renderer or network required for visual clues.')
        return 0
    faults = []
    try:
        import PIL
        from plan import choose_font
        print('Pillow',PIL.__version__)
        if tuple(map(int,PIL.__version__.split('.')[:2]))<(9,2):
            faults.append('Pillow >= 9.2')
        print('font',choose_font(args.font,args.text))
    except (ImportError,ValueError,OSError) as exc:
        faults.append(str(exc))
    if args.mode=='video':
        for name in ('ffmpeg','ffprobe'):
            tool = shutil.which(name)
            if tool:
                print(name,tool)
            else:
                faults.append(name)
        if shutil.which('ffmpeg'):
            encoders = subprocess.check_output(['ffmpeg','-hide_banner','-encoders'])
            for name in ('libx264','aac'):
                if name.encode() not in encoders.split():
                    faults.append(name+' encoder')
    for issue in faults:
        print('Missing:',issue,file=sys.stderr)
    return int(bool(faults))


def main(argv=None):
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure') and not stream.isatty():
            stream.reconfigure(encoding='utf-8',errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version',action='version',version='Photo Clue '+VERSION)
    commands = parser.add_subparsers(dest='command',required=True)
    commands.add_parser('version',help='show the installed version offline')
    point = commands.add_parser('checkpoint',help='evaluate the default pause rules for an open search')
    point.add_argument('--record',metavar='FILE',help='review a local case or plan, or read UTF-8 JSON from -')
    point.add_argument('--elapsed',type=int,metavar='SECONDS',help='active lookup time since the start or last consent')
    point.add_argument('--rounds',nargs='+',choices=['gain','flat','blocked'],default=[],help='checks in order, ignoring blocked attempts')
    point.add_argument('--candidate',action='store_true',help='at least one specific candidate has external support')
    doc = commands.add_parser('doctor',help='inspect just the prerequisites you need')
    doc.add_argument('mode',choices=['analysis','image','video'],default='analysis',nargs='?')
    doc.add_argument('--font')
    doc.add_argument('--text',default='Photo Clue 0123 图片线索')
    for name,helptext in [('image','one annotated still'),('cards','a new folder of numbered PNGs'),
                          ('preview','contact sheet with optional guides'),('video','a 1080x1920 MP4'),
                          ('check','test geometry without encoding')]:
        sub = commands.add_parser(name,help=helptext)
        sub.add_argument('plan',type=Path)
        if name!='check':
            sub.add_argument('--out',type=Path,required=True)
        sub.add_argument('--report',type=Path,help='optional new .json audit path')
        sub.add_argument('--font',help='local .ttf, .ttc or .otf')
        sub.add_argument('--profile',help='xhs, wechat, vertical, douyin, xhs-video or profile.json')
        sub.add_argument('--scene',type=int,help='one scene, counted from 1')
        if name in ('cards','video'):
            sub.add_argument('--draft',action='store_true',help='mark every page as an unchecked draft')
        if name=='video':
            sub.add_argument('--audio',choices=['score','effects','mute'],default='score')
        if name=='preview':
            sub.add_argument('--overlay',action='store_true',help='shade reserved bands on the proof only')
        if name=='check':
            sub.add_argument('--evidence',action='store_true',help='require an inspectable comparison and supported claims')
            sub.add_argument('--still',action='store_true',help='test vertical stills without motion')
    take = commands.add_parser('frame',help='extract one documented frame from a local reference video')
    take.add_argument('movie',type=Path)
    take.add_argument('--at',type=float,required=True,help='playback seconds')
    take.add_argument('--out',type=Path,required=True)
    take.add_argument('--report',type=Path)
    diffs = commands.add_parser('compare',help='test for copies at the same pixel dimensions')
    diffs.add_argument('original',type=Path)
    diffs.add_argument('references',nargs='+',type=Path)
    queue = commands.add_parser('rank',help='order local reference photos for review and flag possible copies')
    queue.add_argument('original',type=Path)
    queue.add_argument('references',type=Path,nargs='*')
    queue.add_argument('--list',dest='reference_list',metavar='FILE',
                       help='read relative reference paths from a UTF-8 list or - for stdin')
    queue.add_argument('--basic',action='store_true',help='screen thumbnails without OpenCV')
    queue.add_argument('--cross-check',action='store_true',help='also compare references with one another (up to 16)')
    queue.add_argument('--report',type=Path,help='also write the results to a new .json')
    queue.add_argument('--brief',action='store_true',help='with --report, print counts and up to five IDs each for other views and possible input sources')
    queue.add_argument('--sheet',type=Path,help='private comparison PNG. For more than 16 references use --brief --report to draw the two shortlists')
    from updates import register, run
    register(commands)
    args = parser.parse_args(argv)
    try:
        if args.command=='version':
            print(VERSION)
        elif args.command=='checkpoint':
            if args.record is not None:
                if args.elapsed is not None or args.rounds or args.candidate:
                    raise ValueError('Use --record alone. Include time and evidence in the record')
                status = read_record(args.record)
            else:
                if args.elapsed is None and not args.rounds:
                    raise ValueError('Supply elapsed seconds or completed rounds')
                status = checkpoint(args.rounds,args.elapsed,args.candidate)
            print(json.dumps(status,ensure_ascii=False))
        elif args.command=='frame':
            from evidence import capture
            capture(args)
        elif args.command=='compare':
            from evidence import compare_inputs
            compare_inputs([args.original,*args.references])
        elif args.command=='rank':
            from ranking import rank
            rank(args)
        elif args.command=='doctor':
            return doctor(args)
        elif args.command in ('check-update','update','rollback','reminders'):
            return run(args,HOME)
        else:
            from export import export
            export(args)
    except (OSError,KeyError,TypeError,ValueError,IndexError,subprocess.SubprocessError) as exc:
        print('Photo Clue:',str(exc).replace('\n',' ')[:340],file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
