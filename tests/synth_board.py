"""Synthetic scan of a hand on the scan board, for the tests: one coloured height-field mesh in arbitrary file units
and orientation (like a phone scan).  The board is drawn from the constants of fc_board, so a change there shows here.

Board frame (mm): fingers toward -x, wrist toward +x, z up, z = 0 on the top of the plate.  Nothing here comes from a
real person's scan.
"""
import numpy as np
import trimesh

import fc_board as BD
import synth_partial as SP

UNITS_PER_MM = 1.0 / 280.0           # so the true scale is 280 mm per file unit
HAND_SQUEEZE = 0.93                  # the synthetic hand of synth_partial is 84 mm wide; the cradle takes 82
CALIPER_W = 2 * SP.PALM_HALF * HAND_SQUEEZE
WHITE, BLACK, SKIN, TABLE = (236, 236, 232), (22, 22, 24), (205, 150, 125), (120, 122, 126)


def _tag_black(X, Y, tid, cx, cy):
    """Cells of the marker ``tid`` that are black, for the grid points X, Y (the marker is drawn upright)."""
    bits = np.zeros((8, 8), dtype=bool)                               # True = white
    bits[1:7, 1:7] = BD._code_matrix(BD.CODES[tid]).astype(bool)
    c = BD.TAG_SIDE / BD.TAG_CELLS
    col = np.floor((X - (cx - BD.TAG_SIDE / 2)) / c).astype(int)
    row = np.floor(((cy + BD.TAG_SIDE / 2) - Y) / c).astype(int)
    inside = (col >= 0) & (col < 8) & (row >= 0) & (row < 8)
    out = np.zeros(X.shape, dtype=bool)
    out[inside] = ~bits[row[inside], col[inside]]
    return out


def scene(side='right', hand=None, seed=0, rotate=True, colour=True, hand_dy=0.0, hand_dx=0.0, spread=False,
          bar_mm=(100.0, 30.0), board_scale=1.0, plate_t=BD.PLATE_T, tab_h=BD.TAB_H, cover_tag=None, mirror=False,
          table_margin=40.0, no_hand=False, peg=True, noise=0.05, step=1.0, holes=(), sunk=(), grid=False, edit=None):
    """(vertices in file units, faces, per-vertex RGBA uint8 or None).

    ``hand``: 'right' | 'left' (default: the hand the board is made for); ``hand_dy`` / ``hand_dx``: the hand moved
    across (toward the little finger for +, on a right hand) / along; ``bar_mm``: the bar as printed; ``board_scale``:
    the whole print scaled (markers, bar, plate); ``plate_t`` / ``tab_h``: as printed; ``cover_tag``: id of a marker
    hidden under a sheet of paper; ``mirror``: the exported scan is a mirror image; ``table_margin``: table in view
    around the plate (0 = scan cropped at the plate); ``holes``: rectangles (x0, x1, y0, y1) with no scan points;
    ``sunk``: rectangles whose points lie on the plate, in its colour, although the hand is over them (points that
    do not measure the back of the hand); ``grid``: also return the colour grid and its shape (for a textured file)."""
    hand = hand or side
    hy, sg = BD.HAND_Y[side], BD.THUMB_SIGN[side]
    py0, py1 = BD.PLATE_Y[side]
    k = float(board_scale)
    xs = np.arange(BD.PLATE_X[0] * k - table_margin, max(BD.PLATE_X[1] * k + table_margin, 150.0) + step / 2, step)
    ys = np.arange(py0 * k - table_margin, py1 * k + table_margin + step / 2, step)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    rng = np.random.default_rng(seed)
    on_plate = (X >= BD.PLATE_X[0] * k) & (X <= BD.PLATE_X[1] * k) & (Y >= py0 * k) & (Y <= py1 * k)
    Z = np.where(on_plate, 0.0, -float(plate_t))
    col = np.tile(np.array(TABLE, float), X.shape + (1,))
    col[on_plate] = WHITE
    Xb, Yb = X / k, Y / k                                             # board coordinates of the printed features
    for tid, (cx, cy) in BD.TAG_CENTRES[side].items():
        col[_tag_black(Xb, Yb, tid, cx, cy) & on_plate] = BLACK
    bx0, bx1, by0, by1 = BD.BAR[side]
    bxc, byc = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
    # colours are interpolated between grid points, so the bar is drawn by coverage: its edge shows at half contrast
    cov = (np.clip((bar_mm[0] / 2 - np.abs(Xb - bxc)) * k / step + 0.5, 0, 1)
           * np.clip((bar_mm[1] / 2 - np.abs(Yb - byc)) * k / step + 0.5, 0, 1))[..., None]
    col = np.where(on_plate[..., None], col * (1 - cov) + np.array(BLACK, float) * cov, col)
    # cradle: two walls with a flat tab on top, from the walls outward
    T = Yb - hy
    wall = (Xb >= BD.BAND_X[0]) & (Xb <= BD.BAND_X[1]) & (np.abs(T) >= BD.APERTURE_HALF) & (np.abs(T) <= 55.0)
    Z[wall] = float(tab_h)
    if peg:
        for (px_, d) in BD.PEGS[:1]:
            Z[np.hypot(Xb - px_, T - sg * d) <= 5.0] = 16.0
    if not no_hand:
        # the hand of synth_partial, its webs moved to the blade (x = 0), squeezed to fit the cradle, on the centre line
        flip = 1.0 if hand == 'right' else -1.0
        Hh = SP.height_field(X - hand_dx + SP.WEB_X, flip * (Y - hy - hand_dy) / HAND_SQUEEZE, spread=spread)
        is_hand = Hh > np.maximum(Z, 0.8)
        Z = np.where(is_hand, Hh, Z)
        col[is_hand] = SKIN
    for (x0_, x1_, y0_, y1_) in sunk:
        r = (X >= x0_) & (X <= x1_) & (Y >= y0_) & (Y <= y1_)
        Z[r] = 0.0
        col[r] = WHITE
    if cover_tag is not None:
        cx, cy = BD.TAG_CENTRES[side][cover_tag]
        col[(np.abs(Xb - cx) <= 22.0) & (np.abs(Yb - cy) <= 22.0)] = WHITE
    if edit is not None:                 # a function (X, Y, Z, colour) -> None changing the grid in place (scene mm)
        edit(X, Y, Z, col)
    Z = Z + rng.normal(0, noise, Z.shape)
    col = np.clip(col + rng.normal(0, 4, col.shape), 0, 255)
    n0, n1 = X.shape
    idx = np.arange(n0 * n1).reshape(n0, n1)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
    F = np.vstack([np.c_[a, b, c], np.c_[a, c, d]])
    V = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
    col = col.reshape(-1, 3)
    gone = np.zeros(len(V), dtype=bool)
    for (x0, x1, y0, y1) in holes:
        gone |= (V[:, 0] >= x0) & (V[:, 0] <= x1) & (V[:, 1] >= y0) & (V[:, 1] <= y1)
    if gone.any():
        new = np.cumsum(~gone) - 1
        F = new[F[~gone[F].any(1)]]
        V, col = V[~gone], col[~gone]
    if mirror:
        V[:, 1] *= -1
        F = F[:, ::-1]
    if rotate:
        q = rng.normal(size=4)
        R = trimesh.transformations.quaternion_matrix(q / np.linalg.norm(q))[:3, :3]
        V = V @ R.T
    V = V * UNITS_PER_MM + rng.normal(size=3)
    rgba = np.c_[col, np.full(len(col), 255)].astype(np.uint8) if colour else None
    if grid:
        assert not gone.any()
        return V, F, rgba, (n0, n1)
    return V, F, rgba


def write(path, **kw):
    V, F, rgba = scene(**kw)
    trimesh.Trimesh(V, F, vertex_colors=rgba, process=False).export(str(path))
    return path


def write_textured(path, **kw):
    """The same scene as a textured OBJ (material library and texture image beside it), as a phone app exports."""
    from PIL import Image
    V, F, rgba, (n0, n1) = scene(grid=True, **kw)
    img = Image.fromarray(np.ascontiguousarray(rgba[:, :3].reshape(n0, n1, 3).transpose(1, 0, 2)[::-1]))    # rows = y, top first
    ii, jj = np.divmod(np.arange(n0 * n1), n1)
    uv = np.c_[ii / (n0 - 1), jj / (n1 - 1)]
    mat = trimesh.visual.material.SimpleMaterial(image=img)
    m = trimesh.Trimesh(V, F, visual=trimesh.visual.TextureVisuals(uv=uv, image=img, material=mat), process=False)
    m.export(str(path))
    return path
