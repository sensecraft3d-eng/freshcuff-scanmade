// Runs the scan-board mode inside the vendored Pyodide (the browser target) under Node.js, on the synthetic scene
// of tests/synth_board.py:  node tests/run_pyodide_board.mjs [left]
// Reads the markers with the program's own reader (no OpenCV in the browser), prepares, analyses with the tried
// size 4 and builds; then checks that a hand out of the cradle releases nothing.
// Prints the key results as JSON; exit code 1 when anything is not as expected.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const PYO = resolve(REPO, 'web/pyodide') + '/';
const left = process.argv[2] === 'left';
const { loadPyodide } = await import(pathToFileURL(PYO + 'pyodide.mjs').href);
const py = await loadPyodide({ indexURL: PYO });
await py.loadPackage(['numpy', 'scipy', 'shapely', 'networkx'], { messageCallback: () => {} });
const dep = JSON.parse(readFileSync(PYO + 'manifesto_dependencias.json', 'utf8'));
py.unpackArchive(new Uint8Array(readFileSync(PYO + dep.trimesh_wheel)), 'wheel', { extractDir: '/lib/python3.12/site-packages' });
for (const d of ['/app', '/tests', '/work']) py.FS.mkdirTree(d);
py.FS.mount(py.FS.filesystems.NODEFS, { root: resolve(REPO, 'web') }, '/app');
py.FS.mount(py.FS.filesystems.NODEFS, { root: resolve(REPO, 'tests') }, '/tests');
py.globals.set('_left', left);
let out;
try {
  out = py.runPython(`
import sys, json, time
sys.path.insert(0, '/app/py'); sys.path.insert(0, '/tests')
import compat_wasm
import fc_api as A
import synth_partial as SP
import synth_board as SB
side = 'left' if _left else 'right'
f = SB.write('/work/scene.ply', side=side, seed=11)
opts = dict(partial=True, board=True, width_mm=SB.CALIPER_W, thickness_mm=SP.CALIPER_T, ring_size=4, hand_seated=True)
T = {}
t = time.time(); p = A.prepare(f, '/work/job', dict(opts)); T['prepare'] = round(time.time() - t, 1)
t = time.time(); a = A.analyze('/work/job', {}); T['analyze'] = round(time.time() - t, 1)
b = None
if a['status'] == 'custom_ready':
    t = time.time(); b = A.build('/work/job', '/app/grade', '/app/dados'); T['build'] = round(time.time() - t, 1)
f2 = SB.write('/work/out.ply', side=side, seed=12, hand_dy=6.0 if side == 'right' else -6.0)   # the hand over the wall on the little-finger side
p2 = A.prepare(f2, '/work/job2', dict(opts))
a2 = A.analyze('/work/job2', {})
b2 = A.build('/work/job2', '/app/grade', '/app/dados')
pt = p.get('partial') or {}
res = {'seconds': T, 'prepare': p['status'], 'side': (p.get('landmarks') or {}).get('side'),
       'checks': {c['code']: c['ok'] for c in pt.get('checks', [])}, 'solid': pt.get('solid_check'),
       'analyze': a['status'], 'size': a.get('recommended_size'), 'variant': (a.get('custom') or {}).get('variant'),
       'build': b and b['status'], 'verification': b and b['verification'] and b['verification']['verdict'], 'files': b and sorted(b['files']),
       'board': {k: v.get('ok') for k, v in ((pt.get('board') or {}).get('checks') or {}).items()}, 'mm_per_unit_x_units': pt.get('mm_per_unit', 0) * SB.UNITS_PER_MM,
       'hand_out_of_cradle': {'prepare': p2['status'], 'failed': sorted(c['code'] for c in (p2.get('partial') or {}).get('checks', []) if not c['ok']),
                              'analyze': a2['status'], 'build': b2['status'], 'files': b2['files']}}
json.dumps(res)
`);
} catch (e) {
  console.error(String(e && e.message || e).slice(-3000));
  process.exit(1);
}
const res = JSON.parse(out);
console.log(JSON.stringify(res, null, 1));
const ok = res.analyze === 'custom_ready' && res.build === 'cuff_ready' && res.verification === 'approved' && res.side === (left ? 'left' : 'right') &&
  res.variant === (left ? 'W82.0_L' : 'W82.0_R') && Math.abs(res.mm_per_unit_x_units - 1) < 0.003 &&
  Object.values(res.board).length === 5 && Object.values(res.board).every(Boolean) &&
  res.hand_out_of_cradle.failed.includes('partial_board_seated') && res.hand_out_of_cradle.analyze === 'standard_only' &&
  res.hand_out_of_cradle.build !== 'cuff_ready' && Object.keys(res.hand_out_of_cradle.files).length === 0;
process.exit(ok ? 0 : 1);
