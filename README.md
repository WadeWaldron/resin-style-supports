# Resin Style Supports

An OrcaSlicer plugin that adds resin-style point supports to FDM prints: thin pillars with tapered tips that touch the model at small points, so they snap or clip off cleanly.

I've spent a lot of time researching different support techniques for miniatures. My preferred supports have been resin style because of how cleanly they come off the miniature. However, I've never been happy with the complex workflow of using them with FDM prints. Doing it properly often involves a combination of a resin slicer, Blender with the Resin2FDM plugin, and then the actual FDM slicer. That got me thinking that I might be able to build a plugin for OrcaSlicer that would do a lot of the work for me.

I did a bit of research and came across [Resin Supports](https://github.com/danigt91/Gartov.OrcaSlicer.Plugin.ResinSupports) by Gartov, a Python port of the [pin support generator](https://github.com/stavroskasidis/BambuStudio-ResinSupports) by Stavros Kasidis and BambuStudio contributors. This plugin already did a lot of the hard work for me. However, there were some things I didn't like about it.

I didn't like the grid-based system it uses to lay out the supports. I didn't want a system that placed supports based on some arbitrary grid. I wanted something that placed the supports where they were needed. I had a similar issue with the bracing.

So I took the fundamentals of the original plugin, but modified it for my own requirements.

Here is an example of the results.

![A miniature in Orca's preview, held up by thin branching pillars with braces between them](docs/preview.png)

The same miniature, printed and painted. It's about 32 mm tall, printed with a 0.2 nozzle at 0.04 mm layers:

![The painted miniature on a round base, holding up a glowing lantern in one hand and a pistol in the other](docs/painted.jpg)

My painting and photography skills aren't the greatest. You'll have to trust me when I say that this mini looks much better in person than it does in a photo.

## What it does

* **Supports only what needs it.** This is a key principle behind the design. No arbitrary grid to enforce. If a support is needed, it adds one, even if that puts it close to another one. The distance between supports is dictated by the capabilities of the printer. How far can it extend an overhang before it starts to sag? What are its bridging capabilities? I measured these on my printer and tuned the defaults to match.

* **Keeps tall, thin parts steady.** One of the hardest parts of printing these is that often a small thin part like a staff, a sword, or even a leg, can end up supported by only a single point. Then as the piece grows, the constant wobble will break that piece off. I wanted to solve that so I introduced side contacts. These provide added support as the object grows so it doesn't snap off mid-print.

* **Comes off cleanly.** The tapered tips are the thing that I really love about resin style supports. They snip off cleanly without leaving a large amount of scarring. I also love the thin branches and supports that allow me to easily clip or break them. With a small gap in the z-distance, these supports break off with almost no effort.

* **Works around the model.** While I was testing, the original vertical tips were creating issues for me. In many cases, a support couldn't be added because there just wasn't room. I ended up introducing tips that could angle up to 45 degrees in order to work around tight spots. Combined with branches and tips that will get carved out to avoid the model if necessary, this allowed me to reach most of the critical areas.

* **Mini pillars for hard-to-reach areas.** Sometimes, a regular branch or pillar can't reach the spot it needs to because it's just too tight. I introduced mini pillars that build off of the model itself in order to reach these spots. I keep these mini pillars small so they are easy to slice off with a hobby knife. They provide the extra support for those hard-to-reach places.

* **Uses few pillars.** By the time I had added all of the features I wanted, and properly supported a model, I had a mess of pillars underneath, and bracing between them. In many cases, due to how the pillars were built, a new pillar would be added even though a nearby pillar could have done the job. So I added a step to merge nearby pillars. This helps reduce the overall support needed, and the bracing keeps things sturdy.

| ![Two pillars narrowing to small tips just below the model](docs/tips.png)              | ![An angled tip touching the side of a leaning staff](docs/side_contact.png)                              |
| :-------------------------------------------------------------------------------------: | :-------------------------------------------------------------------------------------------------------: |
| **Tapered tips** stop just short of the model, so they snap off.                        | **Side contacts** hold tall, thin parts by their walls.                                                   |
| ![One pillar splitting into several angled branches under the model](docs/branches.png) | ![Tall pillars joined by crossed braces, standing on wide round feet with a shared brim](docs/braces.png) |
| **Branches** let one pillar hold several spots.                                         | **Braces, wide feet and a brim** keep tall pillars steady.                                                |

For how it decides all this, see the [design doc](resin_style_supports_design.md).

## Requirements

* OrcaSlicer 2.5.3 or later, with slicing pipeline plugin support.

* Orca installs the Python packages the plugin needs (shapely, numpy) on first use.

## Install

1. Download [`resin_style_supports.py`](https://github.com/WadeWaldron/resin-style-supports/blob/main/resin_style_supports.py) (use the download button on that page).
2. In OrcaSlicer, open **Plugins → Install local plugin** and pick the file.
3. To update, install the new file the same way.

## Use

1. In **Process settings**, add **Resin Style Supports** under **Slicing Pipeline Plugin**.
2. Turn Orca's own **Enable support** off. This plugin is designed to work on its own. It's not designed to work with the existing Orca supports. If you enable both, the slice will stop with an error message. It also stops if the object is on a raft, or has painted supports, support blockers or support enforcers.
3. Slice, then check **Preview**. The pins print as part of the model, so they show up under the model's wall line types, not under Support. They use the model's filament and settings.

The plugin runs once per slice. If the preview doesn't update after a change, nudge the model to force a new slice.

If some contacts can't be reached by any pillar, Orca shows a warning such as "3 of 100 contacts could not be routed". The slice still finishes without them, even if that leaves no pins at all. It also warns about large flat areas, which pins can't hold well, about tall parts it can't steady without side contacts, and about thin parts that hang in mid-air and may not print.

The plugin leaves tiny specks out of the print. These are small pieces that start in mid-air and join the model within half a tip diameter of height. Leaving them out of the print eliminates the need for an extra support without a significant impact on the result. A speck is never larger than the spot where a support touches the model. These are the only thing left out of the model.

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

* **Maximum brace length** (15 mm): Tall pillars are braced to their neighbours. This is the farthest apart two pillars can be, center to center, and still get braced. Half of it is the longest stretch of pillar left without a brace, wherever a neighbour can reach. Pillars more than half this apart get crossed braces, or half a cross where a whole one doesn't fit. Lower it for more braces. Raising it isn't recommended: a long brace with nothing to steady it on the way gets wobbly. 0 turns bracing off.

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

* **Lifted minis.** Raise the figure 1-2 mm so nothing touches the bed.

* **Leave room around the model.** The plugin doesn't check for the edge of the bed or for other objects. With the default settings, feet and brims can reach about 15 mm past the model's edges.

* **Large flat undersides** wider than the bridge distance print poorly on pins. Tilt the model so they become slopes, sit them on the bed, or use Orca's own supports.

* **Make overhangs printable** (Orca, under Quality → Overhangs) at about 70° fills in many tiny overhangs, so they need no pins. In my testing, 70° was barely noticeable but eliminated some of the questionable spots on the model. It changes the model slightly.

* **Pins print as model walls,** so model speed and wall count apply to them too.

## Development

You only need this section if you're changing the plugin's code. To use the plugin, follow [Install](#install) instead.

`deploy.sh` is a macOS script for trying out code changes in Orca. It runs the tests, and if they pass, it replaces the copy of the plugin installed in Orca with the one from your clone of this repo. It can't do the first install, so install the plugin through Orca once before you use it.

1. Install [uv](https://docs.astral.sh/uv/), which runs the tests, and `jq`.
2. Close Orca.
3. Run `./deploy.sh`, or `./deploy.sh --skip-tests` to skip the tests.

## License

GNU Affero General Public License v3.0 only. See [LICENSE](LICENSE).

* Copyright (C) 2026 Wade Waldron (Resin Style Supports changes).

* Copyright (C) 2026 Gartov (OrcaSlicer adaptation).

* Based on the work of Stavros Kasidis and BambuStudio contributors.
