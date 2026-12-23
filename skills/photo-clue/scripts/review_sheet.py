"""Private visual review only. Preserve the direction, aspect and full field of both photos."""
from PIL import Image, ImageDraw, ImageFont
from plan import choose_font, font_at, working_image

INK = '#10191f'
LIGHT = '#f2f6f7'
MUTED = '#a9c4cd'
ACCENTS = ('#6af6df', '#ffcc66', '#f6a7ff')


def font(size, preferred=None):
    for name in ([preferred] if preferred else []) + ['DejaVuSans.ttf', 'Arial.ttf', 'LiberationSans-Regular.ttf']:
        try:
            return font_at(name, size, 570)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow 9
        return ImageFont.load_default()


def draw_sheet(paths, rows):
    board = Image.new('RGB', (1040, 56+370*len(rows)), INK)
    pen = ImageDraw.Draw(board)
    try:
        face = choose_font(None, '实拍对照原图参考逐张核位置疑似同源镜像角落集中复查主体')
    except ValueError:
        face = None
    label, note, number = font(22, face), font(19, face), font(15)
    title = 'PHOTO CLUE   /   实拍对照' if face else 'PHOTO CLUE   /   LOCAL REVIEW'
    if any(r['points'] for r in rows):
        guide = '两边的同号标记是待核对的位置' if face else 'Check the same numbers in both views'
    else:
        guide = '逐张看结构和相对位置' if face else 'Compare structures and their positions'
    pen.text((24, 14), title, fill=LIGHT, font=label)
    pen.text((536, 16), guide, fill=MUTED, font=note)
    original = working_image(paths[0], 800)

    def panel(photo, left, top, points, side):
        w, h = 480, 298
        pen.rectangle((left, top, left+w-1, top+h-1), fill='#0a1116')
        thumb = photo.copy()
        thumb.thumbnail((w, h), Image.Resampling.LANCZOS)
        x, y = left+(w-thumb.width)//2, top+(h-thumb.height)//2
        board.paste(thumb, (x, y))
        for num, pair in enumerate(points):
            u, v = pair[side]
            cx, cy = round(x+thumb.width*u), round(y+thumb.height*v)
            color = ACCENTS[num]
            for radius, stroke, width in ((10, INK, 4), (9, color, 2)):
                pen.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=stroke, width=width)
            dx = 16 if cx < left+w-29 else -16
            dy = -16 if cy > top+29 else 16
            bx, by = cx+dx, cy+dy
            pen.ellipse((bx-10, by-10, bx+10, by+10), fill=color, outline=INK)
            pen.text((bx, by), str(num+1), anchor='mm', fill=INK, font=number)

    for i, row in enumerate(rows):
        y = 56+i*370
        pen.line((24, y, 1016, y), fill='#354753')
        pen.text((24, y+10), '原图  00' if face else 'INPUT  00', font=label, fill=MUTED)
        ref = ('参考  ' if face else 'REF  ')+f"{row['index']:02d}"
        pen.text((536, y+10), ref, font=label, fill=LIGHT)
        if row['copy_of'] is not None:
            tag = f"疑似与 {row['copy_of']:02d} 同源" if face else f"CHECK COPY OF {row['copy_of']:02d}"
            if row['mirrored']:
                tag += '   /   镜像' if face else '   /   MIRROR'
            color = ACCENTS[1]
        elif row.get('corner_inliers'):
            tag, color = ('角落集中，复查主体' if face else 'CHECK CORNERS'), ACCENTS[1]
        elif row['points']:
            tag, color = ('核对标记处' if face else 'CHECK MARKED DETAILS'), ACCENTS[0]
        else:
            tag, color = ('人工比对' if face else 'VISUAL REVIEW'), MUTED
        pen.text((679, y+12), tag, font=note, fill=color)
        panel(original, 24, y+48, row['points'], 0)
        panel(working_image(paths[row['index']], 800), 536, y+48, row['points'], 1)
    return board
