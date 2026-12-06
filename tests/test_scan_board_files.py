"""The published scan board (cad/scan_board) is what the reader expects: closed solids of the declared size, the inlay
flush with the top, and - drawn as a phone scan would see it from above - the four markers of the right side, the bar,
the plate and the side tabs of the cradle read by fc_board.  Board only, no hand (the hand checks are not asked)."""
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.partial          # run in their own CI job (see .github/workflows/ci.yml)
import trimesh

import fc_board as BD

D = Path(__file__).resolve().parents[1] / 'cad' / 'scan_board'


def _load(side):
    return trimesh.load(D / f'scan_board_{side}_base.stl'), trimesh.load(D / f'scan_board_{side}_inlay.stl')


@pytest.mark.parametrize('side', ['right', 'left'])
def test_board_files_have_the_declared_size(side):
    base, inl = _load(side)
    assert np.allclose(np.ptp(base.bounds, 0), [236.0, 200.0, 13.0], atol=0.01)
    assert base.volume > 0 and inl.volume > 0
    assert inl.bounds[0][2] == pytest.approx(2.4, abs=0.01) and inl.bounds[1][2] == pytest.approx(3.0, abs=0.01)
    peg = trimesh.load(D / 'scan_board_thumb_peg.stl')
    assert peg.is_watertight


def _as_scan(side, cell=0.5):
    """Top surface of the board sampled on a 0.5 mm grid, like a dense phone scan: white base, black inlay, grey table
    3 mm below the top of the plate."""
    base, inl = _load(side)
    m = trimesh.util.concatenate([base, inl])
    nb = len(base.faces)
    (x0, y0), (x1, y1) = m.bounds[0][:2] - 5, m.bounds[1][:2] + 5
    X, Y = np.meshgrid(np.arange(x0, x1, cell), np.arange(y0, y1, cell))
    O = np.c_[X.ravel(), Y.ravel(), np.full(X.size, 50.0)]
    loc, ri, ti = m.ray.intersects_location(O, np.tile([0, 0, -1.0], (X.size, 1)), multiple_hits=False)
    Z = np.full(X.size, -3.0)
    C = np.full((X.size, 3), 0.45)
    Z[ri] = loc[:, 2] - 3.0
    C[ri] = np.where((ti >= nb)[:, None], 0.08, 0.92)
    idx = np.arange(X.size).reshape(X.shape)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    return X.ravel(), Y.ravel(), Z, np.r_[np.c_[a, b, d], np.c_[a, d, c]], C


@pytest.mark.parametrize('side', ['right', 'left'])
def test_the_reader_reads_the_published_board(side):
    u, v, h, F, C = _as_scan(side)
    r = BD.read_board(u, v, h, F, colour=C)
    ch = r['checks']
    assert r['side'] == side and r['mm_per_unit'] == pytest.approx(1.0, abs=0.002)
    assert ch['markers']['ok'] and ch['bar']['ok'] and ch['plate']['ok'] and ch['tabs']['ok']
    assert ch['bar']['edges_not_scanned'] == 0
