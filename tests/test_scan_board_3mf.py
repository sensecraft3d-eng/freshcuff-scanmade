"""The ready Bambu Studio projects of the scan board (cad/scan_board/*_P1S_two_colours.3mf) carry the same geometry as
the published STL files: two printable objects, the board with the black inlay as a part of it (filament 2) and the
loose thumb peg, inside the printable area of the profile, with stock printer, process and filament profiles."""
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import trimesh
from scipy.spatial import cKDTree
from shapely.geometry import Polygon, box

D = Path(__file__).resolve().parents[1] / 'cad' / 'scan_board'
NS = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02',
      'p': 'http://schemas.microsoft.com/3dmanufacturing/production/2015/06'}
# Where each STL sits on the plate of the project (the STL files are in board coordinates).
SHIFT = {'right': (123.0, 144.0, 0.0), 'left': (123.0, 124.0, 0.0)}
PEG_SHIFT = (128.0, 17.0, 0.0)


def _mat(t):
    v = [float(x) for x in t.split()]
    m = np.eye(4)
    m[:3, :3] = np.array(v[:9]).reshape(3, 3).T
    m[:3, 3] = v[9:12]
    return m


def _poly(points):
    return Polygon([tuple(float(c) for c in p.split('x')) for p in points])


def _project(side):
    """Printable objects of the project: [(object name, {part name: (mesh on the plate, extruder)})], and settings."""
    z = zipfile.ZipFile(D / f'scan_board_{side}_P1S_two_colours.3mf')
    root = ET.fromstring(z.read('3D/3dmodel.model'))
    cfg = z.read('Metadata/model_settings.config').decode('utf-8')
    objects_cfg = {}
    for oid, body in re.findall(r'<object id="(\d+)">(.*?)</object>', cfg, re.S):
        head = body.split('<part')[0]
        name = re.search(r'key="name" value="([^"]*)"', head).group(1)
        ext = int(re.search(r'key="extruder" value="(\d+)"', head).group(1))
        parts = {}
        for pid, pbody in re.findall(r'<part id="(\d+)"[^>]*>(.*?)</part>', body, re.S):
            e = re.search(r'key="extruder" value="(\d+)"', pbody)
            parts[pid] = (re.search(r'key="name" value="([^"]*)"', pbody).group(1), int(e.group(1)) if e else ext)
        objects_cfg[oid] = (name, parts)
    items = [i for i in root.find('m:build', NS)]
    assert all(i.get('printable') == '1' for i in items)
    out = []
    for item in items:
        oid = item.get('objectid')
        obj = [o for o in root.find('m:resources', NS) if o.get('id') == oid][0]
        name, parts_cfg = objects_cfg[oid]
        comps = list(obj.find('m:components', NS))
        # One component per configured part, no duplicate: a duplicate name would hide a part in the dictionary below.
        assert sorted(c.get('objectid') for c in comps) == sorted(parts_cfg), (name, [c.get('objectid') for c in comps])
        assert len({parts_cfg[c.get('objectid')][0] for c in comps}) == len(comps), name
        parts = {}
        for comp in comps:
            sub = ET.fromstring(z.read(comp.get('{%s}path' % NS['p']).lstrip('/')))
            # The mesh of the object the component points to, not the first mesh of the file.
            target = [o for o in sub.find('m:resources', NS) if o.get('id') == comp.get('objectid')]
            assert len(target) == 1, (name, comp.get('objectid'))
            mesh = target[0].find('m:mesh', NS)
            v = np.array([[float(x.get(k)) for k in 'xyz'] for x in mesh.find('m:vertices', NS)])
            f = np.array([[int(x.get(k)) for k in ('v1', 'v2', 'v3')] for x in mesh.find('m:triangles', NS)])
            m = trimesh.Trimesh(v, f, process=False)
            m.apply_transform(_mat(item.get('transform')) @ _mat(comp.get('transform')))
            pname, ext = parts_cfg[comp.get('objectid')]
            parts[pname] = (m, ext)
        out.append((name, parts))
    return z, out, json.loads(z.read('Metadata/project_settings.config'))


def _same_mesh(mesh, ref, name):
    assert np.allclose(mesh.bounds, ref.bounds, atol=0.01), (name, mesh.bounds, ref.bounds)
    assert abs(mesh.area - ref.area) <= 1e-4 * ref.area, name
    # Bambu Studio drops degenerate triangles on import, so the vertices are compared, not the triangle count:
    # every vertex of the project is a vertex of the STL, and nearly every STL vertex is in the project.
    d_in, _ = cKDTree(ref.vertices).query(mesh.vertices)
    d_back, _ = cKDTree(mesh.vertices).query(ref.vertices)
    assert d_in.max() < 1e-3, (name, d_in.max())
    assert np.mean(d_back < 1e-3) > 0.99, (name, np.mean(d_back < 1e-3))


@pytest.mark.parametrize('side', ['right', 'left'])
def test_project_matches_the_stl_files(side):
    _, objects, d = _project(side)
    assert [o[0] for o in objects] == [f'Scan board ({side} hand)', 'Thumb peg']
    board, peg = objects[0][1], objects[1][1]
    assert set(board) == {f'Scan board ({side} hand)', 'Markers and bar (black)'}
    assert set(peg) == {'Thumb peg'}
    expected = [(board, f'Scan board ({side} hand)', f'scan_board_{side}_base.stl', SHIFT[side], 1),
                (board, 'Markers and bar (black)', f'scan_board_{side}_inlay.stl', SHIFT[side], 2),
                (peg, 'Thumb peg', 'scan_board_thumb_peg.stl', PEG_SHIFT, 1)]
    for parts, name, stl, shift, extruder in expected:
        mesh, ext = parts[name]
        ref = trimesh.load(D / stl)
        ref.apply_translation(shift)
        assert ext == extruder, name
        _same_mesh(mesh, ref, name)
    # Every object inside the printable area of the profile and clear of its excluded area.
    area, excluded = _poly(d['printable_area']), _poly(d['bed_exclude_area'])
    for name, parts in objects:
        for m, _ in parts.values():
            (x0, y0, z0), (x1, y1, z1) = m.bounds
            footprint = box(x0, y0, x1, y1)
            assert area.contains(footprint) and not footprint.intersects(excluded), name
            assert z0 >= -1e-6 and z1 <= float(d['printable_height']), name


@pytest.mark.parametrize('side', ['right', 'left'])
def test_project_uses_stock_profiles(side):
    z, _, d = _project(side)
    assert d['printer_settings_id'] == 'Bambu Lab P1S 0.4 nozzle'
    assert d['inherits_group'][0] == '0.20mm Standard @BBL X1C'
    assert d['filament_settings_id'] == ['Generic PLA', 'Generic PLA']
    assert d['filament_colour'] == ['#FFFFFF', '#161616']
    assert d['curr_bed_type'] == 'Textured PEI Plate'
    assert d['layer_height'] == '0.2' and d['wall_loops'] == '3' and d['top_shell_layers'] == '5'
    assert d['sparse_infill_density'] == '15%' and d['sparse_infill_pattern'] == 'gyroid'
    assert d['enable_prime_tower'] == '0' and d['enable_support'] == '0' and d['brim_type'] == 'auto_brim'
    # No personal preset, no local path and no Portuguese working names left in any text file of the project.
    for n in z.namelist():
        if n.endswith(('.config', '.model', '.json', '.xml', '.rels')):
            t = z.read(n).decode('utf-8', 'replace')
            for word in ('Panda', 'SC produto', 'GB01', 'branco', 'preto', 'direita', 'esquerda', 'Users\\', 'E:\\'):
                assert word not in t, (n, word)
