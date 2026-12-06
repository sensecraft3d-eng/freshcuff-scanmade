// Runs the partial-scan mode inside the vendored Pyodide (the browser target) under Node.js, on the synthetic scene
// of tests/synth_partial.py:  node tests/run_pyodide_partial.mjs [left]
// Prepares, analyses with the tried size 4 and builds; then checks that a refused preparation withdraws the cuff.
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
f = SP.write('/work/scene.ply', left=bool(_left), seed=11)
opts = dict(partial=True, width_mm=80.0, thickness_mm=SP.CALIPER_T, ref_mm=list(SP.REF_MM), ring_size=4)
T = {}
t = time.time(); p = A.prepare(f, '/work/job', dict(opts)); T['prepare'] = round(time.time() - t, 1)
t = time.time(); a = A.analyze('/work/job', {}); T['analyze'] = round(time.time() - t, 1)
b = None
if a['status'] == 'custom_ready':
    t = time.time(); b = A.build('/work/job', '/app/grade', '/app/dados'); T['build'] = round(time.time() - t, 1)
p2 = A.prepare(f, '/work/job', dict(partial=True))          # refused: no measures
b2 = A.build('/work/job', '/app/grade', '/app/dados')
a2 = A.analyze('/work/job', {})
pt = p.get('partial') or {}
res = {'seconds': T, 'prepare': p['status'], 'side': (p.get('landmarks') or {}).get('side'),
       'checks': {c['code']: c['ok'] for c in pt.get('checks', [])}, 'solid': pt.get('solid_check'),
       'analyze': a['status'], 'size': a.get('recommended_size'), 'variant': (a.get('custom') or {}).get('variant'),
       'build': b and b['status'], 'verification': b and b['verification'] and b['verification']['verdict'], 'files': b and sorted(b['files']),
       'after_refused_prepare': {'prepare': p2['status'], 'build': b2['status'], 'files': b2['files'], 'analyze': a2['status'],
                                 'analyze_codes': [m['code'] for m in a2['messages']]}}
json.dumps(res)
`);
} catch (e) {
  console.error(String(e && e.message || e).slice(-3000));
  process.exit(1);
}
const res = JSON.parse(out);
console.log(JSON.stringify(res, null, 1));
const ok = res.analyze === 'custom_ready' && res.build === 'cuff_ready' && res.verification === 'approved' && res.side === (left ? 'left' : 'right') &&
  res.variant === (left ? 'W82.0_L' : 'W82.0_R') && res.after_refused_prepare.prepare === 'refused' && res.after_refused_prepare.build === 'stopped' &&
  Object.keys(res.after_refused_prepare.files).length === 0 && res.after_refused_prepare.analyze === 'refused';
process.exit(ok ? 0 : 1);
