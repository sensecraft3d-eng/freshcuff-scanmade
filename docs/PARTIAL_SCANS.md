# Partial scans: the back of the hand, scanned with a phone

**Doing it for the first time?** Follow the step-by-step guide, [HOME_SCAN.md](HOME_SCAN.md). This page explains the
method and every check.

Most people cannot scan a whole hand. A phone photogrammetry app gives a usable scan of the **back of a hand resting
palm-down on a table**, and nothing of the palm. The normal pipeline refuses such a scan (open surface). Partial mode
turns it into a closed solid that the normal pipeline can read, and says what was measured and what was assumed.

Experimental. The standard sizes are the product; this mode only reshapes the cuff over the back of one hand: on the
board only the spring face moves; with a ruler the spring face and the slot behind it move together, as for a full
scan (see "What the custom cuff is, in this mode"). Five cuffs made this way were compared on one hand, its owner's (see "Evidence so far"); how much it
improves grip or retention has not been measured, and it has not been tried on anyone else.

## Who decides what

| Question | Answered by |
| --- | --- |
| Which **size** (width of the cuff) | **You**: the standard size that fits you snug, tried with the printed sizing rings (`--ring-size`). Nothing estimated from the scan chooses it |
| Is the **scale** of the scan right | The scan board (four markers, cross-checked by its bar) or a reference of known size found in the scan; either one cross-checked with your caliper width |
| The **shape** of the spring face | The scan: the back of the hand, under the spring |
| The **palm** | Nobody: it is rebuilt, from the caliper thickness (ruler mode) or, on the board, from the height of the back of the hand scanned at the knuckles with the palm on the cradle (as you confirm). Side clearance and palm contact are therefore estimates |

Tape table, caliper width and the rebuilt shape each suggest a size. They are shown as estimates and can disagree
(a 20.0 cm hand that wears size 4 is size 3 by the tape table). They are a starting point for the rings, nothing more.

## What you need

| Input | Why |
| --- | --- |
| Scan with colour (OBJ + texture, or PLY with vertex colours) | The reference, or the markers of the board, are found by their colour |
| The standard size that fits you snug (`--ring-size 1-7`) | Sets the width of the cuff. Without it only a starting size is suggested |
| Width across the knuckles, caliper, mm (`--width-mm`) | Cross-checks the scale; the solid is fitted to it |
| Thickness at the knuckles, caliper, mm (`--thickness-mm`) | The palm is not scanned. With a ruler or block the solid gets this thickness; on the board it gets the height scanned at the knuckles and the caliper value only checks it (0.90 to 1.20) |
| Without the board: a flat **coloured** rectangle of known size next to the hand (`--ref-mm LENGTH WIDTH`): a plastic ruler, a card | The scan file has no scale |
| Without the board, optional: a light-coloured block of known height (`--ref-height-mm`) | Second scale check |

Run the commands on this page inside the private Python environment (`.venv`) described in step 8 of
[HOME_SCAN.md](HOME_SCAN.md).

```
python fc_cli.py scan.obj --out out/attempt1 --partial --ring-size 4 --width-mm 79 --thickness-mm 27.9 --ref-mm 210 34.94 --build
```

Use a new output folder for every attempt, and use only the files listed by a run that ends in `BUILD  status: cuff_ready`
(see steps 8 and 9 of [HOME_SCAN.md](HOME_SCAN.md)).

## The scan board (`--board`)

A printed plate the hand rests on while it is scanned. It replaces the loose reference and most of the guessing.
The files to print it, for the right and the left hand, are in [`cad/scan_board/`](../cad/scan_board/README.md). The
right board has been printed and used; the left board has not been printed yet.

<p align="center"><img src="img/05-scan-board.png" width="70%" alt="The printed scan board for the right hand: a flat plate with four coded square markers in the corners, a black bar, texture dots, a cradle where the palm rests and a thin blade that goes between the middle and ring fingers"></p>
<p align="center"><em>Drawing of the right-hand board, made from the print files.</em></p>

| On the board | What the software takes from it |
| --- | --- |
| Four coded square markers (32 mm), one in each corner | Scale (from the distances between their centres), direction of the fingers, and which hand: the right-hand board carries markers 0-3 and the left-hand board 4-7. A mirrored marker does not read, so the two boards are different prints and a mirrored export is refused |
| Black bar, 100 x 30 mm | Checks the scan against the board (limits 1.5 and 1.0 mm); an edge of the bar counts only where the scan has surface around it. It is measured in the scan, seen from above, so it does **not** check the print: a board printed a few percent off in scale can pass, and the caliper width only refuses a hand width more than 5 % off. Measure the printed bar with a ruler once |
| Plate 3.0 mm thick | Heights: the table around the plate must lie 3.0 +- 0.8 mm below its top (skipped, and said, when the scan is cropped at the plate) |
| Cradle: the lower part of the size-4 cuff, fixed to the plate | Where the band is. Its two side tabs are 8.2 mm high: both must be in view (heights +- 1.0 mm). A hidden tab means the hand lies over a wall of the cradle, or the scan did not cover the tab |
| Blade between the middle and ring fingers | The webs of the fingers end at the blade; the knuckle line is 6 mm behind it, where the cradle starts |
| Thumb peg (loose) | Keeps the thumb open. Not read |

```
python fc_cli.py scan.obj --out out/attempt1 --partial --board --hand-seated --ring-size 4 --width-mm 79 --thickness-mm 27.9 --build
```

`--hand-seated` is your confirmation that, during the scan, the blade of the board was pressed into the gap between
your middle and ring fingers and your palm lay flat in the cradle. The software cannot measure either (the blade is
hidden between the fingers), and a few millimetres along the fingers change the fit. Without it no custom cuff is
released from a board scan; if you are not sure, scan again with the hand pressed against the blade.

On the board the palm rests on the cradle, which is the bottom of the cuff, so the thickness used is the height of
the back of the hand at the knuckles above the board, from the scan. Your caliper thickness must cohere with it (scan
from 0.90 to 1.20 times the caliper: a caliper presses the soft tissue).

The markers are read in a view from above drawn from the textured mesh (no camera image is used), with code written
for this program: each dark square is sampled as 8 x 8 cells and compared with the eight codes, which differ from one
another in at least 8 of 36 cells in every rotation and mirror image; up to 2 misread cells are tolerated.

With the board, the knuckle line and the finger end do not come from the gaps between the fingers, the thumb must lie
on the side the board is made for, and the fixtures of the board (cradle, blade, peg) are levelled to the plate
before the hand is read. The cradle is the size-4 cuff: the board exists for size 4 only, like the custom range.

## How to scan

- Matte, textured surface (a mouse pad). Not white, not glossy.
- Hand flat and relaxed, **fingers together, thumb opened away from the index finger**. Do not press down.
- The whole back of the hand in view, up to the wrist.
- With a ruler (no board): one reference only, flat next to the hand, whole, on the same surface, not touching the
  hand; the height block is optional.
- With the board: the board for your hand (right or left), palm flat in the cradle, the blade pressed into the gap
  between your middle and ring fingers, the thumb on its peg side. All four markers, the bar and both side tabs of
  the cradle in view. No loose reference.
- Even light from above. Two slow passes around the hand: one low, one high. The hand must not move.

## What the mode does

1. **Table.** A plane is fitted. It must be a real table: seen from above, its cells have nothing raised over them.
   A flat patch of a full hand scan is refused.
2. **Scale.** With the board: from the four markers (see "The scan board"). With a ruler: the reference is found as a saturated patch at table level and grown to everything that differs from
   the table colour. Photogrammetry blurs the border of flat objects by a few millimetres, on length and width
   alike, so for a reference at least 3 times as long as it is wide the scale comes from **length minus width**;
   for a shorter one it comes from its area. Two rectangles of the declared proportions that give
   different scales are refused as ambiguous. Without a reference the caliper width sets the scale; nothing then
   checks it, and no custom cuff file is released. A scale typed by hand is a value to check, not a check.
3. **Hand.** Height field above the table. The outline is where the height falls to half of the height nearby.
   Colour only removes raised things that are not skin; the outline itself comes from the height.
4. **Knuckle line.** With the fingers together, the gaps between them end at the webs; the line is 6 mm behind that,
   as in the full-scan reader. At least two gaps must be followed along the fingers (one valley is not a hand), and
   they must show before the line and not behind it (this is how the finger end is confirmed). On the board the line
   is placed by the blade instead: the webs are taken at the end of the blade toward the wrist, the line 6 mm behind
   them, and the fingers must reach at least 45 mm beyond the webs.
5. **Palm (assumed).** A resting hand is cupped, so its back is higher above the table than the hand is thick. Each
   row from the knuckle line to the wrist is lowered, as a whole, until it is as thick as the caliper says: the shape
   of the back of the hand across the row is kept. The lower half of the hand's side mirrors the measured upper half.
   Rows that are thinner than the caliper value are left as scanned; they are not made thicker. So the rebuilt hand
   is as thick as the caliper says where the caliper measured (the knuckles) and can be thinner along the rest of
   the band; both numbers are in the report.
   On the board the palm rests on the cradle, so the rows are lowered to the height scanned at the knuckles instead
   of the caliper value (this assumes the hand was seated as you confirm with `--hand-seated`).
   The caliper thickness is also a check: a back of the hand lower than 90 % of it, one that needs lowering by
   more than 60 % of it, or a rebuilt hand that ends up more than 10 % away from it at the knuckles, means the
   scale, the table plane or the measurement is wrong. On the board the last comparison is made with the scanned
   height, and the scanned height may also be at most 1.20 times the caliper value.
6. **Width (fitted).** A hand on a table spreads a little. The solid is scaled across, by at most 5 %, to the caliper
   width. The factor is in the report.
7. **Thumb web (assumed, with a warning).** If the thumb rests near the index finger, the web between them reaches
   into the band and would read as hand width. It is left out along the edge of the index knuckle, and that edge is
   rounded: 12 mm of the band edge on that side is an assumption. If the web starts right at the knuckle line, that
   edge cannot be told from the web; the width check then fails and no custom cuff is made.
8. **Solid.** Checked before use: closed, consistently oriented, no folded or degenerate triangle, outline not
   crossing itself, every top vertex over its bottom vertex, the top covering its outline exactly once (two parts
   running into each other cover some of it twice), at least 1.5 mm thick. The written file is read back: closed,
   one piece, same volume and size as what was built. A solid that fails is not used.
9. **Normal pipeline.** The solid is read like any scan. The back of the hand and the finger end are known by
   construction and cannot be flipped by hand in this mode.

## What releases a custom cuff file

All of these; otherwise the answer is a standard size, to be confirmed with the sizing rings.

| Check | Limit |
| --- | --- |
| Scale | ruler mode: the reference found in the scan, with the declared proportions (aspect within 20 %), unambiguous. With the board: the four markers and the bar (see "The scan board") |
| Scan width across the knuckles (first 10 mm of the band, after the thumb-web cut) vs caliper | within 5 % |
| Height block, if declared: exactly one raised light object with a flat top, level as a whole and in each of its halves (0.04 mm/mm; set with one real block), table visible around it, agreeing | within 6 % |
| Fingers together | table visible between fingers in at most 30 % of the finger rows |
| Thumb found apart from the hand (it tells right from left) | with the board: on the side the board is made for |
| Knuckle line | ruler mode: from the gaps between the fingers, at least 2 gaps followed. With the board: placed by the blade (webs at its end toward the wrist, line 6 mm behind them) |
| Finger end confirmed | ruler mode: gaps in at least 60 % of the rows before the line and in at most 30 % behind it. With the board: the fingers reach at least 45 mm beyond the webs |
| Thickness | ruler mode: at the knuckles the back of the hand is at least 90 % of the caliper thickness above the table, the band is lowered by at most 60 % of it, and the rebuilt hand is within 10 % of the caliper there. With the board: the height scanned at the knuckles (above the board) is the thickness used; scan / caliper from 0.90 to 1.20 (coherence of the two measurements), lowering at most 60 % of the caliper, rebuilt hand within 10 % of the scanned height |
| With the board: position of the hand | confirmed by you (`--hand-seated`): blade pressed into the gap between the middle and ring fingers, palm flat in the cradle. Not measured |
| Back of the hand under the spring comes from scan points | over the band and 3 mm beyond each end: at least 80 % of the strip (+-30 mm) within 1.5 mm of a scan point, and no stretch wider than 5 mm filled in. A scan point counts where it lies on the back of the hand at the height that is used (within 1 mm); a point at table height inside the hand does not |
| No lump or pit under the spring | the scanned surface stays within 5 mm of its own smooth shape (4 mm Gaussian) |
| With the board: markers, bar, plate, side tabs, hand between the walls seen from above | see "The scan board"; the hand lies between the walls of the cradle (1.5 mm margin) along at least 90 % of the band, the thumb side judged over the first 12 mm |
| The band is where the checks were made | moved at most 4 mm; if moved at all, width and scan points are checked again there. The thumb mark is not moved |
| The preparation is current | same scan, same material and texture files (those the reader uses, and every image or material file in the folder of the scan), measures and program version; a refused preparation withdraws the earlier one |
| Every required check is present once and passed | the stored verdict alone releases nothing |
| Analysis and build belong to the current state | each preparation and analysis advances a generation before it does anything else; a step that ends in another generation (overtaken, or after a failure) releases nothing. The analysis files, the rebuilt solid and the scan read by the session are identified by their hashes |
| Hand side in use agrees with the thumb | - |
| Size tried is plausible for the caliper width | opening between 1 mm narrower and 8 mm wider than the hand |
| Size tried is inside the custom range | W 80-84 mm, which is size 4 |

A scan that cannot be used at all is refused with its reason (no table, no hand, band cut off at the wrist, invalid
solid, numbers out of range), and the answer is again: use a standard size, tried with the rings.

The tape around the knuckles is **not** compared with the scan in this mode: the palm is not scanned, so the solid
has no meaningful circumference.

## What the custom cuff is, in this mode

- **Opening width = the opening of the size you tried.** Side clearance cannot be measured without the palm, so
  nothing from the scan chooses the width.
- **The scanned back of the hand sets the shape of the spring face**, the part that was measured.
- **On the board, only the spring moves.** Its face goes down to follow the back of the hand (up to 6 mm, fading out
  from 14 to 32 mm off the centre, resting 0.8 mm above the open hand as a target); the frame side of the slit and the
  outer shell stay as in the standard size, so the slit grows and the spring keeps room to rise when the hand closes.
- **With a ruler (no board), the spring face and the slit behind it move together**, as for a full scan, so the spring
  travel stays the same; the outer shell stays as in the standard size, so the frame above the slit gets thicker where
  the spring goes down (by up to 3 mm).
- Figures about the sides and the palm in the result (side clearance, palm compression, circumference) are computed
  on the rebuilt palm and are labelled as estimates.

## Evidence so far

- Synthetic scenes (tests/test_partial.py, tests/test_partial_r04.py, tests/test_board.py): both hands, each refusal
  and each blocked check by its reason, the solid, the size rules, a moved band, state that is withdrawn, files of
  another analysis, the board and each of its checks, and full builds.
- Four real phone scans on a bare table, from two people (three of the same right hand; not in the repository:
  personal data): **one** gave a custom cuff file whose geometry passed the verification against the rebuilt hand,
  with the size tried by its owner; the other **three** (fingers spread; a capture that does not show the whole
  band; no colour and a steel ruler) correctly gave none.
- Two real phone scans on the board, same right hand, same day: in both the four markers were read and the bar
  measured 99.8 x 30.0 and 100.2 x 30.1 mm. **One** (hand seated, photographed by a second person) gave a custom
  cuff file that passed the verification against the rebuilt hand; the **other** (photographed one-handed by its
  owner: hand over a wall of the cradle, fingers spread) was correctly refused, for five separate reasons.
- The left-hand board has been checked on synthetic scenes only; no real left hand has been scanned on it.
- The limits of the board checks (tabs, seating, relief) were set on those two scans and on synthetic scenes. That
  is too few real scans to call them calibrated.
- Five custom cuffs made from the seated board scan above (one right hand) were printed and tried on that hand while
  the spring settings were tuned. The settings used now are those of the version its owner preferred so far; a
  tighter one was rejected. No custom cuff has been tried on any other hand.

## Limits

- Command line only for now: the web page does not read the colour of a phone scan yet.
- A reference without a saturated colour (steel ruler, white card) is not found.
- How accurate the scale from one reference is has not been measured. The caliper width catches errors above 5 %;
  the optional height block is a second check.
- Something raised and skin-coloured that touches the hand (a sleeve) becomes part of the outline. In the band, a
  change of width above 5 % fails the width check and a lump or pit above 5 mm under the spring fails the relief
  check; a smaller one passes both and shapes the spring face.
- The board is not proof that it was printed at true size: its bar is checked in the scan, seen from above, and the
  caliper width only refuses a scan whose width differs from it by more than 5 %, so a print a few percent off can
  pass. Measure the printed bar with a ruler (100 x 30 mm) once.
- A side tab of the cradle that does not show can also mean the scan did not cover it, not only a hand over the wall.
- On the board, nothing measures that the fingers are pushed against the blade or that the palm touches the cradle
  (the blade is hidden between the fingers; seen from above only the walls of the cradle are checked): you confirm it
  with `--hand-seated`, and the band is where the cradle is.
- The scan points are counted in the frame of the table or board; the reader that follows uses its own axis and a
  fitted pose. The 3 mm margin at both ends of the band is the allowance for that difference; it is not derived.
- The limits 80 %, 5 mm (gap), 4 mm (band move), 5 mm (relief) and those of the board have not been validated on
  enough real scans.
- The thumb is recognised where the hand suddenly widens toward the wrist, and "fingers together" means less than
  8 mm of table showing between them in a row: fingers held slightly apart, or a thumb pressed flat against the
  hand, are not told apart by these tests alone (the width check is what stops a thumb counted as hand).
- The sizing window between the tried size and the caliper width (-1 to +8 mm) only catches a mistyped number.
  It cannot tell a snug size from its neighbour: that is what trying the rings is for.
- Custom cuffs exist only around size 4 (W 80-84 mm).
