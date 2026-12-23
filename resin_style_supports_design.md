# Resin Style Supports: contact spacing design

Status: draft, 2026-12-16. Island support added 2026-12-18 (v2.1.0). Settings regrouped 2026-12-18 (v2.1.1). Plugin-only settings added 2026-12-18 (v2.2.0).

## Goal

Contact spacing should be one setting in millimetres that means the same thing at every layer height and nozzle size.

* **Settings mean what they say.** A spacing of 3 mm gives contacts about 3 mm apart, whatever the layer height or nozzle.

* **Fewer settings, not more.** Replace density and minimum spacing with one spacing value, and add only a minimum overhang area.

* **Contacts where they matter.** Always support lowest points and downward tips. Never leave a wide ledge hanging off a single contact.

* **Skip tiny overhangs.** Overhangs below a minimum area get no contacts, unless they start in mid-air.

## Background

### How contacts are placed today

`_contacts` and `_samples` are the same as in the original Resin Supports plugin by Gartov (v1.3.0).

1. For each layer, find the patches that overhang the layer below by more than the threshold angle.
2. Lay a grid over each patch with
   `pitch = max(min_spacing, √(3.7 × 100/density × nozzle/0.4 × layer/0.2))`.
3. Drop any point closer than the minimum spacing in 3D to one already kept.
4. Route each contact, highest first. Contacts that can't be routed are dropped and counted in a warning.

### Problems

* **Density does nothing at mini layer heights.** The density term shrinks with layer height, so the minimum spacing (default 1.5 mm) always wins. Density only takes effect below about 33% (0.4 nozzle), 16% (0.2) or 8% (0.1) at 0.04 mm layers.

* **Every patch gets at least one point,** however small.

* **Grids are centered per patch,** so they don't line up between neighbouring patches or layers.

### Why the original looked sparse

Both versions sample the same contacts. The original dropped most of them during routing. On a 0.04 mm layer, a sloped underside shifts outward by about 0.07 mm per layer. That puts its contacts within the 0.2 mm xy distance of the layer below, and the original checked the tip against that distance. Resin Style Supports checks tips only against the model itself, so those contacts now get through.

Test model: pedestal, 16° flared underside, flat tab, 0.04 mm layers, default settings.

| Version                                   | Sampled | Routed | Dropped | Pillars |
| ----------------------------------------- | ------- | ------ | ------- | ------- |
| Original                                  | 119     | 9      | 110     | 2       |
| Resin Style Supports                      | 119     | 109    | 10      | 19      |
| Resin Style Supports, tip change reverted | 119     | 9      | 110     | 2       |

The routing change is correct. The density of supports has to be fixed in sampling.

## Terms

* **Contact:** a point on the model's underside that gets supported.

* **Tip:** the tapered top of a pillar, narrowing from the pillar diameter to the tip diameter where it touches the model.

* **Pillar:** the main tapered support. Usually rises from the bed, and stands on the model only when no route to the bed works.

* **Foot:** the flared base of a pillar on the bed.

* **Branch:** an angled member from a contact to a nearby pillar.

* **Brace:** a diagonal between two pillars on the bed.

* **Mini pillar:** a short, straight column from the model to the model, with no taper or branches.

* **Overhang region:** one connected overhang, followed up through all the layers it spans.

* **Spike:** a tall, thin part of the model pointing down, like a sword tip.

## Settings

All plugin settings, grouped as in the config dialog. Defaults in parentheses are the current code values. Settings marked **v2.2.0** changed in that version. See [Plugin-only settings](#plugin-only-settings).

### Contacts

* **Contact spacing** (3 mm, **new**): Target 3D distance between contacts. No scaling by layer height or nozzle. Replaces Contact density and Minimum contact spacing.

* **Minimum overhang area** (1 mm², **new**): Overhangs smaller than this, seen from above, get no contacts. Islands that start in mid-air always get one. 0 turns it off.

* **Threshold angle** (30°, **v2.2.0**, was Custom threshold angle): Overhangs steeper than this from vertical get contacts. Same meaning as Orca's Threshold angle, but set only here.

* **Tip diameter** (0.8 mm): Diameter where a pin touches the model, at both ends: the top layer of a tip, and the bottom layer of a pillar that stands on the model. 0.8 mm fits a proper loop on a 0.4 nozzle; set it lower per process for smaller nozzles (about 0.4 for 0.2, 0.25 for 0.1). Can't be larger than the pillar diameter.

* **Tip length** (1.0 mm, renamed from Taper length): Length of the tip, which narrows from the pillar diameter to the tip diameter. Measured along the tip, so a leaned tip (v2.5.0, see [Angled tips](#angled-tips)) is the same length as a vertical one. 0 turns the taper off.

* **Vertical contact gap** (1 layer, **v2.2.0**, was 0 mm): Number of empty layers between the tip and the model above it. Whole numbers only. 0 means tips touch the model; 1 is what removed cleanly on test minis.

### Islands

See [Island support](#island-support).

* **Island support height** (1.5 mm, **new**): How far above an island's lowest point its underside gets dense support. 0 turns island support off.

* **Island contact spacing** (1.5 mm, **new**): Distance between contacts under an island, within the island support height. Measured from above.

### Pillars

* **Pillar diameter** (1.2 mm): Diameter of pillars, branches and braces.

* **Foot diameter** (8.0 mm): Diameter of the flared foot on pillars that stand on the bed. At or below the pillar diameter there's no flare.

* **Foot height** (1.0 mm): Height over which the bed foot narrows to the pillar diameter. 0 turns the flare off.

* **Foot brim** (off, **v2.3.0**): Adds a single-layer brim around every pillar foot on the bed. See [Foot brim](#foot-brim).

* **Foot brim width** (3.0 mm, **v2.3.0**): How far the brim reaches past the edge of each foot.

* **Pillar bracing** (Zigzag): How nearby pillars are braced: Cross, Zigzag, Dynamic (Cross when 3 or more spans fit, otherwise Zigzag) or None. From v2.4.0 pillars on the model are braced too; mini pillars never are. See [Bracing on the model](#bracing-on-the-model).

* **Support/object xy distance** (0.3 mm, **v2.2.0**, was Custom support/object xy distance): Horizontal gap kept between the model and pillars, branches and braces. Pins only come closer than this at the very top of a contact and where a pillar or mini pillar lands on the model (see [Contact shape](#contact-shape)). Used both when routing (a member inside the gap is rejected) and when building each layer (pins are trimmed back from the model). 0.3 mm is the value the test minis were printed with.

* **On build plate only** (on, **v2.2.0**, was read from Orca): When on, nothing stands on the model: no mini pillars, and no pillars on the model.

### Mini pillars

A support that runs from the model to the model is a mini pillar if it's no longer than the maximum mini pillar length. Otherwise it's a normal tapered pillar. Supports on the model are only tried when no route to the bed works. They're kept at least the contact spacing apart, seen from above, measured between their contacts, except for island contacts (see [Crowding rule](#crowding-rule)).

* **Maximum mini pillar length** (4.0 mm, renamed from Short pillar length): Model-to-model supports this short or shorter print as a straight mini pillar with no taper or branches. 0 means they're always tapered pillars.

* **Mini pillar diameter** (0.8 mm, renamed from Short pillar diameter): Diameter of mini pillars.

### Branches

* **Maximum branch length** (10.0 mm): Longest angled branch from a contact to a pillar, and the farthest apart two pillars can be and still get braced. 0 means vertical pillars only, with no bracing.

* **Maximum tips per pillar** (8): Most contacts one pillar can carry, counting its own.

### Other

* **Export pins as a separate part** (off): Writes the model and pins as two parts in a new 3MF instead of adding the pins to the slice.

* **3MF export path** (blank): Absolute path for that 3MF. Existing files are never overwritten.

### Side contacts

Added in v2.6.0; see [Side contacts](#side-contacts).

* **Side contacts** (off): Adds tips against the sides of tall, thin parts that aren't held in both directions.

* **Height to base ratio** (3): How tall a part may stand over its holds, as a multiple of their narrowest width, before it gets a side contact.

* **Minimum height** (3.0 mm): Parts shorter than this above their last hold never get a side contact.

### Removed

* **Contact density**: Scaled by layer height and nozzle, so it does nothing at mini layer heights. Replaced by Contact spacing.

* **Minimum contact spacing**: Merged into Contact spacing.

* **Spacing of pillars on the model**: Replaced by Contact spacing.

* **Require all contacts to be supported**: Stopped the slice on any routing warning, and nearly every slice has some. The warning is enough.

* **Tip penetration**: Never pushed into the model. It only widened the last layers of the tip, which the tip diameter now controls directly. See [Contact shape](#contact-shape).

* **Override Orca support/object xy distance** and **Override Orca threshold angle** (v2.2.0): The plugin no longer reads these from Orca, so there's nothing to override. Their values are plain plugin settings now.

### Orca settings the plugin reads

* **Enable support**: Must be off, or the slice stops.

* **Layer heights**: The model's own slices, which set where contacts go and how many layers the vertical contact gap is.

From v2.2.0 the plugin reads no other support settings from Orca. Threshold angle, Support/object xy distance and On build plate only are plugin settings. See [Plugin-only settings](#plugin-only-settings).

## Plugin-only settings

### Problem

The plugin needs Orca's Enable support off, and Orca greys out every support setting while it's off. So changing the threshold angle, xy distance or On build plate only meant turning supports on, editing, and remembering to turn them off again. The override toggles worked around that, but split each setting into two (an Orca value and a custom one).

### Change (v2.2.0)

* **All values live in the plugin.** Threshold angle, Support/object xy distance and On build plate only become plain plugin settings, keeping Orca's names. The override toggles and the Overrides group go away. Threshold angle joins Contacts; xy distance and On build plate only join Pillars.

* **Vertical contact gap in layers.** The gap was always rounded up to whole layers, so a distance was misleading: 0.04 mm meant one layer at 0.04 mm layers but a full 0.2 mm at 0.2 mm layers. A layer count means the same thing at every layer height. Default 1, which is what removed cleanly on test minis.

* **Defaults match what was printed.** xy distance 0.3 mm (the test minis used Orca's 0.3), threshold angle 30°, On build plate only on.

### Saved settings

The changed settings get new config keys (`threshold_angle`, `xy_distance`, `on_build_plate_only`, `vertical_contact_gap_layers`), so old saved values can't be misread (an old 0.04 mm gap would otherwise read as 0.04 layers). Old keys are ignored, and those settings fall back to the new defaults. Profiles that saved plugin settings need re-saving once; the three Resin Supports process profiles in this repo get updated with the change.

## Contact shape

Tapered pins touch the model at exactly the tip diameter. Mini pillars touch it at the mini pillar diameter.

* **Tips:** The top layer of a tip is exactly the tip diameter and touches the model's overhang layer (with the vertical gap at 0). Today the tip radius is measured at the middle of each layer and the taper runs 0.3 mm past the contact, so the top layer comes out wider than the tip diameter.

* **Pillars on the model:** The bottom layer is exactly the tip diameter and sits on the model's top surface. It no longer sinks into the model. The foot still widens to the pillar diameter over the fixed 1.5 mm landing.

* **Mini pillars:** Straight at the mini pillar diameter for their whole length, top and bottom. They have no tip and no landing taper.

* **Contact height:** Only the top of a contact may come closer to the model than the support/object xy distance. That height is the contact's radius × tan(threshold angle), the height over which a supported slope is still within the contact's radius: about 0.23 mm for a 0.8 mm tip at 30°. Below it, tips and mini pillars keep the xy distance like pillars do, so they don't fuse to nearby walls.

Pins are added to the model's own slices, so any part pushed into the model would merge with it and print as model anyway, or possibly print twice. Touching is enough for the layers to bond.

A tip diameter narrower than about one extrusion width may not print. Preview will show this as a missing tip.

## Sampling design

1. **Group overhangs across layers.** Link each layer's overhang patches to touching patches on the layer below to form overhang regions. At 0.04 mm layers a slope is a sliver about 0.1 mm wide per layer, so area has to be measured on the whole region seen from above, not per layer.
2. **Islands always get a contact.** An island that starts in mid-air (a patch with nothing below it, including a spike's tip, and more than one overhang reach away from the layer below) gets a contact at its lowest point. These ignore the minimum area and the spacing, but stay at least one tip diameter apart.
3. **Skip small regions, then lowest points.** Regions whose area from above is below the minimum get nothing else. Every other region gets a contact at its lowest layer, such as the spot where an overhang leaves a wall. Applying the minimum area here, not to islands, is what lets it skip tiny bumps while never leaving an island in mid-air.
4. **Fill at the spacing.** Lay one grid over each region as seen from above, at the contact spacing. Each grid point takes the Z of the layer whose patch it falls in. One grid per region means points line up across the whole overhang instead of restarting on every layer. Drop points closer than the spacing in 3D to a kept point. 3D stays on purpose, so stacked features (an arm over a skirt) don't knock each other's contacts out. On shallow slopes it differs from spacing measured from above by only a few percent.
5. **Coverage check.** If any part of a region is more than one spacing from a contact, add a contact at the farthest spot and repeat. This catches a wide ledge held by a single contact. It uses the same spacing value, with no new setting.
6. **Island support.** The bottom of each island, up to the island support height, gets contacts at the island contact spacing, whatever the angle. See [Island support](#island-support).

Routing is unchanged. Contacts that can't be routed are still dropped and reported.

## Island support

### Problem

Minis are usually printed lifted, with nothing under them, so the lowest parts of the figure start in mid-air as islands. Two spots came out under-supported on a lifted test mini (0.2 nozzle, 0.04 mm layers):

* **Boots.** A boot's underside rises steeply from its lowest point, steeper than the threshold angle, so it gets only the island contact. With a vertical contact gap, a boot resting on one contact rocks and can break off.

* **Cloak hem.** The hem rises gently over a wide area. At 3 mm contact spacing that area isn't held well enough. Lowering the contact spacing to 1 mm helps the hem but adds contacts across the whole figure, and still doesn't help the boot.

A first attempt followed every floating piece up until it joined the rest of the model. On a lifted figure nothing is anchored, so the whole figure counted as floating and got far too many contacts. It was rolled back. Island support only looks at a short band at the bottom of each island.

### Rules

1. **Start.** Every island that starts in mid-air (sampling step 2) starts a band at its lowest layer.
2. **Follow it up through the band.** On each layer up to the island support height above the island's lowest point, the island is the part of the layer's solid that touches it on the layer below. Islands that join inside the band become one. If the island touches other model on the layer below, its band ends there: it's held by that model.
3. **Footprint.** The island's footprint is everything it covers inside the band, seen from above. Each spot's underside is the lowest layer of the island inside the band that covers it.
4. **Contacts.** Lay a grid over the footprint at the island contact spacing. Each grid point gets a contact on the underside below it. Then add contacts at the farthest uncovered spots, as in the coverage check, until every part of the footprint is within the island contact spacing of a contact. Contacts already there (the island contact, normal overhang contacts) count, so island support only fills the gaps.
5. **Above the band**, normal rules apply.

### Contact shape

Island contacts often sit on slopes steeper than the threshold angle, like the side of a boot. Under the normal [contact height](#contact-shape) the pin just below the tip would be inside the xy distance of that slope and be rejected. So for island contacts the whole tip (the tip length) may come up to the model. Below it the xy distance applies as usual.

### Effects

* **Boot:** contacts spread around its underside in the first 1.5 mm, not just at the tip.

* **Cloak hem:** a gentle rise climbs little over a wide area, so most of it is inside the band and gets the tighter spacing. The rest of the cloak keeps the contact spacing.

* **Lifted figure:** the bottom 1.5 mm of the figure gets contacts at 1.5 mm, like a resin print's base supports. Nothing above that changes.

* **Small islands:** a fingertip or hair end narrower than the island contact spacing gets few extra contacts, since most of it is already within reach of the island contact.

* **Island on a spike:** a sword pointing down gets dense contacts only along its first 1.5 mm.

### Open questions

* **Steep pieces taller than the band.** A boot whose steep part rises higher than 1.5 mm only gets support up to the band. Raise the island support height if that happens.

* **Contact gap for island contacts.** They could use a 0 gap (fused) for a firmer hold, while other contacts keep the vertical contact gap. Start with the same gap.

## Spikes

A spike pointing down, like a sword tip, gets one contact at its tip, then nothing until its sides flatten out past the threshold angle. That can leave a tall, thin part wobbling on a single contact.

The plugin doesn't fix this automatically. An automatic cross bar was tried and removed: detection fired on fingers, hair, horns and other thin details that didn't need it, and put bars in odd places. Add cross bars by hand in the model where a spike needs one.

## Foot brim

Added in v2.3.0.

### Problem

A pillar standing by itself can carry many branches (up to the maximum tips per pillar) on one 8 mm foot. All that leverage sits on a small patch of first layer, so it may pull off the bed during the print.

Orca's own brim doesn't help. It's built around the model's first layer, before the plugin adds pins, so on a lifted mini it surrounds whatever small piece touches the bed and not the pillar feet. (This is what prints show; it hasn't been confirmed in Orca's code.)

Bigger feet aren't the answer either. The flared foot is already one of the slowest parts of the supports to print, and a wider one would make that worse.

### Rules

1. **First layer only.** The brim is one layer: the first layer, at the first layer height. Nothing above it changes.
2. **Around every bed foot.** Each pillar that stands on the bed gets a ring from the edge of its foot out to the foot brim width. The ring touches the foot with no gap, so the two print as one piece.
3. **Merge close brims.** Brims are joined into one shape, and gaps between neighbouring brims narrower than the brim width are filled, so there are no thin slivers that print badly.
4. **Keep clear of the model.** The brim keeps the support/object xy distance from the model's first layer, like pillars do.
5. **May reach past the model's bounding box.** On a lifted mini the feet already fill that box, so a brim kept inside it would add nothing. From v2.3.1 no pins are clipped to the box (see [No bounding box clip](#no-bounding-box-clip)).
6. **Not on the model.** Pillars and mini pillars standing on the model get no brim.
7. **Off by default.** It's turned on per print when a pillar looks likely to come loose.

### Settings

* **Foot brim** (`foot_brim`, off): Turns the brim on.

* **Foot brim width** (`foot_brim_width`, 3.0 mm, range 0.5 to 20): How far the brim reaches past the edge of each foot. In the Pillars group, under the foot settings.

### Effects

* **Lone pillar with many branches:** a 14 mm wide first layer instead of 8 mm, at the cost of one extra layer of plastic.

* **Pillars close together:** one shared brim patch, which also ties them together on the bed.

* **Print time:** a single layer adds little. If the brim holds well, smaller or shorter feet could save time later. That's a separate change after a test print.

### Open questions

* **Removal.** Confirmed by the user after printing with it (12-20): the brim comes off with the pillars, with no separate removal.

* **Default width.** 3 mm is a starting point. Tune after a test print.

* **Outside the bounding box.** Checked in Preview: the brim prints normally past the model's bounding box.

## No bounding box clip

Added in v2.3.1. Always on: there's no setting.

### Problem

Every pin used to be clipped to a box around the model, seen from above (its bounding box, inherited from the original plugin). A pillar near the edge of that box had part of its foot outside it, so that side of the foot was cut off flat. On a lifted mini this is common: the feet (8 mm across) are wider than the figure's edges. A cut foot holds less of the bed, which is the opposite of what the foot is for.

### Change

* **The clip is gone.** Pins are only trimmed back from the model (the support/object xy distance), never to the bounding box.
* **Routing is unchanged.** Pillar positions are still chosen inside the box, and branches and braces run between points inside it. So in practice only feet, the foot brim, and the outer half of a pillar sitting right at the edge reach past it.
* **Why it's safe:** the foot brim was the first time pins went outside the bounding box, and it looked normal in Preview.

## Bracing on the model

Added in v2.4.0. Always on: it follows the existing Pillar bracing setting, with no new setting.

### Problem

Bracing skips every pillar that stands on the model. On minis that's fine, since supports on the model are short. On large prints many contacts can't reach the bed past the model, so they stand on it, and those pillars can be tens of millimetres tall. With no braces they're a field of loose straight sticks that can wobble or snap partway through a multi-day print.

### Rules

1. **Pillars on the model are braced** like bed pillars, using the same mode (Cross, Zigzag, Dynamic). None still turns all bracing off.
2. **Mini pillars are never braced.** They're at most the maximum mini pillar length (4 mm by default), which leaves no room for a brace.
3. **Braces start above the landing.** On a bed pillar the lowest brace starts at the top of the foot (foot height). On a pillar on the model it starts at the top of the landing taper (1.5 mm), where the pillar reaches full diameter. With two pillars, the higher of the two starts wins.
4. **Model and bed pillars can brace to each other.** A pillar on the coat can tie into a bed pillar next to it.
5. **Same limits as today.** Two pillars are braced only if they're at most the maximum branch length apart and there's room for at least one span between the lowest start and the lower of the two tip bottoms. Braces that would hit the model (inside the xy distance) are skipped.

### Effects

* Large models: tall pillars on the model get the same lattice as bed pillars.
* Minis: braces appear only where two pillars on the model, both taller than the maximum mini pillar length, stand within the maximum branch length of each other, or next to a bed pillar. That's rare at the defaults, but some mini slices will change.
* Bed-only setups (On build plate only on) are unchanged, since there are no pillars on the model.

### Open questions

* **Only the nearest neighbour is tried.** Covered by [Next-neighbour bracing](#next-neighbour-bracing).

* **Pillar diameter for large prints.** Bracing helps, but a 1.2 mm pillar 50 mm tall is still thin. Large prints probably want a bigger pillar diameter; whether that needs anything beyond a different saved setting is left for after a test print.

## Next-neighbour bracing

Planned for v2.4.1. Always on, with no new setting.

### Problem

Each pillar tries to brace to one pillar only: the nearest earlier one within the maximum branch length. If every brace to that pillar would hit the model, the pillar gets no braces, even when a farther pillar has a clear path. Around a large body the nearest pillar is often on the other side of the model, so many pillars stay bare. On the canopy test one of three pillars stays unbraced this way.

### Rules

1. **Try neighbours nearest first.** Same candidates as today: earlier pillars within the maximum branch length, at least one pillar diameter away, not mini pillars.
2. **Stop at the first neighbour that gets a brace.** A neighbour counts once at least one of its brace spans is clear of the model. One braced neighbour per pillar, as today, so the lattice doesn't get denser.
3. **Skip neighbours with no room.** A neighbour where not even one span fits between the brace start and the tips (count < 1) is skipped, as today, and the next one is tried.
4. **Everything else unchanged:** brace mode, where braces start, and the xy distance check.

### Effects

* Large models: pillars whose nearest neighbour is blocked by the model now brace to the next clear one.
* Minis and bed pillars: same rule, so a bed pillar whose nearest brace hit the model now gets one to a farther pillar. Expect a few more braces on some minis; contact counts don't change.
* Slightly more routing work: each blocked neighbour costs one more clear check per span.

### Open questions

* **Longer spans.** Braces always run at 45°, so a farther neighbour means fewer, longer spans: at the 10 mm maximum branch length, one span per 10 mm of height. That's fine for stiffness but leaves short pillars unbraced (rule 3). Revisit if test prints show it.
* **More than one neighbour.** Tall pillars on large models might want braces in two directions, not one. Left for after a test print on a large model.

## Angled tips

Added in v2.5.0. Always on, with no new setting.

### Problem

Every tip runs straight down from its contact for the full tip length before it can join a pillar or turn into a branch. If the model comes within the xy distance of that vertical line anywhere along the tip, or just below it where the branch starts, every route fails and the contact is dropped. A typical case is an island with a bump on the model just beside the spot below it: there's room for a support, but not straight down. An island whose contact is dropped prints in mid-air.

### Rules

1. **Only when a contact fails.** Routing tries everything it does today first (straight pillar, branch to a pillar, branch to the bed, standing on the model). Contacts that route today come out exactly the same.
2. **Lean angles up to the branch angle.** The tip leans 15°, 30° or 45° from vertical. 45° is the steepest a branch runs, so a tip never leans more than a branch. Smallest angle first, so tips stay as close to vertical as possible; each angle is tried in 12 directions (every 30°). The first lean that routes is kept.
3. **Same tip, tilted.** The tip is the tip length long, measured along its slant, and keeps its taper: exactly the tip diameter at the contact, widening to the pillar diameter at its base. The vertical contact gap and the contact height rules (only the top of a contact may come closer than the xy distance) are unchanged.
4. **Routed from the base of the tip.** From the base, routing runs as it does for any contact, without a second tip: a straight pillar to the bed or the model, a branch to a pillar, or a branch to the bed. Never a mini pillar: mini pillars are a separate kind of support, and a leaned tip widens to the pillar diameter, so it always sits on a full-size pillar or branch. A pillar from a tip's base to the model is a normal pillar on the model, with its landing taper, however short. If that pillar is shorter than the landing taper, it widens as far as it can and stops there, and the tip above only widens to match: it tapers out from the contact to whatever width the pillar reached, then the pillar tapers back in to the tip diameter on the model. Getting only partway to the pillar diameter is fine; nothing overhangs. (A single vertical pillar on the model already does this when its tip and landing tapers overlap.) The usual limits apply (maximum branch length, maximum tips per pillar, on build plate only, the crowding rule for supports on the model).
5. **The tip must be clear.** The tilted tip has to stay out of the xy distance from the model along its whole length, like a branch, apart from its very top.
6. **Island contacts too.** Contacts under islands lean the same way.

The joint between a leaned tip and what's below it is the same kind of bend as today's joint between a vertical tip and a branch, with the angles swapped.

### Effects

* Contacts dropped today because the model crowds the space right under them now route. A rough version of these rules, run on a mini at 0.04 mm layers with a 1 mm tip, cut dropped contacts by about three quarters, including an unsupported island.
* For comparison on the same mini: retrying with shorter tips, or letting the tip only follow the branch's angle, rescued about a quarter.
* Slicing does more work only for contacts that would fail today: up to 36 extra tries each.

## Crowding rule

Added in v2.5.0. Always on, with no new setting.

### Problem

A support standing on the model is rejected if another support standing on the model is within the contact spacing (3 mm), seen from above. That crowding rule keeps narrow gaps from filling up with supports. Two problems:

* **It's measured where the support stands, not where it holds.** The distance is taken from the spot where the pillar meets the model. A leaned tip moves that spot up to the tip length sideways, so a contact that's crowded can lean just far enough to pass the check. The same contact then ends up as a leaned tip on a short stub instead of being rejected.
* **It overrides islands.** It applies to island contacts too, so an island can lose its only contact because of supports 2–3 mm away that aren't physically close to it. That contradicts the island rule that every island gets a contact.

### Rules

1. **Measured between contacts.** The distance is taken between the contact being routed and the contacts of supports already standing on the model, seen from above, wherever their pillars meet the model. Leaning, branching or anything else about the route can't change whether a contact is crowded.
2. **Island contacts skip the crowding rule.** That covers both kinds: the contact at an island's lowest point, and the denser contacts under its bottom (island support).
3. **They still count for others.** A support on the model under an island contact still makes later overhang contacts near it crowded.
4. **Everything else is unchanged:** the xy distance, the mini pillar length, and the order of routes (bed first, the model last).

### Effects

* A crowded overhang contact is rejected however it might route; it can no longer lean around the rule.
* Islands that only have room for a support on the model keep a straight mini pillar or pillar instead of being dropped or leaning around the rule.
* Slightly more supports on the model near islands; slightly fewer elsewhere, where leaning used to dodge the rule.

## Side contacts

Added in v2.6.0. Optional, off by default.

### Problem

Supports only go under overhangs and islands. A tall, thin part that rises straight up (a staff, a spear, the edge of a cape) has no overhang, so it gets no support, even when it's held only by a narrow neck or by one support far below. As it gets taller the nozzle pushes it around, which shows up as ringing, blobs or a part that breaks free. Today the fix is to add small sacrificial pins to the model by hand so the plugin has something to support.

A part is usually stable when it's held in both directions. What matters is how wide its holds are, seen from above, in their narrowest direction, compared with how far the part rises above them.

### Rules

1. **Runs after normal routing.** Contacts are placed and routed as they are today. Supports that routed count as holds, so side contacts only go where nothing else is holding a part.
2. **Follow each part up the layers.** Each connected piece of the slice is followed from layer to layer. Pieces that merge join their holds; a smaller piece that splits off a larger one starts fresh.
3. **What holds a part:**
   * its outline on the first layer, if it starts on the bed;
   * its cross-section where it splits off a larger piece;
   * every routed support contact on it;
   * every side contact already added to it.
4. **The test.** The base width is the short side of the smallest rectangle around all the holds, seen from above. The height is how far the current layer is above the highest hold. A part fails when its height is at least the minimum height and at least the height-to-base ratio times the base width. A base width under 0.5 mm counts as 0.5 mm, so a part hanging from a single contact is treated as narrow, not as infinitely unstable.
5. **Where the contact goes.** On the failing layer, at the point on the part's outline farthest out along the narrow direction of its base, on whichever side of the base that point is. That widens the base where it's weakest. The new contact counts as a hold from then on.
6. **The contact is a tip pushed against the wall.** A leaned tip (see [Angled tips](#angled-tips)) comes up from below and outside the part, aimed at the wall point. It always leans 45°, pointing straight out from the wall first, then turned 30° and 60° either way if that's blocked. A steeper tip would run along the wall and fuse to it over most of its length. Its top end is centred on the wall, so half its top layer overlaps the wall; leaning 45°, it moves off the wall as it goes down, so only its last few layers fuse. Below that it keeps the xy distance like any tip. That small overlap is where it breaks off, like the narrow end of a normal tip. There's no top Z gap, since there's nothing above the tip. The tip is the tip length long and keeps its taper.
7. **Routed like any leaned tip.** From the base of the tip: a straight pillar to the bed or the model, a branch to a pillar, or a branch to the bed. Never a mini pillar. Bracing, maximum branch length, maximum tips per pillar and on build plate only apply as usual. Like island contacts, side contacts skip the crowding rule: the part needs them, and the supports already holding it are usually close by.
8. **If the spot is blocked.** Try the next 5 points out along the same side of the outline (0.2 mm apart), then the 6 farthest out on the other side. If none route, the part is skipped and counted with the dropped contacts, and its height is measured afresh from that layer, so it's tried again once it has risen another minimum height.
9. **Needs a tip.** With tip length 0 there's no tip to lean, so no side contacts are added.

### Settings

* **Side contacts** (off, `side_contacts`): Turns this pass on.
* **Height to base ratio** (3, `side_contact_ratio`, 0.5 to 50): How tall a part may stand over its holds, as a multiple of their narrowest width, before it gets a side contact. Higher means fewer side contacts.
* **Minimum height** (3.0 mm, `side_contact_min_height`, 0.5 to 100 mm): Parts are never given a side contact until they're at least this tall above their last hold, so small details are left alone.

Tip size comes from the existing tip diameter and tip length. Orca has no matching settings, so these use the plugin's own names.

### Effects

* Tall, thin parts get held without editing the model. On a tilted mini at 0.04 mm (ratio 3), 6 side contacts went in the same places as 4 hand-placed pins, plus one on a part near the top and one on a small piece hanging from a single contact. Ratio 5 would put 4 and miss two of the hand-placed spots.
* Each side contact leaves a small mark on a side surface, the same as a hand-placed pin.
* Slicing does extra work only when this is on: one pass over the layers plus routing for each side contact. On that mini it added about 0.1 s.

### Open questions

* **Narrowing without a split.** A part that narrows from a wide base without splitting (a thin post on a slab, with nothing beside it) keeps the slab's outline as its hold, so it's never treated as thin. Its own cross-section isn't counted as a hold. Parts that split off a larger piece, the usual case on a figure, are handled.

* **Pieces on one contact.** A piece hanging from a single contact counts as 0.5 mm wide, so it gets a side contact as soon as it's 3 mm tall. That may be more than needed.
* **Height on the part.** The contact goes on the first layer that fails, so it sits low on the free part. Hand-placed pins sometimes sit higher. Measuring at the top of each part instead is an option.
* **Merging.** When pieces merge, their holds are combined and the merged part is measured from the most recent of their last holds. That's generous to a loose piece joining a well-held one, which is usually right, since the join itself holds it.

## Implementation checklist

* Rename the plugin in the script header to "Resin Style Supports" so it can be installed next to the original. Bump the version.
* Rename config keys to match the new names (`pin_support_short_pillar_*` → mini pillar, `pin_support_head_width` → tip length, and so on). Drop removed keys. Old saved values are ignored.
* Update the config dialog groups, labels, help text and defaults, and the description in the script header.
* Remove the nozzle diameter code (`_nozzle_diameter`, `_REFERENCE_NOZZLE`, `_REFERENCE_LAYER_HEIGHT`).
* Move the test harness into the repo. Done: `test_resin_style_supports.py`.

## Testing

Run `test_resin_style_supports.py` (the command is in its docstring). It stubs the `orca` module, builds synthetic layers, and runs `_plan` and the per-layer sections, then checks the results.

Test models (all in the harness), plus a flared underside from the Background test:

* Crease (a small bump starting 0.03 mm off a wall): checks it isn't treated as an island.

* Wall ledge (a ledge off a column): contacts next to the wall. For every model, the harness also checks that no pin comes within the xy distance of the model except at the top of a contact or where it lands on the model.


* Flat ledge on a single stem: checks the coverage check.

* Downward spike (cone pointing down): checks that the tip gets a contact.

* Arm over a skirt: checks that stacked features keep their own contacts.

* Scattered tiny overhangs: checks the minimum area.

* Lifted boot (**new**): a boot that starts at a point and rises steeply, then a leg. Checks that the boot gets several contacts inside the band, that contacts above the band are the same with island support on or off, and that island support height 0 leaves only the island contact.

* Lifted hem (**new**): a wide, gently rising underside that starts in mid-air. Checks that contacts inside the band are within the island contact spacing of each other, and that the rest keeps the contact spacing.

* Every existing model with no islands keeps the same contacts.

* Vertical contact gap (v2.2.0): with 0, 1 and 2 layers, at 0.04 and 0.2 mm layers, each tip stops exactly that many whole layers below its contact. Fractional and out-of-range gaps are rejected. The model results above use xy distance 0.35 mm and gap 0 so they stay comparable with earlier versions; at the v2.2.0 defaults (0.3 mm, 1 layer, on build plate only) every model still routes, with the same counts or within one or two contacts.

* Side contacts (v2.6.0), at 0.04 and 0.2 mm with the setting on:
  * Split post: a slab that splits at Z 1 into a fat column and a 0.8 mm post rising to Z 12. The post gets 3 side contacts (Z 4, 7, 10); the column gets none.
  * Hanging post: a 0.8 mm post starting in mid-air at Z 2, rising to a plate at Z 10, beside a 5 mm column. The post gets 2 (Z 5, 8). With a 3 mm column instead, the column also got one at Z 9, which is what the rule says.
  * Split rejoin: a block that splits at Z 3 into a column and a 0.8 mm post that rejoin at Z 9. One side contact on the post at Z 6, none after the rejoin.
  * Every side contact leans exactly 45°, ends just outside the wall, and its top layer overlaps the wall by 30–60% of its area. The xy distance check passes. Ratio 20 and tip length 0 add none. With the setting off (the default), no side contacts and every existing model's counts are unchanged.
  * Real tilted mini at 0.04 mm: 6 side contacts, matching a test script's placement; routed contacts 75 → 81, dropped unchanged at 2.

* Short pillar under a leaned tip (v2.5.0): tucked shelf model, an island at Z 5 beside a post up to Z 4.8, over a shelf at Z 3, build plate only off. The island gets a 45° leaned tip on a pillar shorter than its landing taper (1.29 mm at 0.04 mm layers, 1.13 mm at 0.2). The tip is never wider than the pillar's top layer (1.12 vs 1.13 mm, 0.95 vs 1.07 mm); without the limit it was 1.17 mm on the 1.13 mm pillar. On a real mini, a leaned tip on a 0.75 mm pillar now widens to 0.78 mm instead of 1.2 mm.

* Crowding rule (v2.5.0): crowded pair model, a wide slab under an island at Z 4 and, 2 mm away, either a second island or a ledge at Z 3, build plate only off, at 0.04 and 0.2 mm. The second island routes as a straight mini pillar (without the island exemption it's dropped). The ledge's contacts within the contact spacing of the first support are dropped, and none of them leans around the rule. Existing models unchanged. On a real mini at 0.04 mm, dropped contacts went 10 → 5 of 72; an island that used to lean onto a stub because of the crowding rule now gets a straight mini pillar.

* Angled tips (v2.5.0): tucked island model, an island starting in mid-air at Z 5 beside a thin post that comes within 0.14 mm of the line straight below it, at 0.04 and 0.2 mm. Without leaning its contact is dropped; with leaning it routes with a leaned tip. Every leaned tip leans at most 45°, is exactly the tip length long, has a top layer no wider than the tip diameter, and keeps the xy distance below its contact height. Tip length 0 never leans. Existing models at 0.04 mm: the contacts they used to drop now route with leaned tips (flared 1, arm over skirt 3, wall ledge 3), so routed counts go 33 → 34, 9 → 12 and 8 → 11 with nothing dropped; 0.08 and 0.2 mm are unchanged. On a real mini at 0.04 mm (1 mm tip, build plate only off), dropped contacts went 18 → 2 of 69 at threshold 30 and 22 → 5 of 75 at threshold 35, with 16–17 leaned tips.

* Next-neighbour bracing (v2.4.1, planned): on canopy, all three pillars get braced. On every existing model, contact counts are unchanged and no brace comes within the xy distance; record how many braces each model gains.

* Bracing on the model (v2.4.0): canopy model (a flat plate 18 mm above a wide square base, so nothing reaches the bed), On build plate only off, at 0.08 and 0.2 mm. Every pillar stands on the model (3 pillars, 17–18 contacts, none dropped), and two of them get braced to each other; braces start at Z 3.5, the top of the landing; no mini pillar is braced; no brace comes within the xy distance; Pillar bracing None adds none. The third pillar stays unbraced because the brace to its nearest neighbour would cross the column (see Open questions). Existing models: contact counts unchanged, and with build plate only off none of them get braces on pillars on the model.

* No bounding box clip (v2.3.1): on lifted hem and flared at 0.04 mm, every bed foot's first layer is a full circle apart from the gap to the model. 40 of 65 feet on lifted hem and 7 of 14 on flared reach past the bounding box and were cut before. First layer without brim: lifted hem 256 → 404 mm², flared 345 → 448 mm². Contact counts are unchanged.

* Foot brim (v2.3.0): on lifted hem and flared at 0.04 mm, the brim changes only the first layer, every bed foot sits inside it, and it keeps the xy distance from the model. First layer with brim: lifted hem 658 mm², flared 767 mm². Defaults: off, 3 mm.

For each model, check how many contacts are sampled and routed, and that changing the layer height (0.04, 0.08, 0.2 mm) barely changes the contact count.

Results at the defaults (contacts routed, 0.04 / 0.08 / 0.2 mm layers): flared 33 / 32 / 33 (was 109 at 0.04), ledge 22 / 23 / 23, spike 24 / 24 / 23, arm over skirt 9 / 9 / 10, tiny bumps 0 / 0 / 0.

Island support (v2.1.0), at 0.04 mm, on vs off: lifted boot 13 vs 9 (the boot gets 5 contacts in its band instead of 1), lifted hem 89 vs 21 (every spot under the hem within about 1.5 mm of a contact), spike 24 vs 24 (its tip is narrower than the island spacing). Models without islands are unchanged. Lifted boot and lifted hem give the same counts at 0.04, 0.08 and 0.2 mm layers.

## Tuning after test prints

Defaults are starting points, to be tuned once real minis are printed.

* Contact spacing (3 mm) and minimum overhang area (1 mm²).

* Island support height and island contact spacing (1.5 mm each): reprint a lifted mini with the 0.04 mm gap and check the boots and hem.
