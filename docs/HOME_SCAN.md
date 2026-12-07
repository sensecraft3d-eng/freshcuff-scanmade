# Scan your hand at home with a phone and the scan board

This is the step-by-step version of [PARTIAL_SCANS.md](PARTIAL_SCANS.md). It explains how I scan the back of a hand
at home with a phone, a printed scan board and a caliper, and how to turn that scan into a custom cuff. The technical
details and every check are in [PARTIAL_SCANS.md](PARTIAL_SCANS.md).

**Easier to read on the website:** [https://sensecraft3d-eng.github.io/freshcuff-scanmade/home-scan/](https://sensecraft3d-eng.github.io/freshcuff-scanmade/home-scan/), with the photos, the download buttons and the commands to copy.

**Video guide (5 min 36 s):** the same steps on [YouTube](https://youtu.be/_7uAqSdcmOY).

> **Before you start**
>
> - **You do not need a scan to use FreshCuff.** The seven standard sizes, with printed sizing rings, are on
>   [MakerWorld](https://makerworld.com/en/models/3595433).
> - **Custom cuffs from the board exist for size 4 only.** If the size 4 sizing ring is not the one that fits you
>   snug, print your standard size and stop here.
> - **Experimental.** I have made custom cuffs this way for one hand only, my right hand. Always dry-fit the cuff with
>   someone to help, and stop if anything pinches or slips. Not a medical device.

<p align="center"><img src="img/05-scan-board.png" width="60%" alt="The printed scan board for the right hand: a flat plate with four coded square markers in the corners, a black bar, texture dots, a cradle where the palm rests and a thin blade that goes between the middle and ring fingers"></p>
<p align="center"><em>Drawing of the right-hand scan board, made from the print files.</em></p>

## What the scan does, and what it does not

This is for the scan board. Without the board, two things differ: see [Without the board](#without-the-board).

- **The sizing ring decides the opening of the cuff.** Nothing measured in the scan changes its width.
- **The scan shapes only the spring face**, the part of the cuff that rests on the back of the hand. The rest of the
  cuff stays as in the standard size, so the slot behind the spring grows and the spring keeps room to move.
- **The palm is not scanned.** The program rebuilds it from the height of your hand on the board. Your caliper
  measurements check the scan: the width also fits the rebuilt hand to your real width, and the thickness checks the
  height that was scanned.

## What you need

| Item | Notes |
| --- | --- |
| A 3D printer that prints **two colours** | The markers on the board are black, inlaid in a white plate. A printer with an AMS or another multi-material unit does it. A one-colour printer cannot print the board: see [Without the board](#without-the-board) |
| A build plate with room for the board, **236 x 200 mm** | With the thumb peg beside it, the parts take 236 x 222 mm, before any brim. I used a Bambu Lab P1S (256 x 256 mm). On a smaller plate, print the peg on its own, and check in the slicer that the board clears any excluded area of your plate |
| White and black **PLA**, about 110 g and 6 g | |
| The **sizing rings** from [MakerWorld](https://makerworld.com/en/models/3595433) | They tell you whether size 4 fits you |
| A **caliper** | For the width and the thickness of the hand at the knuckles |
| A **phone** with **[KIRI Engine](https://www.kiriengine.app/)**, a free photo-scan app for Android and iOS | Its **Photo Scan** mode is free, with a free account: up to 150 photos per scan. Steps 6 and 7 show how I use it. Other apps may work if they export OBJ with its texture image; I have not tried them |
| **A second person** to take the photos | Strongly recommended. My scan taken with one hand was refused, and the one taken by someone else passed |
| A **computer** with **Python 3.13** | The phone-scan mode runs on the command line only for now. I ran these steps with Python 3.13, from [python.org](https://www.python.org/downloads/) |

**Privacy.** KIRI Engine processes your photos on its own servers: read its
[privacy policy](https://www.kiriengine.app/privacy-policy) before you scan, and keep the project private if the app
offers a visibility setting. Once you have exported the model, FreshCuff ScanMade works only on your computer and
uploads nothing.

## Step 1. Check your size with the rings

Print the sizing rings and try them as explained on the MakerWorld page. Continue only if **size 4** is the one that
fits you snug.

## Step 2. Print the scan board for your hand

The board is not the same for the right and the left hand: a marker printed mirrored does not read. Download the
project for the hand you will scan. On GitHub, open the file and click **Download raw file**.

| Hand | Bambu Studio project | Status |
| --- | --- | --- |
| Right | [`scan_board_right_P1S_two_colours.3mf`](../cad/scan_board/scan_board_right_P1S_two_colours.3mf) | Same parts as the board I printed and used for my scans, with the stock P1S profile. Sliced in Bambu Studio |
| Left | [`scan_board_left_P1S_two_colours.3mf`](../cad/scan_board/scan_board_left_P1S_two_colours.3mf) | Made the same way and sliced in Bambu Studio, but not printed yet |

Each project holds two objects: the board (white plate, cradle and blade, with the black markers and bar as a part of
it) and the loose thumb peg. It uses the stock Bambu Lab P1S profile and Generic PLA:

- filament 1 = **white**, filament 2 = **black**;
- 0.20 mm layers, 3 walls, 5 top layers, 15% gyroid infill, textured PEI plate;
- no support, no prime tower; the brim setting is Auto, as in the project of the board I printed.

Open it in Bambu Studio, choose your printer if it is not a P1S, map filament 1 to your white PLA and filament 2 to
your black PLA, and slice. Before you print, look at layer 14 or 15 in the preview: the four markers, the bar and the
dots must be black. For the board I printed, Bambu Studio estimated 3 h 22 min and 115 g, with 4 filament changes
(with my own printer profile). Both projects slice to 3 h 22 min and 115 g with the stock profile.

On another printer, check in the preview that the board, any brim and the purge lines fit, clear of the excluded
areas of your plate.

Another slicer? Use the STL files in [`cad/scan_board/`](../cad/scan_board/README.md): the base and
the inlay of one board share the same coordinates, so load both as two parts of one object and give each its colour.

## Step 3. Check the printed board

1. Measure the black bar with a ruler. It must be **100 x 30 mm**. If it is clearly off, the print is out of scale:
   check your printer before you go on.
2. Push the thumb peg into one of the two holes on the thumb side of the board. It holds by friction.

## Step 4. Measure your hand with the caliper

Hand open and relaxed, fingers together, in the same pose you will use for the scan.

- **Width:** across the knuckles, from the side of the index knuckle to the side of the little-finger knuckle, in mm.
- **Thickness:** at the knuckles, from the back of the hand to the palm, with the jaws just touching, in mm.

Write both down.

## Step 5. Get ready

- Put the board on a table, with even light from above. Avoid direct sun and hard shadows.
- Remove rings and watches.
- Place your hand on the board:
  - palm flat in the **cradle**;
  - the **blade** pressed into the gap between your **middle and ring fingers**;
  - fingers together, thumb opened away from the index finger, on the side of the thumb peg;
  - relaxed, without pressing down.
- Look at the board from above. **All four corner markers, the black bar and both side tabs of the cradle must be in
  view.** A side tab hidden under the hand usually means the hand is lying on a wall of the cradle: seat it again.

## Step 6. Take the photos with KIRI Engine

1. On the helper's phone, install **KIRI Engine** from the App Store or Google Play and create a free account.
2. Tap **+** and choose **Photo Scan**. You can take the photos in the app, or take them with the phone camera and
   import them.
3. Your helper takes the photos. **Your hand must not move until the last photo.**
   - Go slowly round the hand twice: once low, about the height of the fingertips, and once high, looking down at the
     board.
   - Take a photo every few centimetres, so that each photo overlaps the one before by about two thirds.
   - Keep the whole back of the hand, up to the wrist, the four markers, the bar and both side tabs in the photos.
   - My scans used about 150 photos, the most the free plan allows.
4. Upload the photos for processing with these settings:
   - **Auto Object Masking: off.** With masking on, the app can keep only the hand and cut the board away, and the
     program needs the board.
   - If the app shows these choices: texture **4K**, model quality **High**, and **Texture Smoothing** off.
5. KIRI Engine processes the photos on its own servers. Wait until the model is ready. How long it takes depends on
   the number of photos and on how busy the servers are.

## Step 7. Check and export the scan

1. **Open the model in KIRI Engine and look at it before you export it.** The board, the bar, the four markers and both
   side tabs of the cradle must be there. If the board was cut away, upload the photos again with Auto Object Masking
   off. If something is missing from the photos, scan again.
2. Tap **Export**, choose the **OBJ** format and check the email address the app will send it to. KIRI Engine
   prepares a ZIP and sends you a download link by email.
   You can also open the project on the KIRI Engine website on your computer and download it there, which is what I
   did.
3. Unzip it into one folder on your computer. You get a `.obj`, a `.mtl` and an image file (`.jpg` or `.png`). Keep
   them together: the program reads the colours from the texture image.

## Step 8. Run the program

1. Download this repository: **Code → Download ZIP** at the top of the GitHub page, and unzip it.
2. Install **Python 3.13** from [python.org](https://www.python.org/downloads/) if you do not have it.
3. Open a terminal **in the unzipped folder**, the one that contains `fc_cli.py`. On Windows, open the folder in File
   Explorer, type `cmd` in the address bar and press Enter. On macOS, right-click the folder and choose **New Terminal
   at Folder**.
4. The first time only, make a private Python environment for the program in that folder and install the libraries
   into it.

   macOS and Linux:

   ```bash
   python3.13 -m venv .venv
   source .venv/bin/activate
   python -m pip install numpy scipy shapely trimesh matplotlib networkx
   ```

   Windows:

   ```bat
   py -3.13 -m venv .venv
   .venv\Scripts\activate
   python -m pip install numpy scipy shapely trimesh matplotlib networkx
   ```

   Next time, open the terminal in the same folder and run only the second line (`source .venv/bin/activate`, or
   `.venv\Scripts\activate` on Windows). While the environment is active, the terminal shows `(.venv)`.
5. Run the program with your own measurements, the path to your scan and **a new output folder for every attempt**:

   ```bash
   python fc_cli.py "my scan/3DModel.obj" --out "out/attempt1" --partial --board --hand-seated --ring-size 4 --width-mm 79 --thickness-mm 27.9 --build
   ```

| Option | What to put |
| --- | --- |
| `"my scan/3DModel.obj"` | The `.obj` file you exported. Use quotes if the path has spaces |
| `--out "out/attempt1"` | A new folder for this attempt's results. Use another name (`attempt2`, ...) for the next attempt, so that you never mix files from two runs |
| `--partial` | A scan of the back of the hand only |
| `--board` | You scanned on the scan board |
| `--hand-seated` | Your own confirmation that the blade was pressed between your middle and ring fingers and the palm lay flat in the cradle. The program cannot measure this. Leave it out if you are not sure, and scan again instead |
| `--ring-size 4` | The size that fits you in the sizing rings |
| `--width-mm` and `--thickness-mm` | Your caliper measurements from step 4 |
| `--build` | Also make the cuff files, if every check passes |

In my tests a run took 30 to 40 seconds.

## Step 9. Read the result

The program prints every check and its result.

**If it ends with `BUILD  status: cuff_ready`**, the last lines give the paths of the files made by this run:

- `FreshCuff_Custom_W82.0_R_P1S_PETG.3mf` (or `_L_` for a left hand): a Bambu Studio project;
- the same cuff as an `.stl`;
- `report.html`: open it in your browser to see what was measured and what was assumed;
- `report.json`: the same report as data.

Use only those paths. `cuff_ready` means that the cuff passed the manufacturing checks and the geometric check
against the hand rebuilt from your scan. Comfort, grip and wet use are not measured. Open the 3MF in Bambu Studio,
review it, and print it as explained in [Printing your cuff](../README.md#printing-your-cuff): PETG, as placed,
without rotating it. Check the printed cuff with the
[checks before handing the cuff to the user](MAKER_GUIDE.md#5-checks-before-handing-the-cuff-to-the-user), then do
the first dry fit with someone to help, with the [User guide](USER_GUIDE.md) at hand.

**If `cuff_ready` does not appear, there is no custom cuff from this attempt.** The program says why. The reasons I
have seen most:

| Reason | What to do |
| --- | --- |
| A side tab of the cradle is not visible | The hand lay on a wall of the cradle, or the photos did not cover the tab. Seat the hand again and take the photos again |
| Fingers spread | Keep the fingers together (on the board, against the blade) and scan again |
| Markers not found, or no colour in the scan | Export the OBJ together with its texture image, and keep all four markers in the photos and in the model |
| Width or thickness out of range | Measure again with the caliper, in the same pose |

Then either scan again, into a new output folder, or print your standard size from the sizing rings.

## Without the board

If you cannot print the board in two colours, partial mode also works with **one** flat reference of a saturated
colour and known size, such as a coloured plastic ruler or card. A long, narrow reference works best: when it is at
least three times as long as it is wide, the scale comes from its length minus its width, which cancels the blurred
border of the photos. Lay it whole and flat next to the hand, on a matte, textured surface, without touching the hand.
Then follow the same steps, with these changes:

- skip steps 2 and 3 (no board to print);
- in step 4, measure the hand in the same pose as in step 5 below;
- in step 5, rest the hand on the table, relaxed, palm down, fingers together and thumb opened away from the index
  finger, with the reference beside it;
- in steps 6 and 7, the markers, the bar and the side tabs are replaced by the reference: check that **the whole back
  of the hand, up to the wrist, the whole reference and the table around them** are in the photos and in the model,
  with Auto Object Masking off;
- in step 8, give the length and width of the reference in mm with `--ref-mm` (replace `210 34.94` with the size of
  your reference), and leave out `--board` and `--hand-seated`:

```bash
python fc_cli.py "my scan/3DModel.obj" --out "out/ruler1" --partial --ring-size 4 --width-mm 79 --thickness-mm 27.9 --ref-mm 210 34.94 --build
```

Two things differ from the board:

- the palm is rebuilt from your caliper **thickness**, not from a height measured on the board;
- the spring face and the slot behind it move together, as for a full scan, so the frame above the slot gets thicker
  where the spring goes down; the outside of the cuff stays as in the standard size.

If the program refuses the scan, scan again with the fingers together and the whole reference in view. Then run
step 8 again with a new `--out` folder. This way is less reliable: of four real scans on a bare table, one gave a cuff file. See
[PARTIAL_SCANS.md](PARTIAL_SCANS.md).

## Your scan and your feedback

If you try this, I would like to know how it went. Please
[open a fit report](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=fit-feedback.yml).
Reports are **public**. The best report is a written description of what happened. If you also attach a copy of
`report.json`, edit the copy first: it holds your measurements, the original name of your scan file (`scan.file`)
and a hash of the scan in two places (`scan.sha256` and `parameters.manifesto.scan_sha256`). Remove those fields,
and any measurement you prefer to keep private. Renaming the file does not remove them. **Do not attach the scan
itself** unless you really want to share it publicly.
