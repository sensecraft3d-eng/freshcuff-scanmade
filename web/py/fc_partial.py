"""FreshCuff ScanMade - partial scans (back of the hand only, hand resting palm-down on a table).

A phone photogrammetry scan of a hand on a table has no palm, so the normal pipeline refuses it (open surface).
This module turns such a scan into a closed solid that the normal pipeline can read:

    top     = the measured back of the hand (height field above the table plane)
    bottom  = the table plane, corrected where the hand does not really touch it: proximal to the knuckle line each
              row is lowered to the caliper thickness (a resting hand lifts toward the wrist), and the lower half
              of the hand's side mirrors the measured upper half (a real hand has no sharp edge at the table)
    scale   = a flat coloured rectangle of known size lying next to the hand (a ruler, a card), cross-checked
              against the caliper width of the hand; optionally a block of known height

What is MEASURED: the back of the hand and the hand outline seen from above.  What is ASSUMED: the palm.  So in
partial mode the side clearance of the cuff is not measured, and the caller must not let it choose the width.

Frame of the solid (mm, right-handed): x = hand axis, fingers at -x and wrist at +x; y = across; z = up (back of hand).
Only numpy / scipy / shapely / trimesh (all available in the browser build).
"""
import math

import numpy as np
from scipy import ndimage
from shapely.geometry import MultiPoint

CELL = 1.0                # mm, analysis grid
FINE = 2                  # the solid is meshed at CELL / FINE
H_MIN = 4.0               # mm above the table: lower cells are table / photogrammetry skirt
SKIN_SIGMA = 6.0          # chromaticity distance (in sigmas of the hand's own colour) still counted as skin
GROOVE_MIN = 0.6          # mm: a valley between two fingers on the back of the hand
SETBACK = 6.0             # knuckle line = end of the finger grooves + 6 mm (same convention as fc_core.SETBACK)
OPEN_GAP = 8.0            # mm of empty table between the fingers of one row (summed): more in many rows = spread
WIDTH_TOL = 0.05          # scan width vs caliper width (relative) that still confirms the scale
REF_ASPECT_TOL = 0.20     # found rectangle vs declared rectangle (aspect ratio)
BLOCK_TOL = 0.06          # block height check (relative)
HAND_LEN = 190.0          # mm of hand kept from the fingertips (drops the forearm)
EDGE_SHARE = 0.5          # outline of the hand = where the height falls to this share of the height nearby: the
                          # widest point of a rounded side, and the middle of the step that photogrammetry blurs
EDGE_R = 7.0              # mm, neighbourhood of that comparison
KNUCKLE_ROWS = 10.0       # mm from the knuckle line toward the wrist where the caliper width is compared (the heads
                          # of the metacarpals, the widest part of the band)
BAND_LEN = 26.0           # mm, length of the cuff band from the knuckle line toward the wrist (fc_core)
BAND_MARGIN = 8.0         # mm of hand required beyond the band
COVER_MIN = 0.80          # share of the band (seen from above) that must come from scan points, untouched by the
                          # assumptions (filled cells, thumb-web cut), before the scan may shape the spring face
MIN_WALL = 1.5            # mm, least thickness of the solid
REF_AGREE = 0.02          # two candidate references must agree this well, or the reference is ambiguous
TAPER = 8.0               # mm before the knuckle line over which the lowering of the palm fades out (outside the band)
THICK_HIGH_BOARD = 0.20   # on the scan board the knuckles may stand up to this share above the caliper value (it squeezes)
def _ratio_txt(r, limits):
    """R05j: the ratio shown with as many decimals (3 to 8) as it takes to stay on its true side of every limit, so that a
    refused 0.8996 is not shown as 0.900 next to a limit of 0.90."""
    for d in range(3, 9):
        v = round(r, d)
        if all((v < L) == (r < L) and (v > L) == (r > L) for L in limits):
            return '%.*f' % (d, r)
    return repr(r)


PREP_VERSION = 6          # bump when the checks or the solid change: a stored preparation of another version is not used
GAP_MAX = 5.0             # mm, widest stretch of the spring face that may be filled in between scan points (the
                          # height field is smoothed over about 3 mm, so this is interpolation at its own scale)
FACE_HALF = 30.0          # mm, half width of the strip under the spring (26 mm) plus the sideways play of the pose
# R05h: on the board only the spring moves, and its lowering fades out from 14 to 32 mm (fc_core.SPRING_ONLY_TAPER): beyond
# FACE_HALF it moves 0.2 mm at most (0.004 mm on Pedro's Project 4), so this strip covers the part of the spring that moves.
# A wider strip would count the edge assumed along the thumb-web cut (not scanned) as a gap in the scan.
THICK_LOW = 0.90          # at the knuckles the back of the hand cannot be lower above the table than this share of
                          # the caliper thickness (the hand rests on the table: it can only be as high, or higher)
DROP_MAX = 0.60           # ... and a cupped hand does not need lowering by more than this share of it
BLOCK_SLOPE = 0.04        # the top of the height block is level: rise per mm of its fitted plane
BLOCK_SPREAD = 0.05       # ... and flat: its points lie within this share of the declared height (+ 0.5 mm of noise)
SUPPORT_TOL = 1.0         # mm: a cell of the height field is "measured" when a scan point lies this close to the
                          # height that is used there (a point of the table under a filled-in stretch is not support)
COVER_MARGIN = 3.0        # mm beyond both ends of the band where the scan points are counted too: the reader that
                          # follows re-orients the solid by its own axis and seats the cuff in a pose, so the rows
                          # it uses can differ a little from the rows of this frame
THICK_SOLID = 0.10        # the solid, where the caliper measured (the knuckles), is as thick as the caliper says, to
                          # this share
RELIEF_MAX = 5.0          # mm: under the spring, the back of the hand does not leave its own smooth shape (a Gaussian
                          # of RELIEF_SIGMA mm) by more than this; a lump or a pit there is not a hand at rest
RELIEF_SIGMA = 4.0
REQUIRED_CHECKS = ('partial_reference', 'partial_width', 'partial_thickness', 'partial_posture', 'partial_thumb',
                   'partial_knuckles', 'partial_direction', 'partial_coverage', 'partial_relief')
BOARD_CHECKS = ('partial_board_markers', 'partial_board_bar', 'partial_board_plate', 'partial_board_tabs',
                'partial_board_seated')      # required as well when the scan was made on the scan board


class PartialRefusal(Exception):
    """The scan cannot be used as a partial scan.  ``code`` is a key of fc_strings."""

    def __init__(self, code, **kw):
        super().__init__(code)
        self.code, self.kw = code, kw


# ------------------------------------------------------------------------------------------------ loading
def load_coloured(path, texture=False):
    """Vertices (file units), faces and per-vertex RGB in 0..1 (None when the file has no colour).  With
    ``texture``, also the texture coordinates (per vertex) and the texture image (H x W x 3, 0..255), or None, None."""
    import trimesh
    m = trimesh.load(str(path), process=False)
    if isinstance(m, trimesh.Scene):
        m = m.dump(concatenate=True)
    V = np.asarray(m.vertices, dtype=float)
    F = np.asarray(m.faces, dtype=np.int64)
    C = UV = TEX = None
    try:
        vis = m.visual
        if getattr(vis, 'kind', None) == 'texture':
            if texture:
                try:
                    uv = np.asarray(vis.uv, dtype=float)
                    im = np.asarray(vis.material.image.convert('RGB'))
                    if len(uv) == len(V) and im.ndim == 3 and float(np.ptp(im)) > 0:
                        UV, TEX = uv, im
                except Exception:
                    UV = TEX = None
            vis = vis.to_color()
        if getattr(vis, 'kind', None) == 'vertex':
            C = np.asarray(vis.vertex_colors, dtype=float)[:, :3] / 255.0
            if len(C) != len(V) or float(np.ptp(C)) < 1e-6:
                C = None
    except Exception:
        C = None
    return (V, F, C, UV, TEX) if texture else (V, F, C)


# ------------------------------------------------------------------------------------------------ table plane
def table_frame(V, iters=1500, seed=0):
    """RANSAC plane of the table.  Returns centre, e1, e2, n (right-handed, n toward the hand), heights, tol, share."""
    ext = float(np.ptp(V, 0).max())
    tol = 0.004 * ext
    rng = np.random.default_rng(seed)
    S = V[rng.choice(len(V), min(len(V), 40000), replace=False)]
    best = (0, None)
    for _ in range(iters):
        a, b, c = S[rng.choice(len(S), 3, replace=False)]
        n = np.cross(b - a, c - a)
        L = np.linalg.norm(n)
        if L < 1e-12:
            continue
        n = n / L
        k = int((np.abs((S - a) @ n) < tol).sum())
        if k > best[0]:
            best = (k, (n, a))
    if best[1] is None:
        raise PartialRefusal('partial_no_table')
    n, a = best[1]
    inl = np.abs((V - a) @ n) < tol
    cen = V[inl].mean(0)
    vt = np.linalg.svd(V[inl] - cen, full_matrices=False)[2]
    n, e1 = vt[2], vt[0]
    h = (V - cen) @ n
    if (h > 3 * tol).sum() < (h < -3 * tol).sum():          # the hand is the bulk of what is off the plane
        n, h = -n, -h
    e2 = np.cross(n, e1)                                    # right-handed (e1, e2, n)
    return cen, e1, e2, n, h, tol, float(inl.mean())


# ------------------------------------------------------------------------------------------------ scale reference
def _run_around(values, centre, cell, floor=0.3):
    """Longest contiguous occupied stretch of a 1-D histogram that contains ``centre``.  Returns (lo, hi) or None."""
    if len(values) < 3 or not (cell > 0):
        return None
    lo, hi = float(values.min()), float(values.max())
    if hi - lo < 3 * cell:
        return None
    edges = np.arange(lo, hi + cell, cell)
    hist = np.histogram(values, bins=edges)[0]
    if not (hist > 0).any():
        return None
    occ = hist > floor * np.median(hist[hist > 0])
    k = int(np.clip((centre - lo) / cell, 0, len(occ) - 1))
    if not occ[k]:
        near = np.flatnonzero(occ)
        k = int(near[np.argmin(np.abs(near - k))])
    a = b = k
    gap = 2
    while a > 0 and occ[max(a - gap, 0):a].any():
        a -= 1
    while b < len(occ) - 1 and occ[b + 1:b + 1 + gap].any():
        b += 1
    while not occ[a]:
        a += 1
    while not occ[b]:
        b -= 1
    inside = values[(values >= edges[a]) & (values <= edges[b + 1])]
    return float(inside.min()), float(inside.max())          # ends at real points, not at bin edges


def _bin_for(values, lo, hi, cell):
    """Smallest bin (>= cell) that leaves no empty bins between lo and hi, a stretch known to lie inside the
    reference: a regular or sparse mesh needs wider bins, a dense one keeps the fine ones."""
    sub = values[(values >= lo) & (values <= hi)]
    b = float(cell)
    for _ in range(8):
        if len(sub) and (np.histogram(sub, bins=np.arange(lo, hi + b, b))[0] > 0).mean() >= 0.95:
            break
        b *= 1.4
    return b


def find_reference(u, v, h, C, tol, ref_mm):
    """Flat coloured rectangle of known size on the table (file units).  Scale from length - width, which cancels the
    blurred border that photogrammetry adds to both.  Returns a dict (found True/False)."""
    out = {'found': False, 'declared_mm': [float(max(ref_mm)), float(min(ref_mm))]}
    if C is None:
        out['why'] = 'no_colour'
        return out
    L_mm, W_mm = float(max(ref_mm)), float(min(ref_mm))
    mx, mn = C.max(1), C.min(1)
    sat = (mx - mn) / np.maximum(mx, 1e-6)
    low = np.abs(h) < 3 * tol
    seed = low & (sat > 0.5) & (mx > 0.3)
    if seed.sum() < 150:
        out['why'] = 'no_saturated_patch'
        return out
    ext = float(max(np.ptp(u[low]), np.ptp(v[low])))
    cell = ext / 700.0
    iu = ((u - u.min()) / cell).astype(int)
    iv = ((v - v.min()) / cell).astype(int)
    img = np.zeros((iu.max() + 1, iv.max() + 1), dtype=bool)
    img[iu[seed], iv[seed]] = True
    img = ndimage.binary_closing(img, iterations=2)
    lab, n = ndimage.label(img)
    if n == 0:
        out['why'] = 'no_saturated_patch'
        return out
    areas = ndimage.sum(img, lab, index=np.arange(1, n + 1))
    cands = []
    for k in np.argsort(-areas):                            # every patch, not only the largest ones
        if areas[k] < 30:
            break
        sel = seed & (lab[iu, iv] == k + 1)
        if sel.sum() < 100:
            continue
        P = np.c_[u[sel], v[sel]]
        rect = MultiPoint(P[:: max(1, len(P) // 4000)]).minimum_rotated_rectangle
        fill = areas[k] * cell * cell / max(rect.area, 1e-12)
        if fill < 0.55:
            continue
        cands.append(sel)
    if not cands:
        out['why'] = 'no_rectangular_patch'
        return out

    def read(best):
        """Measure one candidate patch.  Returns a dict with found True, or with ``why``."""
        res = {'found': False}
        P = np.c_[u[best], v[best]]
        c0 = P.mean(0)
        ax = np.linalg.svd(P - c0, full_matrices=False)[2]
        s = (np.c_[u, v] - c0) @ ax[0]
        t = (np.c_[u, v] - c0) @ ax[1]
        ss, ts = s[best], t[best]
        half_w = 0.5 * float(np.percentile(ts, 98) - np.percentile(ts, 2))
        half_l = 0.5 * float(np.percentile(ss, 99) - np.percentile(ss, 1))
        s_mid = 0.5 * float(np.percentile(ss, 99) + np.percentile(ss, 1))
        if not (half_w > 0 and half_l > 0):
            res['why'] = 'no_rectangular_patch'
            return res
        # background colour: median of the table around the patch (the patch may be only the coloured part of the
        # reference, so the ring starts well outside it; the median tolerates a minority of other things in the ring)
        ring = low & (np.abs(t) > 2 * half_w) & (np.abs(t) < 8 * half_w) & (np.abs(s - s_mid) < 1.2 * half_l) & ~seed
        if ring.sum() < 30:
            res['why'] = 'no_background_ring'
            return res
        bg = np.median(C[ring], 0)
        obj = low & (np.linalg.norm(C - bg, axis=1) > 0.22) & (np.abs(t) < 8 * half_w)
        mid = obj & (np.abs(s - s_mid) < 0.6 * half_l)
        rw = _run_around(t[mid], 0.0, _bin_for(t[mid], -0.8 * half_w, 0.8 * half_w, cell))
        if rw is None:
            res['why'] = 'width_not_read'
            return res
        band = obj & (t > rw[0]) & (t < rw[1])
        rl = _run_around(s[band], s_mid, _bin_for(s[band], s_mid - 0.8 * half_l, s_mid + 0.8 * half_l, cell))
        if rl is None:
            res['why'] = 'length_not_read'
            return res
        Lu, Wu = rl[1] - rl[0], rw[1] - rw[0]
        if Lu < Wu:
            Lu, Wu = Wu, Lu
        if not (Wu > 0 and Lu > Wu):
            res['why'] = 'width_not_read'
            return res
        aspect_u, aspect_mm = Lu / Wu, L_mm / W_mm
        res.update(length_units=Lu, width_units=Wu, aspect_found=aspect_u, aspect_declared=aspect_mm)
        if abs(aspect_u / aspect_mm - 1) > REF_ASPECT_TOL:
            res['why'] = 'aspect_mismatch'
            return res
        if aspect_mm >= 3.0:
            scale = (L_mm - W_mm) / (Lu - Wu)
            method = 'length_minus_width'
        else:
            scale = math.sqrt(L_mm * W_mm / (Lu * Wu))
            method = 'area'
        res.update(found=True, mm_per_unit=float(scale), method=method, border_mm=float(Lu * scale - L_mm),
                   scale_by_length=L_mm / Lu, scale_by_width=W_mm / Wu)
        return res

    reads = [read(c) for c in cands]
    good = [r for r in reads if r['found']]
    out['candidates'] = len(cands)
    if not good:
        out.update(reads[0])                                # the largest patch explains the failure
        out['found'] = False
        return out
    # Two rectangles of the declared proportions that give different scales: nothing in the scan says which one the
    # user measured, so the reference is not accepted.
    if any(abs(r['mm_per_unit'] / good[0]['mm_per_unit'] - 1.0) > REF_AGREE for r in good[1:]):
        out['why'] = 'ambiguous_reference'
        out['scales_found'] = [r['mm_per_unit'] for r in good]
        return out
    out.update(good[0])
    return out


# ------------------------------------------------------------------------------------------------ hand
def _skin_model(C, seedmask):
    S = C[seedmask]
    tot = np.maximum(S.sum(1), 1e-6)
    ch = np.c_[S[:, 0] / tot, S[:, 1] / tot]
    mu = np.median(ch, 0)
    cov = np.cov((ch - mu).T) + 1e-5 * np.eye(2)
    return mu, np.linalg.inv(cov), float(np.median(S.max(1)))


def _is_skin(C, model):
    mu, icov, bright = model
    tot = np.maximum(C.sum(1), 1e-6)
    d = np.c_[C[:, 0] / tot, C[:, 1] / tot] - mu
    m2 = np.einsum('ij,jk,ik->i', d, icov, d)
    return (m2 < SKIN_SIGMA ** 2) & (C.max(1) > 0.25 * bright)


def _grid_max(a, b, val, a0, b0, na, nb, cell):
    i = ((a - a0) / cell).astype(int)
    j = ((b - b0) / cell).astype(int)
    ok = (i >= 0) & (i < na) & (j >= 0) & (j < nb)
    G = np.full((na, nb), -np.inf)
    np.maximum.at(G, (i[ok], j[ok]), val[ok])
    return G, (i, j, ok)


def _runs(row):
    idx = np.flatnonzero(row)
    if len(idx) == 0:
        return []
    cuts = np.flatnonzero(np.diff(idx) > 1)
    starts = np.r_[idx[0], idx[cuts + 1]]
    ends = np.r_[idx[cuts], idx[-1]]
    return list(zip(starts.tolist(), ends.tolist()))


def _groove(p):
    """Deepest valley between two crests of a transverse height profile (mm)."""
    best = 0.0
    if len(p) < 9:
        return best
    left = np.maximum.accumulate(p)
    right = np.maximum.accumulate(p[::-1])[::-1]
    for k in range(3, len(p) - 3):
        if p[k] <= p[k - 1] and p[k] <= p[k + 1]:
            best = max(best, float(min(left[k - 1], right[k + 1]) - p[k]))
    return best


def _valleys(p, depth=GROOVE_MIN):
    """Positions of the valleys of a transverse height profile that lie at least ``depth`` below the crests on both
    sides (one per finger gap)."""
    out = []
    if len(p) < 9:
        return out
    left = np.maximum.accumulate(p)
    right = np.maximum.accumulate(p[::-1])[::-1]
    k = 3
    while k < len(p) - 3:
        if p[k] <= p[k - 1] and p[k] <= p[k + 1] and min(left[k - 1], right[k + 1]) - p[k] >= depth:
            out.append(k)
            k += 4
        else:
            k += 1
    return out


def analyse_hand(X, Y, Z, C, progress=None, framed=False):
    """Height field of the hand in its own frame.  X, Y, Z: all scan vertices in mm in the table frame (Z up).
    Returns a dict with H (top), mask, rows landmarks and the frame used.  ``framed``: X, Y, Z are already in the
    frame of the hand (scan board: X along the hand from the web of the fingers, fingers at -X, Y across from the
    centre line, Z above the plate), so neither the axis nor the level of the table is estimated."""
    # --- coarse blob above the table: the hand (+ forearm) is the largest raised object
    c2 = 2.0
    a0, b0 = float(X.min()), float(Y.min())
    na, nb = int(np.ptp(X) / c2) + 2, int(np.ptp(Y) / c2) + 2
    G, (gi, gj, gok) = _grid_max(X, Y, Z, a0, b0, na, nb, c2)
    lab, n = ndimage.label(ndimage.binary_opening(G > 6.0, iterations=1))
    if n == 0:
        raise PartialRefusal('partial_no_hand')
    sizes = ndimage.sum(G > 6.0, lab, index=np.arange(1, n + 1))
    blob = lab == (int(np.argmax(sizes)) + 1)
    inblob = np.zeros(len(X), dtype=bool)
    inblob[gok] = blob[gi[gok], gj[gok]]
    raised = inblob & (Z > 6.0) & (Z < 70.0)
    if raised.sum() < 500:
        raise PartialRefusal('partial_no_hand')
    skin = None
    table_skin = None
    if C is not None:
        top = raised & (Z > np.median(Z[raised]))
        model = _skin_model(C, top)
        skin = _is_skin(C, model)
        hand_pts = raised & skin
        # Reported only: share of the table, away from the hand, that has the hand's colour.  The outline of the hand
        # comes from the height above the table; colour only removes raised things that are not skin.
        far = np.zeros(len(X), dtype=bool)
        far[gok] = ~ndimage.binary_dilation(blob, iterations=6)[gi[gok], gj[gok]]
        tab = far & (np.abs(Z) < 3.0)
        table_skin = float(skin[tab].mean()) if tab.sum() >= 200 else None
        if hand_pts.sum() < 500:
            skin, hand_pts = None, raised
    else:
        hand_pts = raised
    # --- hand axis (PCA of the hand seen from above), fingers at -s
    # First direction: PCA of everything raised and skin-coloured (hand + forearm), fingers at -s (thin, low end).
    P = np.c_[X[hand_pts], Y[hand_pts]]
    c0 = P.mean(0)
    ax = np.linalg.svd(P - c0, full_matrices=False)[2][0]
    s = (P - c0) @ ax
    zs = Z[hand_pts]
    if np.median(zs[s > np.percentile(s, 80)]) < np.median(zs[s < np.percentile(s, 20)]):
        ax = -ax
    # The forearm usually leaves the table at an angle to the hand, and the thumb pulls a PCA sideways.  The hand
    # axis is the centre line of the fingers and knuckles: midpoints of the transverse chords from 20 to 85 mm
    # behind the fingertips (midpoints of oblique chords of a parallel strip still lie on its centre line).
    if framed:
        c0, ax = np.zeros(2), np.array([1.0, 0.0])
    for _ in range(0 if framed else 4):
        bx_ = np.array([-ax[1], ax[0]])
        s = (P - c0) @ ax
        tt = (P - c0) @ bx_
        tip = float(np.percentile(s, 0.5))
        mids = []
        for q in np.arange(tip + 20.0, tip + 85.0, 2.0):
            k = (s >= q) & (s < q + 2.0)
            if k.sum() >= 20:
                lo, hi = np.percentile(tt[k], [2, 98])
                mids.append((q + 1.0, 0.5 * (lo + hi)))
        if len(mids) < 10:
            break
        mids = np.array(mids)
        slope = float(np.polyfit(mids[:, 0], mids[:, 1], 1)[0])
        ang = math.atan(slope)
        ax = math.cos(ang) * ax + math.sin(ang) * bx_
        ax = ax / np.linalg.norm(ax)
        if abs(math.degrees(ang)) < 0.3:
            break
    bx_ = np.array([-ax[1], ax[0]])
    s = (P - c0) @ ax
    tip = float(np.percentile(s, 0.5))
    k = (s > tip + 20.0) & (s < tip + 85.0)
    if k.sum() > 50 and not framed:                          # origin on the centre line, 60 mm behind the fingertips
        tt = (P - c0) @ bx_
        c0 = c0 + ax * (tip + 60.0) + bx_ * float(0.5 * (np.percentile(tt[k], 2) + np.percentile(tt[k], 98)))
    bx = np.array([-ax[1], ax[0]])                           # (s, t, up) right-handed
    S_all = (np.c_[X, Y] - c0) @ ax
    T_all = (np.c_[X, Y] - c0) @ bx
    tip = float(np.percentile(S_all[hand_pts], 0.5))
    s0, s1 = tip - 8.0, tip + HAND_LEN
    t0, t1 = -95.0, 95.0
    ns, nt = int((s1 - s0) / CELL), int((t1 - t0) / CELL)
    ok = (S_all > s0) & (S_all < s1) & (T_all > t0) & (T_all < t1) & (Z > -5) & (Z < 120)
    i = ((S_all[ok] - s0) / CELL).astype(int)
    j = ((T_all[ok] - t0) / CELL).astype(int)
    H = np.full((ns, nt), -np.inf)
    np.maximum.at(H, (i, j), Z[ok])
    has = np.isfinite(H)
    Hraw = np.where(has, H, np.nan)                          # highest scan point of each cell, as scanned
    idx = ndimage.distance_transform_edt(~has, return_distances=False, return_indices=True)
    H = ndimage.median_filter(H[tuple(idx)], size=3)
    npts = np.zeros((ns, nt))
    np.add.at(npts, (i, j), 1)
    if skin is not None:
        nsk = np.zeros((ns, nt))
        np.add.at(nsk, (i, j), skin[ok].astype(float))
        fr = ndimage.uniform_filter(nsk, 3) / np.maximum(ndimage.uniform_filter(npts, 3), 1e-9)
        is_hand = fr > 0.3
    else:
        is_hand = H > H_MIN
    # --- local table plane next to the hand (a phone scan leaves the table slightly tilted or bowed)
    SS, TT = np.meshgrid(s0 + (np.arange(ns) + 0.5) * CELL, t0 + (np.arange(nt) + 0.5) * CELL, indexing='ij')
    near = ndimage.binary_dilation(is_hand & (H > H_MIN), iterations=25) & ~ndimage.binary_dilation(is_hand, iterations=4)
    base = near & (npts > 0) & (H < 8)
    tilt = [0.0, 0.0, 0.0]
    if base.sum() > 200 and not framed:
        A, hb = np.c_[SS[base], TT[base], np.ones(int(base.sum()))], H[base]
        for _ in range(3):
            cf = np.linalg.lstsq(A, hb, rcond=None)[0]
            r = hb - A @ cf
            k = np.abs(r) < 2.5 * max(float(np.std(r)), 1e-6)
            A, hb = A[k], hb[k]
        H = H - (cf[0] * SS + cf[1] * TT + cf[2])
        Hraw = Hraw - (cf[0] * SS + cf[1] * TT + cf[2])
        tilt = [float(x) for x in cf]
    loc = ndimage.maximum_filter(H, size=2 * int(EDGE_R / CELL) + 1)
    raw = (H > H_MIN) & (H >= EDGE_SHARE * loc) & is_hand
    mask = ndimage.binary_closing(raw, iterations=2)
    mask = ndimage.binary_opening(mask, iterations=1)
    lab, n = ndimage.label(mask)
    if n == 0:
        raise PartialRefusal('partial_no_hand')
    sizes = ndimage.sum(mask, lab, index=np.arange(1, n + 1))
    k = int(np.argmax(sizes)) + 1
    mask = ndimage.binary_fill_holes(lab == k)
    raw = raw & mask
    return dict(H=H, mask=mask, raw=raw, has=has, Hraw=Hraw, s0=s0, t0=t0, ns=ns, nt=nt, c0=c0, ax=ax, bx=bx, tilt=tilt,
                coloured=skin is not None, table_skin_share=table_skin,
                colour_separates=bool(C is None or skin is not None))


def landmarks(hf, width_mm=None, web_s=None):
    """Rows of the height field: fingertips, end of the finger grooves (webs), knuckle line, thumb, posture.
    ``web_s``: position of the webs when something outside the hand fixes it (the blade of the scan board); the
    grooves are still read and reported, but the line is placed there."""
    H, mask, raw, s0 = hf['H'], hf['mask'], hf['raw'], hf['s0']
    ns, nt = mask.shape
    Hs = ndimage.gaussian_filter(np.where(mask, H, 0.0), 1.0)
    rows = [_runs(mask[r]) for r in range(ns)]
    main = [max(rr, key=lambda ab: ab[1] - ab[0]) if rr else None for rr in rows]
    wid = np.array([(m[1] - m[0] + 1) * CELL if m else 0.0 for m in main])
    tip = next((r for r in range(ns) if wid[r] >= 8.0), None)
    if tip is None:
        raise PartialRefusal('partial_no_hand')
    # finger grooves on the back of the hand
    g = np.zeros(ns)
    vcols = [[] for _ in range(ns)]                          # columns of the finger gaps seen in each row
    for r in range(min(ns, tip + 25), ns):
        if main[r]:
            a, b = main[r]
            g[r] = _groove(Hs[r, a:b + 1])
            vcols[r] = [a + q for q in _valleys(Hs[r, a:b + 1])]
    # spread fingers: the table shows between them (two or more finger runs inside the span of the fingers)
    span = [main[r] for r in range(tip + 30, min(ns, tip + 50)) if main[r]]
    ta = min(m[0] for m in span) - 3 if span else 0
    tb = max(m[1] for m in span) + 3 if span else nt
    sep = np.zeros(ns, dtype=bool)
    for r in range(min(ns, tip + 25), min(ns, tip + 140)):
        fr_ = [ab for ab in _runs(raw[r]) if (ab[1] - ab[0] + 1) * CELL >= 6.0 and ta <= 0.5 * (ab[0] + ab[1]) <= tb]
        sep[r] = len(fr_) >= 2
        vcols[r] = vcols[r] + [0.5 * (fr_[q][1] + fr_[q + 1][0]) for q in range(len(fr_) - 1)]
    has = (g >= GROOVE_MIN) | sep
    web = None
    # the webs lie about one hand width from the fingertips: look only there
    far = tip + (int(1.40 * width_mm / CELL) if width_mm else 140)
    near = tip + (int(0.70 * width_mm / CELL) if width_mm else 35)
    for r in range(min(ns, far) - 1, near, -1):
        lo_ = max(tip + 25, r - 10)
        if main[r] and has[r] and lo_ < r and has[lo_:r].mean() >= 0.6:
            web = r
            break

    def gaps_in(r0, r1):
        """Finger gaps that persist along the rows r0..r1: (number of gaps seen at the same place in at least half
        of the rows, share of the rows that show two gaps or more)."""
        rr = [r for r in range(max(r0, 0), min(r1, ns)) if main[r]]
        if len(rr) < 5:
            return 0, 0.0
        hits = np.zeros(nt)
        for r in rr:
            row = np.zeros(nt, dtype=bool)
            for c in vcols[r]:
                row[max(int(c) - 2, 0):int(c) + 3] = True
            hits += row
        return len(_runs(hits >= 0.5 * len(rr))), float(np.mean([len(vcols[r]) >= 2 for r in rr]))

    web_grooves = web
    if web_s is not None:
        web = int(np.clip(int(math.floor((float(web_s) - s0) / CELL)), 0, ns - 1))
        if not main[web]:
            web = None
    out = {'tip_row': tip, 'web_row': web, 'web_row_grooves': web_grooves, 'groove_mm': g, 'groove_tracks': 0,
           'grooves_distal_share': 0.0, 'grooves_proximal_share': 0.0}
    if web is not None:
        # anatomy, not just one valley: a hand shows three gaps between four fingers.  At least two must persist in
        # the rows just before the webs, and the far side of the knuckles (back of the hand) must not show them.
        out['groove_tracks'], out['grooves_distal_share'] = gaps_in(web - 16, web)
        out['grooves_proximal_share'] = gaps_in(web + int(SETBACK / CELL) + 25, web + int(SETBACK / CELL) + 60)[1]
    # fingers spread?  rows of the fingers with a real gap between two fingers
    end = web if web is not None else tip + 80
    spread = []
    for r in range(min(ns, tip + 40), min(ns, max(tip + 41, end - 5))):
        rr = [ab for ab in _runs(raw[r]) if (ab[1] - ab[0] + 1) * CELL >= 8.0]
        gaps = [(rr[k + 1][0] - rr[k][1] - 1) * CELL for k in range(len(rr) - 1)]
        spread.append(bool(gaps and sum(gaps) >= OPEN_GAP))
    out['fingers_spread_share'] = float(np.mean(spread)) if spread else 0.0
    out['fingers_spread'] = out['fingers_spread_share'] > 0.3
    if web is None:
        out.update(knuckle_row=None, thumb_row=None, thumb_side=0)
        return out
    knuckle = web + int(round(SETBACK / CELL))
    # follow the hand body from the webs toward the wrist; the thumb joins it with a jump in width
    body = [None] * ns
    cur = main[web]
    body[web] = cur
    thumb_row, thumb_side = None, 0
    for r in range(web + 1, ns):
        rr = rows[r]
        if not rr:
            break
        nxt = max(rr, key=lambda ab: min(ab[1], cur[1]) - max(ab[0], cur[0]))
        prev_w = np.median([body[q][1] - body[q][0] + 1 for q in range(max(web, r - 5), r)])
        if (nxt[1] - nxt[0] + 1) - prev_w > 8.0 / CELL:
            thumb_row = r
            thumb_side = 1 if (nxt[1] - cur[1]) > (cur[0] - nxt[0]) else -1
            break
        cur = nxt
        body[r] = cur
    out.update(knuckle_row=knuckle, thumb_row=thumb_row, thumb_side=thumb_side, body=body)
    return out


def _clean_mask(hf, lm):
    """Mask of the solid: everything from the webs to the wrist as scanned (the thumb stays: the reader finds the
    hand side from the thumb lying beside the palm); in the finger region only what continues the hand body."""
    mask = hf['mask'].copy()
    web, body = lm['web_row'], lm.get('body')
    if web is None or body is None:
        return mask
    a, b = body[web]
    for r in range(lm['tip_row'], web):
        row = np.zeros(mask.shape[1], dtype=bool)
        for (p, q) in _runs(mask[r]):
            if q >= a - 3 and p <= b + 3:
                row[p:q + 1] = True
        mask[r] = row
    return mask


# ------------------------------------------------------------------------------------------------ solid
def _solid(H, B, M, cell, s0, t0, smooth=10):
    """Closed triangle mesh of the column solid between B (bottom) and H (top) over the cells of M."""
    ns, nt = M.shape
    cnt = np.zeros((ns + 1, nt + 1))
    top = np.zeros((ns + 1, nt + 1))
    bot = np.zeros((ns + 1, nt + 1))
    for di in (0, 1):
        for dj in (0, 1):
            sl = (slice(di, di + ns), slice(dj, dj + nt))
            cnt[sl] += M
            top[sl] += np.where(M, H, 0.0)
            bot[sl] += np.where(M, B, 0.0)
    used = cnt > 0
    top[used] /= cnt[used]
    bot[used] /= cnt[used]
    nid = -np.ones((ns + 1, nt + 1), dtype=np.int64)
    n = int(used.sum())
    nid[used] = np.arange(n)
    ii, jj = np.nonzero(used)
    XY = np.c_[s0 + ii * cell, t0 + jj * cell].astype(float)
    ci, cj = np.nonzero(M)
    a, b, c, d = nid[ci, cj], nid[ci + 1, cj], nid[ci + 1, cj + 1], nid[ci, cj + 1]
    faces = [np.c_[a, b, c], np.c_[a, c, d], np.c_[a + n, c + n, b + n], np.c_[a + n, d + n, c + n]]
    Mp = np.pad(M, 1)
    edges = []
    for (di, dj, p_off, q_off) in ((-1, 0, (0, 0), (0, 1)), (1, 0, (1, 1), (1, 0)), (0, -1, (1, 0), (0, 0)), (0, 1, (0, 1), (1, 1))):
        out = ~Mp[ci + 1 + di, cj + 1 + dj]
        p = nid[ci[out] + p_off[0], cj[out] + p_off[1]]
        q = nid[ci[out] + q_off[0], cj[out] + q_off[1]]
        faces += [np.c_[p, q, q + n], np.c_[p, q + n, p + n]]
        edges.append(np.c_[p, q])
    E = np.vstack(edges)
    reverted = 0
    if smooth and len(E):                                   # Taubin smoothing of the outline (removes the staircase)
        XY0 = XY.copy()
        bn = np.unique(E)
        loc = -np.ones(n, dtype=np.int64)
        loc[bn] = np.arange(len(bn))
        e0, e1 = loc[E[:, 0]], loc[E[:, 1]]
        deg = np.bincount(np.r_[e0, e1], minlength=len(bn)).astype(float)
        Pb = XY[bn].copy()
        for it in range(smooth):
            for lam in (0.5, -0.53):
                acc = np.zeros_like(Pb)
                np.add.at(acc, e0, Pb[e1])
                np.add.at(acc, e1, Pb[e0])
                Pb = Pb + lam * (acc / deg[:, None] - Pb)
        XY[bn] = Pb
        # Smoothing moves only outline vertices, and a narrow neck can fold a triangle over.  Every triangle must
        # keep its orientation and at least a quarter of its area; the vertices of those that do not go back to the
        # grid (which can ask the same of their neighbours, so repeat until none is left).
        tri = np.vstack(faces[:2])

        def area2(P):
            p, q, r = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]
            return (q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0])

        a0 = area2(XY0)
        moved = np.zeros(n, dtype=bool)
        moved[bn] = True
        for _ in range(200):
            bad = area2(XY) * np.sign(a0) < 0.25 * np.abs(a0)
            if not bad.any():
                break
            v = np.unique(tri[bad])
            v = v[moved[v]]
            if len(v) == 0:
                break
            XY[v] = XY0[v]
            moved[v] = False
            reverted += len(v)
        if (area2(XY) * np.sign(a0) < 0.25 * np.abs(a0)).any():
            XY[:] = XY0                                     # give the staircase back rather than a folded outline
            reverted = int(len(bn))
    V = np.vstack([np.c_[XY, top[used]], np.c_[XY, bot[used]]])
    _solid.last = {'outline_vertices_kept_on_grid': int(reverted)}
    return V, np.vstack(faces).astype(np.int64)


def _manifold_mask(M):
    """Largest 4-connected piece of M with no two cells touching only by a corner.  A column solid over a corner
    contact has four walls on one vertical edge, which is not a solid; the cell on the far side of each such
    contact is removed until none is left."""
    M = np.asarray(M, dtype=bool).copy()
    for _ in range(100):
        lab, n = ndimage.label(M)
        if n == 0:
            return M
        if n > 1:
            sizes = ndimage.sum(M, lab, index=np.arange(1, n + 1))
            M = lab == (int(np.argmax(sizes)) + 1)
        a, b, c, d = M[:-1, :-1], M[1:, :-1], M[1:, 1:], M[:-1, 1:]
        d1 = a & c & ~b & ~d
        d2 = b & d & ~a & ~c
        if not (d1.any() or d2.any()):
            return M
        i, j = np.nonzero(d1)
        M[i + 1, j + 1] = False
        i, j = np.nonzero(d2)
        M[i + 1, j] = False
    lab, n = ndimage.label(ndimage.binary_opening(M, iterations=1))     # did not settle: open the mask instead
    if n == 0:
        return np.zeros_like(M)
    sizes = ndimage.sum(lab > 0, lab, index=np.arange(1, n + 1))
    return _manifold_mask(lab == (int(np.argmax(sizes)) + 1))


def check_solid(V, F, min_wall=MIN_WALL):
    """Is the mesh a closed, consistently oriented solid of positive volume with no degenerate face and the least
    wall thickness?  ``V`` is top vertices followed by the same number of bottom vertices (as _solid builds it)."""
    V = np.asarray(V, dtype=float)
    F = np.asarray(F, dtype=np.int64)
    out = {'faces': int(len(F)), 'vertices': int(len(V))}
    N = len(V) + 1
    d = np.r_[F[:, 0] * N + F[:, 1], F[:, 1] * N + F[:, 2], F[:, 2] * N + F[:, 0]]
    rev = np.r_[F[:, 1] * N + F[:, 0], F[:, 2] * N + F[:, 1], F[:, 0] * N + F[:, 2]]
    uniq, cnt = np.unique(d, return_counts=True)
    out['edges_used_twice_same_way'] = int((cnt > 1).sum())          # more than two faces on an edge, or flipped faces
    out['edges_without_partner'] = int((~np.isin(rev, uniq)).sum())  # open edges
    p, q, r = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cr = np.cross(q - p, r - p)
    area = 0.5 * np.linalg.norm(cr, axis=1)
    out['degenerate_faces'] = int((area < 1e-9).sum())
    out['volume_mm3'] = float(np.einsum('ij,ij->i', p, cr).sum() / 6.0)
    half = len(V) // 2
    out['min_wall_mm'] = float((V[:half, 2] - V[half:, 2]).min()) if half else 0.0
    # Seen from above, the outline of the top sheet must not cross itself anywhere (two parts of the solid running
    # into each other pass every local test): its edges may only meet at their ends.
    T = F[(F < half).all(1)] if half else F[:0]
    out['outline_simple'] = True
    out['columns'] = True
    out['single_sheet'] = True
    if len(T):
        from shapely.geometry import MultiLineString
        from shapely.ops import polygonize, unary_union
        e = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
        ue, c2 = np.unique(e, axis=0, return_counts=True)
        be = ue[c2 == 1]
        lines = MultiLineString([(tuple(V[a, :2]), tuple(V[b, :2])) for a, b in be])
        out['outline_simple'] = bool(lines.is_simple)
        # The solid is a field of columns: every top vertex stands over its bottom vertex, and seen from above the
        # top sheet covers each place at most once.  The outline (the edges that belong to one triangle only, in the
        # direction that triangle gives them) cuts the plane into regions; how many times the outline winds around
        # a region is how many sheets lie over it: 1 over the solid, 0 in a hole or a slot, 2 where two parts run
        # into each other (even when one lies wholly inside the outline of the other).  And the areas of the
        # triangles add up to the area of the regions that are covered once.
        out['columns'] = bool(np.abs(V[:half, :2] - V[half:2 * half, :2]).max() < 1e-6) if 2 * half == len(V) else False
        a2 = ((V[T[:, 1], 0] - V[T[:, 0], 0]) * (V[T[:, 2], 1] - V[T[:, 0], 1])
              - (V[T[:, 1], 1] - V[T[:, 0], 1]) * (V[T[:, 2], 0] - V[T[:, 0], 0]))
        covered = float(np.abs(a2).sum() / 2.0)
        de = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])                     # directed edges of the top
        key = de[:, 0] * N + de[:, 1]
        bd = de[~np.isin(key, de[:, 1] * N + de[:, 0])]                             # those with no opposite edge
        P0, P1 = V[bd[:, 0], :2], V[bd[:, 1], :2]
        winds, inside = [], 0.0
        for face in polygonize(unary_union(lines)):
            q = face.representative_point()
            cross = (P0[:, 1] > q.y) != (P1[:, 1] > q.y)
            xi = P0[cross, 0] + (q.y - P0[cross, 1]) * (P1[cross, 0] - P0[cross, 0]) / (P1[cross, 1] - P0[cross, 1])
            up = np.where(P1[cross, 1] > P0[cross, 1], 1, -1)
            w = int(up[xi > q.x].sum())
            winds.append(w)
            if w != 0:
                inside += float(face.area)
        out['top_area_mm2'], out['outline_area_mm2'] = covered, inside
        out['sheets_max'] = int(max([abs(w) for w in winds] or [0]))
        out['single_sheet'] = bool((a2 > 0).all() or (a2 < 0).all()) and out['sheets_max'] == 1 \
            and abs(covered - inside) <= 1e-6 * max(covered, 1.0) + 1e-6
    out['ok'] = bool(out['edges_used_twice_same_way'] == 0 and out['edges_without_partner'] == 0 and out['outline_simple']
                     and out['columns'] and out['single_sheet']
                     and out['degenerate_faces'] == 0 and out['volume_mm3'] > 0 and out['min_wall_mm'] >= min_wall - 1e-6)
    return out


def build_partial(scan_path, out_stl, width_mm, thickness_mm, ref_mm=None, ref_height_mm=None, mm_per_unit=None,
                  progress=None, board=False):
    """Partial scan -> closed solid (binary STL in mm) + a report dict.  Raises PartialRefusal when the scan cannot
    be used at all.  ``report['custom_ok']`` says whether the scale and the posture were confirmed.
    ``board``: the hand was scanned on the scan board (fc_board).  Its markers then give the scale, the direction of
    the fingers, the hand side and the place of the band, and its own checks are required besides the others."""
    say = progress or (lambda s: None)
    width_mm, thickness_mm = float(width_mm), float(thickness_mm)
    if not (40.0 <= width_mm <= 130.0) or not (12.0 <= thickness_mm <= 60.0):
        raise PartialRefusal('partial_measure_range')
    extra = list(ref_mm or []) + [x for x in (ref_height_mm, mm_per_unit) if x is not None]
    if (ref_mm is not None and len(ref_mm) != 2) or not all(math.isfinite(float(x)) and float(x) > 0 for x in extra):
        raise PartialRefusal('partial_input_range')
    V, F, C, UV, TEX = load_coloured(scan_path, texture=True)
    if len(V) < 2000:
        raise PartialRefusal('partial_no_hand')
    cen, e1, e2, n, h, tol, share = table_frame(V)
    if share < 0.12:
        raise PartialRefusal('partial_no_table', share=share)
    u, v = (V - cen) @ e1, (V - cen) @ e2
    # A real table lies under the hand and extends beyond it, and the hand hides the table below it: seen from
    # above, table cells have nothing raised over them.  A flat patch of a full hand scan (palm, back of the hand)
    # also gives a plane, but its cells lie under the rest of the hand.
    up_pts, on_plane = h > 3 * tol, np.abs(h) < tol
    rep_table = {'below_share': float((h < -3 * tol).mean()), 'free_share': 0.0}
    if up_pts.sum() >= 50 and on_plane.sum() >= 50:
        g = max(float(np.ptp(u)), float(np.ptp(v))) / 150.0
        iu, iv = ((u - u.min()) / g).astype(int), ((v - v.min()) / g).astype(int)
        shape = (iu.max() + 1, iv.max() + 1)
        cu_, cp_ = np.zeros(shape, dtype=bool), np.zeros(shape, dtype=bool)
        cu_[iu[up_pts], iv[up_pts]] = True
        cp_[iu[on_plane], iv[on_plane]] = True
        rep_table['free_share'] = float((cp_ & ~cu_).sum() / max(int(cp_.sum()), 1))
    if rep_table['free_share'] < 0.60:      # (points below the plane are common: a desk under a mouse pad, scan skirts)
        raise PartialRefusal('partial_no_table', share=share)
    rep = {'table_share': share, 'table': rep_table, 'coloured': C is not None, 'width_caliper_mm': width_mm, 'thickness_caliper_mm': thickness_mm,
           'checks': [], 'notes': []}
    brd = None
    if board:
        import fc_board as BD
        try:
            brd = BD.read_board(u, v, h, F, colour=C if TEX is None else None, uv=UV, tex=TEX, progress=say)
        except BD.BoardNotRead as e:
            raise PartialRefusal('partial_board_' + e.why, **e.kw)
        # From here on the frame is the board's: origin on the top of the plate, at the web of the fingers on the
        # centre line of the hand; e1 toward the wrist, e2 across, n up.  The fixtures of the board are levelled.
        fr, Bm = brd['frame'], np.vstack([e1, e2, n])
        e1, e2, n = fr['ex'] @ Bm, fr['ey'] @ Bm, fr['ez'] @ Bm
        cen = cen + fr['origin'] @ Bm + (BD.WEB_X * e1 + BD.HAND_Y[brd['side']] * e2) / brd['mm_per_unit']
        sb, tb, zb, levelled = BD.hand_points(brd['XYZ'], brd['side'])
        u, v, h = sb / brd['mm_per_unit'], tb / brd['mm_per_unit'], zb / brd['mm_per_unit']
        rep['board'] = {'side': brd['side'], 'mm_per_unit': brd['mm_per_unit'], 'plate_noise_mm': brd['plate_noise_mm'],
                        'levelled_points': levelled, 'checks': brd['checks']}
    ref = find_reference(u, v, h, C, tol, ref_mm) if (ref_mm and brd is None) else {'found': False, 'why': 'not_declared'}
    if brd is not None:
        bar = brd['checks']['bar']
        ref = {'found': True, 'mm_per_unit': brd['mm_per_unit'], 'method': 'board_markers', 'declared_mm': bar['declared_mm'],
               'bar_mm': [bar.get('length_mm'), bar.get('width_mm')]}
    rep['reference'] = ref
    if brd is not None:
        scale, src = brd['mm_per_unit'], 'board'
    elif mm_per_unit:
        scale, src = float(mm_per_unit), 'given'
    elif ref['found']:
        scale, src = ref['mm_per_unit'], 'reference'
    else:
        scale, src = None, 'caliper_width'

    def measure(sc):
        hf = analyse_hand(u * sc, v * sc, h * sc, C, framed=brd is not None)
        lm = landmarks(hf, width_mm, web_s=None if brd is None else 0.0)
        w = None
        if lm['knuckle_row'] is not None:
            # the caliper closes on the heads of the metacarpals: the widest row of the first KNUCKLE_ROWS mm of
            # the band, before the thumb joins the hand
            k = lm['knuckle_row']
            n_k = int(round(KNUCKLE_ROWS / CELL))
            stop = min(k + n_k, lm['thumb_row'] if lm['thumb_row'] is not None else k + n_k, hf['ns'])
            ws = [(lm['body'][r][1] - lm['body'][r][0] + 1) * CELL for r in range(min(k, hf['ns'] - 1), max(k + 1, stop))
                  if r < hf['ns'] and lm['body'][r] is not None]
            w = float(max(ws)) if ws else None
        return hf, lm, w

    if scale is None:                                       # no reference: the caliper width sets the scale (2 passes)
        raised = h > 6 * tol
        if raised.sum() < 500:
            raise PartialRefusal('partial_no_hand')
        P = np.c_[u[raised], v[raised]]
        sv = np.linalg.svd(P - P.mean(0), full_matrices=False)
        minor = (P - P.mean(0)) @ sv[2][1]
        scale = 90.0 / max(float(np.percentile(minor, 90) - np.percentile(minor, 10)), 1e-9)
        for _ in range(2):
            hf, lm, w = measure(scale)
            if w is None:
                break
            scale *= width_mm / w
    say('partial: hand')
    hf, lm, w_scan = measure(scale)
    rep.update(mm_per_unit=float(scale), scale_source=src, width_scan_mm=w_scan, fingers_spread=bool(lm['fingers_spread']),
               fingers_spread_share=lm['fingers_spread_share'], table_tilt=hf['tilt'])
    s0, t0 = hf['s0'], hf['t0']
    row_s = lambda r: s0 + (r + 0.5) * CELL
    n_band = int(round(BAND_LEN / CELL))
    n_need = n_band + int(round(BAND_MARGIN / CELL))
    if brd is not None:
        if lm['knuckle_row'] is None:                       # nothing lies on the board where the blade is
            raise PartialRefusal('partial_no_hand')
        rep['knuckle_method'] = 'board'                     # the blade between the fingers places the line
    elif lm['knuckle_row'] is None:
        # fingers not resolved on the back of the hand: anthropometric guess, shown to the user, never fabricated
        k = lm['tip_row'] + int(round(1.05 * width_mm / CELL)) + int(round(SETBACK / CELL))
        lm['knuckle_row'] = max(0, min(k, hf['ns'] - n_need - 2))
        rep['knuckle_method'] = 'estimated'
    elif lm['groove_tracks'] < 2:
        rep['knuckle_method'] = 'weak_grooves'              # one valley across the hand is not the gaps of the fingers
    else:
        rep['knuckle_method'] = 'grooves'
    k = lm['knuckle_row']
    rep['grooves'] = {'gaps_persisting': int(lm['groove_tracks']), 'rows_with_two_gaps_before_webs': lm['grooves_distal_share'],
                      'rows_with_two_gaps_behind_knuckles': lm['grooves_proximal_share']}
    # the whole band and a margin beyond it must be in the scan (a scan cut at the knuckles cannot shape a cuff)
    if k + n_need >= hf['ns'] or not all(hf['mask'][r].any() for r in range(k, k + n_need + 1)):
        raise PartialRefusal('partial_band_truncated', need=BAND_LEN + BAND_MARGIN)
    thumb_found = lm['thumb_row'] is not None and lm['thumb_side'] != 0
    mask_nat = _clean_mask(hf, lm)
    mask = mask_nat.copy()
    cutmask = np.zeros_like(mask)
    # --- thumb web: with the thumb resting near the index finger, the web between them fills part of the band and
    # reads as hand width.  The cuff goes around the four metacarpals, with the thumb outside, so the body is cut
    # along the edge of the index knuckle (a 3 mm gap detaches thumb + web; the reader still sees the thumb).
    cut = None
    body = lm.get('body')
    if thumb_found and body and rep['knuckle_method'] in ('grooves', 'board'):
        side = lm['thumb_side']
        ref_rows = [r for r in range(max(k - 3, 0), min(k + 8, lm['thumb_row'])) if body[r]]
        if ref_rows:
            e0 = int(round(np.median([body[r][1] if side > 0 else body[r][0] for r in ref_rows])))
            end = min(hf['ns'], k + n_need)
            widen = max([side * ((body[r][1] if side > 0 else body[r][0]) - e0) for r in range(k, min(end, lm['thumb_row'])) if body[r]] or [0]) * CELL
            if widen > 3.0:
                gap = int(round(3.0 / CELL))
                for r in range(k, end):
                    if side > 0:
                        cutmask[r, e0 + 1:e0 + 1 + gap] = mask[r, e0 + 1:e0 + 1 + gap]
                    else:
                        cutmask[r, max(e0 - gap, 0):e0] = mask[r, max(e0 - gap, 0):e0]
                mask &= ~cutmask
                cut = dict(rows=(k, end), col=e0, side=side, widen_mm=float(widen))
                lm['thumb_row'] = end
    rep['thumb_web_cut_mm'] = None if cut is None else cut['widen_mm']

    # --- the part of the hand the band goes around, row by row, in the mask that is meshed (after the cut)
    def follow(r_from, r_to, step, start):
        runs, cur = {}, start
        for r in range(r_from, r_to, step):
            rr = _runs(mask[r])
            if not rr:
                break
            nxt = max(rr, key=lambda ab: min(ab[1], cur[1]) - max(ab[0], cur[0]))
            if min(nxt[1], cur[1]) < max(nxt[0], cur[0]):
                break
            runs[r] = cur = nxt
        return runs

    runs_k = _runs(mask[k])
    if not runs_k:
        raise PartialRefusal('partial_band_truncated', need=BAND_LEN + BAND_MARGIN)
    ref_run = body[k] if (body and body[k]) else max(runs_k, key=lambda q: q[1] - q[0])
    start = max(runs_k, key=lambda ab: min(ab[1], ref_run[1]) - max(ab[0], ref_run[0]))
    band_run = {k: start}
    band_run.update(follow(k + 1, min(k + n_need + 1, hf['ns']), 1, start))
    band_run.update(follow(k - 1, max(k - 21, -1), -1, start))
    thumb_stop = lm['thumb_row'] if lm['thumb_row'] is not None else hf['ns']
    wrow = lambda r: (band_run[r][1] - band_run[r][0] + 1) * CELL if (r in band_run and r < thumb_stop) else None
    n_k = int(round(KNUCKLE_ROWS / CELL))
    ws = [wrow(r) for r in range(k, k + n_k) if wrow(r) is not None]
    w_scan = float(max(ws)) if ws else None                 # width across the knuckles in the section that is used
    rep['width_scan_mm'] = w_scan
    rep['row_width_mm'] = {'first_offset_mm': -20, 'widths': [wrow(r) for r in range(k - 20, k + n_need + 1)]}

    H0 = np.where(mask, hf['H'], 0.0)
    H = H0.copy()
    # R05 (05/12/2026): on the scan board the palm rests on the cradle, which is the bottom of the cuff, so the height of
    # the back of the hand above the table at the knuckle line is the real thickness there.  The rows are lowered to
    # that height, not to the caliper value (the caliper squeezes the soft tissue; the hand in the cuff is not squeezed).
    # The caliper stays a measurement to agree with (check 'partial_thickness').  Without the board nothing changes.
    h_knuckle_pre = max([float(H0[r, band_run[r][0]:band_run[r][1] + 1].max())
                         for r in range(k, k + int(round(KNUCKLE_ROWS / CELL))) if r in band_run] or [0.0])
    ref_from_scan = bool(board and h_knuckle_pre > 0.0)    # R05h: the mode says where it comes from, not the value
    thick_ref = h_knuckle_pre if ref_from_scan else thickness_mm
    rep['thickness_reference_mm'] = {'value': thick_ref, 'from': 'scan_on_board' if ref_from_scan else 'caliper',
                                     'height_above': 'top of the board' if brd is not None else 'table'}
    # --- palm by the caliper thickness: proximal to the knuckle line each row is lowered so that it is not thicker
    # than the caliper says (a resting hand lifts toward the wrist).  The whole row moves down by the same amount,
    # so the shape of the back of the hand across the row is kept.
    drop = np.zeros(hf['ns'])
    for r in range(k, hf['ns']):
        if mask[r].any():
            drop[r] = max(0.0, float(H[r][mask[r]].max()) - thick_ref)
    drop[:k] = drop[k]                                      # so that smoothing does not thin the lowering at the line
    drop = ndimage.uniform_filter1d(drop, 5)
    n_tp = int(round(TAPER / CELL))                         # the lowering fades out before the line, outside the band
    drop[:k] = drop[k] * np.clip((np.arange(k) - (k - n_tp)) / float(n_tp), 0.0, 1.0)
    H = np.where(mask, np.maximum(H - drop[:, None], np.minimum(H, 3.0)), 0.0)
    H = ndimage.gaussian_filter(H, 0.8) * mask + 0.0
    H = np.where(mask, np.maximum(H, 2.5), 0.0)
    H_plain = H.copy()                                      # before the rounded edge of the thumb-web cut
    # --- lower half of the hand's side = mirror of the measured upper half.  The outline is the widest point of
    # the side (EDGE_SHARE); below it a real hand curves back in, it does not drop straight to the table.  With E =
    # top height at the nearest outline cell, the bottom is 2 E - H (zero once the top is twice as high).
    edge = mask_nat & ~ndimage.binary_erosion(mask_nat)       # natural outline only (not the thumb-web cut)
    idx = ndimage.distance_transform_edt(~edge, return_distances=False, return_indices=True)
    E = H[tuple(idx)]
    B = np.clip(2.0 * E - H, 0.0, None)
    B = ndimage.gaussian_filter(np.where(mask, B, 0.0), 1.0)
    if cut is not None:                                     # rounded side of the index metacarpal along the cut
        side, e0 = cut['side'], cut['col']
        for r in range(*cut['rows']):
            jf = int(np.clip(e0 - side * 12, 0, hf['nt'] - 1))
            rc = min(12.0, 0.5 * float(H[r, jf]))
            if rc < 2.0:
                continue
            for q in range(int(rc / CELL) + 1):
                j = e0 - side * q
                if not (0 <= j < hf['nt']) or not mask[r, j]:
                    break
                d = (q + 0.5) * CELL
                if d >= rc:
                    break
                cap = rc - math.sqrt(rc * rc - (rc - d) ** 2)
                H[r, j] -= cap
                B[r, j] = max(B[r, j], cap)
    B = np.where(mask, np.minimum(B, np.maximum(H - 2.0, 0.0)), 0.0)

    # --- how much of the band is measurement and how much is assumption.  The scan shapes the spring face of the
    # cuff: a strip over the middle of the back of the hand (+-26 mm, plus the sideways play of the pose).  Each cell
    # of the strip knows how far it is from the nearest scan point; the edge rounded along the thumb-web cut is not
    # a measurement at all.  Per row: the share of the strip within 1.5 mm of a scan point, and the farthest any of
    # its cells is from one.  Twice that distance is the widest stretch of the back of the hand that was filled in.
    # "A scan point" = a point at the height that is used in its cell: a point lying on the table under a stretch of
    # the back of the hand that was filled in from its neighbours does not measure that stretch.
    with np.errstate(invalid='ignore'):
        support = hf['has'] & (np.abs(hf['Hraw'] - hf['H']) <= SUPPORT_TOL) & (hf['Hraw'] > H_MIN)
    far_pt = ndimage.distance_transform_edt(~support) * CELL
    touched = np.abs(H - H_plain) > 0.5                 # rounded edge of the thumb-web cut (beyond the smoothing)
    far_pt = np.where(touched, 99.0, far_pt)
    c_mid = 0.5 * (band_run[k][0] + band_run[k][1])
    face_half = FACE_HALF
    half = int(round(face_half / CELL))
    row_share, row_far = {}, {}
    n_cells = n_meas = dev_n = 0
    th_rows, smooth_dev, dev_sum = [], 0.0, 0.0
    for r in sorted(band_run):
        a, b = band_run[r]
        cols = np.arange(a, b + 1)
        face = np.abs(cols - c_mid) <= half
        if not face.any():
            continue
        d = far_pt[r, cols]
        row_share[r] = float((d[face] <= 1.5).mean())
        row_far[r] = float(d[face].max())
        if k <= r <= k + n_band:
            n_cells += len(cols)
            n_meas += int((d <= 1.5).sum())
            th_rows.append(float((H[r, cols] - B[r, cols]).max()))
            dv = np.abs(H[r, cols][face] - (H0[r, cols][face] - drop[r]))
            smooth_dev = max(smooth_dev, float(dv.max()))
            dev_sum += float(dv.sum())
            dev_n += int(face.sum())
    band_rows = [r for r in range(k, k + n_band + 1) if r in band_run]
    n_cm = int(round(COVER_MARGIN / CELL))
    cover = face_cover([row_share.get(r) for r in range(k - n_cm, k + n_band + n_cm + 1)],
                       [row_far.get(r) for r in range(k - n_cm, k + n_band + n_cm + 1)])
    cover['margin_mm'] = COVER_MARGIN
    cover['half_width_mm'] = face_half
    # --- relief under the spring: the scanned back of the hand against its own smooth shape (lumps and pits)
    Mi = ndimage.binary_erosion(mask, iterations=int(round(6.0 / CELL)))
    wgt = ndimage.gaussian_filter(mask.astype(float), RELIEF_SIGMA / CELL)
    Gs = ndimage.gaussian_filter(np.where(mask, hf['H'], 0.0), RELIEF_SIGMA / CELL) / np.maximum(wgt, 1e-6)
    relief, relief_at = 0.0, None
    for r in range(k - n_cm, k + n_band + n_cm + 1):
        if r not in band_run:
            continue
        a, b = band_run[r]
        cols = np.arange(a, b + 1)
        sel = (np.abs(cols - c_mid) <= half) & Mi[r, cols]
        if sel.any():
            dv = np.abs(hf['H'][r, cols][sel] - Gs[r, cols][sel])
            if float(dv.max()) > relief:
                relief, relief_at = float(dv.max()), [float(row_s(r)), float(t0 + (cols[sel][int(np.argmax(dv))] + 0.5) * CELL)]
    # height of the back of the hand above the table where the caliper measured (the knuckles), before any lowering
    h_knuckle = max([float(H0[r, band_run[r][0]:band_run[r][1] + 1].max()) for r in range(k, k + n_k) if r in band_run] or [0.0])
    # ... and the thickness of the solid in those same rows, after the lowering, the rounded side and the smoothing
    th_knuckle = max([float((H[r, band_run[r][0]:band_run[r][1] + 1] - B[r, band_run[r][0]:band_run[r][1] + 1]).max())
                      for r in range(k, k + n_k) if r in band_run] or [0.0])
    wb = [wrow(r) for r in band_rows if wrow(r) is not None]
    rep['band'] = {
        'rows_mm': [0.0, float(len(band_rows) * CELL)],
        'width_mm': {'min': float(min(wb)) if wb else None, 'max': float(max(wb)) if wb else None, 'across_knuckles': w_scan},
        'thickness_solid_mm': {'min': float(min(th_rows)) if th_rows else None, 'max': float(max(th_rows)) if th_rows else None,
                               'caliper': thickness_mm},
        'height_at_knuckles_scan_mm': h_knuckle, 'thickness_at_knuckles_solid_mm': th_knuckle,
        'relief_mm': relief, 'relief_at': relief_at,
        'scanned_share': n_meas / max(n_cells, 1), 'spring_face': cover, 'spring_face_scanned_share': cover['share'],
        'spring_face_change_mm': smooth_dev, 'spring_face_change_mean_mm': dev_sum / max(dev_n, 1),
        'lowered_up_to_mm': float(drop[k:k + n_band + 1].max()),
        'thumb_web_edge_assumed_mm': 0.0 if cut is None else 12.0}
    rep['row_cover'] = {'first_offset_mm': -20, 'share': [row_share.get(r) for r in range(k - 20, k + n_need + 1)],
                        'far_mm': [row_far.get(r) for r in range(k - 20, k + n_need + 1)]}
    Hf = ndimage.zoom(H, FINE, order=1)
    Bf = ndimage.zoom(B, FINE, order=1)
    Mf = _manifold_mask(ndimage.zoom(mask.astype(float), FINE, order=1) > 0.5)
    # Enclosed empty cells are closed (pin holes in the mask), with the heights of the nearest scanned cell; the
    # thumb-web cut is not a hole to close, it stays open.
    holes = ndimage.binary_fill_holes(Mf) & ~Mf
    if cut is not None:
        holes &= ~(ndimage.zoom(cutmask.astype(float), FINE, order=0) > 0.5)
    if holes.any():
        idx = ndimage.distance_transform_edt(~Mf, return_distances=False, return_indices=True)
        Hf = np.where(holes, Hf[tuple(idx)], Hf)
        Bf = np.where(holes, Bf[tuple(idx)], Bf)
        Mf = _manifold_mask(Mf | holes)
    if not Mf.any():
        raise PartialRefusal('partial_solid_bad')
    Hf = np.where(Mf, np.maximum(Hf, 2.5), 0.0)
    Bf = np.where(Mf, np.clip(np.minimum(Bf, Hf - MIN_WALL), 0.0, None), 0.0)
    say('partial: solid')
    Vs, Fs = _solid(Hf, Bf, Mf, CELL / FINE, s0, t0)
    chk = check_solid(Vs, Fs)
    chk.update(getattr(_solid, 'last', {}), holes_closed_cells=int(holes.sum()))
    rep['solid_check'] = chk
    if not chk['ok']:                                       # never hand a broken solid to the reader
        raise PartialRefusal('partial_solid_bad')
    ctr = lambda r: (t0 + 0.5 * (band_run[r][0] + band_run[r][1] + 1) * CELL) if r in band_run else (
        (t0 + 0.5 * (body[r][0] + body[r][1] + 1) * CELL) if (body and 0 <= r < len(body) and body[r]) else 0.0)
    # --- width by the caliper: a hand resting on a table spreads a little, and the cuff holds it like the caliper
    # does.  The solid is scaled across (about the centre of the knuckles) so that its knuckle width is the caliper
    # width.  The correction is bounded by the width check and is reported: it moves a point of the back of the
    # hand sideways by at most WIDTH_TOL of its distance from the centre line.
    fy = 1.0
    if w_scan and src != 'caliper_width':
        fy = float(np.clip(width_mm / w_scan, 1.0 - WIDTH_TOL, 1.0 + WIDTH_TOL))
    yc = ctr(k)
    Vs[:, 1] = yc + (Vs[:, 1] - yc) * fy
    rep['width_fit_factor'] = fy
    rep['band']['width_mm']['across_knuckles_after_fit'] = None if w_scan is None else w_scan * fy
    chk = dict(rep['solid_check'], **check_solid(Vs, Fs))    # the solid as it is written, after the width fit
    rep['solid_check'] = chk
    if not chk['ok']:
        raise PartialRefusal('partial_solid_bad')
    import trimesh
    trimesh.Trimesh(Vs, Fs, process=False).export(str(out_stl))
    back = trimesh.load(str(out_stl), process=True)         # the file itself, as the reader will get it
    same = abs(float(back.volume) - chk['volume_mm3']) <= 1e-4 * abs(float(back.volume)) + 1e-3 \
        and float(np.abs(np.asarray(back.bounds) - np.array([Vs.min(0), Vs.max(0)])).max()) < 1e-3
    rep['solid_check']['file_closed'] = bool(back.is_watertight and back.is_winding_consistent and back.volume > 0 and same
                                             and back.body_count == 1)
    rep['solid_check']['file_volume_mm3'] = float(back.volume)
    if not rep['solid_check']['file_closed']:
        raise PartialRefusal('partial_solid_bad')
    rep['knuckle_point'] = [row_s(k), ctr(k), 12.0]
    rep['thumb_point'] = None if lm['thumb_row'] is None else [row_s(lm['thumb_row']), yc + (ctr(lm['thumb_row'] - 1) - yc) * fy, 12.0]
    rep['thumb_side_y'] = int(lm['thumb_side'])
    # seen from above with the fingers at -x and the back of the hand up, the thumb of a right hand lies at -y
    rep['side_from_thumb'] = None if not thumb_found else ('right' if lm['thumb_side'] < 0 else 'left')
    if brd is not None:                                     # the markers of the board say which hand it is made for
        rep['side_from_board'] = brd['side']
    rep['web_s'] = None if lm['web_row'] is None else row_s(lm['web_row'])
    rep['solid'] = {'faces': int(len(Fs)), 'vertices': int(len(Vs)), 'cell_mm': CELL / FINE, 'palm_side': 'mirror of the measured upper side',
                    'max_drop_mm': float(drop.max())}
    rep['frame'] = {'centre_units': cen.tolist(), 'e1': e1.tolist(), 'e2': e2.tolist(), 'up': n.tolist(),
                    'hand_origin_mm': [float(x) for x in hf['c0']], 'hand_axis': [float(x) for x in hf['ax']]}
    rep['table_skin_share'] = hf.get('table_skin_share')
    rep['version'] = PREP_VERSION
    # File units -> solid (mm), as a similarity: where a point of the scan lies in the solid BEFORE the palm is
    # lowered, the width fitted and the thumb web cut (those are deformations, listed in rep['band']).
    A3 = float(scale) * np.vstack([hf['ax'][0] * e1 + hf['ax'][1] * e2, hf['bx'][0] * e1 + hf['bx'][1] * e2, n])
    M4 = np.eye(4)
    M4[:3, :3] = A3
    M4[:3, 3] = -A3 @ cen - np.array([float(hf['c0'] @ hf['ax']), float(hf['c0'] @ hf['bx']), 0.0])
    rep['frame']['scan_to_solid'] = M4.tolist()
    # --- checks that release (or not) a custom cuff
    def check(code, ok, **kw):
        rep['checks'].append(dict(code=code, ok=bool(ok), **kw))
        return bool(ok)
    ok = True
    # Only a reference FOUND in the scan confirms the scale.  A scale typed by the user is a value to check, not a
    # check: it must agree with the reference that was found.
    ref_ok = bool(ref['found']) and (src != 'given' or abs(ref['mm_per_unit'] / scale - 1.0) <= WIDTH_TOL)
    if brd is not None:
        bc = brd['checks']
        ref_ok = bool(bc['markers']['ok'] and bc['bar']['ok'])          # scale by the markers, confirmed by the bar
        mk, pl, tb_, se = bc['markers'], bc['plate'], bc['tabs'], bc['seated']
        ok &= check('partial_board_markers', mk['ok'], read=mk['read'], dev=max(mk.get('centre_dev_mm') or [0.0]), tol=mk['tol_mm'],
                    spread=100 * (mk.get('scale_spread') or 0.0))
        ok &= check('partial_board_bar', bc['bar']['ok'], length=bc['bar'].get('length_mm'), width=bc['bar'].get('width_mm'),
                    dl=bc['bar']['declared_mm'][0], dw=bc['bar']['declared_mm'][1], tl=bc['bar']['tol_mm'][0], tw=bc['bar']['tol_mm'][1])
        ok &= check('partial_board_plate', pl['ok'], step=pl.get('step_mm'), declared=pl['declared_mm'], tol=pl['tol_mm'], seen=pl['seen'])
        ok &= check('partial_board_tabs', tb_['ok'], thumb=tb_['tabs']['thumb']['height_mm'], little=tb_['tabs']['little']['height_mm'],
                    declared=tb_['declared_mm'], tol=tb_['tol_mm'], visible=tb_['visible'],
                    seen_thumb=100 * tb_['tabs']['thumb']['seen_share'], seen_little=100 * tb_['tabs']['little']['seen_share'])
        ok &= check('partial_board_seated', se['ok'], share=100 * se['rows_inside_share'], lo=se.get('hand_from_mm'), hi=se.get('hand_to_mm'),
                    walls=se.get('walls_mm'), tabs_visible=se['tabs_visible'], why=se.get('why'))
    ok &= check('partial_reference', ref_ok, source=src, why=ref.get('why'))
    if w_scan is not None:
        d = w_scan / width_mm - 1.0
        # with no reference the caliper width SET the scale, so comparing them proves nothing
        ok &= check('partial_width', src != 'caliper_width' and abs(d) <= WIDTH_TOL, scan=w_scan, caliper=width_mm, pct=100 * d,
                    tol=100 * WIDTH_TOL, independent=src != 'caliper_width')
    else:
        ok &= check('partial_width', False, scan=None, caliper=width_mm, pct=None, tol=100 * WIDTH_TOL)
    ok &= check('partial_posture', not lm['fingers_spread'], share=100 * lm['fingers_spread_share'])
    if brd is None:
        ok &= check('partial_thumb', thumb_found)
        ok &= check('partial_knuckles', rep['knuckle_method'] == 'grooves', gaps=int(lm['groove_tracks']))
        ok &= check('partial_direction', lm['grooves_distal_share'] >= 0.6 and lm['grooves_proximal_share'] <= 0.3,
                    front=100 * lm['grooves_distal_share'], back=100 * lm['grooves_proximal_share'])
    else:
        # On the board the thumb must lie on the side its markers are made for (a left hand on the right-hand board
        # is refused), the blade places the knuckle line, and the fingers must reach well past the blade.
        import fc_board as BD
        wg = lm.get('web_row_grooves')
        ok &= check('partial_thumb', thumb_found and lm['thumb_side'] == BD.THUMB_SIGN[brd['side']], board=brd['side'],
                    found=None if not thumb_found else ('right' if lm['thumb_side'] < 0 else 'left'))
        ok &= check('partial_knuckles', True, gaps=int(lm['groove_tracks']), method='board',
                    grooves_offset=None if wg is None else float((wg - lm['web_row']) * CELL))
        reach = float((lm['web_row'] - lm['tip_row']) * CELL)
        ok &= check('partial_direction', reach >= 45.0, method='board', reach=reach, need=45.0,
                    front=100 * lm['grooves_distal_share'], back=100 * lm['grooves_proximal_share'])
    cov = rep['band']['spring_face']
    ok &= check('partial_coverage', cov['ok'], share=100 * cov['share'], need=100 * COVER_MIN, gap=cov['largest_gap_mm'], gap_max=GAP_MAX)
    # the caliper thickness is a measurement to agree with, not only a height to lower to
    ths = rep['band']['thickness_solid_mm']
    # on the board the scan sets the thickness, so the caliper must also not be much thinner than the scan (a wrong value)
    # each condition by itself, so that the message says which one failed (R05h)
    th_why = [w for w, bad in (('caliper_low', h_knuckle < THICK_LOW * thickness_mm),
                               ('caliper_high', ref_from_scan and h_knuckle > (1.0 + THICK_HIGH_BOARD) * thickness_mm),
                               ('solid', abs(th_knuckle / thick_ref - 1.0) > THICK_SOLID),
                               ('lowered', rep['band']['lowered_up_to_mm'] > DROP_MAX * thickness_mm)) if bad]
    ok &= check('partial_thickness', not th_why,
                scan=h_knuckle, caliper=thickness_mm, lowered=rep['band']['lowered_up_to_mm'], solid=th_knuckle,
                band_min=ths['min'], band_max=ths['max'], tol=100 * THICK_SOLID,
                ratio=h_knuckle / thickness_mm, ratio_txt=_ratio_txt(h_knuckle / thickness_mm, (THICK_LOW, 1.0 + THICK_HIGH_BOARD)),
                lo=THICK_LOW, hi=(1.0 + THICK_HIGH_BOARD) if ref_from_scan else None, why=th_why,
                drop_max=DROP_MAX * thickness_mm, method='board' if ref_from_scan else None, ref=thick_ref)
    ok &= check('partial_relief', relief <= RELIEF_MAX, relief=relief, limit=RELIEF_MAX)
    if ref_height_mm:
        blk = _block_height(u * scale, v * scale, h * scale, C, float(ref_height_mm)) if C is not None else {'found': False, 'why': 'no_colour'}
        rep['block'] = blk
        if blk['found']:
            ok &= check('partial_block', abs(blk['height_mm'] / float(ref_height_mm) - 1) <= BLOCK_TOL, found=blk['height_mm'],
                        declared=float(ref_height_mm), tol=100 * BLOCK_TOL)
        else:                                               # a declared check that cannot be read is a failed check
            ok &= check('partial_block', False, found=None, declared=float(ref_height_mm), tol=100 * BLOCK_TOL, why=blk.get('why'))
    if cut is not None:
        rep['notes'].append('partial_thumb_web')
    rep['required_checks'] = list(REQUIRED_CHECKS) + (list(BOARD_CHECKS) if brd is not None else [])
    rep['custom_ok'] = bool(ok)
    return rep


def face_cover(shares, fars):
    """Support of the spring face by scan points over the rows of a band.  ``shares``: per row, share of the strip
    within 1.5 mm of a scan point; ``fars``: per row, the farthest a cell of the strip is from one (None = row not
    read).  ok = enough of the strip is measured and no stretch wider than GAP_MAX was filled in."""
    if not shares or any(s is None for s in shares) or any(f is None for f in fars):
        return {'ok': False, 'share': 0.0, 'worst_row_share': 0.0, 'largest_gap_mm': None, 'rows': len(shares or [])}
    out = {'share': float(np.mean(shares)), 'worst_row_share': float(min(shares)), 'largest_gap_mm': float(2.0 * max(fars)),
           'rows': len(shares)}
    out['ok'] = bool(out['share'] >= COVER_MIN and out['largest_gap_mm'] <= GAP_MAX)
    return out


def _block_height(X, Y, Z, C, expected):
    """Top height of a raised, light, non-skin object with a FLAT top parallel to the table (second scale check).
    Every raised light patch of about the declared height is examined.  One that slopes, sags or has a roof-shaped
    top is not a block; two that do qualify are ambiguous (nothing in the scan says which one was measured)."""
    mx, mn = C.max(1), C.min(1)
    sat = (mx - mn) / np.maximum(mx, 1e-6)
    cand = (Z > 0.6 * expected) & (Z < 1.4 * expected) & (sat < 0.25) & (mx > 0.45)
    if cand.sum() < 200:
        return {'found': False, 'why': 'no_candidate'}
    c2 = 2.0
    a0, b0 = float(X[cand].min()), float(Y[cand].min())
    i = ((X[cand] - a0) / c2).astype(int)
    j = ((Y[cand] - b0) / c2).astype(int)
    img = np.zeros((i.max() + 1, j.max() + 1), dtype=bool)
    img[i, j] = True
    lab, n = ndimage.label(ndimage.binary_closing(img, iterations=1))
    if n == 0:
        return {'found': False, 'why': 'no_candidate'}
    sizes = ndimage.sum(img, lab, index=np.arange(1, n + 1))
    order = [int(o) for o in np.argsort(-sizes) if sizes[o] * c2 * c2 >= 150.0]
    if not order:
        return {'found': False, 'why': 'no_candidate'}

    def read(k):
        """Measure the patch with label k.  ``flat`` says whether it is a block."""
        sel = lab[i, j] == k
        xs, ys, z = X[cand][sel], Y[cand][sel], Z[cand][sel]
        z_top = float(np.median(z[z > 0.8 * np.percentile(z, 98)]))
        # the flat top: points within a thin slab around that height.  On a block they cover nearly all of its
        # footprint (the sides project onto the outline) and lie on a level plane; on a ramp they are a stripe.
        slab = np.abs(z - z_top) <= BLOCK_SPREAD * expected + 0.5
        foot = np.zeros(img.shape, dtype=bool)
        foot[i[sel][slab], j[sel][slab]] = True
        flat_share = float(foot.sum() / max(float(sizes[k - 1]), 1.0))
        slope = 1.0
        if slab.sum() >= 50:
            A = np.c_[xs[slab] - xs[slab].mean(), ys[slab] - ys[slab].mean(), np.ones(int(slab.sum()))]
            cf = np.linalg.lstsq(A, z[slab], rcond=None)[0]
            slope = float(np.hypot(cf[0], cf[1]))
            # level everywhere, not only on average: each half of the top by itself, split along its two own axes
            # and its two diagonals (a roof or a dish has opposite slopes that cancel in one plane).  Halves, not
            # quarters: on the one real block measured, the noise of a phone scan tilts a quarter of the top by up
            # to 0.05 mm/mm and a half by up to 0.03.
            pa = np.linalg.svd(A[:, :2], full_matrices=False)[2]
            ta, tb = A[:, :2] @ pa[0], A[:, :2] @ pa[1]
            for t in (ta, tb, ta + tb, ta - tb):
                tm = float(np.median(t))
                for q in (t < tm, t >= tm):
                    if q.sum() >= 20:
                        cq = np.linalg.lstsq(np.c_[A[q, :2], np.ones(int(q.sum()))], z[slab][q], rcond=None)[0]
                        slope = max(slope, float(np.hypot(cq[0], cq[1])))
                    else:
                        slope = 1.0
        # local table around the patch
        cx, cy = float(np.median(xs)), float(np.median(ys))
        r = np.hypot(X - cx, Y - cy)
        rad = math.sqrt(sizes[k - 1] * c2 * c2 / math.pi)
        ring = (r > 1.6 * rad) & (r < 2.4 * rad) & (np.abs(Z) < 0.3 * expected)
        out = {'found': True, 'area_mm2': float(sizes[k - 1] * c2 * c2), 'top_flat_share': flat_share, 'top_slope': slope}
        if ring.sum() <= 30:
            out.update(found=False, why='no_table_around')
            return out
        floor = float(np.median(Z[ring]))
        out.update(height_mm=float(np.median(z[slab]) - floor), floor_mm=floor)
        if flat_share < 0.6 or slope > BLOCK_SLOPE:
            out.update(found=False, why='top_not_flat')
        return out

    reads = [read(o + 1) for o in order]
    good = [q for q in reads if q['found']]
    if len(good) > 1:                                       # two objects with a flat, level top: which one was measured?
        return {'found': False, 'why': 'ambiguous', 'candidates': len(good), 'heights_mm': [q['height_mm'] for q in good]}
    if len(good) == 1:
        return dict(good[0], candidates=len(reads))
    return dict(reads[0], candidates=len(reads))            # none: the largest patch explains why
