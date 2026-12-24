# Patches

These patches are applied to the freshly-cloned upstream sources during `make patch`. They are regenerated from the modified source trees via `make patches` — never edit them by hand (unified diff `@@` hunk headers are fragile).

`make patch` keeps a fingerprint of the whole patch set in `src/.patched`. If any patch file changes after the trees were patched (for example after pulling a PR that touched a plugin's build file list), the patched trees are reset to pristine upstream and re-patched on the next build, so a cached checkout never builds with stale build files. `make patches` refreshes the fingerprint, so regenerating patches from your own edited trees never triggers a reset.

## mupen64plus-core.patch

**Target**: `src/mupen64plus-core/` (upstream tag 2.6.0)

Adds ROM-filename-based save naming so save files match NextUI's conventions:

- Adds a `romfilename[256]` field to `ROM_PARAMS` and a new API command `M64CMD_SET_ROM_FILENAME` that the frontend calls with the ROM's basename (without path or extension).
- Adds `SaveFilenameFormat` config option: when set to `2`, save files (`.sra`, `.eep`, `.fla`, `.mpk`, `.st*`) use `romfilename` instead of the internal ROM name or CRC. This produces stable, human-readable filenames like `Super Mario 64.sra`.
- Exports `ROM_PARAMS` in the linker version script (`api_export.ver`) so the frontend can write `romfilename` via dlsym after `dlopen(RTLD_GLOBAL)`.

## mupen64plus-ui-console.patch

**Target**: `src/mupen64plus-ui-console/` (upstream tag 2.6.0)

Three changes to the command-line frontend:

1. **`RTLD_GLOBAL` for `dlopen()`**: changes `osal_dynamiclib_unix.c` from `RTLD_NOW` to `RTLD_NOW | RTLD_GLOBAL` so that GLES/EGL symbols exported by the core library are visible to video plugins. Without this, GLideN64 and Rice fail to resolve GL function pointers on TrimUI's PowerVR/Mali drivers.

2. **ROM filename passthrough**: after loading the ROM, extracts the basename (without path or extension) from the command-line filepath and calls `CoreDoCommand(M64CMD_SET_ROM_FILENAME, ...)` so the core's save-naming logic (from the core patch above) uses the ROM's actual filename.

3. **`--cachedir` flag**: resolves `ConfigOverrideUserPaths` via dlsym from the core library and adds a `--cachedir (dir)` command-line option that calls `ConfigOverrideUserPaths(NULL, dir)` to set the user cache directory (shader cache, texture cache). This avoids the default `$HOME/.cache/mupen64plus/` fallback.

## mupen64plus-audio-sdl.patch

**Target**: `src/mupen64plus-audio-sdl/` (upstream tag 2.6.0)

Keeps the sound in step with the picture when `AUDIO_SYNC` is off, which is the default here. Upstream then does nothing to hold the primary buffer at `PRIMARY_BUFFER_TARGET`. The speed limiter and the sound card don't share a clock, so the buffer slowly fills up or runs dry. On the MLP1 it gained about 1.7 ms every second until it was full, and a fast-forward filled it at once. The sound was then about 370 ms late.

`steer_to_target()` in `src/sdl_backend.c` runs in the audio callback. It resamples to a rate up to 0.5% lower or higher, depending on how far the smoothed buffer level is from the target. If the lowest level of the last 32 callbacks (about 1.5 seconds) is more than twice the target, which happens after a fast-forward, it skips the excess at once. With `AUDIO_SYNC` on it does nothing, and the emulator waits for the sound as upstream does.

The output is always 44.1 kHz. Upstream picks 22 kHz for games with 22 kHz sound, and because the buffer sizes count output samples, those games' sound waited twice as long.

## mupen64plus-input-sdl.patch

**Target**: `src/mupen64plus-input-sdl/` (upstream tag 2.6.0)

Handheld input remapping, gated on `$DEVICE=brick` or explicit
`MUPEN64PLUS_C_BUTTON_MOD=1` at runtime (Smart Pro and Smart Pro S are
unaffected unless they opt in):

1. **Per-game d-pad ↔ joystick mode**: reads the per-game config file at `$EMU_INPUT_MODE_FILE` (managed by `emu_frontend.c` in the overlay) on every `GetKeys()` call via `stat()` mtime caching. When the file contains `input_mode = joystick`, the physical d-pad (SDL hat 0) is routed through the N64 analog stick (`X_AXIS`/`Y_AXIS` set to ±`axis_max_val`) and the N64 d-pad bits are cleared. When `input_mode = dpad`, or the file is missing, the hat is forced onto the N64 d-pad bits in addition to the config/auto-config mapping, so D-Pad mode works even when full-auto picked a profile without a hat mapping. This is the software path used on devices with a real analog stick (Leaf / MLP1); Brick is skipped because `trimui_inputd` already remaps the d-pad to virtual analog axes at the kernel layer and doing it twice would flatten its proportional values. Without a per-game value the plugin defaults to `dpad` on devices with a stick and `joystick` on Brick, matching the overlay's defaults. Values may be quoted (the overlay's per-game save writes `"dpad"`); a bare `0`/`1` from older saves is the option index and only counts on Brick. `parse_input_mode_value()` here and in `emu_frontend.c` must agree.

2. **R2 + ABXY → C-buttons**: when the configured R2 modifier is held, face buttons are remapped to C-buttons by physical position: A (right) → C-Right, B (bottom) → C-Down, X (top) → C-Up, Y (left) → C-Left. The original A/B button bits are cleared so both actions don't fire simultaneously. This compensates for devices without a right analog stick. TrimUI-style devices default to SDL axis 5; MLP1 sets `MUPEN64PLUS_C_BUTTON_MOD_BUTTON=7` because Leaf Gamepad exposes L2/R2 as buttons.

3. **Runtime button remap file**: reads `$EMU_BUTTON_MAP_FILE` on mtime changes. Each line is `<n64_bit_hex> <type> <id> [<dir>] [<mod_type> <mod_id>]`, where `type` is `b` (button), `a` (axis) or `h` (hat direction), and `dir` is the axis direction or the `SDL_HAT_*` bit. The overlay writes this file whenever a binding changes, so remaps apply within a frame without restarting the game. Type-`h` entries are additive (they do not clear the target action's other sources) and are gated on hat 0: in Joystick mode the d-pad is steering the analog stick, so they are inactive; in D-Pad mode they fire and the claimed direction stops sending the N64 d-pad bit (`hat_to_n64_dpad()` converts: SDL numbers the hat Up/Right/Down/Left, the N64 word Right/Left/Down/Up), which is how the d-pad can act as C-Up/Down/Left/Right. Unclaimed directions keep their normal N64 d-pad behaviour.

The C-button block is wrapped in a cached runtime check that reads `DEVICE` and
`MUPEN64PLUS_C_BUTTON_MOD` once; non-Brick devices skip it unless the flag is
set.

## GLideN64-standalone.patch

**Target**: `src/GLideN64/` (upstream commit c8ef81c)

Wires GLideN64 into the shared `emu_frontend` overlay module so all custom TrimUI features work when GLideN64 is the active video plugin. The patch is large but structurally thin — most of the logic lives in the vendored `overlay/*.c` sources, not in GLideN64 code itself.

**What it modifies in GLideN64**:

- **`CMakeLists.txt`**: adds the overlay source files (`emu_overlay.c`, `emu_overlay_cfg.c`, `emu_overlay_sdl.c`, `emu_frontend.c`, `cJSON.c`) to the build, links SDL2_ttf and SDL2_image, adds EGL/`-ldl` for dynamic GL loading, and sets up include paths for the overlay headers and GLES/KHR platform headers.
- **`src/DisplayWindow.cpp`** (the plugin's main render loop): reduced to a thin shim that fills `EmuFrontendPluginOps` (swap_buffers, cycle_aspect, get_render, exec_on_video_thread) and calls `emu_frontend_init()` + `emu_frontend_frame()` from `swapBuffers()`. All custom feature logic that previously lived here was extracted to `overlay/emu_frontend.c` in earlier refactoring commits.
- **`src/mupenplus/MupenPlusAPIImpl.cpp`**: resolves `CoreDoCommand`, `CoreAddCheat`, `CoreCheatEnabled` via dlsym at plugin startup for the cheat and save-state systems.
- **`src/RSP.cpp`**: reads the `extern int g_frameSkip` variable (owned by `emu_frontend.c`) to implement adaptive frame skip.
- **`src/Graphics/OpenGLContext/` files**: patches for PowerVR GE8300 compatibility (EGL via dlopen, `glBufferSubData` instead of `glMapBufferRange`, `eglGetProcAddress` via dlsym).
- **`src/toolchain-aarch64.cmake`**: the MLP1 toolchain file that `scripts/build-mlp1-in-docker.sh` writes before each MLP1 build, captured when the patch was regenerated from an MLP1 tree. The MLP1 build overwrites it, and the TrimUI build uses `scripts/gliden64-trimui-toolchain.cmake` instead.

**What it adds (new files)**:

- `src/overlay/` directory containing the overlay SDL render backend (`emu_overlay_sdl.c`) — though this is actually a symlink/copy from `overlay/` in the repo root, added to the GLideN64 source tree so CMake can find it.
- Platform-specific libpng headers (`png.h`, `pngconf.h`, `pnglibconf.h`) matching the tg5050 sysroot's libpng 1.6.43.

## mupen64plus-video-rice.patch

**Target**: `src/mupen64plus-video-rice/` (upstream tag 2.6.0)

Wires the Rice video plugin into the same `emu_frontend` overlay module as GLideN64, so every custom feature (overlay menu, power button, shortcuts, rewind, cheats, save/load, screenshot, game switcher) works identically regardless of which video plugin is active.

**What it modifies in Rice**:

- **`projects/unix/Makefile`**: adds the overlay source files as build targets (`OVERLAY_DIR = ../../../../overlay`), includes the overlay and cJSON header paths, and links SDL2_ttf and SDL2_image.
- **`src/Video.cpp`**: includes `emu_frontend.h` (via `extern "C"`), adds four static `rice_*` plugin-op callback functions, adds `ensure_frontend_init()` that fills `EmuFrontendCoreAPI` + `EmuFrontendPluginOps` and calls `emu_frontend_init()`, and calls `emu_frontend_frame(windowSetting.uDisplayWidth, windowSetting.uDisplayHeight)` at the end of `UpdateScreen()`.
- **`src/TextureManager.cpp`**: enables the texture cache's memory accounting (a 32 MiB cap on texture data) and makes the eviction path safe, so games that rebuild a texture every frame (animated/palette-cycling textures) no longer grow the cache without bound. Paper Mario's fortune-telling scene used to reach 874 MB RSS and get OOM-killed on a 1 GB device; it now holds at ~283 MB. Mirrors `mupen64plus/mupen64plus-video-rice#127`.

Rice's plugin ops are simpler than GLideN64's because Rice is single-threaded:
- `rice_exec_on_video_thread(fn, ctx)` just calls `fn(ctx)` directly (no thread dispatch needed).
- `rice_swap_buffers()` calls `CoreVideo_GL_SwapBuffers()`.
- `rice_get_render()` returns the SDL overlay backend.
- `rice_cycle_aspect()` is a no-op (Rice reads aspect from VI registers).

The patch also resolves `CoreDoCommand`, `CoreAddCheat`, and `CoreCheatEnabled` via dlsym in `PluginStartup()` for the cheat and save-state systems.
