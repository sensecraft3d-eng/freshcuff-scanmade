"""Partial scans (back of the hand on a table): fc_partial and its use by fc_api.  Synthetic scenes only."""
import json

import numpy as np
import pytest

pytestmark = pytest.mark.partial          # run in their own CI job (see .github/workflows/ci.yml)
import trimesh
from scipy import ndimage

import fc_api as A
import fc_mesh as M
import fc_partial as P
import synth_partial as SP

OPTS = dict(partial=True, width_mm=80.0, thickness_mm=SP.CALIPER_T, ref_mm=list(SP.REF_MM), side='auto')


def _checks(rep):
    return {c['code']: c['ok'] for c in rep['checks']}


def test_column_solid_is_closed_and_outward():
    yy, xx = np.mgrid[0:60, 0:80]
    mask = ((xx - 40) / 30.0) ** 2 + ((yy - 30) / 20.0) ** 2 < 1
    mask[25:35, 60:] = False                                   # a notch
    mask = ndimage.binary_opening(mask)
    H = np.where(mask, 12.0 + 0.1 * xx, 0.0)
    B = np.where(mask, 1.0, 0.0)
    V, F = P._solid(H, B, mask, 0.5, -20.0, -15.0)
    bnd, nonman = M.edge_stats(F, len(V))[:2]
    assert len(bnd) == 0 and nonman == 0
    m = trimesh.Trimesh(V, F, process=False)
    assert m.volume > 0                                        # faces point outward
    assert abs(m.volume - float(((H - B) * mask).sum()) * 0.25) / m.volume < 0.05


@pytest.fixture(scope='module')
def right_scene(tmp_path_factory):
    return SP.write(tmp_path_factory.mktemp('partial') / 'right.ply')


def test_reference_scale_and_landmarks(right_scene, tmp_path):
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['reference']['found'] and rep['scale_source'] == 'reference'
    assert abs(rep['mm_per_unit'] * SP.UNITS_PER_MM - 1) < 0.015          # true scale within 1.5 %
    assert rep['knuckle_method'] == 'grooves'
    assert abs(rep['web_s'] - (SP.WEB_X - SP.TIP_X - 60.0)) < 6.0          # hand frame: origin 60 mm behind the fingertips
    assert abs(rep['width_scan_mm'] - 80.0) < 4.0
    assert not rep['fingers_spread'] and rep['thumb_side_y'] == -1
    assert rep['custom_ok'], rep['checks']
    V, F, _ = M.load_scan(tmp_path / 'solid.stl', 1.0)
    bnd, nonman = M.edge_stats(F, len(V))[:2]
    assert len(bnd) == 0 and nonman == 0
    assert V[:, 2].max() <= SP.CALIPER_T + 1.0                                 # palm lowered to the caliper thickness


@pytest.mark.parametrize('left', [False, True])
def test_side_is_read_from_the_partial_scan(tmp_path, left):
    f = SP.write(tmp_path / 's.ply', left=left, seed=3)
    p = A.prepare(str(f), str(tmp_path / 'w'), dict(OPTS))
    assert p['status'] in ('ok', 'needs_input'), p['messages']
    assert p['landmarks']['side'] == ('left' if left else 'right')
    assert p['scan']['watertight']
    codes = [m['code'] for m in p['messages']]
    assert 'partial_mode_reference' in codes and 'partial_width_ok' in codes
    assert 'manual_orientation' not in codes
    A.release()


def test_wrong_width_blocks_the_custom_cuff(right_scene, tmp_path):
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 68.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert _checks(rep)['partial_width'] is False and not rep['custom_ok']


def test_no_reference_blocks_the_custom_cuff(tmp_path):
    f = SP.write(tmp_path / 'noref.ply', reference=False)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert not rep['reference']['found'] and rep['scale_source'] == 'caliper_width'
    assert abs(rep['mm_per_unit'] * SP.UNITS_PER_MM - 1) < 0.08            # the caliper width still sets a usable scale
    assert _checks(rep)['partial_reference'] is False and not rep['custom_ok']


def test_spread_fingers_are_refused_for_custom(tmp_path):
    f = SP.write(tmp_path / 'spread.ply', spread=True)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['fingers_spread'] and _checks(rep)['partial_posture'] is False and not rep['custom_ok']


def test_typed_scale_does_not_confirm_itself(tmp_path):
    f = SP.write(tmp_path / 'noref.ply', reference=False)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, mm_per_unit=1.0 / SP.UNITS_PER_MM)
    assert rep['scale_source'] == 'given' and abs(rep['width_scan_mm'] - 80.0) < 4.0      # the geometry is fine...
    assert _checks(rep)['partial_reference'] is False and not rep['custom_ok']            # ...but nothing confirmed it


def test_typed_scale_must_agree_with_the_reference(right_scene, tmp_path):
    good = P.build_partial(right_scene, tmp_path / 'a.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, mm_per_unit=1.0 / SP.UNITS_PER_MM)
    assert _checks(good)['partial_reference'] is True
    bad = P.build_partial(right_scene, tmp_path / 'b.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, mm_per_unit=1.12 / SP.UNITS_PER_MM)
    assert _checks(bad)['partial_reference'] is False and not bad['custom_ok']


def test_declared_block_that_cannot_be_read_fails(right_scene, tmp_path):
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, ref_height_mm=22.0)
    assert _checks(rep)['partial_block'] is False and not rep['custom_ok']               # the scene has no block


@pytest.mark.parametrize('kw', [dict(ref_mm=(150.0, -30.0)), dict(ref_mm=(150.0,)), dict(ref_height_mm=0.0), dict(mm_per_unit=float('nan'))])
def test_bad_numbers_are_refused(right_scene, tmp_path, kw):
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, **kw)
    assert e.value.code == 'partial_input_range'


def test_refused_prepare_withdraws_an_earlier_release(right_scene, tmp_path, repo):
    import json
    w = tmp_path / 'w'
    assert A.prepare(str(right_scene), str(w), dict(OPTS))['status'] in ('ok', 'needs_input')
    st = json.loads((w / 'fc_state.json').read_text(encoding='utf8'))
    st['analysis'] = {'dir': 'analysis_01', 'scale_confirmed': True, 'partial': True, 'lang': 'en'}   # as if a cuff had been released
    (w / 'fc_state.json').write_text(json.dumps(st), encoding='utf8')
    p = A.prepare(str(right_scene), str(w), dict(partial=True))                                   # refused: no measures
    assert p['status'] == 'refused'
    assert 'analysis' not in json.loads((w / 'fc_state.json').read_text(encoding='utf8'))
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'stopped' and b['messages'][-1]['code'] == 'build_no_analysis' and not b['files']
    A.release()


def test_partial_needs_the_caliper_measures(right_scene, tmp_path):
    p = A.prepare(str(right_scene), str(tmp_path / 'w'), dict(partial=True))
    assert p['status'] == 'refused'
    assert [m['code'] for m in p['messages']] == ['partial_needs_measures', 'partial_fallback_standard']


def test_scan_without_a_table_is_refused(tmp_path, synth):
    f = tmp_path / 'full.stl'
    trimesh.Trimesh(synth[0], synth[1], process=False).export(str(f))
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(f, tmp_path / 'solid.stl', 80.0, 28.0)
    assert e.value.code == 'partial_no_table'


def test_blocked_partial_never_reaches_build(right_scene, tmp_path, repo):
    w = tmp_path / 'w'
    o = dict(OPTS)
    o['width_mm'] = 76.0                                                   # 6 % from the scan: the width check blocks
    o['ring_size'] = 4                                                     # (the size is given and plausible: not the reason)
    p = A.prepare(str(right_scene), str(w), o)
    assert p['status'] in ('ok', 'needs_input')
    an = A.analyze(str(w), {})
    assert an['status'] == 'standard_only' and not an['scale_confirmed']
    codes = [m['code'] for m in an['messages']]
    assert 'partial_width_bad' in codes and 'partial_custom_blocked' in codes and 'partial_ring_width' not in codes
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'needs_input' and [m['code'] for m in b['messages']] == ['partial_custom_blocked'] and not b['files']
    A.release()


# ------------------------------------------------------------------------------------------------ the solid
def _top_areas(V, F):
    """Signed xy areas of the triangles of the top sheet (the first half of the vertices)."""
    half = len(V) // 2
    T = F[(F < half).all(1)]
    p, q, r = V[T[:, 0], :2], V[T[:, 1], :2], V[T[:, 2], :2]
    return 0.5 * ((q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0]))


def test_smoothing_never_folds_a_triangle():
    # the staircase 1110 / 0011 / 0001: plain outline smoothing turns one of its triangles over
    mask = np.array([[1, 1, 1, 0], [0, 0, 1, 1], [0, 0, 0, 1]], dtype=bool)
    H, B = np.where(mask, 10.0, 0.0), np.zeros(mask.shape)
    V, F = P._solid(H, B, mask, 1.0, 0.0, 0.0)
    assert (_top_areas(V, F) >= 0.25 * 0.5 - 1e-9).all()               # none folded, none squashed
    chk = P.check_solid(V, F)
    assert chk['ok'], chk
    big = np.kron(mask, np.ones((6, 6), dtype=bool))                    # the same shape at a finer grid
    V, F = P._solid(np.where(big, 10.0, 0.0), np.zeros(big.shape), big, 0.5, 0.0, 0.0)
    assert (_top_areas(V, F) > 0).all() and P.check_solid(V, F)['ok']


def test_cells_touching_by_a_corner_are_not_meshed_together():
    mask = np.zeros((12, 12), dtype=bool)
    mask[1:6, 1:6] = True
    mask[6:10, 6:10] = True                                             # touches the first block by one corner only
    bad = P.check_solid(*P._solid(np.where(mask, 8.0, 0.0), np.zeros(mask.shape), mask, 1.0, 0.0, 0.0, smooth=0))
    assert not bad['ok'] and bad['edges_used_twice_same_way'] > 0       # four walls on one vertical edge
    clean = P._manifold_mask(mask)
    assert clean.sum() == 25 and clean[1:6, 1:6].all()                  # the larger block alone
    assert P.check_solid(*P._solid(np.where(clean, 8.0, 0.0), np.zeros(mask.shape), clean, 1.0, 0.0, 0.0))['ok']
    ring = np.ones((9, 9), dtype=bool)                                  # corner contact inside one connected piece
    ring[3:6, 3:6] = False
    ring[2, 2] = False
    ring[3, 3] = True
    clean = P._manifold_mask(ring)
    assert P.check_solid(*P._solid(np.where(clean, 8.0, 0.0), np.zeros(ring.shape), clean, 1.0, 0.0, 0.0))['ok']


def test_check_solid_sees_holes_flips_and_thin_walls():
    yy, xx = np.mgrid[0:20, 0:30]
    mask = np.ones((20, 30), dtype=bool)
    V, F = P._solid(np.full(mask.shape, 9.0), np.full(mask.shape, 1.0), mask, 1.0, 0.0, 0.0)
    assert P.check_solid(V, F)['ok']
    assert P.check_solid(V, F[1:])['edges_without_partner'] > 0 and not P.check_solid(V, F[1:])['ok']
    G = F.copy()
    G[0] = G[0][::-1]
    assert P.check_solid(V, G)['edges_used_twice_same_way'] > 0 and not P.check_solid(V, G)['ok']
    thin = P.check_solid(*P._solid(np.full(mask.shape, 9.0), np.full(mask.shape, 8.4), mask, 1.0, 0.0, 0.0))
    assert not thin['ok'] and thin['min_wall_mm'] < P.MIN_WALL


def test_the_solid_written_for_the_reader_passes_the_same_check(right_scene, tmp_path):
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['solid_check']['ok'] and rep['solid_check']['min_wall_mm'] >= P.MIN_WALL - 1e-6
    b = rep['band']
    assert b['thickness_solid_mm']['max'] <= SP.CALIPER_T + 0.3              # never thicker than the caliper in the band
    assert b['spring_face_scanned_share'] > 0.95 and b['spring_face_change_mm'] < 1.0
    assert abs(b['width_mm']['across_knuckles_after_fit'] - 80.0) < 0.6


# ------------------------------------------------------------------------------------------------ refusals, by reason
def test_scan_cut_before_the_end_of_the_band_is_refused(tmp_path):
    f = SP.write(tmp_path / 'cut.ply', crop_x=5.0)                       # ends ~25 mm behind the knuckle line
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert e.value.code == 'partial_band_truncated'
    p = A.prepare(str(f), str(tmp_path / 'w'), dict(OPTS))
    codes = [m['code'] for m in p['messages']]
    assert p['status'] == 'refused' and 'partial_band_truncated' in codes and codes[-1] == 'partial_fallback_standard'
    A.release()


def test_too_small_a_mesh_is_not_a_hand(tmp_path):
    f = tmp_path / 'tiny.stl'
    trimesh.creation.box((1, 1, 1)).export(str(f))
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T)
    assert e.value.code == 'partial_no_hand'


@pytest.mark.parametrize('w, t', [(39.0, 28.0), (131.0, 28.0), (80.0, 11.0), (80.0, 61.0), (float('nan'), 28.0)])
def test_caliper_measures_out_of_range_are_refused(right_scene, tmp_path, w, t):
    with pytest.raises(P.PartialRefusal) as e:
        P.build_partial(right_scene, tmp_path / 'solid.stl', w, t, ref_mm=SP.REF_MM)
    assert e.value.code == 'partial_measure_range'


# ------------------------------------------------------------------------------------------------ checks, by reason
def test_scan_without_colour_cannot_confirm_anything(tmp_path):
    f = SP.write(tmp_path / 'grey.ply', colour=False)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, ref_height_mm=22.0)
    c = _checks(rep)
    assert rep['reference']['why'] == 'no_colour' and rep['scale_source'] == 'caliper_width'
    assert c['partial_reference'] is False and c['partial_width'] is False and c['partial_block'] is False and not rep['custom_ok']
    width = next(x for x in rep['checks'] if x['code'] == 'partial_width')
    assert width['independent'] is False                                 # the caliper width set the scale: no check


def test_grey_reference_is_not_found(tmp_path):
    f = SP.write(tmp_path / 'greyref.ply', ref_rgb=(150, 150, 150))
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert not rep['reference']['found'] and rep['reference']['why'] == 'no_saturated_patch'
    assert _checks(rep)['partial_reference'] is False and not rep['custom_ok']


def test_two_references_that_disagree_are_ambiguous(tmp_path):
    f = SP.write(tmp_path / 'two.ply', second_ref=True)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['reference']['why'] == 'ambiguous_reference' and not rep['reference']['found']
    assert _checks(rep)['partial_reference'] is False and not rep['custom_ok']
    p = A.prepare(str(f), str(tmp_path / 'w'), dict(OPTS))
    assert 'partial_reference_ambiguous' in [m['code'] for m in p['messages']]
    A.release()


def test_reference_of_other_proportions_is_not_accepted(right_scene, tmp_path):
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=(150.0, 60.0))
    assert rep['reference']['why'] == 'aspect_mismatch' and _checks(rep)['partial_reference'] is False


def test_table_of_the_colour_of_the_hand(tmp_path):
    f = SP.write(tmp_path / 'skin.ply', table_rgb=(205, 150, 125))
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['table_skin_share'] > 0.9                                 # colour does not separate hand and table...
    assert abs(rep['width_scan_mm'] - 80.0) < 4.0 and rep['knuckle_method'] == 'grooves'     # ...the height does
    assert rep['custom_ok'], rep['checks']


def test_missing_thumb_blocks_the_custom_cuff(tmp_path):
    f = SP.write(tmp_path / 'nothumb.ply', thumb=False)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert _checks(rep)['partial_thumb'] is False and rep['side_from_thumb'] is None and not rep['custom_ok']


@pytest.mark.parametrize('left', [False, True])
def test_thumb_lying_against_the_index_blocks_the_custom_cuff(tmp_path, left):
    f = SP.write(tmp_path / 'glued.ply', thumb_pose='glued', left=left)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    c = _checks(rep)
    assert not rep['custom_ok'] and (c['partial_thumb'] is False or c['partial_width'] is False), rep['checks']


@pytest.mark.parametrize('left', [False, True])
def test_thumb_web_in_the_band_is_cut_and_stays_open(tmp_path, left):
    f = SP.write(tmp_path / 'close.ply', thumb_pose='close', left=left)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['thumb_web_cut_mm'] and rep['thumb_web_cut_mm'] > 3.0 and 'partial_thumb_web' in rep['notes']
    assert rep['side_from_thumb'] == ('left' if left else 'right')
    assert rep['solid_check']['ok'] and abs(rep['width_scan_mm'] - 80.0) < 4.0       # width of the body, without the web
    assert rep['band']['thumb_web_edge_assumed_mm'] > 0 and rep['band']['scanned_share'] < 1.0
    assert rep['band']['spring_face_scanned_share'] > 0.95 and rep['custom_ok'], rep['checks']


def test_thumb_web_that_starts_at_the_knuckle_line_fails_the_width_check(tmp_path):
    # the edge of the index knuckle cannot be told from the web there: the body comes out too wide, and is not used
    f = SP.write(tmp_path / 'web.ply', thumb_pose='close', web_from=-20.0)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert _checks(rep)['partial_width'] is False and not rep['custom_ok']


def test_one_valley_is_not_the_fingers():
    # a field with a single lengthwise valley: one gap can be followed, a hand needs at least two
    ns, nt = 198, 190
    yy = np.arange(nt)[None, :] - 95.0
    xx = np.arange(ns)[:, None]
    H = 16.0 * np.sqrt(np.clip(1 - (yy / 40.0) ** 2, 0, None)) * np.ones((ns, 1))
    H = np.where(xx < 100, H - 6.0 * np.exp(-(yy / 4.0) ** 2), H)        # one valley along the first 100 mm
    H[:10] = 0
    mask = H > 4
    lm = P.landmarks(dict(H=H, mask=mask, raw=mask.copy(), s0=0.0), 80.0)
    assert lm['web_row'] is not None and lm['groove_tracks'] == 1        # found a valley end, but not a hand's


# ------------------------------------------------------------------------------------------------ size and band (fc_api)
def _ready(tmp_path, scene, repo, **extra):
    w = tmp_path / 'w'
    p = A.prepare(str(scene), str(w), dict(OPTS, **extra))
    assert p['status'] in ('ok', 'needs_input'), p['messages']
    return w, p


def _codes(res):
    return [m['code'] for m in res['messages']]


def test_the_size_is_the_ring_the_user_tried(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, tape_cm=18.0, ring_size=4)          # the tape table says size 1
    an = A.analyze(str(w), {})
    assert an['recommended_size'] == 4 and an['size_source'] == 'sizing_ring' and an['sizes_are_estimates']
    assert an['size_estimates']['tape_table'] == 1 and an['size_estimates']['caliper_width'] == 4
    assert 'partial_size_ring' in _codes(an) and 'partial_size_estimates' in _codes(an)
    assert 'size_by_shape' not in _codes(an) and 'size_differs' not in _codes(an) and 'size_by_tape' not in _codes(an)
    assert an['status'] == 'custom_ready', _codes(an)
    assert an['custom']['W'] == 82.0 and an['custom']['variant'] == 'W82.0_R' and an['scale_confirmed']
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'cuff_ready', _codes(b)
    assert set(b['files']) >= {'stl', '3mf', 'report_json', 'report_html'}
    rep = json.loads((w / b['files']['report_json']).read_text(encoding='utf8'))
    assert rep['partial']['ring_size'] == 4 and rep['partial']['band_check']['ok']
    assert rep['parameters']['folga_lateral_mm'] < 0                     # side clearance not required: the palm is rebuilt
    html = (w / b['files']['report_html']).read_text(encoding='utf8')
    assert 'Partial scan: measured and assumed' in html and 'palm rebuilt, not scanned' in html
    # a new preparation that is blocked withdraws the cuff that was released
    p2 = A.prepare(str(right_scene), str(w), dict(OPTS, width_mm=68.0, ring_size=4))
    assert p2['status'] in ('ok', 'needs_input')
    b2 = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b2['status'] == 'stopped' and _codes(b2)[-1] == 'build_no_analysis' and not b2['files']
    A.release()


def test_left_hand_gets_the_left_cuff(tmp_path, repo):
    f = SP.write(tmp_path / 'left.ply', left=True, seed=5)
    w, p = _ready(tmp_path, f, repo, ring_size=4)
    assert p['partial']['side_from_thumb'] == 'left' and p['landmarks']['side'] == 'left'
    an = A.analyze(str(w), {})
    assert an['status'] == 'custom_ready' and an['custom']['variant'] == 'W82.0_L' and an['custom']['side'] == 'left'
    A.release()


def test_without_the_ring_only_a_starting_size_is_suggested(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo)
    an = A.analyze(str(w), {})
    assert an['status'] == 'standard_only' and an['recommended_size'] is None and an['custom'] is None
    assert 'partial_no_ring' in _codes(an) and 'partial_try_rings' in _codes(an)
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'stopped' and _codes(b)[-1] == 'build_no_analysis' and not b['files']
    an = A.analyze(str(w), {'ring_size': 4})                             # the ring can be told afterwards
    assert an['status'] == 'custom_ready' and an['recommended_size'] == 4
    A.release()


@pytest.mark.parametrize('ring, code', [(5, 'custom_partial_width'),      # plausible for an 80 mm hand, outside the custom range
                                        (3, 'partial_ring_width'),        # opening 78 mm: 2 mm narrower than the hand
                                        (7, 'partial_ring_width'), (1, 'partial_ring_width')])
def test_ring_that_cannot_give_a_custom_cuff(right_scene, tmp_path, repo, ring, code):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=ring)
    an = A.analyze(str(w), {})
    assert an['status'] == 'standard_only' and code in _codes(an) and an['custom'] is None
    if code == 'partial_ring_width':                                     # tried size and caliper width disagree: no size is given
        assert an['recommended_size'] is None and 'partial_recheck_ring' in _codes(an) and 'partial_use_ring' not in _codes(an)
    else:
        assert an['recommended_size'] == ring and 'partial_use_ring' in _codes(an)
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] != 'cuff_ready' and not b['files']
    A.release()


@pytest.mark.parametrize('ring', [0, 8, 4.5, 'four'])
def test_ring_that_is_not_a_size_is_refused(right_scene, tmp_path, repo, ring):
    w, p = _ready(tmp_path, right_scene, repo)
    an = A.analyze(str(w), {'ring_size': ring})
    assert an['status'] == 'refused' and 'ring_range' in _codes(an) and an['custom'] is None
    A.release()


def test_moved_band_is_checked_again_or_blocked(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    an = A.analyze(str(w), {'band_shift_mm': 2.0})
    assert an['partial_band']['ok'] and abs(an['partial_band']['moved_mm'] - 2.0) < 1e-6
    assert 'partial_band_rechecked' in _codes(an) and an['status'] == 'custom_ready'
    an = A.analyze(str(w), {'band_shift_mm': 10.0})
    assert not an['partial_band']['ok'] and 'partial_band_moved' in _codes(an)
    assert an['status'] == 'standard_only' and not an['scale_confirmed']
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'needs_input' and _codes(b)[-1] == 'partial_custom_blocked' and not b['files']
    an = A.analyze(str(w), {'band_shift_mm': 0.0, 'knuckle_s': p['partial']['knuckle_s'] + 9.0})      # same, by the line
    assert not an['partial_band']['ok'] and 'partial_band_moved' in _codes(an) and an['status'] != 'custom_ready'
    A.release()


def test_back_of_the_hand_cannot_be_flipped_in_partial_mode(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    other = {'keep': 'flip', 'flip': 'keep'}[p['partial']['dorsum']]
    an = A.analyze(str(w), {'dorsum': other})
    assert an['status'] == 'refused' and _codes(an)[-2:] == ['partial_orientation_fixed', 'partial_fallback_standard']
    other = {'low': 'high', 'high': 'low'}[p['partial']['fingers']]
    p2 = A.prepare(str(right_scene), str(w), dict(OPTS, ring_size=4, fingers=other))
    assert p2['status'] == 'refused' and _codes(p2)[-2:] == ['partial_orientation_fixed', 'partial_fallback_standard']
    A.release()


def test_side_forced_against_the_thumb_blocks_the_custom_cuff(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    an = A.analyze(str(w), {'side': 'left'})
    assert an['status'] != 'custom_ready' and not an['scale_confirmed']
    if an['status'] not in ('refused', 'needs_input'):                   # read as a left hand: the thumb disagrees
        assert 'partial_side' in _codes(an) and not an['partial_band']['ok']
    # the rule itself, whatever the reader made of the forced side
    band = A._partial_band(dict(p['partial']), {'knuckle_s': p['partial']['knuckle_s'], 'band_shift_mm': 0.0}, 'left')
    assert not band['ok'] and band['code'] == 'partial_side'
    b = A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] != 'cuff_ready' and not b['files']
    A.release()


def test_full_scan_path_keeps_its_own_rules(tmp_path, synth, repo):
    """A closed scan does not use the ring: the tape confirms the scale and the shape recommends the size."""
    import synth_hand as SH
    f = SH.write_mesh(tmp_path / 'h.stl', *synth)
    w = tmp_path / 'w'
    assert A.prepare(str(f), str(w), {})['status'] in ('ok', 'needs_input')
    an = A.analyze(str(w), {'ring_size': 4})
    assert an.get('size_source') != 'sizing_ring' and not an.get('sizes_are_estimates') and 'partial' not in an
    assert an['status'] != 'custom_ready'                                # no tape: nothing is released
    A.release()


# ================================================================================================ round 3
# ------------------------------------------------------------------------------------------------ state
def _state(w):
    return json.loads((w / 'fc_state.json').read_text(encoding='utf8'))


def _build(w, repo):
    return A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))


def test_any_refused_preparation_withdraws_the_earlier_one(right_scene, tmp_path, repo, monkeypatch):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    monkeypatch.setattr(A, 'SCAN_LIMIT_MB', 1e-6)                        # refused before anything is read: file too large
    p2 = A.prepare(str(right_scene), str(w), dict(OPTS, ring_size=4))
    monkeypatch.undo()
    assert p2['status'] == 'refused' and _codes(p2) == ['too_big', 'partial_fallback_standard']
    st = _state(w)
    assert 'analysis' not in st and st['prepared'] is False
    b = _build(w, repo)
    assert b['status'] == 'stopped' and _codes(b) == ['build_no_analysis'] and not b['files']
    an = A.analyze(str(w), {})                                           # and the old preparation cannot be analysed again
    assert an['status'] == 'refused' and _codes(an) == ['prepare_first']
    assert _build(w, repo)['status'] == 'stopped'
    # same after a partial preparation refused for lack of measures
    w2 = tmp_path / 'w2'
    assert A.prepare(str(right_scene), str(w2), dict(OPTS, ring_size=4))['status'] in ('ok', 'needs_input')
    assert A.analyze(str(w2), {})['status'] == 'custom_ready'
    p3 = A.prepare(str(right_scene), str(w2), dict(partial=True))
    assert p3['status'] == 'refused' and _codes(p3) == ['partial_needs_measures', 'partial_fallback_standard']
    an = A.analyze(str(w2), {'ring_size': 4})
    assert an['status'] == 'refused' and _codes(an) == ['prepare_first']
    b = _build(w2, repo)
    assert b['status'] == 'stopped' and not b['files']
    A.release()


def test_changed_measure_gets_new_folders_and_can_be_built(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    b1 = _build(w, repo)
    assert b1['status'] == 'cuff_ready'
    p2 = A.prepare(str(right_scene), str(w), dict(OPTS, ring_size=4, thickness_mm=SP.CALIPER_T - 0.5))
    assert p2['status'] in ('ok', 'needs_input')
    assert _build(w, repo)['status'] == 'stopped'                        # nothing analysed for the new measure yet
    an2 = A.analyze(str(w), {})
    assert an2['status'] == 'custom_ready'
    b2 = _build(w, repo)
    assert b2['status'] == 'cuff_ready', _codes(b2)
    assert b2['files']['stl'] != b1['files']['stl'] and (w / b1['files']['stl']).exists() and (w / b2['files']['stl']).exists()
    A.release()


def test_preparation_made_by_other_code_is_not_used(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    st = _state(w)
    st['partial'].pop('version')                                         # as an older program left it: no version,
    st['partial']['checks'] = [c for c in st['partial']['checks'] if c['code'] not in ('partial_coverage', 'partial_thickness')]
    (w / 'fc_state.json').write_text(json.dumps(st), encoding='utf8')    # two checks missing, and still "custom_ok"
    A.release()
    assert st['partial']['custom_ok'] and st['analysis']['scale_confirmed']
    b = _build(w, repo)
    assert b['status'] == 'needs_input' and _codes(b) == ['partial_custom_blocked'] and not b['files']
    an = A.analyze(str(w), {})
    assert an['status'] == 'refused' and _codes(an) == ['prepare_first']
    p2 = A.prepare(str(right_scene), str(w), dict(OPTS, ring_size=4))    # the same call prepares again instead of re-using it
    assert p2['partial']['version'] == P.PREP_VERSION and A._partial_current(p2['partial'])
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    A.release()


def test_texture_files_are_part_of_the_identity_of_a_partial_scan(tmp_path):
    obj = tmp_path / 's.obj'
    obj.write_text('# scan\nmtllib s.mtl\nv 0 0 0\n', encoding='utf8')
    (tmp_path / 's.mtl').write_text('newmtl m\nmap_Kd -s 1 1 1 tex.jpg\n', encoding='utf8')
    (tmp_path / 'tex.jpg').write_bytes(b'colour-1')
    a = A._companions_sha(obj)
    (tmp_path / 'tex.jpg').write_bytes(b'colour-2')
    b = A._companions_sha(obj)
    (tmp_path / 'tex.jpg').unlink()
    c = A._companions_sha(obj)
    (tmp_path / 's.mtl').unlink()
    d = A._companions_sha(obj)
    assert len({a, b, c, d}) == 4                                        # changed, texture gone, material gone
    assert A._companions_sha(tmp_path / 's.ply') is None


# ------------------------------------------------------------------------------------------------ scan points under the spring
def _knuckle_x(tmp_path):
    """Knuckle line of the standard scene, as x of the scene.  Measured: a small marker hole at a known x shows up in
    one row of ``row_cover``, whose offsets count from the knuckle line."""
    rep = P.build_partial(SP.write(tmp_path / 'base.ply', holes=[(9.5, 12.5, -6.0, 6.0)]), tmp_path / 'base.stl', 80.0, SP.CALIPER_T,
                          ref_mm=SP.REF_MM)
    far = [v or 0.0 for v in rep['row_cover']['far_mm']]
    assert max(far) >= 1.0
    hit = [i for i, v in enumerate(far) if v == max(far)]
    return 11.0 - (0.5 * (hit[0] + hit[-1]) + rep['row_cover']['first_offset_mm'])


def test_stretch_without_scan_points_under_the_spring_blocks(tmp_path):
    kx = _knuckle_x(tmp_path)
    f = SP.write(tmp_path / 'gap.ply', holes=[(kx + 13.0, kx + 21.0, -15.0, 15.0)])    # 9 rows inside the band, across the spring
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    # On a bare table the line of the knuckles comes from the gaps between the fingers, and a stretch of the back of
    # the hand with no points reads as table showing through the hand: it is the reading of the gaps that stops this
    # scan, for exactly these two reasons.  (On the scan board the line does not depend on the gaps, and the same
    # hole is stopped by the coverage rule alone: tests/test_board.py.)
    assert sorted(c['code'] for c in rep['checks'] if not c['ok']) == ['partial_direction', 'partial_knuckles']
    assert rep['knuckle_method'] == 'weak_grooves' and not rep['custom_ok']


def test_coverage_rule_counts_the_widest_stretch_not_only_the_average():
    n = 27
    assert P.face_cover([1.0] * n, [0.5] * n)['ok']
    gap = P.face_cover([1.0] * 13 + [0.6] + [1.0] * 13, [0.5] * 13 + [3.0] + [0.5] * 13)       # 6 mm filled in, 98 % on average
    assert gap['share'] > 0.95 and gap['largest_gap_mm'] == 6.0 and not gap['ok']
    assert P.face_cover([1.0] * n, [P.GAP_MAX / 2.0] * n)['ok'] and not P.face_cover([1.0] * n, [P.GAP_MAX / 2.0 + 0.1] * n)['ok']
    assert not P.face_cover([0.7] * n, [1.0] * n)['ok']                  # too little of the strip near a scan point
    assert not P.face_cover([1.0] * 26 + [None], [0.5] * 26 + [None])['ok']      # a row of the band that was not read
    assert not P.face_cover([], [])['ok']


def test_sparse_points_are_measured_as_sparse(tmp_path):
    kx = _knuckle_x(tmp_path)
    f = SP.write(tmp_path / 'thin.ply', thin=(kx + 8.0, kx + 30.0, -24.0, 24.0, 3))    # one line of points in three
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    cov = rep['band']['spring_face']
    assert 1.9 <= cov['largest_gap_mm'] <= P.GAP_MAX and cov['ok']       # allowed, and said: not "100 % measured, no gap"
    dense = P.build_partial(SP.write(tmp_path / 'dense.ply'), tmp_path / 'd.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert dense['band']['spring_face']['largest_gap_mm'] < cov['largest_gap_mm']


def test_moved_band_needs_scan_points_there_too(tmp_path, repo):
    kx = _knuckle_x(tmp_path)
    f = SP.write(tmp_path / 'gap2.ply', holes=[(kx + 30.6, kx + 39.0, -15.0, 15.0)])   # just behind the band as found and the
                                                                                       # 3 mm beyond it that are counted too
    w, p = _ready(tmp_path, f, repo, ring_size=4)
    assert p['partial']['custom_ok'], p['partial']['checks']
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    an = A.analyze(str(w), {'band_shift_mm': 4.0})                       # moved onto the stretch without points
    assert not an['partial_band']['ok'] and an['partial_band']['code'] == 'partial_band_cover'
    assert an['status'] == 'standard_only' and 'partial_band_cover' in _codes(an)
    b = _build(w, repo)
    assert b['status'] == 'needs_input' and not b['files']
    A.release()


def test_thumb_mark_cannot_be_moved_in_partial_mode(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    an = A.analyze(str(w), {'thumb_s': p['partial']['thumb_s'] + 6.0})
    assert an['status'] != 'custom_ready' and not an['scale_confirmed']
    if an['status'] not in ('refused', 'needs_input'):
        assert an['partial_band']['code'] == 'partial_thumb_moved'
    band = A._partial_band(dict(p['partial']), {'knuckle_s': p['partial']['knuckle_s'], 'thumb_s': p['partial']['thumb_s'] + 6.0, 'band_shift_mm': 0.0}, 'right')
    assert not band['ok'] and band['code'] == 'partial_thumb_moved'
    assert not _build(w, repo)['files']
    A.release()


# ------------------------------------------------------------------------------------------------ block and thickness
def test_a_ramp_is_not_a_height_block(tmp_path):
    ramp = P.build_partial(SP.write(tmp_path / 'ramp.ply', ramp=True), tmp_path / 'a.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, ref_height_mm=22.0)
    assert ramp['block']['why'] == 'top_not_flat' and not ramp['block']['found']
    assert _checks(ramp)['partial_block'] is False and not ramp['custom_ok']
    blk = P.build_partial(SP.write(tmp_path / 'block.ply', block=22.0), tmp_path / 'b.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, ref_height_mm=22.0)
    assert blk['block']['found'] and abs(blk['block']['height_mm'] - 22.0) < 0.8 and blk['block']['top_slope'] < 0.01
    assert _checks(blk)['partial_block'] is True and blk['custom_ok'], blk['checks']
    wrong = P.build_partial(SP.write(tmp_path / 'block2.ply', block=22.0), tmp_path / 'c.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM, ref_height_mm=26.0)
    assert wrong['block']['found'] and _checks(wrong)['partial_block'] is False and not wrong['custom_ok']


@pytest.mark.parametrize('t', [28.0, 13.0])
def test_thickness_that_does_not_agree_blocks(right_scene, tmp_path, t):
    # the hand is about 21 mm high at the knuckles: it cannot be 28 mm thick, nor lie cupped 15 mm above a 13 mm hand
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, t, ref_mm=SP.REF_MM)
    assert abs(rep['band']['height_at_knuckles_scan_mm'] - 21.0) < 1.5
    assert _checks(rep)['partial_thickness'] is False and not rep['custom_ok']


# ------------------------------------------------------------------------------------------------ solid, globally
def test_check_solid_rejects_parts_that_run_into_each_other():
    m = np.ones((10, 14), dtype=bool)
    V1, F1 = P._solid(np.full(m.shape, 9.0), np.zeros(m.shape), m, 1.0, 0.0, 0.0, smooth=0)
    V2, F2 = P._solid(np.full(m.shape, 9.0), np.zeros(m.shape), m, 1.0, 4.5, 3.5, smooth=0)     # overlaps the first
    h1, h2 = len(V1) // 2, len(V2) // 2
    V = np.vstack([V1[:h1], V2[:h2], V1[h1:], V2[h2:]])                  # tops first, then bottoms
    r1 = np.r_[np.arange(h1), h1 + h2 + np.arange(h1)]
    r2 = np.r_[h1 + np.arange(h2), 2 * h1 + h2 + np.arange(h2)]
    chk = P.check_solid(V, np.vstack([r1[F1], r2[F2]]))
    assert chk['edges_without_partner'] == 0 and chk['edges_used_twice_same_way'] == 0       # every local test passes...
    assert chk['outline_simple'] is False and not chk['ok']                                  # ...the outline crosses itself
    V3, F3 = P._solid(np.full(m.shape, 9.0), np.zeros(m.shape), m, 1.0, 40.0, 0.0, smooth=0) # apart: two solids, both fine
    h3 = len(V3) // 2
    V = np.vstack([V1[:h1], V3[:h3], V1[h1:], V3[h3:]])
    r3 = np.r_[h1 + np.arange(h3), 2 * h1 + h3 + np.arange(h3)]
    assert P.check_solid(V, np.vstack([np.r_[np.arange(h1), h1 + h3 + np.arange(h1)][F1], r3[F3]]))['ok']


def test_a_slot_inside_the_solid_stays_open_and_valid():
    m = np.ones((30, 40), dtype=bool)
    m[8:24, 18:21] = False                                               # an enclosed slot, like an inner thumb-web cut
    V, F = P._solid(np.full(m.shape, 9.0), np.zeros(m.shape), m, 0.5, 0.0, 0.0)
    chk = P.check_solid(V, F)
    assert chk['ok'] and chk['outline_simple']
    mesh = trimesh.Trimesh(V, F, process=False)
    assert abs(mesh.volume - m.sum() * 0.25 * 9.0) / mesh.volume < 0.03  # the slot is empty, not a zero-thickness sheet


@pytest.mark.parametrize('left', [False, True])
def test_the_cut_is_a_real_gap_in_the_written_file(tmp_path, left):
    f = SP.write(tmp_path / 'close.ply', thumb_pose='close', left=left)
    rep = P.build_partial(f, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert rep['solid_check']['file_closed'] and rep['thumb_web_cut_mm'] > 3.0
    mesh = trimesh.load(str(tmp_path / 'solid.stl'), process=True)
    kx = rep['knuckle_point'][0]
    from shapely.geometry import Polygon
    for dx in (16.0, 24.0):                                              # rows of the band where the web has widened the hand
        # cut the written solid with the plane of that row: the hand and the detached thumb web are two separate
        # closed outlines, with empty space between them all the way down
        sec = mesh.section(plane_origin=[kx + dx, 0.0, 0.0], plane_normal=[1.0, 0.0, 0.0])
        parts = sorted((Polygon(np.asarray(d)[:, 1:]) for d in sec.discrete if len(d) >= 4), key=lambda g: g.bounds[0])
        parts = [g for g in parts if g.area > 15.0]
        assert len(parts) >= 2, (dx, len(parts))
        gaps = [parts[i + 1].bounds[0] - parts[i].bounds[2] for i in range(len(parts) - 1)]
        assert max(gaps) >= 2.0 and all(not parts[i].intersects(parts[i + 1]) for i in range(len(parts) - 1)), (dx, gaps)


def test_scan_to_solid_places_the_file_on_the_solid(right_scene, tmp_path):
    rep = P.build_partial(right_scene, tmp_path / 'solid.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    M4 = np.array(rep['frame']['scan_to_solid'])
    assert abs(np.linalg.norm(M4[0, :3]) - rep['mm_per_unit']) < 1e-6 * rep['mm_per_unit']   # a similarity: scale only
    V, _, _ = P.load_coloured(right_scene)
    Q = V @ M4[:3, :3].T + M4[:3, 3]
    assert abs(np.median(Q[:, 2])) < 0.5                                 # the table of the file lies at z = 0 of the solid
    S = np.asarray(trimesh.load(str(tmp_path / 'solid.stl'), process=True).vertices)
    fingers = Q[(Q[:, 2] > 8.0) & (Q[:, 0] < rep['web_s'] - 10.0)]      # the fingers are not lowered, fitted or cut
    assert fingers[:, 0].min() > S[:, 0].min() - 3.0 and abs(fingers[:, 1].min() - S[S[:, 0] < rep['web_s'] - 10.0, 1].min()) < 4.0
    p = A.prepare(str(right_scene), str(tmp_path / 'w'), dict(OPTS))
    assert p['frame']['scan_to_view_exact'] is False and np.array(p['frame']['solid_to_view']).shape == (4, 4)
    A.release()


# ------------------------------------------------------------------------------------------------ size, at the limits
@pytest.mark.parametrize('width, doubt', [(83.0, False), (83.3, True), (74.0, False), (73.7, True)])
def test_window_between_the_tried_size_and_the_caliper_width(right_scene, tmp_path, repo, width, doubt):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4, width_mm=width)      # size 4 opens 82 mm: from -1 to +8 mm
    an = A.analyze(str(w), {})
    assert ('partial_ring_width' in _codes(an)) == doubt
    if doubt:                                                            # neither number is recommended until both are checked
        assert an['recommended_size'] is None and 'partial_recheck_ring' in _codes(an) and 'partial_use_ring' not in _codes(an)
        assert 'partial_size_ring' not in _codes(an) and an['status'] == 'standard_only'
    else:
        assert an['recommended_size'] == 4
    assert not _build(w, repo)['files'] or an['status'] == 'custom_ready'
    A.release()


def test_left_hand_is_built_as_a_left_cuff(tmp_path, repo):
    f = SP.write(tmp_path / 'left.ply', left=True, seed=7)
    w, p = _ready(tmp_path, f, repo, ring_size=4)
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    b = _build(w, repo)
    assert b['status'] == 'cuff_ready', _codes(b)
    assert 'W82.0_L' in b['files']['3mf'] and b['verification']['verdict'] == 'approved'
    rep = json.loads((w / b['files']['report_json']).read_text(encoding='utf8'))
    assert rep['parameters']['esquerda'] is True and rep['landmarks']['side'] == 'left'
    assert rep['partial']['preparation']['side_from_thumb'] == 'left'
    A.release()


def test_ring_out_of_range_in_partial_mode_still_points_to_the_rings(right_scene, tmp_path, repo):
    w, p = _ready(tmp_path, right_scene, repo, ring_size=4)
    an = A.analyze(str(w), {'ring_size': 9})
    assert an['status'] == 'refused' and _codes(an)[-2:] == ['ring_range', 'partial_fallback_standard']
    A.release()
