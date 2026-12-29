# CPU regression for the Metal render states

Run from the project root with Python 3 and clang++. Set `RA2_SDL_SOURCE`
to your SDL 3.4.2 source directory if it lives outside `toolchains/SDL3-3.4.2`.

```sh
python3 mo/vibe39/faithful/performance/states/check.py
python3 mo/vibe39/faithful/performance/states/check.py --sanitize
```

The second run enables
AddressSanitizer and UndefinedBehaviorSanitizer. The driver extracts the real
Binding, Pipeline, shader strings, light layout, Region and draw_picture lambda
at test time. It uses the project SDL headers and mock functions. All compiled
objects and extracted source live in a temporary directory here. It opens no
game, GPU device, window or artwork.

* Resize replaces weather and the map, recycling all three state addresses in
  one frame with unchanged parameters. All three must receive fresh uniforms.
  A repeated cursor repaint refreshes weather but reuses the map. A new pass
  at the same tick must still upload changed data.
* All draws check the 11 additional samplers and 896 uniform bytes. Only the
  upper pass can receive the negative selector. The checks also cover light
  bins, card status, debug mode, menus, invalid fields, the HUD boundary,
  title/movie and standard rendering paths, and state-free voxel and UI draws.
* Sharp, Smooth and Nearest must all draw the Modern field and roofs with
  identical voxel blending. Switching filters in place must also preserve
  the menu, dialog, movie, diagnostic and Performance rendering paths.
* Faults exercise shader setup, initial texture allocation, resize rollback,
  in-place uploads, each state creation and uniform push, bind and draw
  failures. The complete shader must redraw the affected region when a pass
  fails. Standard presentation handles a failure of that shader too. Retiring
  a referenced texture, sampler or shader or leaking any resource fails.
* The real mo_field_raster.hpp runs against the same mock. A 1230 × 868
  field at 1.6× becomes a 1722 × 1215 offscreen target. The final 32 source
  rows remain in the original 51 output rows starting at y=1389. Fixtures
  cover a combined sidebar, a split map, zoom, fractional crop with all four
  margins, surface reuse, the 1× floor, rejected inputs and 18 failure cases.
  They track both the logical clip and the last successfully queued clip, as
  SDL 3.4.2 can update the former before the scissor command fails.
* When the host or Pipeline calls raster.render, the same test also runs the
  integrated path through both GPU states. Look for the separate integrated
  raster pass line. It checks the overlay, a zoomed crop with changed camera
  uniforms, separate status and sidebar regions and full-size fallback after
  a failed target copy.
* The host cadence test extracts Clock, the eligibility block, updateFastSync
  and pacedWindowPresent. Simulated successful primary returns activate the
  optional target despite two extra repaints per frame. Failed swaps, loss of
  focus, network play, slower speeds, menus, vsync and both kinds of image
  capture are excluded from the local adaptive target. The swap calls use
  a mock clock and never wait.
* The LAN checks supply the profile decision as a bool and exercise the real
  renderer eligibility, playClock predicate, swap requests, cursor guard,
  display invalidation, explicit options and renderer release. They cover
  59.94 and 60 Hz, unsupported refresh rates, temporarily unavailable modes,
  failed enable and disable attempts, hidden windows, menus and the handover
  between LAN, loading and local play. LAN must leave the local frame clock,
  intermediate draws and adaptive render target idle.

This checks the calls submitted by C++. It does not compile Metal or model
the full SDL queue, deferred GPU errors, shader output or presentation time.
Use real frame replays and a windowed test for those.
