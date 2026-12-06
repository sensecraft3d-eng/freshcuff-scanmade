"""R05h (05/12/2026): closing items of the cross-review of R05 (real use).  The user confirms the position of the hand
on the board; the thickness check says which condition failed; the slit is checked along the moving spring; the edges
of the moving spring are verified; files get their final name only after the verification; the command line refuses
inconsistent flags and returns a failure when a requested build released nothing.  Synthetic board scenes only."""
import json
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.partial          # run in their own CI job (see .github/workflows/ci.yml)

import fc_api as A
import fc_core as C
import fc_partial as P
import gerador_web as GW
import synth_board as SB
import synth_partial as SP

W, T = SB.CALIPER_W, SP.CALIPER_T
OPTS = dict(partial=True, board=True, width_mm=W, thickness_mm=T, side='auto', ring_size=4)


def _codes(res):
    return [m['code'] for m in res['messages']]


def _checks(pt):
    return {c['code']: c for c in pt['checks']}


@pytest.fixture(scope='module')
def scene(tmp_path_factory):
    return SB.write(tmp_path_factory.mktemp('r05h') / 's.ply', seed=7)


@pytest.fixture(scope='module')
def built(tmp_path_factory, scene, repo):
    work = tmp_path_factory.mktemp('r05h_build') / 'w'
    A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True))
    a = A.analyze(str(work), {})
    b = A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    return a, b, work


# ------------------------------------------------------------------------------------------- position of the hand
@pytest.mark.parametrize('flag', [None, False, 'yes'])
def test_board_without_the_confirmation_releases_no_cuff(tmp_path, scene, repo, flag):
    o = dict(OPTS) if flag is None else dict(OPTS, hand_seated=flag)
    p = A.prepare(str(scene), str(tmp_path / 'w'), o)
    st = json.loads((tmp_path / 'w' / 'fc_state.json').read_text(encoding='utf-8'))
    c = _checks(st['partial'])
    assert c['partial_board_confirmed']['ok'] is False and st['partial']['custom_ok'] is False
    assert 'partial_board_confirmed_bad' in _codes(p)
    a = A.analyze(str(tmp_path / 'w'), {})
    assert a['status'] != 'custom_ready'
    b = A.build(str(tmp_path / 'w'), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] != 'cuff_ready' and not any(k in (b.get('files') or {}) for k in ('stl', '3mf'))
    A.release(tmp_path / 'w')


def test_the_confirmation_is_required_with_the_board_only(tmp_path, scene):
    import fc_api as A2
    st = {'board': True, 'scale_source': 'board'}
    assert A2.BOARD_CONFIRM in A2._partial_required(st)
    assert A2.BOARD_CONFIRM not in A2._partial_required({'scale_source': 'reference'})


# ------------------------------------------------------------------------------------------------- thickness
@pytest.mark.parametrize('factor,why,key', [(0.70, 'caliper_high', 'partial_thickness_board_bad_caliper_high'),
                                            (1.30, 'caliper_low', 'partial_thickness_board_bad_caliper_low')])
def test_board_thickness_says_which_condition_failed(tmp_path, scene, factor, why, key):
    rep = P.build_partial(scene, tmp_path / 's.stl', W, T * factor, board=True)
    th = _checks(rep)['partial_thickness']
    assert th['ok'] is False and th['why'] == [why] and th['method'] == 'board'
    assert abs(th['ratio'] - th['scan'] / (T * factor)) < 1e-9
    p = A.prepare(str(scene), str(tmp_path / 'w'), dict(OPTS, thickness_mm=T * factor, hand_seated=True))
    assert key in _codes(p)
    A.release(tmp_path / 'w')


def test_reference_label_follows_the_mode_not_the_value(tmp_path, scene):
    r1 = P.build_partial(scene, tmp_path / 'a.stl', W, T, board=True)
    h = r1['thickness_reference_mm']['value']
    r2 = P.build_partial(scene, tmp_path / 'b.stl', W, h, board=True)      # caliper equal to the scanned height
    assert r2['thickness_reference_mm']['from'] == 'scan_on_board' and _checks(r2)['partial_thickness']['method'] == 'board'
    assert r2['thickness_reference_mm']['height_above'] == 'top of the board'


def test_the_spring_hardly_moves_outside_the_strip_the_scan_must_support(built):
    # the scan supports the spring face over +-FACE_HALF; the lowering fades out from 14 to 32 mm, so beyond the strip
    # the spring moves 0.2 mm at most by construction
    _, _, work = built
    dj = json.loads(sorted(Path(work).glob('analysis_*/dorso_hand.json'))[-1].read_text(encoding='utf-8'))
    X, low = np.array(dj['X_W']), np.array(dj['abaixamento'])
    assert low[np.abs(X) > P.FACE_HALF].max() <= 0.2
    ss = lambda x: np.clip((x - 14.0) / 18.0, 0, 1) ** 2 * (3 - 2 * np.clip((x - 14.0) / 18.0, 0, 1))
    assert C.SPRING_ONLY_LIMIT * (1 - ss(P.FACE_HALF)) <= 0.21           # the bound itself


# ------------------------------------------------------------------------------------------------ slit locks
def _r(**kw):
    r = dict(estanque=True, pecas=1, faixa_z=26.0, lamina_min=0.9, vao_lateral_min=0.7, fix_desloc_max_mm=0.0,
             fix_variante_mm3=0.0, fenda=2.1, aro_ombro_min=8.0, maior=120.0)
    r.update(kw)
    return r


ALONG = dict(fenda_extra_min=0.0, fenda_extra_max=5.9, fenda_extra_fora_max=0.0, fenda_estacoes=77, fenda_estacoes_faltando=0,
             fenda_estacoes_min_trecho=4)


@pytest.mark.parametrize('fenda,lim,fails', [(1.94, None, True), (1.95, None, False), (2.25, None, False), (2.26, None, True),
                                             (8.25, 6.0, False), (8.26, 6.0, True), (1.94, 6.0, True)])
def test_slit_at_the_centre_on_both_sides_of_the_limit(fenda, lim, fails):
    r = _r(fenda=fenda, **(ALONG if lim else {}))
    assert ('G07' in GW.trava(r, lim)) is fails


@pytest.mark.parametrize('change,fails', [({}, False), ({'fenda_extra_max': 6.05}, False), ({'fenda_extra_max': 6.06}, True),
                                          ({'fenda_extra_min': -0.06}, True), ({'fenda_extra_fora_max': 0.06}, True),
                                          ({'fenda_estacoes': 10}, True), ({'fenda_extra_max': float('nan')}, True),
                                          ({'fenda_estacoes_faltando': 1}, True), ({'fenda_estacoes_min_trecho': 2}, True),
                                          ({'fenda_extra_fora_max': float('nan')}, True)])
def test_slit_along_the_moving_spring(change, fails):
    r = _r(fenda=5.0, **dict(ALONG, **change))
    f = GW.trava(r, 6.0)
    assert ('G07L' in f or 'G00' in f) is fails


def test_slit_along_is_not_asked_without_the_board():
    assert GW.trava(_r()) == []                    # the legacy cuff: no along-the-slit measurement, nothing fails


def test_board_build_measures_the_slit_along_the_spring(built):
    _, b, _ = built
    g = {c['id']: c for c in b['locks']['checks']}
    assert g['G07']['ok'] and g['G07L']['ok']
    raw = b['locks']['raw']
    assert raw['fenda_estacoes'] >= 60 and -0.05 <= raw['fenda_extra_min'] and raw['fenda_extra_max'] <= C.SPRING_ONLY_LIMIT + 0.05
    assert raw['fenda_extra_fora_max'] <= 0.05 and raw['fenda_estacoes_faltando'] == 0 and raw['fenda_estacoes_min_trecho'] >= 3


# ------------------------------------------------------------------------------- verification of the moving edges
def test_verification_reports_the_edges_of_the_moving_spring(built):
    _, b, _ = built
    ed = b['verification']['moving_zone_edges']
    assert b['verification']['verdict'] == 'approved'
    assert ed['half_width_mm'] == C.SPRING_ONLY_HALF and ed['from_mm'] == pytest.approx(26.0)
    assert ed['stations_with_hand'] > 0 and ed['max_overlap_mm'] <= b['verification']['limits']['spring_travel_mm']
    assert 'nominal' in b['verification']['spring_travel_note']


def test_an_overlap_at_the_edges_beyond_the_travel_rejects(built, monkeypatch, repo):
    import gerador_scan as G
    real = G.matriz_folga_dorsal

    def deeper(pos, est, ab, X):
        Gm = real(pos, est, ab, X)
        if np.abs(X).max() > 26.5:                     # only the wide matrix of the moving edges
            Gm = np.where(np.abs(np.asarray(X))[None, :] > 27.0, -3.0, Gm)
        return Gm
    monkeypatch.setattr(G, 'matriz_folga_dorsal', deeper)
    _, _, work = built
    b = A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'stopped' and b['verification']['verdict'] == 'rejected'
    assert b['verification']['moving_zone_edges']['max_overlap_mm'] == pytest.approx(3.0)


# ------------------------------------------------------------------------------- files only after the verification
def test_an_interrupted_build_leaves_no_file_with_a_final_name(built, monkeypatch, repo):
    _, _, work = built

    def boom(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(C, 'verify_against_scan', boom)
    with pytest.raises(KeyboardInterrupt):
        A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    last = sorted(Path(work).glob('build_*'), key=lambda d: int(d.name.split('_')[1]))[-1]
    names = [f.name for f in last.rglob('*')]
    assert not any(n.startswith('FreshCuff_Custom') for n in names)    # no final name anywhere, sub-folders included
    assert (last / 'unverified' / 'NOT_VERIFIED_hand.stl').is_file()   # what was made stays apart, named as unverified


def test_a_released_build_has_its_files_at_the_final_place(built):
    _, b, work = built
    assert b['status'] == 'cuff_ready'
    for k in ('stl', '3mf'):
        f = Path(work) / b['files'][k]
        assert f.is_file() and f.parent.name.startswith('build_') and f.name.startswith('FreshCuff_Custom')
    d = (Path(work) / b['files']['stl']).parent
    assert not list((d / 'unverified').iterdir())                     # moved, not copied
    ver = json.loads((d / 'verification.json').read_text(encoding='utf-8'))
    assert ver['stl'] == 'FreshCuff_Custom_hand.stl'


def test_board_preparation_lists_the_confirmation_among_its_required_checks(built):
    _, _, work = built
    st = json.loads((Path(work) / 'fc_state.json').read_text(encoding='utf-8'))
    assert A.BOARD_CONFIRM in st['partial']['required_checks']


def test_thickness_upper_bound_is_reported_only_on_the_board(tmp_path):
    rep = P.build_partial(SP.write(tmp_path / 'r.ply'), tmp_path / 's.stl', 80.0, T, ref_mm=list(SP.REF_MM))
    th = _checks(rep)['partial_thickness']
    assert th['hi'] is None and th.get('method') is None


# ------------------------------------------------------------------------------------------------ reports, CLI
def test_report_names_the_thickness_used_and_the_rebuilt_solid(built):
    _, b, work = built
    html = (Path(work) / b['files']['report_html']).read_text(encoding='utf-8')
    assert 'Lowered to the height scanned at the knuckles' in html and 'Lowered to the caliper thickness' not in html
    assert 'above the top of the board' in html and 'Triangles (rebuilt hand solid, not your file)' in html
    assert 'Edges of the moving spring' in html and 'gap sampled on the STL against the rebuilt hand' in html
    assert 'thickness from the height scanned on the board' in html
    rep = json.loads((Path(work) / b['files']['report_json']).read_text(encoding='utf-8'))
    assert 'height scanned at the knuckles' in rep['partial']['what_is_assumed'] and 'height scanned on the board' in rep['notice']


def test_report_says_skipped_for_a_check_that_could_not_be_made():
    import report_html as RH
    rep = {'status': 'stopped', 'partial': {'preparation': {'checks': [{'code': 'partial_board_plate', 'ok': True, 'seen': False}]}}}
    html = RH.render(rep, 'en')
    assert 'skipped (not seen in the scan)' in html


def test_cli_refuses_board_without_partial(tmp_path, scene):
    import fc_cli
    with pytest.raises(SystemExit) as e:
        fc_cli.main([str(scene), '--out', str(tmp_path / 'o'), '--board'])
    assert e.value.code == 2
    with pytest.raises(SystemExit):
        fc_cli.main([str(scene), '--out', str(tmp_path / 'o'), '--partial', '--width-mm', '80', '--thickness-mm', '20', '--hand-seated'])


def test_cli_build_that_releases_nothing_fails(tmp_path, scene):
    import fc_cli
    code = fc_cli.main([str(scene), '--out', str(tmp_path / 'o'), '--partial', '--board', '--width-mm', str(W), '--thickness-mm', str(T),
                        '--build', '--quiet'])                    # no --hand-seated and no ring: nothing is released
    assert code == 3
    A.release()


# ------------------------------------------------------------------------------- bar edges must be scanned (R05i)
@pytest.mark.parametrize('holes', [[(46.0, 56.0, 50.0, 88.0)], [(-50.0, 50.0, 80.0, 88.0)]])
def test_a_bar_edge_without_scan_points_is_not_measured(tmp_path, holes):
    f = SB.write(tmp_path / 's.ply', seed=6, holes=holes)                 # an end / a long edge of the bar not scanned
    rep = P.build_partial(f, tmp_path / 's.stl', W, T, board=True)
    bar = rep['board']['checks']['bar']
    assert bar['ok'] is False and bar['edges_not_scanned'] > 0 and not rep['custom_ok']


def test_a_fully_scanned_bar_counts_no_unscanned_edge(tmp_path):
    rep = P.build_partial(SB.write(tmp_path / 's.ply', seed=6), tmp_path / 's.stl', W, T, board=True)
    assert rep['board']['checks']['bar']['ok'] and rep['board']['checks']['bar']['edges_not_scanned'] == 0


# ------------------------------------------------------------------------------------------------ R05i -> R05j
def test_released_3mf_names_the_object_by_its_final_name(built):
    import zipfile
    _, b, work = built
    cfg = zipfile.ZipFile(Path(work) / b['files']['3mf']).read('Metadata/model_settings.config').decode('utf-8')
    assert 'FreshCuff_Custom_hand.stl' in cfg and 'NOT_VERIFIED' not in cfg


def test_without_the_confirmation_nothing_says_it_was_confirmed(tmp_path, scene, capsys):
    import fc_cli
    code = fc_cli.main([str(scene), '--out', str(tmp_path / 'o'), '--partial', '--board', '--width-mm', str(W), '--thickness-mm', str(T),
                        '--ring-size', '4', '--build', '--quiet'])
    out = capsys.readouterr().out
    assert code == 3 and 'as you confirmed' not in out and 'NOT confirmed' in out
    assert 'Custom cuff PREVIEW, NOT released' in out and '  Custom cuff: ' not in out      # the blocked preview says so
    p = A.prepare(str(scene), str(tmp_path / 'o'), dict(OPTS))
    assert 'partial_thickness_board_ok_unconfirmed' in _codes(p) and 'partial_thickness_board_ok' not in _codes(p)
    a = A.analyze(str(tmp_path / 'o'), {})
    assert 'custom_preview_blocked' in _codes(a) and 'custom_ok' not in _codes(a)
    A.release()


@pytest.mark.parametrize('r,txt', [(0.896, '0.896'), (0.89996, '0.89996'), (0.9, '0.900'), (1.193, '1.193'),
                                   (1.2, '1.200'), (1.20004, '1.20004'), (1.19996, '1.19996')])
def test_the_ratio_is_never_shown_on_the_wrong_side_of_a_limit(r, txt):
    assert P._ratio_txt(r, (0.9, 1.2)) == txt


def test_coherence_message_shows_the_ratio_to_three_decimals_and_the_side(tmp_path, scene):
    r = P.build_partial(scene, tmp_path / 'a.stl', W, T, board=True)
    h = r['thickness_reference_mm']['value']
    cal = h / 0.896                                                       # just below 0.90
    p = A.prepare(str(scene), str(tmp_path / 'w'), dict(OPTS, thickness_mm=cal, hand_seated=True))
    m = next(x for x in p['messages'] if x['code'] == 'partial_thickness_board_bad_caliper_low')
    assert '0.896' in m['text'] and 'below' in m['text']
    A.release(tmp_path / 'w')


def test_profile_caption_uses_the_limit_of_the_mode(built):
    _, b, work = built
    html = (Path(work) / b['files']['report_html']).read_text(encoding='utf-8')
    assert '(up to 6 mm)' in html and '(up to 3 mm)' not in html


def test_json_report_says_whose_counts_and_units_they_are(built):
    _, b, work = built
    rep = json.loads((Path(work) / b['files']['report_json']).read_text(encoding='utf-8'))
    assert 'rebuilt hand solid' in rep['scan']['faces_units_of']


# ------------------------------------------------------------------------------- re-using an output folder (R05r)
def test_a_folder_from_another_version_is_prepared_again(tmp_path, scene):
    # a state written by an earlier version has no file hashes: prepare() must read the scan again, not re-use it
    work = tmp_path / 'w'
    A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True))
    sp = work / 'fc_state.json'
    st = json.loads(sp.read_text(encoding='utf-8'))
    st.pop('files_sha256')
    sp.write_text(json.dumps(st), encoding='utf-8')
    A.release()
    p = A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True))
    assert p['status'] == 'ok'
    assert json.loads(sp.read_text(encoding='utf-8')).get('files_sha256')
    a = A.analyze(str(work), {})
    assert a['status'] == 'custom_ready', _codes(a)
    A.release(work)


def test_a_withdrawn_build_is_not_left_as_the_current_record(tmp_path, scene, repo):
    work = tmp_path / 'w'
    A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True))
    A.analyze(str(work), {})
    b = A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))
    assert b['status'] == 'cuff_ready'
    first = json.loads((work / 'build.json').read_text(encoding='utf-8'))
    A.prepare(str(scene), str(work), dict(OPTS))                     # same folder, no confirmation
    a = A.analyze(str(work), {})
    assert a['status'] != 'custom_ready'
    rec = json.loads((work / 'build.json').read_text(encoding='utf-8'))
    assert rec['status'] == 'withdrawn' and rec['files'] == {}
    kept = json.loads((work / rec['previous']).read_text(encoding='utf-8'))
    assert rec['previous'].startswith('build_')                      # kept as history, next to its files
    assert kept['status'] == 'cuff_ready' and kept['files'] == first['files'] and kept['hashes'] == first['hashes']
    assert kept['result_glb'] is None and 'views_note' in kept       # the root view belongs to later runs now
    for f in first['files'].values():
        assert (work / f).is_file()                                  # nothing deleted
    assert json.loads((work / 'analysis.json').read_text(encoding='utf-8'))['status'] == a['status']
    A.release(work)


def test_records_are_withdrawn_even_without_the_state_file(tmp_path, scene, repo):
    work = tmp_path / 'w'
    A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True))
    A.analyze(str(work), {})
    assert A.build(str(work), str(repo / 'web' / 'grade'), str(repo / 'web' / 'dados'))['status'] == 'cuff_ready'
    (work / 'fc_state.json').rename(work / 'fc_state.json.moved_by_test')
    A.release()
    p = A.prepare(str(scene), str(work), dict(OPTS, width_mm=None))   # refused: no caliper width
    assert p['status'] == 'refused'
    rec = json.loads((work / 'build.json').read_text(encoding='utf-8'))
    assert rec['status'] == 'withdrawn' and (work / rec['previous']).is_file()
    assert json.loads((work / 'analysis.json').read_text(encoding='utf-8'))['status'] == 'withdrawn'
    A.release(work)


def test_partial_side_question_offers_only_readings_that_keep_the_back_of_the_hand(tmp_path, scene):
    work = tmp_path / 'w'
    p0 = A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True))
    side = p0['landmarks']['side']
    other = 'left' if side == 'right' else 'right'
    p = A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True, side=other))
    assert p['status'] == 'needs_input'
    amb = [a for a in p['landmarks']['ambiguities'] if a['kind'] == 'side']
    assert amb and len(amb[0]['candidates']) == 1
    c = amb[0]['candidates'][0]['overrides']
    assert c['side'] == side
    assert 'only the hand side can be wrong' in amb[0]['message'] and '--side %s' % side in amb[0]['message']
    assert 'back/palm reading' not in amb[0]['message'] and 'preview' not in amb[0]['message']
    p2 = A.prepare(str(scene), str(work), dict(OPTS, hand_seated=True, **c))
    assert p2['status'] == 'ok', [m['code'] for m in p2['messages']]
    A.release(work)


def test_report_lists_the_rigid_minimum_once(built):
    _, b, work = built
    html = (Path(work) / b['files']['report_html']).read_text(encoding='utf-8')
    assert html.count('<div>Rigid minimum</div>') == 1
