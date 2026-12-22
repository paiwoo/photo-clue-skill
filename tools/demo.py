#!/usr/bin/env python3
"""Run the illustrated example locally. Never install packages or contact a service."""
from pathlib import Path
import argparse
import subprocess
import sys

BASE = Path(__file__).resolve().parents[1]
C = BASE/'skills/photo-clue/scripts/photo_clue.py'
ARCH = BASE/'examples/arch'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True,help='new local work directory')
    ap.add_argument('--font')
    ap.add_argument('--stills-only',action='store_true')
    args = ap.parse_args()
    path = args.out.resolve()
    if path.is_relative_to(BASE/'skills'):
        ap.error('Use a work directory outside skills')
    path.mkdir(parents=True,exist_ok=False)

    def run(mode,*options):
        font = ['--font',args.font] if args.font else []
        subprocess.run([sys.executable,'-B',C,mode,*options,*font],check=True)

    run('doctor','image')
    run('image',ARCH/'one.json','--out',path/'clue.png','--report',path/'clue.json')
    plan = ARCH/'plan.json'
    run('cards',plan,'--out',path/'xhs','--report',path/'cards.json')
    run('cards',plan,'--profile','wechat','--out',path/'wechat')
    run('preview',plan,'--out',path/'pages.jpg')
    run('preview',plan,'--profile','vertical','--overlay','--out',path/'check.jpg')
    run('check',plan,'--profile','vertical','--report',path/'geometry.json')
    if not args.stills_only:
        run('doctor','video')
        run('video',plan,'--out',path/'demo.mp4','--report',path/'rendered.json')
        graph = ('setpts=PTS/2.0,fps=10,scale=252:448:flags=lanczos,split[a][b];'
                 '[a]palettegen=max_colors=192:stats_mode=diff[map];'
                 '[b][map]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle')
        subprocess.run(['ffmpeg','-v','error','-nostdin','-i',path/'demo.mp4','-vf',graph,
                        '-loop','0','-n',path/'preview.gif'],check=True)
    (path/'CREDITS.md').write_bytes((ARCH/'CREDITS.md').read_bytes())
    print('Output:',path)


if __name__=='__main__':
    main()
