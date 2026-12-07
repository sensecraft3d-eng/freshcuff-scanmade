# FreshCuff ScanMade

**Turn a 3D scan of your hand into a custom, 3D-printable FreshCuff, right in your browser. FreshCuff ScanMade never uploads your scan.** (A phone scanning app may process your photos on its own servers before you get the scan file.)

**[Try it online](https://sensecraft3d-eng.github.io/freshcuff-scanmade/)** · [Full-hand scan](docs/SCANNING.md) · [Scan at home with a phone](https://sensecraft3d-eng.github.io/freshcuff-scanmade/home-scan/) ([video](https://youtu.be/_7uAqSdcmOY)) · [How to print it](#printing-your-cuff) · [How it works](docs/METHOD.md) · [What has been validated](docs/VALIDATION.md) · [Give feedback](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=fit-feedback.yml)

<p align="center">
  <img src="docs/img/01-landmarks.png" width="32%" alt="The sample hand scan with the detected knuckle line and the band where the cuff sits">
  <img src="docs/img/02-sizes.png" width="32%" alt="Comparison of the hand band with the seven standard cuff sizes">
  <img src="docs/img/03-result.png" width="32%" alt="The generated custom cuff on the hand, coloured by the predicted gap">
</p>

## What FreshCuff is

- **One person, one cuff.** FreshCuff is for a person with a weak grip who cannot hold a hairbrush, a comb or a bath sponge. This person wears one cuff around the palm, just behind the knuckles. The hand stays open.
- **Several heads.** The cuff holds one head at a time: a soft brush, a comb, a sponge basket, or the person's own hairbrush in the universal head. The same person changes the head with one hand, at a wall station. Each person has their own cuff and their own heads.
- **A scan is optional.** FreshCuff comes in seven standard sizes, with printable sizing rings, on [MakerWorld](https://makerworld.com/en/models/3595433). No scan is needed for those. A scan only shapes the cuff closer to the back of one hand.

FreshCuff is my entry for the FreshStart brief of MakerWorld's *Make for Good* accessibility contest. FreshCuff ScanMade, this repository, is its scan part.

## Choose your path

| What you have | What to do | What you get |
|---|---|---|
| **No scan** | Print the sizing rings from [MakerWorld](https://makerworld.com/en/models/3595433) and pick the ring that fits | A standard cuff, size 1 to 7 |
| **A scan of the whole hand**, as one closed mesh (handheld scanner, or a phone app that gives a closed mesh) | Open the [web app](https://sensecraft3d-eng.github.io/freshcuff-scanmade/) and load the scan. Nothing to install. [How to scan](docs/SCANNING.md) | A check against all seven sizes. A custom cuff only if every check passes and the cuff opening is in the custom range. For a custom cuff, measure around your palm at the knuckles with your thumb outside the tape, and enter the measurement in centimetres in the app |
| **Only a phone scan of the back of the hand**, in colour | Use this path if the size 4 sizing ring fits. Print the [scan board](cad/scan_board/README.md), scan the hand on it with a free phone app such as KIRI Engine, and run the command line. [Step-by-step guide](https://sensecraft3d-eng.github.io/freshcuff-scanmade/home-scan/) | A custom cuff only if every check passes. You also need the sizing rings and two caliper measurements: the width and the thickness of the hand at the knuckles. The sizing rings give the size; the scan shapes the spring |

The custom range is narrow for now: a cuff opening 80–84 mm wide, which is size 4. (This is the width of the cuff opening, not a measurement of the hand.) For every other hand, and whenever a check fails, no custom cuff is made: try the sizing rings, and use a standard cuff only if its ring fits.

<p align="center">
  <img src="docs/img/05-scan-board.png" width="60%" alt="The printed scan board for the right hand: a flat plate with four coded square markers, a black bar, and a cradle where the palm rests">
</p>
<p align="center"><em>Drawing of the right-hand scan board, made from the print files. This is the board I printed and used: the hand rests in the cradle while a phone takes the photos. The left-hand board has been checked only with computer-generated scans.</em></p>

> [!WARNING]
> **Experimental. Worn by one person so far: me, the designer.**
> - **Custom cuffs from a full scan** have been checked **in CAD only** (geometry against the scan). Nobody has worn one yet.
> - **Custom cuffs from a phone scan on the scan board** ([partial scans](docs/PARTIAL_SCANS.md)) have been tried on one hand only, my right hand: five versions from one scan while the spring was tuned. I judged fit, grip and how well they stayed on by feel. I have no wear-test results from anyone else.
> - **My own lab scan could not be used.** My right hand was scanned at IPELab (UFG) with an EinScan Rigil, free of charge. The files came as two separate meshes, back and palm, and the app needs one closed mesh. That is why the phone-scan mode exists. Details in [docs/VALIDATION.md](docs/VALIDATION.md).
> - **FreshCuff is not a medical device.** Always dry-fit first, stop if anything hurts or feels too tight, and check the skin after use. If you have fragile skin, poor sensation or circulation problems, ask a clinician (for example an occupational therapist) before using it.
> - If you have a hand scan and try the app, **your feedback is very welcome**. See [Feedback](#feedback).

## What it does

The steps below are for a **full scan** of the hand (the browser app, or the command line). A phone scan of only the back of the hand goes through the command line in partial mode, and some steps differ there: the width is the opening of the standard size you tried with the sizing rings, on the scan board only the spring moves (by up to 6 mm), and the cuff is checked against the hand rebuilt from the scan. See [docs/PARTIAL_SCANS.md](docs/PARTIAL_SCANS.md).

1. **Reads your scan.** STL, OBJ, PLY or GLB (also a single-file glTF or a text-based USDZ), in any orientation. It works out the units (metres, centimetres or millimetres), whether it is a left or right hand, which side is the back of the hand, and where the knuckles and thumb are. You see the result in 3D and can correct it before going on.
2. **Finds the band.** This is the 26 mm strip just behind the knuckles where the cuff sits. The app samples it at five cross-sections.
3. **Compares all seven standard sizes.** Each size is seated rigidly on the band, and the app reports which ones fit. It recommends a size only if that size passed the check; if none did, it says so and suggests the printable sizing rings.
4. **Builds a custom cuff if your hand is in the custom range.** The range is an opening width of 80–84 mm, around size 4. The app picks the width in 0.5 mm steps and lowers the spring face by up to 3 mm to follow the back of your hand. The outside of the cuff, with the logo, stays the same as the standard cuff. Outside that range it points you to a standard size that passed the check, if there is one.
5. **Checks the cuff and hands you the files.** The finished solid must pass manufacturing checks, and it is checked again against your scan. Only then do you get a Bambu Studio project (`.3mf`, PETG, ready for the P1S and easy to switch to another printer), the `.stl` and a printable fit report. A custom cuff has an **R** or **L** and an arrow pointing to the fingers engraved on it.

## Why fit from a scan?

Two hands with the same knuckle width can have quite different backs: one flat, one strongly arched, one sloping toward the thumb. A tape measure cannot see that, so a standard size can sit well on one of those hands and leave a gap or a pressure point on the other. In an earlier one-hand study I did this by hand on the hand scan shared with MakerWorld's PaddleUp brief. In that CAD study I counted the sampled positions where the gap between the spring and the hand model was 0.5 mm or less; contact and overlap between the rigid models counted too. The result was 73% for the cuff shaped to that hand. The four standard sizes that could seat the hand model, sizes 4 to 7, ranged from 0% to 8%. The hand model could not seat in sizes 1 to 3. This app automates that method. Details are in [docs/METHOD.md](docs/METHOD.md).

## Privacy

- Everything runs **in your browser**: Python compiled to WebAssembly ([Pyodide](https://pyodide.org)), loaded from the same site.
- **There is no server, no upload, no account, no analytics and no cookies.** Your scan is read from your disk into the page's memory and is gone when you close the tab.
- The app loads all its code and data from its own site and contacts no other server. You can check this in your browser's developer tools (Network tab).
- The offline launcher and the command-line tool work the same way, entirely on your computer.

See [PRIVACY.md](PRIVACY.md).

## Quick start

### 1. Online (nothing to install)

Open **<https://sensecraft3d-eng.github.io/freshcuff-scanmade/>** in a recent Chrome, Edge or Firefox on a desktop or laptop computer. Then either:

- click **Try with a sample hand** to see the whole process on a public scan, or
- choose your own scan file, check the detected landmarks, and follow the steps.

The first visit downloads roughly 40–50 MB: the Python runtime and the cuff geometry. Your browser caches it for later visits. On the sample hand, a full run (read, check, fit and build) takes about one minute in Chrome on a modest two-core machine. Larger scans take longer.

### 2. Offline on your computer

Download the repository: **Code → Download ZIP** on GitHub, then unzip it. Double-click the launcher for your system:

| System | Launcher |
|---|---|
| Windows | `launchers/FreshCuff-ScanMade-Windows.bat` |
| macOS | `launchers/FreshCuff-ScanMade-macOS.command` (first time: right-click → Open) |
| Linux | `launchers/freshcuff-scanmade-linux.sh` |

The launcher starts a small web server on your own computer (`127.0.0.1`) and opens the app in your browser. It needs Python 3.8 or newer. If you do not have Python, use the online version. It is the same app. More in [launchers/README.md](launchers/README.md).

### 3. Command line (for makers and developers)

First make and activate a private Python environment (`.venv`) in the repository folder, as shown in step 8 of [docs/HOME_SCAN.md](docs/HOME_SCAN.md). Run the commands below inside it.

```bash
python -m pip install numpy scipy shapely trimesh matplotlib networkx
python fc_cli.py examples/Artec_Hand.ply --out out/artec --side auto --tape-cm 18.2 --build
```

The CLI uses the same Python code as the web app and writes the same files: report, `.3mf` and `.stl`. Run `python fc_cli.py --help` for all options.

### 4. Phone scan of the back of the hand (command line)

Inside the same `.venv`:

```bash
python fc_cli.py scan.obj --out out/attempt1 --partial --board --hand-seated --ring-size 4 --width-mm 79 --thickness-mm 27.9 --build
```

Use a new output folder for every attempt, and use only the files listed by a run that ends in `BUILD  status: cuff_ready`. This is partial mode, for a phone scan taken with the hand resting on the printed scan board. You need the board, the size you tried with the sizing rings, and two caliper measurements of the hand. Step by step, from printing the board to the cuff file: [docs/HOME_SCAN.md](docs/HOME_SCAN.md). Every check: [docs/PARTIAL_SCANS.md](docs/PARTIAL_SCANS.md).

## Scanning your hand

This section is for a **full scan** of the hand (the browser app). A phone scan of only the back of the hand, on the scan board or with a ruler, goes through the command line instead, with a caliper and the size you tried with the sizing rings in place of the tape: see [docs/PARTIAL_SCANS.md](docs/PARTIAL_SCANS.md).

You can use a phone app (Polycam, Scaniverse, KIRI Engine, Heges, 3d Scanner App) or a handheld scanner (EinScan, Revopoint, Creality, Bambu Lab S1). The pose matters most:

- open, relaxed hand;
- fingers straight, with a small gap between them;
- thumb held away from the palm;
- straight wrist;
- about 5 cm of forearm in the scan.

The band behind the knuckles must be complete all the way round. Also measure around your knuckles with a soft tape in the same pose. The app needs it before it builds a custom cuff: it confirms the scan's scale.

Full guide: **[docs/SCANNING.md](docs/SCANNING.md)**.

## Printing your cuff

<p align="center"><img src="docs/img/04-print-orientation.png" width="90%" alt="The custom cuff standing on one edge of the band on the build plate, and the two teardrop-shaped screw holes with their tips pointing up"></p>

The `.3mf` is a ready Bambu Studio project. **Open it and print it as placed. Do not rotate it.**

- **Orientation:** the cuff stands on one edge of the band, with the opening facing up.
- **Teardrop holes, tip up:** the two latch-plate screw holes are teardrop-shaped so they print without support. Their tip must point **up**. If it points down or sideways, the cuff has been rotated.
- **No brim, no supports.**
- **PETG**, 0.4 mm nozzle, 0.20 mm layers, 4 walls, 15% gyroid infill, textured PEI plate.
- **Keep the 100% infill modifier** around the fastener housings and the seam painting. Both are part of the 3MF.
- **Another slicer?** Import the `.stl`. It is already in the print orientation (flat band edge at z = 0, teardrop tips toward +z). Do not re-orient it, and add a 100% infill modifier around the fastener housings.
- **After printing:** clear any strings from the narrow slot behind the spring leaf, so the leaf moves freely.

Full checklist, other Bambu Lab printers and checks before handing the cuff over: **[docs/MAKER_GUIDE.md](docs/MAKER_GUIDE.md)**.

## Documentation

| Document | For |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | People who will wear a cuff, and their helpers |
| [docs/MAKER_GUIDE.md](docs/MAKER_GUIDE.md) | Makers: printing, post-processing, assembly, checks before handing over |
| [docs/SCANNING.md](docs/SCANNING.md) | How to scan the whole hand (full scan, for the browser app) |
| [docs/HOME_SCAN.md](docs/HOME_SCAN.md) | Step by step: scan the back of your hand at home with a phone and the printed scan board |
| [docs/METHOD.md](docs/METHOD.md) | How the analysis and the cuff generation work |
| [docs/VALIDATION.md](docs/VALIDATION.md) | What has been verified, what has not, and the validation plan |
| [cad/README.md](cad/README.md) | CAD sources and how to regenerate the solids |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute code, data or feedback |

## Validation status

| Checked | Status |
|---|---|
| Generated solid passes the manufacturing checks (wall and spring thickness, slot, single watertight body, fasteners untouched) | Yes, automatically, on every cuff |
| Generated cuff re-checked against the scan | Yes, automatically, on every cuff (partial scans: against the hand rebuilt from the scan, see [PARTIAL_SCANS](docs/PARTIAL_SCANS.md)) |
| Browser gives the same result as desktop Python | Yes, on the sample scan |
| Browser solid vs full CAD rebuild | Yes. On the sample scan (current release, W 82.0 mm), 99% of the surface is within 0.014 mm |
| **Worn by a real person** | Only custom cuffs from the scan board, on one hand (mine), five versions while the spring was tuned. Not measured, not tried on anyone else. See the [validation plan](docs/VALIDATION.md#validation-plan) |

## Words used here

| Word | Meaning |
|---|---|
| Cuff | The printed ring worn around the palm, just behind the knuckles |
| Head | A tool that locks onto the cuff: soft brush, comb, sponge basket or universal head. One person changes heads; heads are not fixed to the cuff |
| Latch plate | The plate under the cuff that holds the head |
| Wall station | The holder on the wall where a head waits. The person slides the cuff in to take the head, and pushes the head back in to leave it |
| Sizing rings | Seven quick-to-print rings used to find the standard size |
| Spring | The flexible leaf of the cuff that rests on the back of the hand. A custom cuff reshapes it; in scan board mode it is the only part that changes |
| Band | The 26 mm strip of the hand, just behind the knuckles, where the cuff sits |
| Scan board | The printed plate the hand rests on during a phone scan. It gives the scale and the position of the hand |
| Full scan / partial scan | A closed mesh of the whole hand / a phone scan of only the back of the hand |

## How the code was written

I designed FreshCuff and decided what this app should do and what it must refuse to do. Most of the code in this repository was written with AI coding assistants (Claude and GPT), working under my direction. Before each release, a second AI model reviewed the code, and the automated tests in this repository had to pass. The commit history shows this: commits written with an assistant carry a `Co-Authored-By` line.

AI-written code can be wrong in ways that tests do not catch. What has been checked, what has been tried on a real hand and what has not is in [docs/VALIDATION.md](docs/VALIDATION.md). If you find a mistake, please [open a bug report](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=bug.yml).

## Licence

| Part | Licence | In short |
|---|---|---|
| Source code | [PolyForm Noncommercial 1.0.0](LICENSE) | Free to use, change and share for any non-commercial purpose |
| CAD, geometry and generated cuffs (`cad/`, `web/grade/`, `web/dados/`, your generated `.stl`/`.3mf`) | [CC BY-NC-SA 4.0](LICENSE-CAD.md) | Free to print, remix and share non-commercially, with credit, under the same licence |
| Sample scan, Python runtime, three.js, Inter font | Their own licences | See [NOTICE.md](NOTICE.md) |

Printing a cuff for yourself or for someone you help, without charging, is fine. **Selling prints** needs a commercial licence. SenseCraft offers one through its MakerWorld membership (see the [model page](https://makerworld.com/en/models/3595433)). For other commercial use, please ask in an issue.

## Credits

- **Design and app:** Pedro, [SenseCraft](https://makerworld.com/en/models/3595433). Code written with AI coding assistants; see [How the code was written](#how-the-code-was-written).
- **Sample scan:** "Hand" by Artec 3D, <https://www.artec3d.com/3d-models/hand>. The downloaded file states CC BY 3.0; Artec's page now lists CC BY 4.0. Details in [NOTICE.md](NOTICE.md).
- **Anatomical data:** the CeTI-Age hand-scan dataset by Muschter et al., CC0 (<https://doi.org/10.6084/m9.figshare.23502060.v1>), used to shape the standard cuff's spring.
- **Software:** Pyodide, NumPy, SciPy, Shapely/GEOS, trimesh, Matplotlib, NetworkX, three.js, OpenCascade/OCP and the Inter typeface. See [NOTICE.md](NOTICE.md).
- **Contest:** MakerWorld *Make for Good*. Thanks to the evaluators whose scans and comments shaped this work.

To cite this project, use [CITATION.cff](CITATION.cff) (GitHub shows a "Cite this repository" button).

## Feedback

The most useful thing you can do is try it and tell me what happened.

- **Fit feedback:** [open a fit report](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=fit-feedback.yml). It is a short form: scanner, size, what you saw on a dry fit. Reports are public. A written description is the best report. If you also attach a copy of the report (`.json`), edit the copy first: it holds your measurements, the original name of your scan file (`scan.file`) and a hash of the scan in two places (`scan.sha256` and `parameters.manifesto.scan_sha256`). Remove those fields, and any measurement you prefer to keep private; renaming the file does not remove them. **Do not attach your scan** unless you really want to share it publicly.
- **Bugs:** [open a bug report](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=bug.yml).
- **Security problems:** see [SECURITY.md](SECURITY.md).
