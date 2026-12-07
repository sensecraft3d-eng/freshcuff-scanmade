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
> - **Experimental.** I have made custom cuffs this way for one hand only, my right hand. Always dry-fit the cuff,
>   and stop if anything pinches or slips. Not a medical device.

<p align="center"><img src="img/05-scan-board.png" width="60%" alt="The printed scan board for the right hand: a flat plate with four coded square markers in the corners, a black bar, texture dots, a cradle where the palm rests and a thin blade that goes between the middle and ring fingers"></p>
<p align="center"><em>Drawing of the right-hand scan board, made from the print files.</em></p>

## What you need

| Item | Notes |
| --- | --- |
| A 3D printer that prints **two colours** and has a bed of at least **236 x 200 mm** | The markers on the board are black, inlaid in a white plate. A printer with an AMS or another multi-material unit does it. A one-colour printer cannot print the board: see [Without the board](#without-the-board) |
| White and black **PLA**, about 110 g and 6 g | |
| The **sizing rings** from [MakerWorld](https://makerworld.com/en/models/3595433) | They tell you whether size 4 fits you |
| A **caliper** | For the width and the thickness of the hand at the knuckles |
| A **phone** with a photo-scan app that exports a **textured mesh** | I used **KIRI Engine** (Photo Scan, free plan), on Android and iOS. Other apps may work if they export OBJ with its texture image; I have not tried them |
| **A second person** to take the photos | Strongly recommended. My scan taken with one hand was refused, and the one taken by someone else passed |
| A **computer** with Python 3.8 or newer | The phone-scan mode runs on the command line only for now |

## Step 1. Check your size with the rings

Print the sizing rings and try them as explained on the MakerWorld page. Continue only if **size 4** is the one that
fits you snug.

## Step 2. Print the scan board for your hand

The board is not the same for the right and the left hand: a marker printed mirrored does not read. Download the
project for the hand you will scan:

| Hand | Bambu Studio project | Status |
| --- | --- | --- |
| Right | [`scan_board_right_P1S_two_colours.3mf`](../cad/scan_board/scan_board_right_P1S_two_colours.3mf) | Printed and used for my scans |
| Left | [`scan_board_left_P1S_two_colours.3mf`](../cad/scan_board/scan_board_left_P1S_two_colours.3mf) | Made the same way and sliced in Bambu Studio, but not printed yet |

Each project holds the board (white plate, cradle and blade), the markers and bar (black, as a part of the board) and
the loose thumb peg. It is set up for a Bambu Lab P1S with an AMS and Generic PLA:

- filament 1 = **white**, filament 2 = **black**;
- 0.20 mm layers, 3 walls, 5 top layers, 15% gyroid infill, textured PEI plate;
- no brim, no support, no prime tower.

Open it in Bambu Studio, choose your printer if it is not a P1S, map filament 1 to your white PLA and filament 2 to
your black PLA, and slice. Bambu Studio estimated about **3 h 20 min and 115 g** with 4 filament changes. Before you
print, look at layer 14 or 15 in the preview: the four markers, the bar and the dots must be black.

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

Write both down. The program uses them to check the scan.

## Step 5. Get ready

- Put the board on a table, with even light from above. Avoid direct sun and hard shadows.
- Remove rings and watches.
- Place your hand on the board:
  - palm flat in the **cradle**;
  - the **blade** pressed into the gap between your **middle and ring fingers**;
  - fingers together, thumb opened away from the index finger, on the side of the thumb peg;
  - relaxed, without pressing down.
- Look at the board from above. **All four corner markers, the black bar and both side tabs of the cradle must be in
  view.** A side tab hidden under the hand means the hand is lying on a wall of the cradle: seat it again.

## Step 6. Take the photos

Your helper takes the photos with the photo-scan mode of the app. **Your hand must not move until the last photo.**

- Go slowly round the hand twice: once low, about the height of the fingertips, and once high, looking down at the
  board.
- Keep the whole back of the hand, up to the wrist, and the four markers in the photos.
- My scans used about 150 photos.

## Step 7. Process and export the scan

1. Let the app process the photos at the highest quality it offers.
2. Export the model as **OBJ with its texture**. You get a `.obj`, a `.mtl` and an image file (`.jpg` or `.png`). With
   KIRI Engine I downloaded them as a ZIP from the KIRI website (Export, then Download).
3. Unzip the files into one folder on your computer. Keep them together: the program reads the colours from the
   texture image.

The app processes your photos on its own servers. Read its privacy terms before you use it.

## Step 8. Run the program

1. Download this repository: **Code → Download ZIP** at the top of the GitHub page, and unzip it.
2. Open a terminal in that folder and install the libraries once:

   ```bash
   python -m pip install numpy scipy shapely trimesh matplotlib networkx
   ```

3. Run it, with your own measurements and the path to your scan:

   ```bash
   python fc_cli.py my_scan/3DModel.obj --out out/my_hand --partial --board --hand-seated --ring-size 4 --width-mm 79 --thickness-mm 27.9 --build
   ```

| Option | What to put |
| --- | --- |
| `my_scan/3DModel.obj` | The `.obj` file you exported |
| `--out out/my_hand` | A folder for the results. It is created if needed |
| `--board` | You scanned on the scan board |
| `--hand-seated` | You confirm that the blade was pressed between your middle and ring fingers and the palm lay flat in the cradle. Leave it out if you are not sure, and scan again instead |
| `--ring-size 4` | The size that fits you in the sizing rings |
| `--width-mm` and `--thickness-mm` | Your caliper measurements from step 4 |
| `--build` | Also make the cuff files, if every check passes |

On Windows, if `python` is not found, try `py` instead. On my computer a run takes under a minute.

## Step 9. Read the result

The program prints every check and its result. If all of them pass, the last folder named `build_...` inside your
output folder holds:

- `FreshCuff_Custom_W82.0_R_P1S_PETG.3mf` (or `_L_` for a left hand): a Bambu Studio project, ready to print;
- the same cuff as an `.stl`;
- `report.html`: open it in your browser to see what was measured and what was assumed.

Print the cuff as explained in [Printing your cuff](../README.md#printing-your-cuff): PETG, as placed, without
rotating it. Then dry-fit it, with the [User guide](USER_GUIDE.md) at hand.

**If the program refuses the scan, it says why, and no cuff file is made.** The reasons I have seen most:

| Reason | What to do |
| --- | --- |
| A side tab of the cradle is not visible | The hand lay on a wall of the cradle. Seat it again |
| Fingers spread | Keep the fingers together, against the blade |
| Markers not found, or no colour in the scan | Export the OBJ together with its texture image, and keep all four markers in the photos |
| Width or thickness out of range | Measure again with the caliper, in the same pose |

When a scan is refused, the answer is your standard size from the sizing rings. You can also scan again.

## Without the board

If you cannot print the board in two colours, partial mode also works with a coloured plastic ruler or a card of known
size lying next to the hand (`--ref-mm` instead of `--board`). This way is less reliable: of four real scans on a bare
table, one gave a cuff file. See [PARTIAL_SCANS.md](PARTIAL_SCANS.md).

## Your scan and your feedback

Your scan stays on your computer: the program does not upload anything. If you try this, I would like to know how it
went. Please [open a fit report](https://github.com/sensecraft3d-eng/freshcuff-scanmade/issues/new?template=fit-feedback.yml)
and attach the `report.json` file if you like. **Do not attach your scan** unless you really want to share it publicly.
