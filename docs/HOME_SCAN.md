# Scan your hand at home with a phone and the scan board

This is the step-by-step version of [PARTIAL_SCANS.md](PARTIAL_SCANS.md). It explains how I scan the back of a hand
at home with a phone, a printed scan board and a caliper, and how to turn that scan into a custom cuff. The technical
details and every check are in [PARTIAL_SCANS.md](PARTIAL_SCANS.md).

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

- **The sizing ring decides the opening of the cuff.** Nothing measured in the scan changes its width.
- **The scan shapes only the spring face**, the part of the cuff that rests on the back of the hand.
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
| A **phone** with **[KIRI Engine](https://www.kiriengine.app/)**, a free photo-scan app for Android and iOS | I used its **Photo Scan** mode on the free plan (you need an account), exported as OBJ with a 4K texture. Other apps may work if they export OBJ with its texture image; I have not tried them |
| **A second person** to take the photos | Strongly recommended. My scan taken with one hand was refused, and the one taken by someone else passed |
| A **computer** with Python | The phone-scan mode runs on the command line only for now. Python 3.8 or newer works; I ran these steps with Python 3.13, from [python.org](https://www.python.org/downloads/) |

**Privacy.** KIRI Engine processes your photos on its own servers: read its privacy terms before you scan. Once you
have exported the model, FreshCuff ScanMade works only on your computer and uploads nothing.

## Step 1. Check your size with the rings

Print the sizing rings and try them as explained on the MakerWorld page. Continue only if **size 4** is the one that
fits you snug.

## Step 2. Print the scan board for your hand

The board is not the same for the right and the left hand: a marker printed mirrored does not read. Download the
project for the hand you will scan. On GitHub, open the file and click **Download raw file**.

| Hand | Bambu Studio project | Status |
| --- | --- | --- |
| Right | [`scan_board_right_P1S_two_colours.3mf`](../cad/scan_board/scan_board_right_P1S_two_colours.3mf) | Same parts as the board I printed and used for my scans, with the stock P1S profile. I have not sliced this project file itself yet: check the preview before you print |
| Left | [`scan_board_left_P1S_two_colours.3mf`](../cad/scan_board/scan_board_left_P1S_two_colours.3mf) | Made the same way and sliced in Bambu Studio, but not printed yet |

Each project holds two objects: the board (white plate, cradle and blade, with the black markers and bar as a part of
it) and the loose thumb peg. It uses the stock Bambu Lab P1S profile and Generic PLA:

- filament 1 = **white**, filament 2 = **black**;
- 0.20 mm layers, 3 walls, 5 top layers, 15% gyroid infill, textured PEI plate;
- no support, no prime tower; the brim setting is Auto, as in the project of the board I printed.

Open it in Bambu Studio, choose your printer if it is not a P1S, map filament 1 to your white PLA and filament 2 to
your black PLA, and slice. Before you print, look at layer 14 or 15 in the preview: the four markers, the bar and the
dots must be black. For the board I printed, Bambu Studio estimated 3 h 22 min and 115 g, with 4 filament changes
(with my own printer profile). The left project slices to 3 h 22 min and 115 g with the stock profile.

Another slicer, or another printer? Use the STL files in [`cad/scan_board/`](../cad/scan_board/README.md): the base and
the inlay of one board share the same coordinates, so load both as two parts of one object and give each its colour.

## Step 3. Check the printed board

1. Measure the black bar with a ruler. It must be **100 x 30 mm**. If it is clearly off, the print is out of scale:
   check your printer before you go on.
2. Push the thumb peg into one of the two holes on the thumb side of the board. It holds by friction.

## Step 4. Measure your hand with the caliper

Hand open and relaxed, fingers together, in the same pose you will use on the board.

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

## Step 6. Take the photos

Your helper takes the photos in the photo-scan mode of the app. **Your hand must not move until the last photo.**

In KIRI Engine, when you upload the photos for processing, **leave Auto Object Masking off**, so that the board stays in
the model, and choose the 4K texture.

- Go slowly round the hand twice: once low, about the height of the fingertips, and once high, looking down at the
  board.
- Keep the whole back of the hand, up to the wrist, the four markers, the bar and both side tabs in the photos.
- My scans used about 150 photos, the most the free plan of KIRI Engine allowed.

## Step 7. Check and export the scan

1. Let the app process the photos at the highest quality it offers.
2. **Look at the 3D model before you export it.** The board, the bar, the four markers and both side tabs of the
   cradle must be there. If the app cut the model down to the hand (object masking, cropping), process the photos
   again with masking off, or enlarge the crop: the program needs the board.
3. Export the model as **OBJ with its texture**. You get a `.obj`, a `.mtl` and an image file (`.jpg` or `.png`). With
   KIRI Engine I downloaded them as a ZIP from the KIRI website (Export, then Download).
4. Unzip the files into one folder on your computer. Keep them together: the program reads the colours from the
   texture image.

## Step 8. Run the program

1. Download this repository: **Code → Download ZIP** at the top of the GitHub page, and unzip it.
2. Open a terminal **in the unzipped folder**, the one that contains `fc_cli.py`. On Windows, open the folder in File
   Explorer, type `cmd` in the address bar and press Enter. On macOS, right-click the folder and choose **New Terminal
   at Folder**.
3. Check Python: type `py --version` on Windows, or `python3 --version` on macOS and Linux. It should say 3.8 or
   newer. The commands below use `python3`; **on Windows, type `py` instead of `python3`**.
4. Install the libraries once:

   ```bash
   python3 -m pip install numpy scipy shapely trimesh matplotlib networkx
   ```

5. Run it with your own measurements, the path to your scan and **a new output folder for every attempt**:

   ```bash
   python3 fc_cli.py "my scan/3DModel.obj" --out "out/attempt1" --partial --board --hand-seated --ring-size 4 --width-mm 79 --thickness-mm 27.9 --build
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
without rotating it. Then do the first dry fit with someone to help, with the [User guide](USER_GUIDE.md) at hand.

**If `cuff_ready` does not appear, there is no custom cuff from this attempt.** The program says why. The reasons I
have seen most:

| Reason | What to do |
| --- | --- |
| A side tab of the cradle is not visible | The hand lay on a wall of the cradle, or the photos did not cover the tab. Seat the hand again and take the photos again |
| Fingers spread | Keep the fingers together, against the blade |
| Markers not found, or no colour in the scan | Export the OBJ together with its texture image, and keep all four markers in the photos and in the model |
| Width or thickness out of range | Measure again with the caliper, in the same pose |

Then either scan again, into a new output folder, or print your standard size from the sizing rings.

## Without the board

If you cannot print the board in two colours, partial mode also works with **one** flat reference of a saturated
colour and known size, such as a coloured plastic ruler or card. Lay it whole and flat next to the hand, on a matte,
textured surface, without touching the hand. Give its length and width in mm with `--ref-mm` (replace `210 34.94` with
the size of your reference), and leave out `--board` and `--hand-seated`:

```bash
python3 fc_cli.py "my scan/3DModel.obj" --out "out/ruler1" --partial --ring-size 4 --width-mm 79 --thickness-mm 27.9 --ref-mm 210 34.94 --build
```

This way is less reliable: of four real scans on a bare table, one gave a cuff file. See
[PARTIAL_SCANS.md](PARTIAL_SCANS.md).

## Your scan and your feedback

If you try this, I would like to know how it went. Please
[open a fit report](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=fit-feedback.yml).
Reports are **public**. The `report.json` file holds your measurements and, under `scan`, the original name and a
hash of your scan file; renaming the file does not change that. Send only your description, or attach a copy of the
report from which you have removed what you prefer to keep private. **Do not attach the scan itself** unless you
really want to share it publicly.
