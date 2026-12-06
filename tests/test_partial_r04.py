"""Partial scans: the cases found by the review of the third round (state that outlives its withdrawal, files of
another analysis, colours that are no longer there, points that measure nothing, a block that is not one, a solid
check that could be passed by two solids, outputs that said more than was checked).  Synthetic scenes only."""
import json
import shutil

import numpy as np
import pytest

pytestmark = pytest.mark.partial          # run in their own CI job (see .github/workflows/ci.yml)
import trimesh

import fc_api as A
import fc_board as BD
import fc_partial as P
import synth_board as SB
import synth_partial as SP

OPTS = dict(partial=True, width_mm=80.0, thickness_mm=SP.CALIPER_T, ref_mm=list(SP.REF_MM), side='auto', ring_size=4)
BOPTS = dict(partial=True, board=True, width_mm=SB.CALIPER_W, thickness_mm=SP.CALIPER_T, side='auto', ring_size=4, hand_seated=True)


def _codes(res):
    return [m['code'] for m in res['messages']]


def _failed(rep):
    return sorted(c['code'] for c in rep['checks'] if not c['ok'])


def _state(w):
    return json.loads((w / 'fc_state.json').read_text(encoding='utf8'))


def _build(w, repo, progress=None):
    return A.build(str(w), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'), progress=progress)


def _released(w):
    return [f.name for f in w.glob('build_*/*') if f.suffix in ('.3mf', '.stl')]


@pytest.fixture(scope='module')
def scene(tmp_path_factory):
    return SP.write(tmp_path_factory.mktemp('r04') / 'right.ply')


def _ready(tmp_path, scene, name='w', **extra):
    w = tmp_path / name
    p = A.prepare(str(scene), str(w), dict(OPTS, **extra))
    assert p['status'] in ('ok', 'needs_input'), p['messages']
    an = A.analyze(str(w), {})
    assert an['status'] == 'custom_ready', _codes(an)
    return w


# ------------------------------------------------------------------------------------------------ state
def test_build_overtaken_by_a_new_preparation_releases_nothing(scene, tmp_path, repo):
    w = _ready(tmp_path, scene)
    fired = []

    def during(_):
        if not fired:                                   # while the build runs, the user starts a preparation that is refused
            fired.append(A.prepare(str(scene), str(w), {'partial': True})['status'])
    b = _build(w, repo, progress=during)
    assert fired == ['refused']
    assert b['status'] == 'stopped' and _codes(b)[-1] == 'superseded' and not b['files'] and not b['hashes']
    st = _state(w)
    assert st['prepared'] is False and 'analysis' not in st and 'build' not in st      # the refusal stands
    assert _released(w) == []                                                         # made, and taken back
    b2 = _build(w, repo)
    assert b2['status'] == 'stopped' and _codes(b2) == ['build_no_analysis'] and not b2['files']
    A.release()


def test_analysis_overtaken_by_a_new_preparation_is_discarded(scene, tmp_path, repo):
    w = _ready(tmp_path, scene)
    fired = []

    def during(_):
        if not fired:
            fired.append(A.prepare(str(scene), str(w), {'partial': True})['status'])
    an = A.analyze(str(w), {'band_shift_mm': -1.0}, progress=during)
    assert fired == ['refused'] and an['status'] == 'refused' and _codes(an)[-1] == 'superseded' and not an['scale_confirmed']
    assert _state(w)['prepared'] is False and 'analysis' not in _state(w)
    assert _build(w, repo)['status'] == 'stopped'
    A.release()


def test_an_analysis_that_fails_withdraws_the_earlier_one(scene, tmp_path, repo):
    w = _ready(tmp_path, scene)
    gen = _state(w)['gen']
    an = A.analyze(str(w), {'knuckle_s': float('nan')})                 # used to raise, leaving the earlier analysis in place
    assert an['status'] == 'refused' and _codes(an) == ['override_invalid']
    st = _state(w)
    assert 'analysis' not in st and st['gen'] == gen + 1
    b = _build(w, repo)
    assert b['status'] == 'stopped' and _codes(b) == ['build_no_analysis'] and not b['files']
    assert A.analyze(str(w), {})['status'] == 'custom_ready'           # the preparation itself is still good
    assert _build(w, repo)['status'] == 'cuff_ready'
    A.release()


def test_files_of_another_analysis_are_not_built(tmp_path, repo):
    a = _ready(tmp_path, SP.write(tmp_path / 'a.ply', seed=11), 'wa')
    b = _ready(tmp_path, SP.write(tmp_path / 'b.ply', seed=0), 'wb', thickness_mm=SP.CALIPER_T - 0.5)
    da, db = a / _state(a)['analysis']['dir'], b / _state(b)['analysis']['dir']
    for f in db.iterdir():
        shutil.copy(f, da / f.name)                                     # B's dorsal profile and parameters under A's name
    A.release()
    res = _build(a, repo)
    assert res['status'] == 'stopped' and _codes(res) == ['build_no_analysis'] and not res['files'] and _released(a) == []
    assert _build(b, repo)['status'] == 'cuff_ready'                    # B itself is untouched
    A.release()


def test_changed_solid_or_scan_file_is_not_analysed_or_built(scene, tmp_path, repo):
    w = _ready(tmp_path, scene)
    other = tmp_path / 'other.stl'
    P.build_partial(SP.write(tmp_path / 'o.ply', seed=5), other, 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    shutil.copy(other, w / 'partial_solid.stl')
    A.release()
    assert _codes(_build(w, repo)) == ['build_no_analysis']
    assert _codes(A.analyze(str(w), {})) == ['prepare_first']
    A.release()


@pytest.mark.parametrize('code', ['partial_reference', 'partial_coverage', 'partial_relief'])
def test_a_failed_check_blocks_even_when_the_stored_verdict_says_ok(scene, tmp_path, repo, code):
    w = _ready(tmp_path, scene)
    st = _state(w)
    for c in st['partial']['checks']:
        if c['code'] == code:
            c['ok'] = False
    assert st['partial']['custom_ok'] is True
    (w / 'fc_state.json').write_text(json.dumps(st), encoding='utf8')
    A.release()
    b = _build(w, repo)                                                 # the earlier analysis cannot be built ...
    assert b['status'] == 'needs_input' and _codes(b) == ['partial_custom_blocked'] and not b['files']
    an = A.analyze(str(w), {})                                          # ... and a new one does not release
    assert an['status'] == 'standard_only' and an['scale_confirmed'] is False and code + '_bad' in _codes(an)
    assert _build(w, repo)['status'] != 'cuff_ready' and _released(w) == []
    A.release()


# ------------------------------------------------------------------------------------------------ colours
def _rename_texture(folder, obj, new_name, comment=0):
    """Give the texture of an exported OBJ another file name, and optionally push ``mtllib`` far into the file."""
    mtl = next(folder.glob('*.mtl'))
    png = next(folder.glob('*.png'))
    mtl.write_text(mtl.read_text(encoding='utf8').replace(png.name, new_name), encoding='utf8')
    png.rename(folder / new_name)
    if comment:
        obj.write_text('# ' + 'x' * comment + '\n' + obj.read_text(encoding='utf8'), encoding='utf8')


@pytest.mark.parametrize('name,comment', [('tex with space.png', 0), ('tex.png', 66000)])
def test_a_texture_that_is_gone_is_not_remembered(tmp_path, repo, name, comment):
    obj = SB.write_textured(tmp_path / 'scan.obj', seed=9)
    _rename_texture(tmp_path, obj, name, comment)
    w = tmp_path / 'w'
    before = A._companions_sha(obj)
    p = A.prepare(str(obj), str(w), dict(BOPTS))
    assert p['status'] in ('ok', 'needs_input'), p['messages']
    assert A.analyze(str(w), {})['status'] == 'custom_ready'
    (tmp_path / name).unlink()
    assert A._companions_sha(obj) != before
    p2 = A.prepare(str(obj), str(w), dict(BOPTS))                       # same folder, same options, same OBJ
    assert p2['status'] == 'refused' and _codes(p2) == ['partial_board_no_colour', 'partial_fallback_standard']
    b = _build(w, repo)
    assert b['status'] == 'stopped' and _codes(b) == ['build_no_analysis'] and not b['files']
    A.release()


def test_identity_covers_what_the_reader_reads_and_what_lies_beside_the_scan(tmp_path):
    obj = tmp_path / 's.obj'
    obj.write_text('# ' + 'c' * 70000 + '\nmtllib my lib.mtl\nv 0 0 0\n', encoding='utf8')
    (tmp_path / 'my lib.mtl').write_text('newmtl m\nmap_Kd -s 1 1 1 a b.jpg\n', encoding='utf8')
    (tmp_path / 'a b.jpg').write_bytes(b'1')
    seen = [A._companions_sha(obj)]
    (tmp_path / 'a b.jpg').write_bytes(b'2')
    seen.append(A._companions_sha(obj))
    (tmp_path / 'a b.jpg').unlink()
    seen.append(A._companions_sha(obj))
    (tmp_path / 'other.png').write_bytes(b'3')                          # not named anywhere, but beside the scan
    seen.append(A._companions_sha(obj))
    (tmp_path / 'my lib.mtl').unlink()
    seen.append(A._companions_sha(obj))
    assert len(set(seen)) == 5


# ------------------------------------------------------------------------------------------------ support
def test_points_at_table_height_inside_the_hand_are_not_support(tmp_path):
    def sink(x0, x1):
        def f(X, Y, Z, col):
            r = (X >= x0) & (X <= x1) & (np.abs(Y) <= 7.0)
            Z[r] = 0.0
            col[r] = (28, 28, 32)
        return f
    base = P.build_partial(SP.write(tmp_path / 'a.ply', rotate=False), tmp_path / 'a.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    kx = SP.WEB_X + P.SETBACK + (base['knuckle_point'][0] - base['web_s'] - P.SETBACK)       # knuckle line in scene x
    assert _failed(base) == [] and base['band']['spring_face']['largest_gap_mm'] == 0.0
    line = P.build_partial(SP.write(tmp_path / 'b.ply', rotate=False, edit=sink(kx + 9.6, kx + 10.4)), tmp_path / 'b.stl', 80.0,
                           SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert line['band']['spring_face']['largest_gap_mm'] >= 2.0          # one line of such points: reported, not counted
    # A whole patch of them: on a bare table it reads as table showing through the hand, and the gaps between the
    # fingers are no longer followed - that is what stops this scan here.  (On the scan board the line does not
    # depend on the gaps, and the same patch fails the coverage and the relief checks: tests/test_board.py.)
    patch = P.build_partial(SP.write(tmp_path / 'c.ply', rotate=False, edit=sink(kx + 8.0, kx + 15.0)), tmp_path / 'c.stl', 80.0,
                            SP.CALIPER_T, ref_mm=SP.REF_MM)
    assert not patch['custom_ok'] and _failed(patch) == ['partial_knuckles']


def test_hole_under_the_spring_on_the_board_is_stopped_by_coverage_alone(tmp_path):
    hy = BD.HAND_Y['right']
    f = SB.write(tmp_path / 's.ply', holes=[(19.0, 27.0, hy - 15.0, hy + 15.0)])
    rep = P.build_partial(f, tmp_path / 's.stl', SB.CALIPER_W, SP.CALIPER_T, board=True)
    assert _failed(rep) == ['partial_coverage'] and rep['knuckle_method'] == 'board'
    assert rep['band']['spring_face']['largest_gap_mm'] > P.GAP_MAX


def test_a_lump_on_the_back_of_the_hand_blocks(tmp_path):
    hy = BD.HAND_Y['right']

    def lump(X, Y, Z, col):
        r = np.hypot(X - 18.0, Y - hy) <= 6.0                           # something skin-coloured lying on the hand
        Z[r] += 8.0
    rep = P.build_partial(SB.write(tmp_path / 's.ply', edit=lump), tmp_path / 's.stl', SB.CALIPER_W, SP.CALIPER_T, board=True)
    assert 'partial_relief' in _failed(rep) and rep['band']['relief_mm'] > P.RELIEF_MAX and not rep['custom_ok']


# ------------------------------------------------------------------------------------------------ block, thickness, solid
def _block(shape):
    def f(X, Y, Z, col):
        r = (np.abs(X - 115.0) <= 20.0) & (np.abs(Y + 100.0) <= 15.0)
        Z[r] = shape(X[r])
        col[r] = (232, 232, 232)
    return f


def test_a_roof_or_a_second_block_is_not_the_height_block(tmp_path):
    kw = dict(ref_mm=SP.REF_MM, ref_height_mm=22.0)
    roof = P.build_partial(SP.write(tmp_path / 'a.ply', seed=7, rotate=False, edit=_block(lambda x: 22.0 + 0.07 * (np.abs(x - 115.0) - 10.0))),
                           tmp_path / 'a.stl', 80.0, SP.CALIPER_T, **kw)
    assert roof['block']['why'] == 'top_not_flat' and roof['block']['top_slope'] > P.BLOCK_SLOPE     # level on average only
    assert _failed(roof) == ['partial_block'] and not roof['custom_ok']

    def two(X, Y, Z, col):
        _block(lambda x: 22.0)(X, Y, Z, col)
        r = (np.abs(X + 120.0) <= 10.0) & (np.abs(Y + 100.0) <= 10.0)   # a smaller one, 25 mm high
        Z[r] = 25.0
        col[r] = (232, 232, 232)
    both = P.build_partial(SP.write(tmp_path / 'b.ply', seed=7, rotate=False, edit=two), tmp_path / 'b.stl', 80.0, SP.CALIPER_T, **kw)
    assert both['block']['why'] == 'ambiguous' and _failed(both) == ['partial_block'] and not both['custom_ok']
    one = P.build_partial(SP.write(tmp_path / 'c.ply', seed=7, rotate=False, edit=_block(lambda x: 22.0)), tmp_path / 'c.stl', 80.0, SP.CALIPER_T, **kw)
    assert one['block']['found'] and _failed(one) == []


def test_reported_thickness_is_the_thickness_of_the_written_solid(scene, tmp_path):
    rep = P.build_partial(scene, tmp_path / 's.stl', 80.0, SP.CALIPER_T, ref_mm=SP.REF_MM)
    c = {q['code']: q for q in rep['checks']}['partial_thickness']
    assert c['ok'] and abs(c['solid'] / SP.CALIPER_T - 1) <= P.THICK_SOLID and c['band_min'] <= c['solid'] <= c['band_max'] + 1e-6
    mesh = trimesh.load(str(tmp_path / 's.stl'), process=True)
    kx = rep['knuckle_point'][0]
    thick = []
    for dx in np.arange(0.75, P.KNUCKLE_ROWS, 1.0):                     # cut the solid where the caliper measured
        sec = mesh.section(plane_origin=[kx + dx, 0.0, 0.0], plane_normal=[1.0, 0.0, 0.0])
        pts = np.vstack([np.asarray(d) for d in sec.discrete])
        ys = np.round(pts[:, 1] * 2) / 2
        thick.append(max(np.ptp(pts[ys == y, 2]) for y in np.unique(ys)))
    assert abs(max(thick) - c['solid']) < 0.6                           # what the message says is what the file holds
    assert c['band_min'] < SP.CALIPER_T - 2.0                           # and thinner rows are reported, not hidden


def test_check_solid_rejects_one_solid_inside_the_outline_of_another():
    def box(n, cell, s0, t0, z0, z1):
        m = np.ones((n, n), dtype=bool)
        return P._solid(np.full(m.shape, z1), np.full(m.shape, z0), m, cell, s0, t0, smooth=0)
    V1, F1 = box(4, 1.0, 0.0, 0.0, 0.0, 8.0)                            # outer: x, y in 0..4, z 0..8
    V2, F2 = box(2, 1.0, 1.0, 1.0, 4.0, 12.0)                           # inner: x, y in 1..3, z 4..12, runs into the first
    h1, h2 = len(V1) // 2, len(V2) // 2
    V = np.vstack([V1[:h1], V2[:h2], V1[h1:], V2[h2:]])                  # all the tops, then all the bottoms
    r1 = np.r_[np.arange(h1), h1 + h2 + np.arange(h1)]
    r2 = np.r_[h1 + np.arange(h2), 2 * h1 + h2 + np.arange(h2)]
    chk = P.check_solid(V, np.vstack([r1[F1], r2[F2]]))
    assert chk['edges_without_partner'] == 0 and chk['edges_used_twice_same_way'] == 0 and chk['outline_simple']
    assert chk['single_sheet'] is False and not chk['ok']                # 20 mm2 of top over an outline of 16 mm2
    assert abs(chk['top_area_mm2'] - 20.0) < 1e-6 and abs(chk['outline_area_mm2'] - 16.0) < 1e-6
    alone = P.check_solid(V1, F1)
    assert alone['ok'] and alone['single_sheet'] and alone['columns']
    shifted = V1.copy()
    shifted[h1:, 0] += 0.3                                              # bottoms no longer under their tops
    assert P.check_solid(shifted, F1)['columns'] is False


# ------------------------------------------------------------------------------------------------ what is said
def test_command_line_says_the_ring_given_and_that_no_size_is_chosen_yet(scene, tmp_path, capsys):
    import fc_cli
    code = fc_cli.main([str(scene), '--out', str(tmp_path / 'o'), '--partial', '--width-mm', '80', '--thickness-mm', str(SP.CALIPER_T),
                        '--ref-mm', str(SP.REF_MM[0]), str(SP.REF_MM[1]), '--ring-size', '7', '--quiet'])
    out = capsys.readouterr().out
    assert 'Size you tried (sizing rings): 7' in out and 'Size to use: none yet' in out and 'not given' not in out
    assert code in (0, None)
    A.release()


def test_command_line_names_the_rebuilt_hand_in_the_verification(scene, tmp_path, capsys, repo):
    import fc_cli
    fc_cli.main([str(scene), '--out', str(tmp_path / 'o'), '--partial', '--width-mm', '80', '--thickness-mm', str(SP.CALIPER_T),
                 '--ref-mm', str(SP.REF_MM[0]), str(SP.REF_MM[1]), '--ring-size', '4', '--build', '--quiet'])
    out = capsys.readouterr().out
    assert 'Verification against the rebuilt hand (back scanned, palm assumed): approved' in out
    assert 'against the scan' not in out and 'against your scan' not in out
    rep = json.loads(next((tmp_path / 'o').glob('build_*/report.json')).read_text(encoding='utf8'))
    assert 'build_ok_partial' in [m['code'] for m in rep['messages']]
    html = next((tmp_path / 'o').glob('build_*/report.html')).read_text(encoding='utf8')
    assert 're-checked against the rebuilt hand' in html and 're-checked against the scan' not in html
    A.release()


def test_every_early_refusal_of_a_partial_scan_points_to_the_rings(scene, tmp_path, monkeypatch):
    monkeypatch.setattr(A, 'SCAN_LIMIT_MB', 1e-6)
    assert _codes(A.prepare(str(scene), str(tmp_path / 'a'), dict(OPTS))) == ['too_big', 'partial_fallback_standard']
    monkeypatch.undo()
    assert _codes(A.prepare(str(scene), str(tmp_path / 'b'), dict(OPTS, dorsum='flip')))[-2:] == ['partial_orientation_fixed', 'partial_fallback_standard']
    assert _codes(A.prepare(str(scene), str(tmp_path / 'c'), dict(partial=True))) == ['partial_needs_measures', 'partial_fallback_standard']
    assert _codes(A.prepare(str(scene), str(tmp_path / 'd'), dict(OPTS, knuckle_s='x')))[-2:] == ['override_invalid', 'partial_fallback_standard']
    A.release()


def test_refused_band_in_partial_mode_releases_nothing_and_points_to_the_rings(scene, tmp_path, repo):
    w = _ready(tmp_path, scene)
    an = A.analyze(str(w), {'band_shift_mm': 10.0})                     # the band moved off the rows that were checked
    assert an['status'] == 'standard_only' and an['scale_confirmed'] is False
    assert [c for c in _codes(an) if c in ('partial_band_moved', 'partial_custom_blocked')] == ['partial_band_moved', 'partial_custom_blocked']
    st = _state(w)
    assert st['analysis']['partial_band']['ok'] is False and st['analysis']['partial_band']['code'] == 'partial_band_moved'
    b = _build(w, repo)
    assert b['status'] == 'needs_input' and _codes(b) == ['partial_custom_blocked'] and not b['files'] and _released(w) == []
    A.release()
