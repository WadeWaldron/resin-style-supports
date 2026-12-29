# Resin Style Supports

An OrcaSlicer plugin that adds resin-style point supports to FDM prints: thin pillars with tapered tips that touch the model at small points, so they snap or clip off cleanly. It was built for miniatures printed at very low layer heights (0.04 mm), but it works on any model.

![A miniature in Orca's preview, held up by thin branching pillars with braces between them](docs/preview.png)

The same miniature, printed and painted. It's about 32 mm tall, printed with a 0.2 nozzle at 0.04 mm layers:

<img src="docs/painted.jpg" alt="The painted miniature on a round base, holding up a glowing lantern in one hand and a pistol in the other" width="450">

Based on [Resin Supports](https://github.com/danigt91/Gartov.OrcaSlicer.Plugin.ResinSupports) by Gartov, a Python port of the [pin support generator](https://github.com/stavroskasidis/BambuStudio-ResinSupports) by Stavros Kasidis and BambuStudio contributors.

## What it does

* **Supports only what needs it.** Contacts go where an overhang would sag, and small bumps held by the wall beside them are left alone.
* **Keeps tall, thin parts steady.** Legs, staffs and cape edges get extra contacts as they grow, so they don't rock or break off mid-print.
* **Comes off cleanly.** Tapered tips touch the model at small points, with a thin gap for easier removal.
* **Works around the model.** Branches and tips lean to reach tight spots, and short gaps get mini pillars that are easy to clip.
* **Uses few pillars.** Nearby contacts share a pillar, tall pillars are braced, and wide feet with a brim hold them to the bed.

For how it decides all this, see the [design doc](resin_style_supports_design.md).

## Requirements

* OrcaSlicer 2.5.3 or later, with slicing pipeline plugin support.
* Orca installs the Python packages the plugin needs (shapely, numpy) on first use.

## Install

1. Download [`resin_style_supports.py`](https://github.com/WadeWaldron/resin-style-supports/blob/main/resin_style_supports.py) (use the download button on that page).
2. In OrcaSlicer, open **Plugins → Install local plugin** and pick the file.
3. To update, install the new file the same way.

**Working from a clone of this repo on macOS:** after the first install through Orca, `./deploy.sh` runs the tests and copies the plugin straight into Orca's plugin folder. Close Orca first. It needs [uv](https://docs.astral.sh/uv/) for the tests and `jq`; `./deploy.sh --skip-tests` skips the tests.

## Use

1. In **Process settings**, add **Resin Style Supports** under **Slicing Pipeline Plugin**. It goes there, not under G-code post-processing.
2. Turn Orca's own **Enable support** off. The slice stops if both are on. It also stops if the object is on a raft, or has painted supports, support blockers or support enforcers.
3. Slice, then check **Preview**. The pins print as part of the model, so they show up under the model's wall line types, not under Support. They use the model's filament and settings.

The plugin runs once per slice. If the preview doesn't update after a change, nudge the model to force a new slice.

If some contacts can't be reached by any pillar, Orca shows a warning such as "12 of 300 contacts could not be routed". The slice still finishes without them, even if that leaves no pins at all. It also warns about large flat areas, which pins can't hold well, about tall parts it can't steady without side contacts, and about thin parts that hang in mid-air and may not print.

The plugin leaves tiny specks out of the print: small pieces that start in mid-air and join the model within half a tip diameter of height. They'd print on air, so they start a few layers later, where they're attached. A speck is never larger than a tip. Nothing else is removed from the model.

## Settings

Open **Plugins → Config → Resin Style Supports** for global settings, or **Process → Plugin Configuration → Configure** to override them for one process. Hover over a setting to see its range and default. Click **Save settings**, then slice again.

### Nozzle sizes

The defaults are for minis printed with a 0.2 nozzle at 0.04 mm layers. For another nozzle, change only the **Tip diameter**:

* **0.4 nozzle:** 0.8 mm.
* **0.1 nozzle:** 0.25 mm.

These are starting points and haven't been tested as thoroughly as the defaults.

### Contacts

* **Maximum overhang distance** (1.5 mm): How far a spot of an overhang may be from what holds it before it needs a contact. Lower it if undersides sag or loop.
* **Maximum bridge distance** (3 mm): How far filament can be printed straight through the air between two points that hold it. Lower it if bridges sag.
* **Threshold angle** (30°): Surfaces flatter than this, measured from horizontal, are overhangs.
* **Tip diameter** (0.4 mm): Where the tip touches the model. A tip narrower than one extrusion width may not print. A thicker tip also holds a taller part before it needs more contacts. Mini pillars are as wide as a tip.
* **Tip length** (1 mm): Length over which the tip narrows from the pillar diameter to the tip diameter. Tips are vertical, but lean up to 45° when a contact has no room straight below it.
* **Vertical contact gap** (1 layer): Empty layers between a tip and the model. 1 snaps off cleanly; 0 holds more firmly.

### Pillars

* **Pillar diameter** (1.2 mm): Diameter of pillars, branches and braces.
* **Foot diameter** (8 mm): The flared foot where a pillar meets the bed. Feet are always printed whole, even where they reach past the model's outline seen from above.
* **Foot brim width** (3 mm): A single-layer brim on the first layer around every pillar foot on the bed, so lone pillars carrying many branches stay down. Brims close together merge. 0 turns it off.
* **Maximum brace length** (15 mm): Tall pillars are braced to their neighbours. This is the farthest apart two pillars can be, center to center, and still get braced. Half of it is the longest stretch of pillar left without a brace, wherever a neighbour can reach. Raise it if a tall pillar stands alone; lower it for more braces. 0 turns bracing off.
* **Support/object xy distance** (0.3 mm): Sideways gap between the model and every pin, except at the very top of a contact and where a pillar lands on the model.
* **On build plate only** (off): When off, supports can stand on the model, including mini pillars, if no route to the bed works. Turn it on to keep every support on the bed.
* **Maximum mini pillar length** (4 mm): Model-to-model supports this short or shorter print as a straight mini pillar. 0 turns mini pillars off.

### Branches

* **Maximum branch length** (10 mm): Longest angled branch from a contact to a pillar, measured along its slope. Longer branches put more contacts on fewer pillars.
* **Maximum tips per pillar** (12): Most contacts one pillar can carry.

### Stability

* **Height to base ratio** (2): How tall a part may get, compared with the width of what holds it, before it gets more contacts. Lower it if parts wobble or break off; raise it if small parts get too many.
* **Side contacts** (on): Lets the plugin steady a part by its walls, not only from underneath. These tips fuse to the wall, so they can leave a mark. Needs a tip length above 0.

### Orca settings it uses

None, apart from **Enable support**, which must be off. It also reads the nozzle diameter, to tell which edges are too thin to print. Orca greys out its support settings while supports are off, so everything the plugin needs is in its own settings.

## Tips

* **Lifted minis.** Raise the figure a few millimetres so nothing touches the bed.
* **Leave room around the model.** The plugin doesn't check for the edge of the bed or for other objects. With the default settings, feet and brims can reach about 15 mm past the model's edges.
* **Large flat undersides** wider than the bridge distance print poorly on pins. Tilt the model so they become slopes, sit them on the bed, or use Orca's own supports.
* **Too many pins on fingers, hair or spikes?** Raise the height to base ratio.
* **Print outer walls first** (Orca's Outer/Inner wall order), with Extra perimeters on overhangs off. On flat overhangs the pins only touch the outer loops, so those need to be there before the ones inside.
* **Make overhangs printable** (Orca, under Quality → Overhangs) at about 70° fills in many tiny overhangs, so they need no pins. It changes the model slightly.
* **Pins print as model walls,** so model speed and wall count apply to them too.

## License

GNU Affero General Public License v3.0 only. See [LICENSE](LICENSE).

* Copyright (C) 2026 Wade Waldron (Resin Style Supports changes).
* Copyright (C) 2026 Gartov (OrcaSlicer adaptation).
* Based on the work of Stavros Kasidis and BambuStudio contributors.
