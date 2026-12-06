"""R05 (05/12/2026): on the scan board only the spring follows the back of the hand (Pedro's rule), the frame and the
shell stay as in the standard size, the spring sits 0.8 mm above the open hand, and the thickness reference is the
height of the back of the hand at the knuckles on the board, not the caliper.  Synthetic board scenes only."""
import json
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.partial          # run in their own CI job (see .github/workflows/ci.yml)

import fc_api as A
import fc_core as C
import nucleo_r08a as N
import synth_board as SB
import synth_partial as SP

W, T = SB.CALIPER_W, SP.CALIPER_T


def _run(tmp_path, repo, name, thickness=T, side='right', seed=7, build=True):
    f = SB.write(tmp_path / (name + '.ply'), side=side, seed=seed)
    work = tmp_path / name
    A.prepare(str(f), str(work), dict(partial=True, board=True, width_mm=W, thickness_mm=thickness, side='auto', ring_size=4, hand_seated=True))
    a = A.analyze(str(work), {})
    b = A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados')) if build else None
    dj = sorted(Path(work).glob('analysis_*/dorso_hand.json'))[-1]
    return a, b, json.loads(dj.read_text(encoding='utf-8')), work


@pytest.fixture(scope='module')
def board_run(tmp_path_factory, repo):
    t = tmp_path_factory.mktemp('r05')
    return _run(t, repo, 'r')


def test_board_cuff_moves_only_the_spring(board_run, repo):
    a, b, dj, _ = board_run
    assert a['status'] == 'custom_ready' and b['status'] == 'cuff_ready'
    assert dj['so_mola'] is True and dj['limite_mm'] == C.SPRING_ONLY_LIMIT
    N.carregar_base(str(repo / 'web' / 'dados' / 'contornos_base.json'))
    std, own = N.contours(), N.contornos_com_dorso(dj)
    assert np.allclose(own['outer'], std['outer'])                       # the shell is the standard one
    from shapely.geometry import LinearRing, Point
    sk0 = LinearRing(std['skin'])
    far = [j for j, p in enumerate(std['slot']) if sk0.distance(Point(p)) >= N.SO_MOLA_COSTAS]
    assert far and np.allclose(own['slot'][far], std['slot'][far])        # the frame side of the slit does not move
    low = np.array(dj['abaixamento']); X = np.array(dj['X_W'])
    assert low.max() <= C.SPRING_ONLY_LIMIT + 1e-6
    assert np.all(low[np.abs(X) >= C.SPRING_ONLY_TAPER[1]] <= 1e-6)        # the spring is free near the side walls


def test_spring_rests_above_the_open_hand(board_run):
    _, _, dj, _ = board_run
    X = np.array(dj['X_W']); g = np.array(dj['folga_antes'], float); low = np.array(dj['abaixamento'])
    ok = ~np.isnan(g) & (np.abs(X) <= C.SPRING_ONLY_TAPER[0])
    rest = g[ok] - low[ok]
    assert rest.min() >= C.SPRING_ONLY_CLEAR - 0.05                       # never pressed into the open hand


def test_slit_lock_allows_the_travel_the_spring_gained(board_run):
    _, b, _, _ = board_run
    g07 = [c for c in b['locks']['checks'] if c.get('code') == 'G07' or 'slit' in str(c.get('name', '')).lower()]
    assert g07 and all(c['ok'] for c in g07)


def test_on_the_board_the_caliper_does_not_set_the_lowering(tmp_path, repo):
    _, _, dj1, w1 = _run(tmp_path, repo, 'c1', thickness=T, build=False)
    _, _, dj2, w2 = _run(tmp_path, repo, 'c2', thickness=T * 0.93, build=False)
    l1, l2 = np.array(dj1['abaixamento']), np.array(dj2['abaixamento'])
    assert np.abs(l1 - l2).max() < 0.15                                    # same hand on the board, same spring
    st = json.loads((Path(w1) / 'fc_state.json').read_text(encoding='utf-8'))
    s = json.dumps(st)
    assert 'scan_on_board' in s


def test_on_the_board_a_caliper_far_thinner_than_the_scan_blocks(tmp_path, repo):
    a, _, _, _ = _run(tmp_path, repo, 'thin', thickness=T * 0.70, build=False)
    assert a['status'] != 'custom_ready'                                   # a wrong caliper value is still caught
