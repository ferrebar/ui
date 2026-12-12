# Ferrebar UI

[ferrebar/ui](https://pkg.ferron-lang.dev/@ferrebar/ui) · `anvil add ferrebar/ui`

Use `ui.view` for a component tree with typed messages, scaled layout,
input, animation and a GPU-independent `ui.scene.Scene`. The smaller
[`Ui` API](#immediate-widgets-and-drawlist) records ordinary `DrawList` quads.
Use a single input owner per viewport. Both interfaces are pure Ferron
and depend only on the `draw` package.

## Examples

- [Headless widgets](examples/headless/src/main.fer) demonstrate text input, keyboard focus and button events.
- [Components](examples/components/src/main.fer) measures layout and painting for large views and animated controls.
- [Mixer](examples/mixer/) shows how a volume control handles input and updates its state.
- [UI Showcase](https://github.com/ferrebar/studio) is a Linux demo with a music player, dockable panels and live theme controls.

See [UI benchmarks](benchmarks/) for frame timings and memory measurements.

### Run the headless examples

Use Ferron and Anvil 0.11.0-alpha.5. The following two examples run without a display.

```sh
anvil fmt --check
anvil check --locked
anvil test --locked
(cd examples/components && anvil run --release)
(cd examples/headless && anvil run --release)
```

The [components example](examples/components/src/main.fer) reports CPU
build, layout and paint times for a static panel, 1,000 buttons, a
100,000-row virtual list and 200 moving meters. It measures 30 rebuilds
after five warm-ups at 1920 × 1080 and scale 1. Each fake text run produces
one glyph primitive. GPU work, real shaping and platform services are
outside this measurement.

## Components

```ferron
use ui.view.View
use ui.style.Style
use ui.motion.{Motion, Property}

type Msg = | Toggle | Set(value: f32)

fn level(value: f32) -> Msg {
  return Set(value)
}

fn mixer(cx: mut View[Msg], volume: f32, muted: Bool) -> Unit {
  cx.column("mixer", Style.new().width(320).pad(20).gap(12))
  cx.label("Music", Style.new().size(18))
  cx.meter("meter", if muted { 0.0f32 } else { volume }, Style.new().height(64))
  cx.slider("volume", volume, level, Style.new())
  cx.button("mute", if muted { "Unmute" } else { "Mute" }, Msg.Toggle,
    Style.new().hover(Style.new().lift(2)).transition(Property.TranslateY, Motion.out(120)))
  cx.end()
}
```

1. Keep a `Surface[Msg]` per window or game viewport. Declare the model in
   a fresh `var cx = surface.view()`, call `mixer(mut cx, volume, muted)`,
   then `surface.build(cx)`. Helpers can add their own keyed containers.
2. Call `surface.layout(viewport, scale, now_ms, font)` before dispatch or
   paint. `viewport` is a `draw.Rect` in framebuffer pixels including the
   origin. `scale` is a positive `f32` and `now_ms` is an explicit `f64`
   clock. `ui.scene.Font` supplies measurements, caret positions,
   selection spans and drawing in framebuffer pixels. Use the same
   provider for layout and paint. Call `surface.invalidate("font")` when
   font metrics or atlas references change.
3. Dispatch one `ui.view.Event` at a time. Apply `reply.messages` to the
   model after dispatch returns. Rebuild for model changes or
   `reply.rebuild`, then lay out before routing another event. Only
   `!reply.consumed` propagates to gameplay. `surface.drain()` returns
   timeline completions after sampling.
4. Call `surface.paint(mut scene, font)` to append or
   `surface.snapshot(width, height, font)` for a complete cached scene.
   An idle surface skips layout and reuses snapshots until invalidated.
   The host owns the graphics device, texture IDs and presentation.

### Keys, layout and input

- Every container opens a scope until `cx.end()`. Keys are unique among
  siblings. Reserve `/` for paths and leading `#` for generated labels.
  A button called `mute` inside `mixer` has the path `/mixer/mute`.
  Check `surface.diagnostics()` for duplicate keys, malformed scopes and
  relative sizes inside explicitly fit-sized parents. Check
  `surface.generation(path)` against delayed work. Zero means absent.
  Removing or replacing a scope retires its focus, capture and tracks.
- `column`, `row`, `stack`, `scroll` and `modal` use logical units.
  `width` and `height` set fixed sizes. `w` and `h` accept `Length.Auto`,
  `Fit`, `Fixed`, `Fraction` and `Grow`. Main-axis growth redistributes
  spare space after min/max constraints. `align` sets cross alignment,
  including row baselines. `justify` positions main-axis content.
  `absolute(x, y)` positions a child relative to the padded origin.
  Text with `wrap()` reflows by grapheme after width distribution.
- `theme(Theme.dark())` or `theme(Theme.light())` sets per-surface defaults.
  Font size, ink, accent and direction inherit. Use `selected`, `disabled`,
  `on_selected`, `hover`, `pressed`, `focus_visible` and `on_disabled` to
  refine styles. A disabled subtree ignores hover and press refinements.
  `radius` rounds the background and hit area. `clip()` clips descendants
  to a rectangle and `mask()` also clips corners. Translation and uniform
  scaling transform the shared paint and hit geometry. Scale zero removes
  a subtree from picking.
- `Event.Pointer` takes a `ui.Pointer` transition and framebuffer
  coordinates. Pointer capture survives leaving a control. A slider
  produces clamped `f32` values, and a button fires on release over itself
  or keyboard activation. `Event.Wheel` takes framebuffer coordinates and
  a signed logical scroll distance. Positive deltas move down. Scroll
  chains to an ancestor at the edge. The latest modal is painted last,
  blocks background input and restores valid prior focus on removal.
- `cx.listen(phase, trigger, message, policy)` applies to the most recently
  declared node. Capture runs from the scope root to the parent, followed
  by target and bubbling. `Policy` separates stopping propagation,
  preventing the default action and consuming input. `Event.Press` and
  `Event.Release` take `ui.edit.Key`. Send both halves of input sequences.
  Send `Event.Blur` on window focus loss or `Event.Cancel` on cancellation.
- `cx.field` uses grapheme indices and a single-line limit.
  `surface.selection()` and `surface.edit(text, cursor, anchor)` let a
  host supply clipboard and undo. `preedit` is transient and `Event.Text`
  commits. `preedit_at(text, cursor)` takes a grapheme offset inside the
  transient composition. Plain `preedit(text)` places the cursor at its end.
  `caret()` returns the same framebuffer rectangle used for painting after
  layout, including scrolling and composition. Left, Right, Home, End and
  pointer selection follow visual grapheme order, preserving which edge of
  a mixed-direction boundary was selected. This uses the provider's
  `caret(i)` and `selection(i, i + 1)` for each grapheme. The provider
  should return its occupied visual span, including trailing whitespace.
  Selection indices, deletion and committed edits remain logical.
- `semantics()` returns visible names, values, states, bounds and parent
  paths in the active modal scope. `focus(path)`, `activate(path)` and
  `set_slider(path, value)` expose actions for an accessibility adapter.
  Slider writes emit the usual clamped change message for an enabled
  slider in scope. `inspect(path)` and
  `inspect_at(x, y)` expose the resolved style, ancestor path, geometry,
  material, sampled parameters and redraw cause. Append
  `paint_inspector(x, y, mut scene, font)` to visualize the picked node.

### Virtualization, custom elements and motion

```ferron
let range = cx.virtual_list("records", 100000, 30, 600, 2, Style.new())
for id in range.first..range.end {
  cx.button("{id}", "Track {id}", Msg.Choose(id), Style.new().height(30))
}
cx.end()
```

Use an application ID for each row and supply the matching fixed height.
The example assumes a `Choose(id: Int)` message. Build using `surface.view()`
so the range includes the retained offset. Evicted fields relinquish focus
and editing. Store persistent selection in the model.

`canvas` accepts a paint function and `element` accepts measurement, hit
and paint functions. Measurement receives -1 for intrinsic width, then the
assigned logical width for reflow. Picking and painting use framebuffer
bounds. `image` refers to an external texture. `material` refers to a
registered pipeline and its parameter list. `meter` uses material 1,
accent tint and level in slot zero. `opacity` and `blur` request an isolated
layer. `backdrop` requests the renderer's backdrop operation.

`transition(property, motion)` supports scalar geometry, linear colors,
opacity, transforms, level and individual material parameters.
`Motion.linear`, `out` and `smooth` use milliseconds. `Motion.spring` uses
a damping ratio and frequency in Hertz. Retargeting a spring preserves its
sampled velocity. `delay` postpones the start.

```ferron
let pulse = Timeline.once().to(Property.Scale, 1.1f32, 100).hold(150)
  .to(Property.Scale, 1.0f32, 140)
let _ = surface.play("/mixer/mute", pulse, None)
```

Use `Timeline.parallel` for independent channels and `repeat(0)` for an
explicit loop. `play` takes an optional completion message and belongs to
the current generation. Call it in response to an event. `demand()` returns
`Idle`, `At(timestamp_ms)` or `NextFrame`. Clipped paint-only animations
sleep until visible or until a finite timeline's completion deadline.
Transforms, layout and opacity can restore visibility, so those tracks
continue to request samples. A finite timeline emits completion once.
An indefinite loop has no completion message. Zero-sized viewports suspend
animation time until resume. `reduce_motion(true)` snaps transitions and
suppresses repeating effects.

Use `Style.new().exit_fade(180)` on a container to fade its resolved
subtree when removed. Focus, capture, semantics and callbacks retire
immediately. A separate non-interactive overlay composites the last
layout over live content, clipped to the original bounds. It reuses the
host's current font and texture references, so keep those available until
the fade ends. Nested fades share the outer group. A remount at the same
path or reduced motion cancels the overlay. Durations are capped at five
seconds. At most 32 groups and 4,096 nodes are retained across the surface.
Additional subtrees are removed immediately.

## Immediate widgets and DrawList

The [example](examples/headless/src/main.fer) declares a label, an editable
name and a Save button. It sends a text event, moves focus to Save and
activates it. A fake typeface emits a rectangle per line. The result is
seven quads in four batches.

### Frame contract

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

### Layout and clipping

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

### Text editing scope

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
