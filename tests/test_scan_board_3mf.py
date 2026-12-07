"""The ready Bambu Studio projects of the scan board (cad/scan_board/*_P1S_two_colours.3mf) carry the same geometry as
the published STL files, with the markers on filament 2 and stock printer and filament profiles."""
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import trimesh
from scipy.spatial import cKDTree

D = Path(__file__).resolve().parents[1] / 'cad' / 'scan_board'
NS = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02',
      'p': 'http://schemas.microsoft.com/3dmanufacturing/production/2015/06'}
# Where each STL sits on the 256 x 256 bed of the project (the STL files are in board coordinates).
SHIFT = {'right': (123.0, 144.0, 0.0), 'left': (123.0, 124.0, 0.0)}
PEG_SHIFT = (128.0, 17.0, 0.0)


def _mat(t):
    v = [float(x) for x in t.split()]
    m = np.eye(4)
    m[:3, :3] = np.array(v[:9]).reshape(3, 3).T
    m[:3, 3] = v[9:12]
    return m


def _parts(path):
    """{part name: (mesh in bed coordinates, extruder or None)} from a Bambu Studio project."""
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read('3D/3dmodel.model'))
    cfg = z.read('Metadata/model_settings.config').decode('utf-8')
    names, extruders = {}, {}
    for pid, body in re.findall(r'<part id="(\d+)"[^>]*>(.*?)</part>', cfg, re.S):
        names[pid] = re.search(r'key="name" value="([^"]*)"', body).group(1)
        e = re.search(r'key="extruder" value="(\d+)"', body)
        extruders[pid] = int(e.group(1)) if e else None
    obj_extruder = {oid: int(e) for oid, e in re.findall(r'<object id="(\d+)">\s*<metadata key="name" value="[^"]*"/>\s*'
                                                         r'<metadata key="extruder" value="(\d+)"/>', cfg)}
    items = {i.get('objectid'): _mat(i.get('transform')) for i in root.find('m:build', NS)}
    out = {}
    for obj in root.find('m:resources', NS):
        for comp in obj.find('m:components', NS):
            sub = ET.fromstring(z.read(comp.get('{%s}path' % NS['p']).lstrip('/')))
            mesh = sub.find('.//m:mesh', NS)
            v = np.array([[float(x.get(k)) for k in 'xyz'] for x in mesh.find('m:vertices', NS)])
            f = np.array([[int(x.get(k)) for k in ('v1', 'v2', 'v3')] for x in mesh.find('m:triangles', NS)])
            m = trimesh.Trimesh(v, f, process=False)
            m.apply_transform(items[obj.get('id')] @ _mat(comp.get('transform')))
            pid = comp.get('objectid')
            out[names[pid]] = (m, extruders[pid] or obj_extruder[obj.get('id')])
    return z, out


@pytest.mark.parametrize('side', ['right', 'left'])
def test_project_matches_the_stl_files(side):
    z, parts = _parts(D / f'scan_board_{side}_P1S_two_colours.3mf')
    assert set(parts) == {f'Scan board ({side} hand)', 'Markers and bar (black)', 'Thumb peg'}
    expected = {f'Scan board ({side} hand)': (f'scan_board_{side}_base.stl', SHIFT[side], 1),
                'Markers and bar (black)': (f'scan_board_{side}_inlay.stl', SHIFT[side], 2),
                'Thumb peg': ('scan_board_thumb_peg.stl', PEG_SHIFT, 1)}
    for name, (stl, shift, extruder) in expected.items():
        mesh, ext = parts[name]
        ref = trimesh.load(D / stl)
        ref.apply_translation(shift)
        assert ext == extruder, name
        assert np.allclose(mesh.bounds, ref.bounds, atol=0.01), (name, mesh.bounds, ref.bounds)
        assert abs(mesh.area - ref.area) <= 1e-4 * ref.area, name
        # Bambu Studio drops degenerate triangles on import, so the vertices are compared, not the triangle count:
        # every vertex of the project is a vertex of the STL, and nearly every STL vertex is in the project.
        d_in, _ = cKDTree(ref.vertices).query(mesh.vertices)
        d_back, _ = cKDTree(mesh.vertices).query(ref.vertices)
        assert d_in.max() < 1e-3, (name, d_in.max())
        assert np.mean(d_back < 1e-3) > 0.99, (name, np.mean(d_back < 1e-3))
    # The board stays clear of the excluded corner of the P1S bed (18 x 28 mm at the front left).
    board = parts[f'Scan board ({side} hand)'][0]
    assert board.bounds[0][1] >= 28.0 and board.bounds[1][0] <= 256.0 and board.bounds[1][1] <= 256.0


@pytest.mark.parametrize('side', ['right', 'left'])
def test_project_uses_stock_profiles(side):
    z = zipfile.ZipFile(D / f'scan_board_{side}_P1S_two_colours.3mf')
    d = json.loads(z.read('Metadata/project_settings.config'))
    assert d['printer_settings_id'] == 'Bambu Lab P1S 0.4 nozzle'
    assert d['filament_settings_id'] == ['Generic PLA', 'Generic PLA']
    assert d['filament_colour'] == ['#FFFFFF', '#161616']
    assert d['enable_prime_tower'] == '0' and d['top_shell_layers'] == '5' and d['wall_loops'] == '3'
    assert d['layer_height'] == '0.2' and d['sparse_infill_density'] == '15%'
    text = json.dumps(d)
    assert 'Panda' not in text and 'SC produto' not in text
