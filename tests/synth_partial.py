"""Synthetic partial scan for the tests: the back of a hand resting on a dark table, with a red reference rectangle,
as one coloured height-field mesh in arbitrary file units and an arbitrary orientation (like a phone scan).

Hand frame of the scene (mm): fingers toward -x, wrist toward +x, back of the hand +z.  A right hand has the thumb
at -y; ``left=True`` mirrors the scene.  Nothing here comes from a real person's scan.
"""
import numpy as np
import trimesh

UNITS_PER_MM = 1.0 / 250.0           # so the true scale is 250 mm per file unit
REF_MM = (150.0, 30.0)
WEB_X = -25.0                        # where the grooves between the fingers end (the palm takes over)
TIP_X = -105.0                       # longest finger
PALM_HALF = 42.0
THICK = 28.0                         # the back of the hand at its highest above the table (a resting hand is cupped)
CALIPER_T = 21.0                     # what a caliper reads at the knuckles of this hand: its height there


def _capsule(X, Y, p0, p1, half_w, height):
    """Half-elliptic ridge along the segment p0-p1."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    L2 = float(d @ d)
    t = np.clip(((X - p0[0]) * d[0] + (Y - p0[1]) * d[1]) / L2, 0, 1)
    r = np.hypot(X - (p0[0] + t * d[0]), Y - (p0[1] + t * d[1])) / half_w
    return height * np.sqrt(np.clip(1 - r * r, 0, None))


def height_field(X, Y, spread=False, thumb=True, thumb_pose='open', web_from=-10.0):
    H = np.zeros_like(X)
    gap = 27.0 if spread else 20.0
    half = 10.0 if spread else 12.5
    for k, tip in enumerate((-95.0, TIP_X, -100.0, -85.0)):
        y = (k - 1.5) * gap
        H = np.maximum(H, _capsule(X, Y, (tip + half, y), (WEB_X + 25.0, y * (0.75 if spread else 1.0)), half, 14.0))
    ramp = np.clip((X - WEB_X) / 35.0, 0, 1)                    # the back of the hand rises from the webs
    dome = np.clip(1 - (Y / PALM_HALF) ** 2, 0, None) ** 0.3
    endcap = np.sqrt(np.clip(1 - np.clip((X - 80.0) / 25.0, 0, 1) ** 2, 0, None))
    palm = (14.0 + (THICK - 14.0) * ramp) * dome * endcap * (X >= WEB_X - 1.0)
    H = np.maximum(H, palm)
    if thumb and thumb_pose == 'open':
        H = np.maximum(H, _capsule(X, Y, (45.0, -38.0), (8.0, -78.0), 11.0, 16.0))
    elif thumb and thumb_pose == 'close':                       # thumb near the index: the web between them enters the band
        w = 8.0 * np.clip((X - web_from) / 8.0, 0, 1)           # the web: the hand widens 8 mm on the thumb side, smoothly
        dome2 = np.clip(1 - (Y / np.where(Y < 0, PALM_HALF + w, PALM_HALF)) ** 2, 0, None) ** 0.3
        H = np.maximum(H, (14.0 + (THICK - 14.0) * ramp) * dome2 * endcap * (X >= WEB_X - 1.0))
        H = np.maximum(H, _capsule(X, Y, (45.0, -46.0), (8.0, -76.0), 10.0, 16.0))
    elif thumb and thumb_pose == 'glued':                       # thumb lying against the index, no gap at all
        H = np.maximum(H, _capsule(X, Y, (45.0, -50.0), (-45.0, -50.0), 11.0, 16.0))
    return H


def scene(left=False, spread=False, reference=True, seed=0, rotate=True, thumb=True, thumb_pose='open',
          table_rgb=(28, 28, 32), ref_rgb=(215, 30, 30), second_ref=False, crop_x=None, colour=True, web_from=-10.0,
          holes=(), thin=None, block=None, ramp=False, edit=None):
    """(vertices in file units, faces, per-vertex RGBA uint8 or None).  ``second_ref`` adds a smaller rectangle of the
    same proportions; ``crop_x`` cuts the scan (hand and table) at that x, toward the wrist; ``colour=False`` gives
    a scan without vertex colours.  ``holes``: rectangles (x0, x1, y0, y1) with no scan points; ``thin``: (x0, x1, y0,
    y1, step) keeps one line of points in ``step``; ``block``: height of a light flat block on the table; ``ramp``:
    the same footprint as a slope from 15 to 25 mm; ``edit``: a function (X, Y, Z, colour) -> None that changes the
    heights and colours of the grid in place, in mm of the scene, before the mesh is made."""
    xs = np.arange(-150.0, 150.5 if crop_x is None else float(crop_x), 1.0)
    ys = np.arange(-130.0, 130.5, 1.0)
    X, Y = np.meshgrid(xs, ys, indexing='ij')
    H = height_field(X, Y, spread=spread, thumb=thumb, thumb_pose=thumb_pose, web_from=web_from)
    rng = np.random.default_rng(seed)
    Z = H + rng.normal(0, 0.05, H.shape)
    col = np.tile(np.array(table_rgb, float), X.shape + (1,))
    col[H > 0.8] = (205, 150, 125)
    if reference:
        r = (np.abs(X - 0.0) <= REF_MM[0] / 2) & (np.abs(Y - 100.0) <= REF_MM[1] / 2)
        col[r] = ref_rgb
        Z[r] += 0.6
    if second_ref:                                              # same proportions (5:1), two thirds of the size
        r = (np.abs(X + 60.0) <= REF_MM[0] / 3) & (np.abs(Y + 115.0) <= REF_MM[1] / 3)
        col[r] = ref_rgb
        Z[r] += 0.6
    if block is not None or ramp:
        r = (np.abs(X - 115.0) <= 20.0) & (np.abs(Y + 100.0) <= 15.0)
        Z[r] = (15.0 + 10.0 * (X[r] - 95.0) / 40.0) if ramp else float(block)
        col[r] = (232, 232, 232)
    if edit is not None:
        edit(X, Y, Z, col)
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
    if thin is not None:
        x0, x1, y0, y1, step = thin
        gone |= (V[:, 0] >= x0) & (V[:, 0] <= x1) & (V[:, 1] >= y0) & (V[:, 1] <= y1) & (np.round(V[:, 1]).astype(int) % int(step) != 0)
    if gone.any():
        new = np.cumsum(~gone) - 1
        F = new[F[~gone[F].any(1)]]
        V, col = V[~gone], col[~gone]
    if left:
        V[:, 1] *= -1
        F = F[:, ::-1]
    if rotate:
        q = rng.normal(size=4)
        R = trimesh.transformations.quaternion_matrix(q / np.linalg.norm(q))[:3, :3]
        V = V @ R.T
    V = V * UNITS_PER_MM + rng.normal(size=3)
    rgba = np.c_[col, np.full(len(col), 255)].astype(np.uint8) if colour else None
    return V, F, rgba


def write(path, **kw):
    V, F, rgba = scene(**kw)
    trimesh.Trimesh(V, F, vertex_colors=rgba, process=False).export(str(path))
    return path
