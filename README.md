# Ferrebar UI

Declare controls each frame in Ferron. The game supplies font metrics,
translates window events and owns the state it wants to save. The only
package dependency is the sibling `../draw`. No native libraries are
needed for layout, editing, tests or the headless example.

## Run

With Ferron 0.11.0-alpha.5 and `anvil` on your path, run these commands
from this package.

```sh
anvil fmt --check
anvil check
anvil test
cd examples/headless
anvil run --release
```

The [example](examples/headless/src/main.fer) declares a label, an editable
name and a Save button. It sends a text event, moves focus to Save and
activates it. A fake typeface emits a rectangle per line. The result is
seven quads in four batches. The starter's station panel uses the same
interface with an actual glyph atlas.

## Frame contract

1. Create one `Ui` per independent input surface. Keep it between frames.
   Call `begin(width, height)` to replace declarations and reset the clip.
   Each interactive widget or scroll view needs a unique positive integer
   ID. Keep that ID stable through reorderings. If a control is omitted
   or fully clipped for a frame, its keyboard focus and pointer capture
   expire. Restoring it cannot trigger a stale click. Call `focus(id)`
   to request focus before declaring a newly opened modal.
2. Declare panels, labels, buttons and fields in paint order. Use the same
   framebuffer pixels for geometry and pointer events. The topmost
   interactive widget wins. Panels and labels are decorative.
3. Route committed text through `text`, editing keys through `key`,
   primary pointer transitions through `pointer` and vertical wheel motion
   through `wheel`. A press captures one widget. A release over the same
   button yields `Clicked(id)`. Only `Ignored` can propagate to gameplay.
   A modal owner can suppress propagation entirely.
4. Apply `Changed(id, value)` to your model before declaring a field again.
   Redeclare after layout or scroll changes so later events target current
   geometry. `Key.Next` and `Key.Previous` visit visible controls in
   declaration order. `Key.Activate` clicks the focused button.
5. Call `paint(mut list, font)` to append quads to an existing
   `DrawList`. Implement `Typeface.width` and `Typeface.text` with the same
   metrics. Text coordinates use the baseline. The caller chooses the
   actual texture, font and glyph shaping.
6. Use `blur()` when a surface loses focus. Call `forget(id)` when retiring
   persistent state, reusing an ID for a different field, or replacing its
   typeface with different metrics at the same size. Forgetting an ID
   removes its current declaration as well as its retained state.

## Layout and clipping

`Area.inset` provides padding. `row` and `column` allocate fixed lengths,
measured lengths clamped with `Track.fit`, and bounded or unbounded weighted
growth. Children fill the cross axis. Minimum sizes can overflow a parent,
so apply `push_clip` and `pop_clip` or place them inside a scroll region.
`View.fit` scales a logical canvas and rounds shared edges together.

```ferron
let content = ui.scroll(20, viewport, rows.len() * 32)
for i in 0..rows.len() {
  let row = Area.new(content.x, content.y + i * 32, content.w, 32)
  ui.label(row, rows[i], 16, ink, Align.Start)
}
ui.pop_clip()
```

Both hit testing and rendering honor nested clips. Positive wheel deltas
advance the content offset. Inner views pass excess wheel events to their
parent when already at the corresponding end. An overlapping sibling
never receives the event through the viewport above it.

## Text editing scope

Single-line fields support navigation by extended grapheme cluster,
selection by Shift or pointer drag, Select All, Backspace and Delete.
The insertion limit counts graphemes after joining the new text to
the surrounding value. A combining accent can still complete a character
in a full field. The caller supplies an initial
single-line value. Editing discards line breaks and control characters.
The field scrolls horizontally to keep the caret visible. Pointer placement
uses the positions measured during painting. The first paint after an edit
or size change measures each prefix, so fields work best for short labels.
Clipboard integration, IME composition and multiline editing remain outside
this package.
