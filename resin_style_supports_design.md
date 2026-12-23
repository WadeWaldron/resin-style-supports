# Resin Style Supports: design

Current version: v2.6.1. This describes how the plugin works now; the git history has how it got here. Design changes go here first, then into the code.

## Goals

* **Settings mean what they say.** Distances are in millimetres and mean the same at every layer height and nozzle size. A contact spacing of 3 mm gives contacts about 3 mm apart.
* **Few settings.** Add one only when no existing setting can do the job.
* **Contacts where they matter.** Always support lowest points and parts that start in mid-air. Never leave a wide ledge hanging off a single contact.
* **Skip what doesn't matter.** Tiny overhangs get no contacts, unless they start in mid-air.
* **Easy removal.** Pins touch the model only at narrow tips that snap off.

## Terms

* **Contact:** a point on the model that gets supported, usually on an underside.
* **Island:** a piece of a layer that starts in mid-air, with nothing below it.
* **Tip:** the tapered top of a support, narrowing from the pillar diameter to the tip diameter where it touches the model.
* **Leaned tip:** a tip tilted up to 45° from vertical, used when a contact has no room straight below it.
* **Pillar:** the main vertical support. Usually stands on the bed, and stands on the model only when no route to the bed works.
* **Foot:** the flared base of a pillar on the bed.
* **Landing:** the taper at the bottom of a pillar standing on the model, from the tip diameter up to the pillar diameter.
* **Branch:** an angled member from a contact to a nearby pillar or down to the bed.
* **Brace:** a diagonal between two pillars.
* **Mini pillar:** a short, straight column from the model to the model, with no taper or branches.
* **Side contact:** a leaned tip pressed against the side of a tall, thin part.
* **Overhang region:** one connected overhang, followed up through all the layers it spans.

## Settings

Grouped as in the config dialog. Defaults in parentheses.

### Contacts

* **Contact spacing** (3 mm): Target 3D distance between contacts. No scaling by layer height or nozzle.
* **Minimum overhang area** (1 mm²): Overhang regions smaller than this, seen from above, get no contacts. Islands always get one. 0 turns it off.
* **Threshold angle** (30°): Overhangs steeper than this from vertical get contacts. Same meaning as Orca's Threshold angle.
* **Tip diameter** (0.8 mm): Where a pin touches the model: the top layer of a tip and the bottom layer of a pillar on the model. Can't be larger than the pillar diameter. About 0.4 suits a 0.2 nozzle and 0.25 a 0.1; narrower than one extrusion width may not print.
* **Tip length** (1.0 mm): Length of the tip, measured along it, so a leaned tip is as long as a vertical one. 0 turns the taper off, and with it leaned tips and side contacts.
* **Vertical contact gap** (1 layer): Empty layers between a tip and the model above it. Whole numbers only, so it means the same at every layer height. 0 means tips touch the model; 1 snaps off cleanly on minis.

### Islands

* **Island support height** (1.5 mm): How far above an island's lowest point its underside gets dense contacts. 0 turns island support off.
* **Island contact spacing** (1.5 mm): Distance between those contacts, measured from above.

### Pillars

* **Pillar diameter** (1.2 mm): Diameter of pillars, branches and braces.
* **Foot diameter** (8.0 mm) and **Foot height** (1.0 mm): The flared foot on bed pillars. At or below the pillar diameter, or with height 0, there's no flare.
* **Foot brim** (off) and **Foot brim width** (3.0 mm): A one-layer brim around every bed foot. See [Feet and foot brim](#feet-and-foot-brim).
* **Pillar bracing** (Zigzag): Cross, Zigzag, Dynamic (Cross when 3 or more spans fit, otherwise Zigzag) or None. See [Bracing](#bracing).
* **Support/object xy distance** (0.3 mm): Horizontal gap between the model and every pin, except at the top of a contact and in a landing (see [Contact shape](#contact-shape)). Used both when routing (a member inside it is rejected) and when building each layer (pins are trimmed back from the model).
* **On build plate only** (on): When on, nothing stands on the model: no pillars on the model and no mini pillars.

### Mini pillars

* **Maximum mini pillar length** (4.0 mm): Model-to-model supports this short or shorter print as mini pillars. 0 means they're always normal pillars.
* **Mini pillar diameter** (0.8 mm): About two extrusion widths prints reliably and is easy to clip.

### Branches

* **Maximum branch length** (10.0 mm): Longest branch, and the farthest apart two pillars can be and still get braced. 0 means vertical pillars only, with no bracing.
* **Maximum tips per pillar** (8): Most contacts one pillar can carry, counting its own.

### Side contacts

See [Side contacts](#side-contacts).

* **Side contacts** (off): Turns side contacts on.
* **Height to base ratio** (3): How tall a part may stand over its holds, as a multiple of their narrowest width, before it gets a side contact. Higher means fewer.
* **Minimum height** (3.0 mm): Parts shorter than this above their last hold never get one.

### Other

* **Export pins as a separate part** (off) and **3MF export path** (blank): Instead of adding pins to the slice, write the model and pins as two parts to a new 3MF at an absolute path. Existing files are never overwritten. Needs one object with one part and one instance, and a non-belt printer.

### Where settings live

Every value lives in the plugin's own config. Orca greys out its support settings while Enable support is off, and the plugin needs it off, so reading them from Orca would mean turning supports on to edit them. Settings use Orca's names where Orca has one.

The plugin reads only two things from Orca: **Enable support**, which must be off (the slice stops otherwise, and also if there are painted supports or support modifiers), and the model's own layer slices.

Changing a setting's meaning or units needs a new config key, so old saved values can't be misread. Unknown keys are ignored.

## Contacts

1. **Overhang patches.** On each layer, the parts that overhang the layer below by more than the threshold angle. Slivers under 0.001 mm² are slicing noise.
2. **Overhang regions.** Patches touching across neighbouring layers are grouped into regions. At 0.04 mm layers a slope is a sliver about 0.1 mm wide per layer, so area is measured on the whole region seen from above.
3. **Islands always get a contact** at their lowest point (its deepest inside point). An island is a patch with nothing below it, more than one overhang reach from the layer below; a bump that starts just off a wall prints off that wall and isn't one. Island contacts ignore the minimum area and spacing but stay at least one tip diameter apart.
4. **Small regions get nothing else.** Regions under the minimum overhang area are skipped. That's what lets tiny bumps go unsupported without ever leaving an island in mid-air.
5. **Lowest point.** Every other region gets a contact at its lowest layer, such as where an overhang leaves a wall.
6. **Grid.** One grid per region, seen from above, at the contact spacing. Each grid point takes the Z of the lowest patch it falls in. Points closer than the spacing in 3D to a kept contact are dropped. 3D on purpose, so stacked features (an arm over a skirt) don't knock out each other's contacts.
7. **Coverage.** While any part of a region is more than one spacing from a contact, a contact goes in the middle of the biggest such part. This catches a wide ledge held by a single contact. Leftover gaps smaller than a quarter spacing square are ignored.
8. **Island support** adds dense contacts under the bottom of each island. See [Island support](#island-support).

Contacts are then routed, highest first.

## Island support

Minis are usually printed lifted, so their lowest parts start in mid-air as islands. A boot rises steeply from its lowest point (steeper than the threshold), so normal sampling gives it just the island contact, and it rocks on that one contact. A cloak hem rises gently over a wide area that one contact spacing doesn't hold well. Lowering the contact spacing everywhere would help the hem but add contacts over the whole figure.

### Rules

1. **Start.** Every island starts a band at its lowest layer.
2. **Follow it up.** On each layer up to the island support height above its lowest point, the band is the part of the layer that mostly overlaps it on the layer below. Bands that join become one. A band ends early where it comes within overhang reach of other model, which holds it from there.
3. **Footprint.** Everything the band covers, seen from above. Each spot's underside is the lowest layer of the band that covers it.
4. **Contacts.** A grid at the island contact spacing over the footprint, each point on the underside below it, then coverage as in sampling. Contacts already there count, so island support only fills gaps.
5. **Above the band**, normal sampling applies. Following an island all the way up was tried and dropped: on a lifted figure nothing is anchored, so the whole figure counted and got far too many contacts.

Island contacts often sit on slopes steeper than the threshold, so their whole tip may come up to the model (see [Contact shape](#contact-shape)). They also skip the crowding rule.

### Open questions

* **Steep parts taller than the band.** A boot whose steep part rises past 1.5 mm is only supported up to the band. Raise the island support height if that happens.
* **Gap for island contacts.** They could use a 0 gap for a firmer hold while other contacts keep the vertical contact gap. They use the same gap for now.

## Spikes

A spike pointing down, like a sword tip, gets one contact at its tip, then nothing until its sides flatten past the threshold angle. That can leave it wobbling on one contact. An automatic cross bar was tried and removed: it fired on fingers, hair and horns that didn't need it, and put bars in odd places. Add cross bars in the model where a spike needs one. Side contacts can help with a spike that rises tall above its contact.

## Routing

Each contact tries these routes in order and keeps the first that works:

1. **Branch to a pillar:** an angled branch from the base of the tip to the nearest pillar that can take it (not a mini pillar, under its maximum tips, within the maximum branch length).
2. **Straight pillar to the bed.**
3. **Branch to the bed:** a branch down to a new bed pillar nearby, in rings out to the maximum branch length, 12 directions each.
4. **On the model**, only with on build plate only off: straight down to the model below. If it's no longer than the maximum mini pillar length it's a mini pillar, otherwise a normal pillar with a landing. Subject to the crowding rule.
5. **Leaned tip:** if all of that fails. See [Angled tips](#angled-tips).

A contact with no route is dropped. The slice reports how many were dropped and the lowest one, and finishes without them.

Every member must stay out of the xy distance from the model along its length (checked at each layer), apart from the top of a contact and the landing.

### Contact shape

* **Tips:** the top layer is exactly the tip diameter, the vertical contact gap below the model. The taper is measured at each layer's top so the top layer comes out right.
* **Pillars on the model:** the bottom layer is exactly the tip diameter and sits on the model's top surface, widening to the pillar diameter over a fixed 1.5 mm landing. A pillar shorter than its landing widens as far as it gets; anything on top of it only widens to match.
* **Mini pillars:** straight at the mini pillar diameter for their whole length. No tip, no landing.
* **Contact height:** only the top of a contact may come closer to the model than the xy distance: the contact's radius × tan(threshold), the height over which a supported slope is still within its radius (about 0.23 mm for a 0.8 mm tip at 30°). Island contacts may use their whole tip length. Below that, tips keep the xy distance so they don't fuse to nearby walls.

Pins are added to the model's own slices, so they print as model, with its filament and settings. Nothing is pushed into the model; touching is enough to bond.

### Crowding rule

A support standing on the model is rejected if another support on the model holds a contact within the contact spacing, seen from above. This keeps narrow gaps from filling up with supports.

* **Measured between contacts,** not where the pillars stand, so leaning or branching can't dodge it.
* **Island and side contacts skip it.** Every island gets its contact; a side contact is placed because the part needs it. They still count for others.

### Angled tips

When nothing else routes, the tip leans. A typical case is a bump on the model just beside the spot below a contact: there's room for a support, but not straight down.

1. **Smallest lean first:** 15°, 30°, then 45° from vertical, 12 directions each. 45° is the steepest a branch runs, so a tip never leans more than a branch.
2. **Same tip, tilted:** the tip length along its slant, the same taper, the same vertical gap and contact height.
3. **Must be clear:** the tilted tip keeps the xy distance along its whole length, apart from its top.
4. **Routed from its base** like any contact but without a second tip: branch to a pillar, pillar to the bed, branch to the bed, or a normal pillar on the model with a landing. Never a mini pillar, since a leaned tip widens to the pillar diameter. On a pillar shorter than its landing, the tip only widens to that pillar's top.
5. **Island contacts lean too.**

Up to 36 extra tries per contact, only for contacts that would otherwise be dropped.

## Side contacts

Supports only go under overhangs and islands. A tall, thin part that rises straight up (a staff, a spear, the edge of a cape) has no overhang, so it gets no support, even when it's held only by a narrow neck or one support far below. As it gets taller the nozzle pushes it around: ringing, blobs, or a part that breaks free. A part is usually stable when it's held in both directions, so what matters is how wide its holds are, seen from above, in their narrowest direction, against how far it rises above them.

Optional, off by default. Runs after normal routing, so supports that routed count as holds.

1. **Follow each part up the layers.** Each connected piece of a layer (ignoring pieces under 0.01 mm²) is linked to the pieces it overlaps on the layer below. Pieces that merge combine their holds and are measured from the most recent of their last holds. A smaller piece that splits off a larger one starts fresh.
2. **What holds a part:**
   * its outline on the first layer, if it starts on the bed;
   * its cross-section where it splits off a larger piece;
   * every routed contact on it;
   * every side contact added to it.
3. **The test.** The base width is the short side of the smallest rectangle around all the holds, seen from above; under 0.5 mm counts as 0.5 mm, so a part on a single contact is narrow, not infinitely unstable. The height is the current layer above the last hold. A part fails when its height is at least the minimum height and at least the ratio times the base width.
4. **Where.** On the failing layer, at the point on the part's outline farthest out along the narrow direction of its base. That widens the base where it's weakest.
5. **The tip.** A leaned tip at 45° comes up from below and outside, pointing straight out from the wall, or turned 30° or 60° either way if that's blocked. Always 45°: a more upright tip would run along the wall and fuse to it. Its top end sits just off the wall at the top of the failing layer, so half its top layer overlaps the wall and fuses; it moves off the wall as it goes down, so only its last few layers touch. Below that it keeps the xy distance. No vertical gap, since there's nothing above it.
6. **Routed from its base** like any leaned tip, skipping the crowding rule.
7. **If it's blocked,** the next 5 points out along the same side (0.2 mm apart) are tried, then the 6 farthest out on the other side. If none route, it's counted as dropped. Either way the part is measured afresh from that layer, so it's tried again after another minimum height.

On a tilted mini at 0.04 mm and ratio 3, 6 side contacts went where 4 hand-placed pins had been, plus a part near the top and a small piece hanging from one contact. It added about 0.1 s to the slice.

### Open questions

* **Narrowing without a split.** A part that narrows from a wide base without splitting off anything (a thin post on a slab, with nothing beside it) keeps the slab as its hold, so it's never treated as thin. Parts that split off a larger piece, the usual case on a figure, are handled.
* **Parts on one contact** get a side contact as soon as they're the minimum height tall. That may be more than needed.
* **Height on the part.** The contact goes on the first layer that fails, so it sits low on the free part. Hand-placed pins sometimes sit higher.

## Bracing

Pillars on the bed and on the model are braced alike, using the Pillar bracing mode. None turns all bracing off.

1. **Nearest clear neighbour.** Each pillar tries earlier pillars nearest first, within the maximum branch length and at least one pillar diameter away. It braces to the first one where at least one span is clear of the model, and only that one, so the lattice doesn't get denser. If the model blocks every span to a neighbour, the next nearest is tried.
2. **Mini pillars are never braced.** They're too short for a brace.
3. **Where braces go.** Spans run at 45° between the two pillars, from the higher of their starts (the top of a bed foot, or the top of a landing) up to the tip length below the lower of their tops. A neighbour with no room for one span is skipped. Spans that would hit the model are left out.
4. **Bed and model pillars can brace to each other.**

### Open questions

* **Longer spans.** A farther neighbour means fewer, longer spans: at the 10 mm maximum branch length, one span per 10 mm of height, so short pillars may stay unbraced.
* **More than one neighbour.** Tall pillars on large models might want braces in two directions.
* **Pillar diameter for large prints.** A 1.2 mm pillar 50 mm tall is still thin even when braced. Large prints probably want a bigger saved pillar diameter.

## Feet and foot brim

Feet are always printed whole. Pins are only trimmed back from the model, never clipped to the model's bounding box, so a foot near the edge of a lifted mini isn't cut flat. Pillar positions are still chosen inside the bounding box.

A pillar standing alone can carry many branches on one 8 mm foot, and may pull off the bed. Orca's brim is built around the model's first layer before the pins exist, so on a lifted mini it doesn't surround the feet. Bigger feet would slow the slowest part of the supports further.

The foot brim:

1. **First layer only.** Nothing above it changes.
2. **Around every bed foot,** from the edge of the foot out to the foot brim width, touching the foot.
3. **Close brims merge,** and gaps narrower than the brim width are filled, so no thin slivers print.
4. **Clear of the model** by the xy distance.
5. **Not on the model.** Pillars on the model get none.
6. **Off by default.** Turn it on when a pillar looks likely to come loose.

It comes off with the pillars in one piece, and prints normally past the model's bounding box. The 3 mm default width is a starting point.

## Testing

Run `test_resin_style_supports.py` (the command is in its docstring and in CLAUDE.md). It stubs the `orca` module, builds synthetic layers, runs `_plan` and the per-layer sections, and checks the results. One function per feature; the last, the xy distance check, runs over every plan the others made: no pin may come within the xy distance of the model except at the top of a contact or in a landing.

The model runs use xy distance 0.35 mm and a 0-layer gap (`BASELINE`), so counts stay comparable over time.

### Models and what they check

* **Core models** (each at 0.04, 0.08 and 0.2 mm; contact counts must barely change with layer height):
  * Flared: a pedestal with a 16° flared underside and a flat tab. The top layer of a tip is the tip diameter; the vertical gap is that many whole layers at 0, 1 and 2 layers.
  * Ledge: a wide ledge on a thin stem. Coverage gives it 12 or more contacts.
  * Spike: a cone pointing down into a plate. Its tip gets a contact.
  * Arm over skirt: stacked features keep their own contacts.
  * Tiny bumps: bumps under the minimum area get nothing.
  * Crease: a bump starting 0.03 mm off a wall isn't an island.
  * Wall ledge: contacts next to a wall.
  * Lifted boot: an island that rises steeply. With island support the boot gets 3 or more contacts in its band; with it off, one; contacts above the band are the same either way.
  * Lifted hem: a wide, gently rising island. Every spot under it is within about the island contact spacing of a contact.
  * Island support doesn't change models without islands.
* **Feet and brim:** on lifted hem and flared, every bed foot's first layer is whole apart from the gap to the model, and some reach past the bounding box. The brim changes only the first layer, contains every foot, and keeps the xy distance.
* **Angled tips:** tucked island, an island beside a thin post that comes within 0.14 mm of the line straight below it. Its contact leans; every leaned tip leans at most 45°, is exactly the tip length, and has a top layer no wider than the tip diameter; tip length 0 never leans.
* **Short pillar under a leaned tip:** tucked shelf, the same island over a shelf, on build plate only off. The tip sits on a pillar shorter than its landing and is never wider than that pillar's top.
* **Crowding rule:** crowded pair, two supports on the model 2 mm apart. A second island gets a straight mini pillar; a ledge's contacts within the spacing are dropped and none leans around the rule.
* **Side contacts:** split post (a thin post splitting off a slab), hanging post (a thin post starting in mid-air beside a wide column), split rejoin (a thin post that splits off and rejoins). Side contacts land only on the thin post, below the rejoin; each leans exactly 45°, ends outside the wall, and overlaps the wall by 30–60% of its top. Ratio 20, tip length 0 and the setting off add none.
* **Bracing:** canopy, a plate 18 mm above a wide base so every pillar stands on the model. Every pillar gets a brace, none starts below the top of a landing, no mini pillar is braced, and None adds none.
* **Settings:** defaults, rejected values, and a dialog field for every setting.

### Current results

Contacts routed at 0.04 / 0.08 / 0.2 mm, none dropped: lifted boot 13 / 13 / 13, lifted hem 89 / 89 / 89, flared 34 / 33 / 33, ledge 22 / 23 / 23, spike 24 / 24 / 23, arm over skirt 12 / 9 / 10, tiny bumps 0, crease 0, wall ledge 11 / 8 / 9.

Other models, at 0.04 / 0.2 mm: tucked island 1 leaned tip; tucked shelf tip 1.12 mm on a 1.13 mm pillar, 0.95 mm on 1.07 mm; crowded islands 2 routed, crowded ledge 1 routed and 1 dropped; side contacts on split post at Z 4, 7, 10, hanging post at 5, 8, split rejoin at 6; canopy 17 / 18 contacts on 3 pillars with 2 braces.

## Tuning after test prints

Defaults are starting points:

* Contact spacing (3 mm) and minimum overhang area (1 mm²).
* Island support height and island contact spacing (1.5 mm each): check the boots and hem on a lifted mini.
* Foot brim width (3 mm).
* Height to base ratio (3) and minimum height (3 mm) for side contacts.
