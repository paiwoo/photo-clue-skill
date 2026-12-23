"""Local reference triage. No lookup, location claims or edits to the case record."""
from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Optional

from plan import local, need, working_image
from PIL import Image, ImageChops, ImageOps, ImageStat


def distance(a, b):
    diff = ImageChops.difference(a, b)
    return round(sum(ImageStat.Stat(diff).mean)/3, 5)


def small(image):
    return image.resize((64, 64), Image.Resampling.LANCZOS)


def repeat_score(a, b):
    return min(distance(a, b), distance(a, ImageOps.mirror(b)))


def spread_points(x, y, a, b):
    """Show up to three separated correspondences in the original orientations."""
    points = []
    for p, q in zip(x, y):
        pair = [[round((float(v)+.5)/size, 6) for v, size in zip(pt, shape[::-1])]
                for pt, shape in ((p, a.shape), (q, b.shape))]
        if any(not .025 <= c <= .975 for pt in pair for c in pt):
            continue
        if any(sum((s-t)**2 for s, t in zip(u, v)) < .12**2
               for previous in points for u, v in zip(pair, previous)):
            continue
        points.append(pair)
        if len(points) == 3:
            break
    return points


@dataclass
class Sample:
    index: int
    path: Path
    digest: str
    thumb: Image.Image
    features: Optional[tuple] = None
    flipped: Optional[tuple] = None

    @cached_property
    def mean(self):
        return ImageStat.Stat(self.thumb).mean

    def identity(self):
        return dict(index=self.index, file=self.path.name, sha256=self.digest)


def file_digest(path):
    need(not path.drive.startswith('\\\\') and path.is_file(), 'Use a local JPEG, PNG or WebP file')
    digest = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def load_sample(index, path, matcher, digest=None):
    digest = digest or file_digest(path)
    try:
        image = working_image(path, 800)
    except OSError as exc:
        label = f'Reference {index}' if index else 'Input'
        raise ValueError(f'{label}: unreadable photo. Check the local JPEG, PNG or WebP file') from exc
    features = matcher.extract(image) if matcher else None
    return Sample(index, path, digest, small(image), features)


def screen(previous, current):
    # Compare every thumbnail, including mirrors. A suggestion always points to a supplied file.
    mirror = ImageOps.mirror(current.thumb)
    for other in previous:
        # The absolute difference of channel means bounds the pixel MAE from below.
        if sum(abs(u-v) for u, v in zip(other.mean, current.mean)) >= 12:
            continue
        direct = distance(other.thumb, current.thumb)
        reflected = distance(other.thumb, mirror)
        if min(direct, reflected) < 4:
            return other.index, 'similar_thumbnail', reflected < direct
    return None, None, None


class Matcher:
    """SIFT orders reviews. A separate, conservative pixel test screens likely copies."""
    def __init__(self):
        import cv2
        import numpy
        self.cv = cv2
        self.np = numpy
        if not hasattr(cv2, 'SIFT_create'):
            raise ImportError('No SIFT in this OpenCV build')
        try:
            self.sift = cv2.SIFT_create(nfeatures=1600)
            self.bf = cv2.BFMatcher(cv2.NORM_L2)
        except cv2.error as exc:
            raise ImportError('OpenCV lacks a usable SIFT implementation') from exc

    def describe(self, gray):
        if min(gray.shape) < 8:
            return gray, self.np.empty((0, 2), 'float32'), None
        points, descriptors = self.sift.detectAndCompute(gray, None)
        return gray, self.np.float32([p.pt for p in points]), descriptors

    def extract(self, image):
        return self.describe(self.np.asarray(image.convert('L')))

    def coverage(self, points, area):
        cv = self.cv
        return cv.contourArea(cv.convexHull(points))/area if len(points) > 2 else 0.

    def corner_cluster(self, x, y, a, b):
        """Flag one dominant pair of corners. A publisher graphic can move between photos."""
        if len(x)<4:
            return None
        np = self.np
        def corners(points, shape):
            u,v = ((points+.5)/shape[::-1]).T
            valid = ((u<.25)|(u>=.75)) & ((v<.25)|(v>=.75))
            return np.where(valid, (u>=.75).astype(int)+2*(v>=.75), -1)
        first, second = corners(x,a.shape), corners(y,b.shape)
        pairs = np.where((first>=0)&(second>=0),4*first+second,-1)
        bins = np.bincount(pairs[pairs>=0],minlength=16)
        i = bins.argmax()
        if bins[i]>=4 and 2*bins[i]>=len(x):
            return pairs==i
        return None

    def residual(self, a, b, matrix, area_a, area_b):
        cv, np = self.cv, self.np
        # Resample the denser view onto the coarser grid. Ignore borders and flat sky.
        if area_a < area_b:
            a, b = b, a
            try:
                matrix = np.linalg.inv(matrix)
            except np.linalg.LinAlgError:
                return None
        if not np.isfinite(matrix).all():
            return None
        warp = cv.warpPerspective(a, matrix, b.shape[::-1])
        mask = cv.warpPerspective(np.full_like(a, 255), matrix, b.shape[::-1])
        valid = cv.erode((mask == 255).astype('uint8'), np.ones((7, 7), 'uint8')).astype(bool)
        if valid.sum() < 4096:
            return None
        x, y = [cv.GaussianBlur(im, (5, 5), 1) for im in (warp, b)]
        textured = valid & ((cv.absdiff(x, cv.GaussianBlur(x, (0, 0), 2)) > 5) |
                            (cv.absdiff(y, cv.GaussianBlur(y, (0, 0), 2)) > 5))
        if textured.sum() < 512:
            return None
        delta = x.astype('int16') - y
        shift = int(np.clip(np.median(delta[valid]), -28, 28))
        diff = np.abs(delta - shift)
        return dict(mae=round(float(diff[valid].mean()), 3), offset=shift,
                    texture_mae=round(float(diff[textured].mean()), 3),
                    texture_outliers=round(float((diff[textured] > 12).mean()), 5))

    def match(self, first, second):
        cv, np = self.cv, self.np
        a, pa, da = first
        b, pb, db = second
        hits = {}
        if da is not None and db is not None and len(db) >= 2:
            for m, n in self.bf.knnMatch(da, db, k=2):
                if m.distance < .75*n.distance and (m.trainIdx not in hits or m.distance < hits[m.trainIdx].distance):
                    hits[m.trainIdx] = m
        info = dict(matches=len(hits), inliers=0, corner_inliers=0, review_inliers=0,
                    coverage=[0., 0.], priority=False, alignment=None, points=[])
        if len(hits) < 4:
            return info
        x = pa[[m.queryIdx for m in hits.values()]]
        y = pb[list(hits)]
        h, mask = cv.findHomography(x, y, cv.RANSAC, 4., maxIters=2000, confidence=.995)
        if h is None or mask is None or not np.isfinite(h).all():
            return info
        keep = mask.ravel().astype(bool)
        count = int(keep.sum())
        px, py = x[keep], y[keep]
        ca, cb = self.coverage(px, a.size), self.coverage(py, b.size)
        # Use the original transform for pixel-level copy screening. Only review hints
        # and order discount a dominant corner. No pixels are masked or changed.
        cluster = self.corner_cluster(px,py,a,b)
        spread = min(ca,cb)
        if cluster is not None:
            px, py = px[~cluster], py[~cluster]
            spread = min(self.coverage(px,a.size),self.coverage(py,b.size))
        info.update(inliers=count, corner_inliers=count-len(px), review_inliers=len(px),
                    coverage=[round(ca, 6), round(cb, 6)], priority=len(px)>=8 and spread>=.01)
        if info['priority']:
            info['points'] = spread_points(px, py, a, b)
        if count >= 16 and count >= .65*len(hits) and min(ca, cb) >= .015 and max(ca, cb) >= .15:
            info['alignment'] = self.residual(a, b, h, ca*a.size, cb*b.size)
        return info


def get_matcher():
    try:
        return Matcher()
    except (ImportError, AttributeError, OSError):
        return None


def aligned(info):
    r = info['alignment']
    return bool(r and r['mae'] < 4 and r['texture_mae'] < 5 and r['texture_outliers'] < .04)


def compare_view(matcher, sample, others):
    # Keep metrics relative to the input, even if a crop belongs to another reference.
    input_metrics = None
    for other in others:
        direct = matcher.match(other.features, sample.features)
        if other.index == 0:
            input_metrics = direct
        if aligned(direct):
            return input_metrics, other.index, False, direct['alignment']
        # Flip the fixed view once per batch. Never edit the source or the displayed orientation.
        if other.flipped is None:
            other.flipped = matcher.describe(other.features[0][:, ::-1].copy())
        mirror = matcher.match(other.flipped, sample.features)
        if aligned(mirror):
            if other.index == 0:
                for position, _ in mirror['points']:
                    position[0] = round(1-position[0], 6)
                input_metrics = mirror
            return input_metrics, other.index, True, mirror['alignment']
    return input_metrics, None, None, None


def triage(paths, *, basic=False, cross_check=False):
    need(not cross_check or len(paths) <= 17, 'Use --cross-check on a shortlist of at most 16 references')
    matcher = None if basic else get_matcher()
    if matcher:
        try:
            return review_batch(paths, matcher, cross_check)
        except matcher.cv.error:
            # Keep the whole list, never mix uncomputed matches with real zeroes.
            data = review_batch(paths, None, False)
            data['notice'] = 'OpenCV failed on this batch. '+data['notice']
            return data
    return review_batch(paths, None, False)


def review_batch(paths, matcher, cross_check):
    original = load_sample(0, paths[0], matcher)
    samples = [original]
    seen = {original.digest:original}
    rows = []
    for index, path in enumerate(paths[1:], 1):
        digest = file_digest(path)
        # Exact reposts cannot add a new framing. Keep each ID, reuse the first thumbnail.
        if digest in seen:
            first = seen[digest]
            sample = Sample(index, path, digest, first.thumb)
            target, reason, mirrored = first.index, 'same_file', False
        else:
            sample = load_sample(index, path, matcher, digest)
            target, reason, mirrored = screen(samples, sample)
        row = dict(**sample.identity(), matches=None, inliers=None, corner_inliers=None, review_inliers=None, coverage=None,
                   priority=None, alignment=None, copy_alignment=None, points=[])
        if matcher and target != 0 and reason != 'same_file':
            # Check the input first: an earlier thumbnail may itself be a crop of it.
            others = samples if cross_check and target is None else [original]
            metrics, matched, flipped, proof = compare_view(matcher, sample, others)
            row.update(metrics)
            if matched is not None:
                target, mirrored = matched, flipped
                row['copy_alignment'] = proof
                reason = 'aligned_pixels'
        if target is not None:
            row['priority'] = False if matcher else None
        row.update(copy_of=target, copy_reason=reason, mirrored=mirrored)
        rows.append(row)
        if not cross_check:
            sample.features = None
        if digest not in seen:
            samples.append(sample)
            seen[digest] = sample
    rows.sort(key=lambda row: (True, 0) if row['copy_of'] is not None else (False, -(row['review_inliers'] or 0)))
    notice = ('Inspect sources, capture groups and counterexamples. A match is not a location verdict.' if matcher
              else 'No OpenCV geometry. Check crops and sources manually. Order is for review only.')
    return dict(method='sift' if matcher else 'thumbnails', input=original.identity(), results=rows,
                cross_check=bool(matcher and cross_check), notice=notice)


def listed_paths(name):
    """Read only explicitly listed working files, relative to the list (or cwd for stdin)."""
    if name == '-':
        root = Path.cwd().resolve()
        raw = sys.stdin.buffer.read(2_000_001)
    else:
        path = Path(name)
        need(not path.drive.startswith('\\\\') and path.is_file(), 'Use a local reference list')
        root = path.absolute().parent.resolve()
        with path.open('rb') as stream:
            raw = stream.read(2_000_001)
    need(len(raw) <= 2_000_000, 'Use a reference list of at most 2 MB')
    paths = []
    for number, entry in enumerate(raw.decode('utf-8-sig').splitlines(), 1):
        if not entry.strip():
            continue
        filename = entry.replace('\\', '/')
        try:
            need(':' not in filename and not filename.startswith('/'), 'Use relative paths')
            paths.append(local(root, filename))
        except (OSError, ValueError, RuntimeError) as exc:
            raise ValueError(f'Reference list line {number}: use a file inside the list folder') from exc
    return paths


def short_report(data):
    rows = data['results']
    views = [r for r in rows if r['copy_of'] is None]
    # Copy links point to earlier input IDs. Walk in that order, not in display order.
    # A related encoding can lead to a source page but cannot add an independent view.
    related, digests = {0}, {}
    for row in sorted(rows, key=lambda r:r['index']):
        if row['copy_of'] not in related:
            continue
        related.add(row['index'])
        digests.setdefault(row['sha256'],row['index'])
    exact = digests.pop(data['input']['sha256'],None)
    sources = ([exact] if exact else []) + list(digests.values())
    return dict(method=data['method'], cross_check=data['cross_check'], total=len(rows),
                copy_flags=Counter(r['copy_reason'] for r in rows if r['copy_of'] is not None),
                review_first=[r['index'] for r in views[:5]], source_first=sources[:5],
                corner_flags=sum(bool(r['corner_inliers']) for r in views) if data['method']=='sift' else None,
                marked=sum(bool(r['points']) for r in views) if data['method']=='sift' else None,
                notice=data['notice'])


def rank(args):
    from export import destination
    report = destination(args.report) if args.report else None
    need(not report or report.suffix.lower()=='.json', 'Use a new .json report')
    need(not args.brief or report, 'Use --brief with --report to preserve every result')
    sheet = destination(args.sheet) if args.sheet else None
    need(not sheet or sheet.suffix.lower()=='.png', 'Use a new .png for the comparison sheet')
    need(args.reference_list is None or not args.references, 'Use either reference arguments or --list')
    refs = listed_paths(args.reference_list) if args.reference_list is not None else args.references
    need(refs, 'Provide one or more local reference photos')
    need(not sheet or len(refs) <= 16 or args.brief,
         'Use --sheet on a shortlist of at most 16 references or add --brief --report review.json')
    paths = [args.original, *refs]
    data = triage(paths, basic=args.basic, cross_check=args.cross_check)
    summary = short_report(data) if args.brief else None
    if sheet:
        from review_sheet import draw_sheet
        shown = data['results']
        if len(refs)>16:
            by_id = {r['index']:r for r in shown}
            shown = [by_id[i] for i in summary['review_first']+summary['source_first']]
        proof = draw_sheet(paths, shown)
        for row in [data['input'],*shown]:
            need(file_digest(paths[row['index']])==row['sha256'], 'A photo changed while preparing the sheet')
        data['sheet_order'] = [r['index'] for r in shown]
        if summary is not None:
            summary['sheet_order'] = data['sheet_order']
        with sheet.open('xb') as stream:
            proof.save(stream, format='PNG')
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    if report:
        with report.open('x', encoding='utf8') as stream:
            stream.write(text+'\n')
    if summary is not None:
        print(json.dumps(summary, ensure_ascii=False))
    else:
        print(text)
