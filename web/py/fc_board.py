"""FreshCuff ScanMade - the scan board (a printed plate the hand rests on while it is scanned with a phone).

The board gives the software what a loose ruler cannot: four coded square markers at known places (scale, direction of
the fingers, which hand), a black bar of known size (an independent check of that scale), a plate of known thickness
and a cradle - the lower part of the standard size-4 cuff, fixed to the plate - that says where the band sits and
whose two side tabs must stay in view (if the hand hides one, the hand is not in the cradle).

Nothing here needs more than numpy / scipy / shapely (the browser build has no OpenCV): the markers are read in an
orthographic top view drawn from the textured mesh, as dark squares with a known 6 x 6 code inside.

Board frame (mm): x along the hand, fingers at -x, wrist at +x; y across; z up; z = 0 on the top of the plate.
Right-hand board: thumb at -y, markers 0-3.  Left-hand board: the mirror image in y, markers 4-7 (a mirrored marker
is not readable, so the two boards are different prints and the markers say which hand lies on them).
"""
import math

import numpy as np
from scipy import ndimage

# ---------------------------------------------------------------------------------------------- geometry (GB01 v0.3)
TAG_SIDE = 32.0                                  # mm, outer side of a marker (8 x 8 cells of 4 mm, border included)
TAG_CELLS = 8
TAG_CENTRES = {'right': {0: (-91.0, 68.0), 1: (101.0, 68.0), 2: (101.0, -88.0), 3: (-91.0, -88.0)},
               'left': {4: (-91.0, -68.0), 5: (101.0, -68.0), 6: (101.0, 88.0), 7: (-91.0, 88.0)}}
PLATE_X = (-113.0, 123.0)
PLATE_Y = {'right': (-110.0, 90.0), 'left': (-90.0, 110.0)}
PLATE_T = 3.0                                    # mm, thickness of the plate (the table lies this far below z = 0)
BAR = {'right': (-50.0, 50.0, 54.0, 84.0), 'left': (-50.0, 50.0, -84.0, -54.0)}   # x0, x1, y0, y1: 100 x 30 mm, black
HAND_Y = {'right': -8.0, 'left': 8.0}            # centre line of the hand (and of the cradle)
THUMB_SIGN = {'right': -1, 'left': 1}            # side of the thumb in y
WEB_X = 0.0                                      # the blade between the middle and ring fingers ends here (their web)
KNUCKLE_X = 6.0                                  # knuckle line = start of the band = start of the cradle
BAND_X = (6.0, 32.0)
APERTURE_HALF = 41.0                             # half width of the cradle between its walls (size 4, W 82)
TAB = (10.0, 28.0, 48.0, 53.0)                   # flat top of each side tab: x0, x1 and |y - HAND_Y| from, to
TAB_H = 8.2                                      # mm above the plate
CRADLE_X = (4.0, 34.0)                           # footprint of the cradle with a margin
BLADE = (-15.0, 1.0, 2.5, 2.4, 10.0)             # x0, x1, offset in y from the centre line toward the little finger,
                                                 # half width with margin, height
PEGS = ((20.0, 67.0), (20.0, 76.0))              # thumb peg holes: x and distance from the centre line (thumb side)
PEG_R, PEG_H = 7.0, 19.0
# the 6 x 6 codes of AprilTag 36h11, ids 0-7, row by row from the top left (1 = white).
# The codes come from AprilTag (https://github.com/AprilRobotics/apriltag), used under its BSD 2-Clause License:
#
#   Copyright (C) 2013-2016, The Regents of The University of Michigan.
#   All rights reserved.
#
#   Redistribution and use in source and binary forms, with or without
#   modification, are permitted provided that the following conditions are met:
#
#   1. Redistributions of source code must retain the above copyright notice, this
#      list of conditions and the following disclaimer.
#
#   2. Redistributions in binary form must reproduce the above copyright notice,
#      this list of conditions and the following disclaimer in the documentation
#      and/or other materials provided with the distribution.
#
#   THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
#   AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
#   IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
#   DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
#   FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
#   DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
#   SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
#   CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
#   OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
#   OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#
#   The views and conclusions contained in the software and documentation are those
#   of the authors and should not be interpreted as representing official policies,
#   either expressed or implied, of the Regents of The University of Michigan.
#
# (The same text is in docs/licenses/AprilTag-BSD-2-Clause.txt of the repository.)
CODES = (0x21a146bab, 0x92d18fe9b, 0x7089014bb, 0x193979e27, 0x44153d3d7, 0x35cd5b8cf, 0xa10ba56a0, 0x2b874a608)

# ---------------------------------------------------------------------------------------------- tolerances
CODE_ERRORS = 2          # cells of the 36 that may be misread (any two of these codes differ in at least 8)
CENTRE_TOL = 1.0         # mm, a marker centre vs its place on the board after the fit (print + scan)
BAR_TOL = (1.5, 1.0)     # mm, bar length and width vs 100 x 30
PLATE_TOL = 0.8          # mm, step from the table to the top of the plate vs 3.0 (checked when the table shows)
TAB_TOL = 1.0            # mm, height of the side tabs vs 8.2
TAB_VISIBLE = 0.8        # share of the top of a tab that must be seen at its height
SEAT_MARGIN = 1.5        # mm the hand may reach beyond the walls of the cradle (blurred edge of a phone scan)
SEAT_ROWS = 0.9          # share of the rows of the band that must lie between the walls
SEAT_THUMB_MM = 12.0     # the thumb side is judged over this much of the band from the knuckle line: farther back
                         # the web of the thumb rises over the wall of the cradle in any hand
HAND_HIGH = 12.0         # mm above the plate: above the cradle walls only the hand is this high
VIEW_COARSE = 1.5        # pixels per mm (guessed scale) of the view in which the markers are searched
VIEW_FINE = 4.0          # pixels per mm of the view in the board frame


class BoardNotRead(Exception):
    """The board could not be read.  ``why`` is a short machine code, reported with the refusal."""

    def __init__(self, why, **kw):
        super().__init__(why)
        self.why, self.kw = why, kw


def _code_matrix(v):
    return np.array([(v >> (35 - k)) & 1 for k in range(36)], dtype=np.uint8).reshape(6, 6)


_CODE_M = [_code_matrix(v) for v in CODES]


# ---------------------------------------------------------------------------------------------- top view
def top_view(px, py, hgt, F, colour, shape, uv=None, tex=None, step=0.7):
    """Orthographic view from above with a depth test (the highest surface wins), drawn by sampling every triangle
    on a lattice no coarser than ``step`` pixels.  ``px, py``: vertex positions in pixels (column, row); ``hgt``:
    vertex heights; ``colour``: per-vertex RGB in 0..1, or None when ``uv`` (per vertex) and ``tex`` (H x W x 3,
    0..255) are given.  Returns (image 0..1, height map with NaN where nothing was drawn)."""
    Hh, Ww = shape
    F = np.asarray(F)
    x, y = px[F], py[F]
    inside = (x.max(1) >= 0) & (x.min(1) < Ww) & (y.max(1) >= 0) & (y.min(1) < Hh)
    F, x, y = F[inside], x[inside], y[inside]
    edge = np.maximum.reduce([np.hypot(x[:, i] - x[:, (i + 1) % 3], y[:, i] - y[:, (i + 1) % 3]) for i in range(3)])
    n_sub = np.clip(np.ceil(edge / step), 1, 48).astype(int)
    pix_all, h_all, c_all = [], [], []
    groups = [(n, F[n_sub == n][q:q + 20000]) for n in np.unique(n_sub) for q in range(0, int((n_sub == n).sum()), 20000)]
    for n, f in groups:
        i, j = np.meshgrid(np.arange(n), np.arange(n), indexing='ij')
        up = (i + j) <= n - 1
        dn = (i + j) <= n - 2
        b1 = np.r_[(i[up] + 1 / 3) / n, (i[dn] + 2 / 3) / n]
        b2 = np.r_[(j[up] + 1 / 3) / n, (j[dn] + 2 / 3) / n]
        w = np.stack([1 - b1 - b2, b1, b2], 1)                         # (m, 3) barycentric weights
        sx = px[f] @ w.T                                              # (faces, m)
        sy = py[f] @ w.T
        ok = (sx >= 0) & (sx < Ww) & (sy >= 0) & (sy < Hh)
        if not ok.any():
            continue
        fi, mi = np.nonzero(ok)
        pix_all.append((sy[fi, mi].astype(np.int64)) * Ww + sx[fi, mi].astype(np.int64))
        h_all.append((hgt[f] @ w.T)[fi, mi])
        if colour is not None:
            c_all.append(np.einsum('fkc,fk->fc', colour[f][fi], w[mi]))
        else:
            t = np.einsum('fkc,fk->fc', uv[f][fi], w[mi])
            th, tw = tex.shape[:2]
            tx = np.clip((t[:, 0] * (tw - 1)).round().astype(int), 0, tw - 1)
            ty = np.clip(((1.0 - t[:, 1]) * (th - 1)).round().astype(int), 0, th - 1)
            c_all.append(tex[ty, tx, :3] / 255.0)
    img = np.full((Hh * Ww, 3), np.nan)
    hm = np.full(Hh * Ww, np.nan)
    if pix_all:
        pix, hh, cc = np.concatenate(pix_all), np.concatenate(h_all), np.vstack(c_all)
        order = np.lexsort((hh, pix))                                 # per pixel, the highest sample last
        pix, hh, cc = pix[order], hh[order], cc[order]
        last = np.r_[pix[1:] != pix[:-1], True]
        img[pix[last]] = cc[last]
        hm[pix[last]] = hh[last]
    return img.reshape(Hh, Ww, 3), hm.reshape(Hh, Ww)


def _fill(a):
    """Nearest-neighbour fill of the NaN cells of an image or map."""
    bad = np.isnan(a[..., 0] if a.ndim == 3 else a)
    if not bad.any() or bad.all():
        return a
    idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
    return a[tuple(idx)]


# ---------------------------------------------------------------------------------------------- markers
def _decode(gray, corners):
    """Read the 8 x 8 cells of a dark square whose corners (x, y in pixels, in order around it) are given.  Returns
    (id, rotation, mirrored, errors) of the best of the eight codes, or None when the border is not dark or no code
    is close."""
    c = np.asarray(corners, dtype=float)
    if np.sum(c[:, 0] * np.roll(c[:, 1], -1) - np.roll(c[:, 0], -1) * c[:, 1]) < 0:
        c = c[::-1]                                                    # clockwise on the screen (y points down)
    k = (np.arange(TAG_CELLS) + 0.5) / TAG_CELLS
    a, b = np.meshgrid(k, k, indexing='ij')                            # a along side 0->3, b along side 0->1
    P = ((1 - a)[..., None] * ((1 - b)[..., None] * c[0] + b[..., None] * c[1])
         + a[..., None] * ((1 - b)[..., None] * c[3] + b[..., None] * c[2]))
    side = 0.25 * sum(np.linalg.norm(c[i] - c[(i + 1) % 4]) for i in range(4))
    r = max(1, int(round(side / TAG_CELLS * 0.2)))
    sm = ndimage.uniform_filter(gray, 2 * r + 1)
    xi = np.clip(P[..., 0].round().astype(int), 0, gray.shape[1] - 1)
    yi = np.clip(P[..., 1].round().astype(int), 0, gray.shape[0] - 1)
    val = sm[yi, xi]
    thr = 0.5 * (float(val.min()) + float(val.max()))
    if float(val.max()) - float(val.min()) < 0.2:
        return None
    bits = (val > thr).astype(np.uint8)
    border = np.r_[bits[0], bits[-1], bits[1:-1, 0], bits[1:-1, -1]]
    if border.sum() > 2:                                               # the border of a marker is black
        return None
    inner = bits[1:-1, 1:-1]
    best = None
    for mirrored in (False, True):
        m0 = inner[:, ::-1] if mirrored else inner
        for rot in range(4):
            m = np.rot90(m0, rot)
            for tid, code in enumerate(_CODE_M):
                e = int((m != code).sum())
                if best is None or e < best[3]:
                    best = (tid, rot, mirrored, e)
    return best if best[3] <= CODE_ERRORS else None


def find_tags(img, hm=None):
    """Markers in a top view (image 0..1).  Returns {'tags': {id: {'centre': (x, y), 'corners': 4 x 2, 'errors': n}},
    'mirrored': [ids read only as a mirror image], 'squares': number of dark squares looked at}."""
    from shapely.geometry import MultiPoint
    gray = _fill(img).mean(2)
    gray = ndimage.gaussian_filter(gray, 0.7)
    out = {'tags': {}, 'mirrored': [], 'squares': 0}
    seen = []
    for win in (41, 81, 161):
        dark = gray < ndimage.uniform_filter(gray, win) - 0.10
        lab, n = ndimage.label(dark)
        if n == 0:
            continue
        for k, sl in enumerate(ndimage.find_objects(lab), start=1):
            hh, ww = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
            if min(hh, ww) < 16 or max(hh, ww) > 0.8 * min(gray.shape) or max(hh, ww) > 1.6 * min(hh, ww):
                continue
            comp = ndimage.binary_fill_holes(lab[sl] == k)
            area = float(comp.sum())
            if area < 0.5 * hh * ww * 0.5:
                continue
            yy, xx = np.nonzero(comp & ~ndimage.binary_erosion(comp))
            if len(xx) < 12:
                continue
            rect = MultiPoint(np.c_[xx + sl[1].start + 0.5, yy + sl[0].start + 0.5]).minimum_rotated_rectangle
            if rect.geom_type != 'Polygon':
                continue
            c = np.array(rect.exterior.coords)[:4]
            s1, s2 = np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[1])
            if min(s1, s2) < 14 or abs(s1 / s2 - 1.0) > 0.18 or area / (s1 * s2) < 0.85:
                continue
            cy, cx = ndimage.center_of_mass(comp)
            centre = (cx + sl[1].start + 0.5, cy + sl[0].start + 0.5)
            if any(math.hypot(centre[0] - q[0], centre[1] - q[1]) < 0.3 * s1 for q in seen):
                continue
            out['squares'] += 1
            got = _decode(gray, c)
            if got is None:
                continue
            seen.append(centre)
            tid, rot, mirrored, err = got
            if mirrored:
                out['mirrored'].append(tid)
                continue
            if tid in out['tags'] and out['tags'][tid]['errors'] <= err:
                continue
            out['tags'][tid] = {'centre': centre, 'corners': c, 'errors': err, 'side_px': 0.5 * (s1 + s2)}
    return out


# ---------------------------------------------------------------------------------------------- frame
def _similarity(A, B):
    """Least-squares similarity (rotation, one scale, translation; no mirror) taking the points A (n x d) to B."""
    ma, mb = A.mean(0), B.mean(0)
    a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(a.T @ b)
    D = np.eye(A.shape[1])
    D[-1, -1] = np.sign(np.linalg.det(U @ Vt))
    R = (U @ D @ Vt).T
    s = float((S * np.diag(D)).sum() / (a ** 2).sum())
    t = mb - s * (R @ ma)
    res = (s * (R @ A.T).T + t) - B
    return s, R, t, res


def _edges_50(profile, xs):
    """Ends of the dark stretch around the middle of a 1-D profile, at half way between its dark and light levels
    (sub-cell).  None when the middle is not dark or the stretch runs off the profile."""
    lo, hi = np.percentile(profile, 5), np.percentile(profile, 95)
    if hi - lo < 0.15:
        return None
    lim = 0.5 * (lo + hi)
    dark = profile < lim
    a = b = len(profile) // 2
    if not dark[a]:
        return None
    while a > 0 and dark[a - 1]:
        a -= 1
    while b < len(dark) - 1 and dark[b + 1]:
        b += 1
    if a == 0 or b == len(dark) - 1:
        return None
    fa = xs[a] - (lim - profile[a]) / (profile[a - 1] - profile[a]) * (xs[a] - xs[a - 1])
    fb = xs[b] + (lim - profile[b]) / (profile[b + 1] - profile[b]) * (xs[b + 1] - xs[b])
    return float(fa), float(fb)


def read_board(u, v, h, F, colour=None, uv=None, tex=None, progress=None):
    """Find the board in a scan given in the frame of its largest plane (file units: u, v in the plane, h above it).

    Returns a dict: side ('right' | 'left'), mm_per_unit, the board frame as (origin, ex, ey, ez) expressed in the
    (u, v, h) frame - origin on the top of the plate at the board origin - , XYZ (all vertices in board mm), the
    fine top view (image, height map, pixels per mm, x0, y1) and ``checks``: markers, bar, plate, tabs, seated.
    Raises BoardNotRead when the four markers of one board are not found."""
    say = progress or (lambda s: None)
    if colour is None and (uv is None or tex is None):
        raise BoardNotRead('no_colour')
    # --- pass 1: the whole scan from above, at a scale guessed from its extent (the plate is 236 x 200 mm and
    # fills a good part of any scan of it; the markers are searched over a range of sizes anyway)
    # The view must look at the printed side of the plate.  The caller's "up" is where most of what is off the plane
    # lies; with little on the board that can be the wrong side, and the markers then read as mirror images: look
    # from the other side before giving up.  (A scan that was really mirrored is told apart below.)
    ext = max(float(np.ptp(u)), float(np.ptp(v)))
    u_in, v_in, h_in = u, v, h
    side, first = None, None
    for flipped in (False, True):
        if flipped:
            u, v, h = u_in, -v_in, -h_in
        for guess_mm in (500.0, 800.0, 320.0):
            pxu = VIEW_COARSE * guess_mm / ext                         # pixels per file unit
            shape = (int(np.ptp(v) * pxu) + 2, int(np.ptp(u) * pxu) + 2)
            img, hm = top_view((u - u.min()) * pxu, (v.max() - v) * pxu, h, F, colour, shape, uv, tex)
            found = find_tags(img)
            first = first or found
            ids = set(found['tags'])
            side = 'right' if ids >= set(TAG_CENTRES['right']) else ('left' if ids >= set(TAG_CENTRES['left']) else None)
            if side or (found['mirrored'] and not ids):
                break
        if side:
            break
    if not side:
        raise BoardNotRead('markers_missing', markers=sorted(first['tags']), squares=first['squares'])
    say('board: markers')
    hm_f = _fill(hm)
    nom = TAG_CENTRES[side]
    A3, B3 = [], []
    for tid, (bx, by) in nom.items():
        cx, cy = found['tags'][tid]['centre']
        uu, vv = cx / pxu + u.min(), v.max() - cy / pxu
        hh = float(hm_f[int(np.clip(cy, 0, shape[0] - 1)), int(np.clip(cx, 0, shape[1] - 1))])
        A3.append([uu, vv, hh])
        B3.append([bx, by, 0.0])
    A3, B3 = np.array(A3), np.array(B3)
    s, R, t, res = _similarity(A3, B3)
    P = np.c_[u, v, h]
    XYZ = s * (P @ R.T) + t
    if flipped and (XYZ[:, 2] < -(PLATE_T + 6.0)).sum() > max(500, 3 * int((XYZ[:, 2] > 6.0).sum())):
        raise BoardNotRead('mirrored')          # the hand lies on the unprinted side: the export is a mirror image
    # --- the top of the plate, from its own points away from the hand, the cradle, the markers and the bar
    hy = HAND_Y[side]
    py0, py1 = PLATE_Y[side]

    def plate_free(Q):
        x, y = Q[:, 0], Q[:, 1]
        on = (x > PLATE_X[0] + 5) & (x < PLATE_X[1] - 5) & (y > py0 + 5) & (y < py1 - 5)
        hand = (x > -80) & (np.abs(y - hy) < 62)                       # hand, thumb, cradle, forearm
        return on & ~hand
    for _ in range(3):
        sel = plate_free(XYZ)
        if sel.sum() < 300:
            raise BoardNotRead('plate_not_seen')
        z = XYZ[sel, 2]
        sel[np.flatnonzero(sel)[np.abs(z - np.median(z)) > 1.5]] = False
        G = np.c_[XYZ[sel, 0], XYZ[sel, 1], np.ones(int(sel.sum()))]
        cf = np.linalg.lstsq(G, XYZ[sel, 2], rcond=None)[0]
        # rotate (not shear) the frame onto the fitted plane
        nrm = np.array([-cf[0], -cf[1], 1.0])
        nrm /= np.linalg.norm(nrm)
        ex = np.array([1.0, 0.0, cf[0]])
        ex /= np.linalg.norm(ex)
        ey = np.cross(nrm, ex)
        Rt = np.vstack([ex, ey, nrm])
        o = np.array([0.0, 0.0, cf[2]])
        XYZ = (XYZ - o) @ Rt.T
        R = Rt @ R
        t = Rt @ (t - o)
    plate_noise = float(np.std(XYZ[sel, 2]))
    # the frame in (u, v, h): X = s R p + t  ->  p = R^T (X - t) / s
    back = np.array([1.0, -1.0, -1.0]) if flipped else np.ones(3)      # to the (u, v, h) the caller gave
    origin = -(R.T @ t) / s
    frame = {'origin': origin * back, 'ex': R[0] * back, 'ey': R[1] * back, 'ez': R[2] * back}
    # --- pass 2: the board from above, in its own frame
    x0, x1 = PLATE_X[0] - 12.0, PLATE_X[1] + 12.0
    y0, y1 = py0 - 12.0, py1 + 12.0
    shape = (int((y1 - y0) * VIEW_FINE), int((x1 - x0) * VIEW_FINE))
    img, hm = top_view((XYZ[:, 0] - x0) * VIEW_FINE, (y1 - XYZ[:, 1]) * VIEW_FINE, XYZ[:, 2], F, colour, shape, uv, tex)
    say('board: view')
    fine = find_tags(img)
    ctr = {}
    for tid in nom:
        if tid in fine['tags']:
            cx, cy = fine['tags'][tid]['centre']
            ctr[tid] = (cx / VIEW_FINE + x0, y1 - cy / VIEW_FINE)
    checks = {}
    if len(ctr) == 4:                                                  # refine the fit in the plane with the fine centres
        A2 = np.array([ctr[k] for k in nom])
        B2 = np.array([nom[k] for k in nom])
        s2, R2, t2, res2 = _similarity(A2, B2)
        dev = np.linalg.norm(res2, axis=1)
        d6 = []
        ks = list(nom)
        for a in range(4):
            for b in range(a + 1, 4):
                d6.append(np.linalg.norm(A2[a] - A2[b]) / np.linalg.norm(B2[a] - B2[b]))
        checks['markers'] = {'ok': bool(dev.max() <= CENTRE_TOL), 'read': 4, 'centre_dev_mm': [float(x) for x in dev],
                             'tol_mm': CENTRE_TOL, 'scale_spread': float(max(d6) / min(d6) - 1.0), 'refit_scale': float(s2),
                             'code_errors': int(max(fine['tags'][k]['errors'] for k in nom))}
        M3 = np.eye(3)
        M3[:2, :2] = s2 * R2
        XYZ = XYZ @ M3.T
        XYZ[:, 2] *= s2
        XYZ[:, :2] += t2
        s *= s2
        Rz = np.eye(3)
        Rz[:2, :2] = R2
        R = Rz @ R
        t = s2 * (Rz @ t) + np.r_[t2, 0.0]
        origin = -(R.T @ t) / s
        frame = {'origin': origin * back, 'ex': R[0] * back, 'ey': R[1] * back, 'ez': R[2] * back}
        img, hm = top_view((XYZ[:, 0] - x0) * VIEW_FINE, (y1 - XYZ[:, 1]) * VIEW_FINE, XYZ[:, 2], F, colour, shape, uv, tex)
    else:
        checks['markers'] = {'ok': False, 'read': len(ctr), 'tol_mm': CENTRE_TOL}
    gray = ndimage.gaussian_filter(_fill(img).mean(2), 0.6)
    ix = lambda x: int(round((x - x0) * VIEW_FINE))
    iy = lambda y: int(round((y1 - y) * VIEW_FINE))
    # --- bar: its ends at half contrast, along and across
    bx0, bx1, by0, by1 = BAR[side]
    xs = (np.arange(ix(bx0 - 12), ix(bx1 + 12)) + 0.5) / VIEW_FINE + x0
    m_out, m_in = 5.0, 10.0                                            # the bar lies 6 mm from the edge of the plate:
                                                                       # stay on the plate on that side
    ya_, yb_ = (by1 + m_out, by0 - m_in) if abs(by1) > abs(by0) else (by1 + m_in, by0 - m_out)
    ys = y1 - (np.arange(iy(ya_), iy(yb_)) + 0.5) / VIEW_FINE
    # R05i: an edge counts only where the scan has surface around it (+-1 mm): the image is filled in between scan
    # points for reading, and a filled-in edge is not a measured one.
    obs = np.isfinite(hm)
    seen_row = lambda y, xe: bool(obs[iy(y), max(ix(xe - 1.0), 0):ix(xe + 1.0) + 1].mean() >= 0.5)
    seen_col = lambda x, ye: bool(obs[max(iy(ye + 1.0), 0):iy(ye - 1.0) + 1, ix(x)].mean() >= 0.5)
    L0 = [(y, _edges_50(gray[iy(y), ix(bx0 - 12):ix(bx1 + 12)], xs)) for y in np.arange(by0 + 6, by1 - 5, 1.0)]
    W0 = [(x, _edges_50(gray[iy(ya_):iy(yb_), ix(x)], ys)) for x in np.arange(bx0 + 6, bx1 - 5, 2.0)]
    L = np.array([q for y, q in L0 if q and seen_row(y, q[0]) and seen_row(y, q[1])])
    W = np.array([q for x, q in W0 if q and seen_col(x, q[0]) and seen_col(x, q[1])])
    unseen = sum(1 for _, q in L0 if q) - len(L) + sum(1 for _, q in W0 if q) - len(W)
    if len(L) >= 8 and len(W) >= 12:
        bl, bw = float(np.median(L[:, 1] - L[:, 0])), float(np.median(np.abs(W[:, 1] - W[:, 0])))
        checks['bar'] = {'ok': bool(abs(bl - (bx1 - bx0)) <= BAR_TOL[0] and abs(bw - (by1 - by0)) <= BAR_TOL[1]),
                         'length_mm': bl, 'width_mm': bw, 'declared_mm': [bx1 - bx0, by1 - by0], 'tol_mm': list(BAR_TOL),
                         'edges_not_scanned': int(unseen)}
    else:
        checks['bar'] = {'ok': False, 'length_mm': None, 'width_mm': None, 'declared_mm': [bx1 - bx0, by1 - by0],
                         'tol_mm': list(BAR_TOL), 'why': 'bar_not_seen', 'edges_not_scanned': int(unseen)}

    def zone(xa, xb, ya, yb):
        a = hm[iy(max(ya, yb)):iy(min(ya, yb)), ix(xa):ix(xb)]
        return a[np.isfinite(a)]
    # --- plate thickness: the table around the plate, where it shows
    ring = np.concatenate([zone(x0 + 1, PLATE_X[0] - 4, py0 + 20, py1 - 20), zone(PLATE_X[0] + 20, 60.0, y0 + 1, py0 - 4),
                           zone(PLATE_X[0] + 20, 60.0, py1 + 4, y1 - 1)])
    if len(ring) >= 2000:
        step = float(-np.median(ring))
        checks['plate'] = {'ok': bool(abs(step - PLATE_T) <= PLATE_TOL), 'step_mm': step, 'declared_mm': PLATE_T, 'tol_mm': PLATE_TOL,
                           'seen': True}
    else:                                                              # a scan cropped at the plate: nothing to compare
        checks['plate'] = {'ok': True, 'step_mm': None, 'declared_mm': PLATE_T, 'tol_mm': PLATE_TOL, 'seen': False}
    # --- side tabs of the cradle: both in view, at their height
    tabs = {}
    for name, sg in (('thumb', THUMB_SIGN[side]), ('little', -THUMB_SIGN[side])):
        a = zone(TAB[0], TAB[1], hy + sg * TAB[2], hy + sg * TAB[3])
        n_cells = max(1, int((TAB[1] - TAB[0]) * (TAB[3] - TAB[2]) * VIEW_FINE ** 2))
        # in view = the zone is flat (at one height within 1.5 mm) and lower than a hand; its height is checked apart
        med = float(np.median(a)) if len(a) >= 50 else None
        at = (np.abs(a - med) <= 1.5) if med is not None and med < HAND_HIGH else np.zeros(len(a), dtype=bool)
        tabs[name] = {'seen_share': float(at.sum() / n_cells), 'height_mm': float(np.median(a[at])) if at.sum() >= 50 else None}
    vis = all(q['seen_share'] >= TAB_VISIBLE for q in tabs.values())
    hts = [q['height_mm'] for q in tabs.values() if q['height_mm'] is not None]
    checks['tabs'] = {'ok': bool(vis and len(hts) == 2 and all(abs(q - TAB_H) <= TAB_TOL for q in hts)), 'visible': bool(vis),
                      'tabs': tabs, 'declared_mm': TAB_H, 'tol_mm': TAB_TOL, 'need_share': TAB_VISIBLE}
    # --- the hand lies between the walls of the cradle: over the band, the raised stretch around the centre line
    rows, inside, counted = [], 0, 0
    sg = THUMB_SIGN[side]
    lim = APERTURE_HALF + SEAT_MARGIN
    hm_s = _fill(hm)                    # a stretch of the hand with no scan points is a matter for the coverage check
    for x in np.arange(BAND_X[0] + 0.5, BAND_X[1], 1.0):
        col = hm_s[:, ix(x)]
        hi = np.isfinite(col) & (col > HAND_HIGH)
        j = iy(hy)
        if not hi[j]:
            near = np.flatnonzero(hi)
            if len(near) == 0 or abs(near[np.argmin(np.abs(near - j))] - j) > 15 * VIEW_FINE:
                rows.append(None)
                continue
            j = int(near[np.argmin(np.abs(near - j))])
        a = b = j
        while a > 0 and hi[a - 1]:
            a -= 1
        while b < len(hi) - 1 and hi[b + 1]:
            b += 1
        ya, yb = y1 - (b + 1) / VIEW_FINE, y1 - a / VIEW_FINE
        rows.append((float(ya - hy), float(yb - hy)))
        th, li = (-(ya - hy), yb - hy) if sg < 0 else (yb - hy, -(ya - hy))      # reach toward the thumb / little finger
        counted += 1
        inside += int(li <= lim and (th <= lim or x > BAND_X[0] + SEAT_THUMB_MM))
    got = [q for q in rows if q is not None]
    if got:
        first = [q for q in rows[:int(SEAT_THUMB_MM)] if q is not None] or got
        lo, hi_ = float(np.median([q[0] for q in first])), float(np.median([q[1] for q in first]))
        checks['seated'] = {'ok': bool(vis and counted == len(rows) and inside >= SEAT_ROWS * len(rows)), 'tabs_visible': bool(vis),
                            'rows_inside_share': inside / len(rows), 'need_share': SEAT_ROWS,
                            'hand_from_mm': lo, 'hand_to_mm': hi_, 'walls_mm': APERTURE_HALF, 'margin_mm': SEAT_MARGIN,
                            'centre_offset_mm': 0.5 * (lo + hi_), 'width_above_walls_mm': hi_ - lo}
    else:
        checks['seated'] = {'ok': False, 'tabs_visible': bool(vis), 'rows_inside_share': 0.0, 'need_share': SEAT_ROWS, 'why': 'no_hand_in_cradle'}
    return {'side': side, 'mm_per_unit': float(s), 'frame': frame, 'XYZ': XYZ, 'plate_noise_mm': plate_noise,
            'view': {'image': img, 'height': hm, 'px_per_mm': VIEW_FINE, 'x0': x0, 'y1': y1},
            'checks': checks, 'ok': all(c['ok'] for c in checks.values())}


def hand_points(XYZ, side):
    """Board frame -> the frame the partial-scan reader works in (s along the hand from the web, t across from the
    centre line, z above the plate), with the fixtures of the board levelled to the plate so that only the hand
    stands up: the cradle walls and tabs, the blade between the fingers and the thumb peg."""
    s = XYZ[:, 0] - WEB_X
    t = XYZ[:, 1] - HAND_Y[side]
    z = XYZ[:, 2].copy()
    sg = THUMB_SIGN[side]
    cradle = (s > CRADLE_X[0]) & (s < CRADLE_X[1]) & (np.abs(t) > APERTURE_HALF - 0.5) & (z < HAND_HIGH)
    blade = (s > BLADE[0]) & (s < BLADE[1]) & (np.abs(t + sg * BLADE[2]) < BLADE[3]) & (z < BLADE[4] + 1.0)
    peg = np.zeros(len(s), dtype=bool)
    for (px_, d) in PEGS:
        peg |= (np.hypot(s - px_, t - sg * d) < PEG_R) & (z < PEG_H)
    z[cradle | blade | peg] = 0.0
    return s, t, z, {'cradle': int(cradle.sum()), 'blade': int(blade.sum()), 'peg': int(peg.sum())}
