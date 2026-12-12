# Shared volume control

[One component](src/lib.fer) runs in a desktop mixer or an in-game
pause menu. Keep a `Mixer.new()` in your application's model. Call
`model.panel(mut cx, theme)` inside a `ui.view.View[Msg]`. The host decides
where to place the panel and owns its sound device.

- `model.desktop(mut cx)` centers the light panel and adds a preset field.
- `model.overlay(mut cx)` builds a dark modal with an amber accent.
- Deliver each `Volume`, `Toggle` or `Rename` to `model.update(msg)` and
  rebuild. Read `model.gain()` to apply a normalized linear gain to audio.
  Muting preserves the selected volume. The preset name lives in memory.

The shader meter visualizes the selected gain. Its bars are decorative.
This package depends only on `draw` and `ui`. From here, run
`anvil test --locked pkg` or try the [desktop example](https://github.com/ferrebar/desktop/tree/main/examples/mixer).
