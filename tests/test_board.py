"""The scan board (fc_board) and its use by the partial-scan mode.  Synthetic scenes only."""
import numpy as np
import pytest

pytestmark = pytest.mark.partial          # run in their own CI job (see .github/workflows/ci.yml)

import fc_api as A
import fc_board as BD
import fc_partial as P
import fc_strings as S
import synth_board as SB
import synth_partial as SP

W, T = SB.CALIPER_W, SP.CALIPER_T
OPTS = dict(partial=True, board=True, width_mm=W, thickness_mm=T, side='auto', ring_size=4, hand_seated=True)


def _checks(rep):
    return {c['code']: c for c in rep['checks']}


def _failed(rep):
    return sorted(c['code'] for c in rep['checks'] if not c['ok'])


def _tag_image(tid, px=12, angle=0.0, margin=60):
    """A marker drawn white-on-black on a light background, rotated by ``angle`` degrees."""
    from scipy import ndimage
    bits = np.zeros((8, 8))
    bits[1:7, 1:7] = BD._code_matrix(BD.CODES[tid])
    img = np.full((8 * px + 2 * margin,) * 2, 0.9)
    img[margin:-margin, margin:-margin] = np.kron(bits, np.ones((px, px))) * 0.85 + 0.05
    if angle:
        img = ndimage.rotate(img, angle, reshape=True, order=1, cval=0.9)
    return np.dstack([img] * 3)


def test_the_eight_codes_differ_in_every_rotation_and_mirror():
    least = 36
    for a in range(8):
        for b in range(8):
            for mir in (False, True):
                mb = BD._CODE_M[b][:, ::-1] if mir else BD._CODE_M[b]
                for rot in range(4):
                    if a == b and not mir and rot == 0:
                        continue
                    least = min(least, int((BD._CODE_M[a] != np.rot90(mb, rot)).sum()))
    assert least > 2 * BD.CODE_ERRORS + 1                      # a misread within the tolerance cannot become another marker


@pytest.mark.parametrize('tid,angle', [(0, 0.0), (3, 17.0), (5, 90.0), (7, 211.0)])
def test_a_marker_is_read_at_any_angle_and_a_mirror_image_is_not(tid, angle):
    img = _tag_image(tid, angle=angle)
    got = BD.find_tags(img)
    assert list(got['tags']) == [tid] and not got['mirrored']
    c = got['tags'][tid]['centre']
    assert abs(c[0] - img.shape[1] / 2) < 1.0 and abs(c[1] - img.shape[0] / 2) < 1.0
    flipped = BD.find_tags(img[:, ::-1])
    assert not flipped['tags'] and flipped['mirrored'] == [tid]


def test_top_view_keeps_the_highest_surface():
    V = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [2, 2, 5], [8, 2, 5], [8, 8, 5], [2, 8, 5]], float)
    F = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    col = np.array([[1, 0, 0]] * 4 + [[0, 0, 1]] * 4, float)
    img, hm = BD.top_view(V[:, 0] * 4, V[:, 1] * 4, V[:, 2], F, col, (40, 40))
    assert np.isfinite(hm).mean() > 0.99
    assert abs(hm[20, 20] - 5) < 1e-9 and np.allclose(img[20, 20], (0, 0, 1))   # the raised square hides the floor
    assert abs(hm[2, 2]) < 1e-9 and np.allclose(img[2, 2], (1, 0, 0))


def test_fixtures_of_the_board_are_levelled_and_the_hand_is_not():
    hy = BD.HAND_Y['right']
    pts = np.array([[20.0, hy + 50.0, 8.2],       # tab on the little-finger side
                    [20.0, hy - 50.0, 8.2],       # tab on the thumb side
                    [20.0, hy + 50.0, 22.0],      # a hand lying over that tab stays
                    [-7.0, hy + 2.5, 9.0],        # the blade
                    [20.0, hy - 67.0, 15.0],      # the thumb peg
                    [20.0, hy, 25.0],             # back of the hand
                    [20.0, hy + 39.0, 6.0]])      # side of the hand inside the cradle
    s, t, z, n = BD.hand_points(pts, 'right')
    assert z.tolist() == [0.0, 0.0, 22.0, 0.0, 0.0, 25.0, 6.0]
    assert np.allclose(t, pts[:, 1] - hy) and np.allclose(s, pts[:, 0])
    assert n == {'cradle': 2, 'blade': 1, 'peg': 1}


@pytest.fixture(scope='module')
def right_board(tmp_path_factory):
    return SB.write(tmp_path_factory.mktemp('board') / 'right.ply')


def test_board_gives_scale_side_and_band(right_board, tmp_path):
    rep = P.build_partial(right_board, tmp_path / 'solid.stl', W, T, board=True)
    assert rep['scale_source'] == 'board' and rep['knuckle_method'] == 'board'
    assert abs(rep['mm_per_unit'] * SB.UNITS_PER_MM - 1) < 0.003              # true scale within 0.3 %
    assert rep['side_from_board'] == 'right' and rep['side_from_thumb'] == 'right'
    assert abs(rep['knuckle_point'][0] - (BD.KNUCKLE_X - BD.WEB_X)) <= 1.0     # the line is where the cradle starts
    assert abs(rep['web_s']) <= 1.0
    assert abs(rep['width_scan_mm'] - W) < 4.0
    ck = _checks(rep)
    assert set(P.REQUIRED_CHECKS) | set(P.BOARD_CHECKS) <= set(ck) and set(rep['required_checks']) == set(P.REQUIRED_CHECKS) | set(P.BOARD_CHECKS)
    assert _failed(rep) == [] and rep['custom_ok']
    b = rep['board']['checks']
    assert abs(b['bar']['length_mm'] - 100.0) < 0.5 and abs(b['bar']['width_mm'] - 30.0) < 0.5
    assert abs(b['plate']['step_mm'] - BD.PLATE_T) < 0.2 and b['plate']['seen']
    assert all(abs(q['height_mm'] - BD.TAB_H) < 0.2 for q in b['tabs']['tabs'].values())
    assert max(b['markers']['centre_dev_mm']) < 0.3
    assert rep['board']['levelled_points']['cradle'] > 500


def test_a_textured_obj_is_read_like_the_coloured_mesh_and_needs_its_texture(tmp_path):
    f = SB.write_textured(tmp_path / 'scan.obj', seed=4)
    rep = P.build_partial(f, tmp_path / 'solid.stl', W, T, board=True)
    assert rep['custom_ok'], _failed(rep)
    assert abs(rep['mm_per_unit'] * SB.UNITS_PER_MM - 1) < 0.003
    for img in tmp_path.glob('*.png'):
        img.unlink()
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(f, tmp_path / 'solid2.stl', W, T, board=True)
    assert e.value.code == 'partial_board_no_colour'


@pytest.mark.parametrize('kw,code', [
    (dict(cover_tag=2), 'partial_board_markers_missing'),
    (dict(mirror=True), 'partial_board_mirrored'),
    (dict(colour=False), 'partial_board_no_colour'),
    (dict(no_hand=True), 'partial_no_hand'),
])
def test_a_board_that_cannot_be_read_is_refused_with_its_reason(tmp_path, kw, code):
    f = SB.write(tmp_path / 's.ply', seed=5, **kw)
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(f, tmp_path / 'solid.stl', W, T, board=True)
    assert e.value.code == code


@pytest.mark.parametrize('kw,failed', [
    (dict(hand_dy=6.0), ['partial_board_seated', 'partial_width']),              # the hand over a wall of the cradle
    (dict(bar_mm=(96.0, 30.0)), ['partial_board_bar', 'partial_reference']),      # the bar does not agree with the markers
    (dict(plate_t=5.0), ['partial_board_plate']),                                # heights of the scan are off
    (dict(tab_h=10.5), ['partial_board_tabs']),
    # a left hand on the right-hand board: its thumb is on the wrong side, where it also lies over the bar
    (dict(hand='left'), ['partial_board_bar', 'partial_reference', 'partial_thumb']),
    # fingers spread: the posture check blocks it.  (Before R05 the thickness check failed too, because the solid was
    # compared with the caliper; on the board the scan height at the knuckles is now the reference.)
    (dict(spread=True), ['partial_posture']),
])
def test_each_board_check_blocks_for_its_own_reason(tmp_path, kw, failed):
    f = SB.write(tmp_path / 's.ply', seed=6, **kw)
    rep = P.build_partial(f, tmp_path / 'solid.stl', W, T, board=True)
    assert _failed(rep) == failed and not rep['custom_ok']


def test_a_hidden_tab_is_told_apart_from_a_tab_of_the_wrong_height(tmp_path):
    over = P.build_partial(SB.write(tmp_path / 'a.ply', hand_dy=14.0), tmp_path / 'a.stl', W, T, board=True)
    tall = P.build_partial(SB.write(tmp_path / 'b.ply', tab_h=10.5), tmp_path / 'b.stl', W, T, board=True)
    a, b = _checks(over)['partial_board_tabs'], _checks(tall)['partial_board_tabs']
    assert not a['ok'] and not a['visible'] and a['seen_little'] < 100 * BD.TAB_VISIBLE
    assert not _checks(over)['partial_board_seated']['ok']
    assert not b['ok'] and b['visible'] and abs(b['thumb'] - 10.5) < 0.3


def test_a_scan_cropped_at_the_plate_says_that_the_plate_was_not_compared(tmp_path):
    rep = P.build_partial(SB.write(tmp_path / 's.ply', table_margin=0.0), tmp_path / 's.stl', W, T, board=True)
    pl = _checks(rep)['partial_board_plate']
    assert pl['ok'] and pl['seen'] is False and pl['step'] is None
    assert rep['custom_ok'], _failed(rep)


def test_points_lying_on_the_plate_do_not_measure_the_back_of_the_hand(tmp_path):
    hy = BD.HAND_Y['right']
    whole = P.build_partial(SB.write(tmp_path / 'a.ply'), tmp_path / 'a.stl', W, T, board=True)
    sunk = P.build_partial(SB.write(tmp_path / 'b.ply', sunk=[(12.0, 20.0, hy - 8.0, hy + 8.0)]), tmp_path / 'b.stl', W, T, board=True)
    assert _checks(whole)['partial_coverage']['ok'] and _checks(whole)['partial_coverage']['gap'] <= 1.5
    c = _checks(sunk)['partial_coverage']
    assert not c['ok'] and c['gap'] > P.GAP_MAX and not sunk['custom_ok']
    assert _failed(sunk) == ['partial_coverage', 'partial_relief'] and sunk['band']['relief_mm'] > P.RELIEF_MAX


@pytest.mark.parametrize('side', ['right', 'left'])
def test_board_scan_goes_through_to_the_cuff_of_that_hand(tmp_path, repo, side):
    f = SB.write(tmp_path / 's.ply', side=side, seed=7)
    work = tmp_path / 'w'
    p = A.prepare(str(f), str(work), dict(OPTS))
    assert p['status'] in ('ok', 'needs_input'), p['messages']
    codes = [m['code'] for m in p['messages']]
    assert 'partial_mode_board' in codes and 'partial_board_seated_ok' in codes and 'partial_knuckles_board' in codes
    assert 'partial_reference_ok' not in codes and 'partial_reference_bad' not in codes
    a = A.analyze(str(work), {})
    assert a['status'] == 'custom_ready', [m['text'] for m in a['messages'] if m['level'] != 'info']
    b = A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'cuff_ready', b['messages']
    assert ('W82.0_%s' % side[0].upper()) in b['files']['3mf']


def test_board_scan_with_the_hand_out_of_the_cradle_releases_no_file(tmp_path, repo):
    f = SB.write(tmp_path / 's.ply', hand_dy=6.0, seed=8)
    work = tmp_path / 'w'
    p = A.prepare(str(f), str(work), dict(OPTS))
    assert 'partial_board_seated_bad' in [m['code'] for m in p['messages']]
    a = A.analyze(str(work), {})
    assert a['status'] == 'standard_only' and a['scale_confirmed'] is False
    b = A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] != 'cuff_ready' and not b.get('files')
    assert 'partial_custom_blocked' in [m['code'] for m in b['messages']]


def test_release_needs_every_required_check_present_once_and_passed(right_board, tmp_path):
    rep = P.build_partial(right_board, tmp_path / 'solid.stl', W, T, board=True)
    pt = A._clean(dict(rep))
    assert not A._partial_released(pt)                  # R05h: without the user's confirmation of the hand position
    pt = dict(pt, checks=pt['checks'] + [{'code': A.BOARD_CONFIRM, 'ok': True}])     # as prepare() adds it
    assert A._partial_released(pt)
    for code in list(P.REQUIRED_CHECKS) + list(P.BOARD_CHECKS) + [A.BOARD_CONFIRM]:
        flipped = dict(pt, checks=[dict(c, ok=False) if c['code'] == code else c for c in pt['checks']])
        assert not A._partial_released(flipped), code                        # custom_ok alone does not release
        dropped = dict(pt, checks=[c for c in pt['checks'] if c['code'] != code])
        assert not A._partial_released(dropped), code
        twice = dict(pt, checks=pt['checks'] + [dict(c) for c in pt['checks'] if c['code'] == code])
        assert not A._partial_released(twice), code
    assert not A._partial_released(dict(pt, version=P.PREP_VERSION - 1))
    assert not A._partial_released(dict(pt, custom_ok=False))


def test_every_board_message_exists_in_both_languages():
    keys = [k for k in S.STRINGS if k.startswith('partial_board_') or k.endswith('_board') or '_board_' in k]
    assert len(keys) >= 24
    for k in keys:
        assert S.STRINGS[k].get('en') and S.STRINGS[k].get('pt'), k
    for c in P.BOARD_CHECKS:
        assert c + '_ok' in S.STRINGS and c + '_bad' in S.STRINGS, c
    for why in ('no_colour', 'markers_missing', 'mirrored', 'plate_not_seen'):
        assert 'partial_board_' + why in S.STRINGS
