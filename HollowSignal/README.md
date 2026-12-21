# HOLLOW SIGNAL

**Co-op proximity-voice psychological horror: an Unreal Engine 5 vertical slice.**
Up to 6 friends. Your **real microphone** is a noise source. A stalker that hunts by sound shadows you
through an abandoned clinic, and at 3+ players one of you is secretly **its voice**.

![corridor](Media/still_corridor_silhouette.jpg)

🎬 **Teaser:** [`Media/HollowSignal_Previs_Teaser.mp4`](Media/HollowSignal_Previs_Teaser.mp4) (36 s).
This is a **previs**: a software raycast of the slice's real layout, with a soundtrack from Python ports
of the game's synths (`Tools/make_teaser.py`). **It is not Unreal footage.** Capture a real trailer with
Movie Render Queue once the project is built (see *Verification* below).

---

## Status: read this first

| | |
|---|---|
| ✅ Written | Complete UE5 C++ project: ~6,000 lines, 28 classes. It builds the whole map, lighting, audio and input at runtime, so there are **no `.uasset` dependencies** |
| ⚠️ **Not compiled / not played** | It was authored in a Linux sandbox with **no Unreal Engine and no GPU**, so it has never been built, played or captured. It was reviewed by hand against UE 5.5 APIs. Expect a short round of compile fixes on first build (see *Likely first-build fixes*). |
| ❌ Not done here | No YouTube research (no access from the sandbox; the design bible is written from general knowledge), no Fab download, no Higgsfield generation (connector is read-only), no packaged build |

## Quick start (UE 5.5, Windows)

1. Install **Unreal Engine 5.5** and **Visual Studio 2022** (Game development with C++ workload).
2. Right-click `HollowSignal.uproject` → **Generate Visual Studio project files**.
3. Open `HollowSignal.sln`, select **Development Editor | Win64**, build.
4. Open `HollowSignal.uproject` → press **Play**. The game mode generates *Ashgrove Clinic* on the
   empty Entry map. Solo play auto-starts the round after 4 s.
5. Package: *Platforms → Windows → Package Project* → the build lands in your chosen folder.

### Multiplayer with friends

* **LAN / same network**: host opens the console (`~`) and types `Host`. Friends type `Join <host-ip>`.
  The host presses **F5** in the lobby to deal roles and start.
* **PIE test**: Play → *Number of Players: 3*, *Net Mode: Play As Listen Server*. Press F5 in the host window.
* **Internet**: enable `OnlineSubsystemSteam` in the `.uproject` and uncomment the Steam block in
  `Config/DefaultEngine.ini` (uses Spacewar app id 480 for testing).
* Voice is **open mic** (`bRequiresPushToTalk=false`). Allow microphone access for UE.

## Controls

| Action | Keyboard / Mouse | Gamepad |
|---|---|---|
| Move / look | WASD / mouse | left / right stick |
| Sprint (stamina, you'll hear it) | Left Shift | L3 |
| Crouch (quieter) | Ctrl or C | B |
| Lean left / right | Q / E | LB / RB |
| Flashlight | F | Y |
| Interact / read / put note down | Left click | A |
| **Imposter ability** (sabotage near fuse box, else lure) | G | X |
| Start round (host, lobby) | F5 or console `StartRound` | — |

## How to play

**Survivors**: find 3 fuses (Ward A, the Morgue, and the locked Pharmacy; its key is in Records), seat
them in the generator room's fuse box, and get through the gate at the end of the corridor once it lifts.
It hears footsteps, doors, the fuse box, and **your voice**. Watch the MIC meter: above the red tick, it can hear you.
Close doors behind you. Don't look at it for long. Restoring the power wakes it fully.

**Its voice (imposter, 3+ players)**: it won't touch you. Tear the wiring at the fuse box, lure it with
whispers, and keep the others from getting out without being caught.

## Project map

```
HollowSignal/
├─ HollowSignal.uproject          plugins: EnhancedInput, AudioCapture, OnlineSubsystem(+Null), Metasound
├─ Config/                        Lumen/VSM/fog, nav invokers, voice, open-mic, enhanced input
├─ Source/Hollow/
│  ├─ Core/    HollowCharacter (movement, bob, lean, stamina, footsteps-as-noise),
│  │           FlashlightComponent, StressComponent, InteractionComponent, VoiceComponent,
│  │           Interactable interface, Statics, Types
│  ├─ AI/      HollowEntity (the stalker), HollowEntityController (perception + state machine)
│  ├─ Game/    GameMode (roles, rounds), GameState, PlayerState, PlayerController, Director (pacing)
│  ├─ World/   LevelBuilder (the whole map), Door, Pickup, FuseBox, FlickerLight, LightSwitch,
│  │           ExitGate, ScareTrigger (+ScareData asset), Silhouette, Prop
│  ├─ Audio/   HollowSynthWave (real-time procedural audio), HollowAudio (spatial helpers)
│  └─ UI/      HollowHUD (camcorder overlay, mic meter, notes)
├─ Content/{Core,Environment,Audio,AI,UI}   empty, ready for Fab / MetaSound / MetaHuman assets
├─ Docs/HORROR_DESIGN_BIBLE.md     tension loop, lighting/post rules, audio spec, AI and voice design
├─ Docs/ASSET_UPGRADE_GUIDE.md     Fab, Higgsfield, MetaSounds, MetaHuman, recommended plugins
├─ Tools/make_teaser.py            regenerates the previs teaser (python3 + numpy + pillow + ffmpeg)
└─ Media/                          teaser + stills
```

## Techniques integrated

These are the standard techniques the brief asked for. They come from established UE5 horror practice,
not from specific videos (none could be watched here). The design bible has all the numbers.

* **Lumen in dark interiors**: practical-only lighting, an exposure range lock instead of free auto-exposure, lifted shadow offset, higher final-gather quality to fight GI noise, and a tiny owner-only fill light for readability.
* **Lumen flicker and moving shadows**: replicated flicker/blackout windows on fixtures, faulty tubes, and a swinging lamp.
* **MetaSounds-ready spatial audio**: occlusion LPF, distance LPF, reverb sends, per-room reverb zones, and stress-driven heartbeat/breathing layers. Procedural today, MetaSound overrides tomorrow.
* **Camera bob and VHS post**: speed-scaled bob/roll, collision-checked lean, a lagging flashlight, stress-driven grain, chromatic aberration, vignette and desaturation, plus scanlines and tracking tears.
* **Pacing loop**: an AI Director sawtooth (BuildUp → Peak → Relax), scare triggers gated by tension, ambient events from unseen points, and a power-restored finale twist.
* **Stalker AI**: hidden-point selection outside every survivor's view cone, retreat when observed, door shoving, noise investigation, and hunts only when the director allows.

## Verification checklist (on a machine with UE5)

Phase 4 of the brief (compile → play → capture → fix) could not run in this sandbox. When you build:

1. **Compile.** Fix anything UBT reports (see below).
2. **Readability.** Stand in the unlit pharmacy with the torch off. Silhouettes should be barely readable, not pure black. If blacks crush, raise `ReadabilityFill` (6 lm) or `ColorOffsetShadows`. If Lumen highlights blow out under mains lights, lower fixture lumens (800–1200) before touching exposure.
3. **Audio sync.** Footsteps every 135 cm walking. Check they land with the head-bob dip (`BobTime` vs `StepAccum`). Knock in the next room should sound muffled.
4. **Voice.** Watch the MIC meter. Normal speech should cross the red tick, a whisper shouldn't. Tune `SilenceDb`, `ShoutDb` and `AudibleThreshold` per mic.
5. **AI.** Type `show navigation` (or press `'`). If there's no green navmesh around the stalker, add a NavMeshBoundsVolume. The fallback steering works but is dumb.
6. **Collision.** Walk every doorway with the door at 0° and 100°. Lean into walls. Crouch under nothing.
7. **Capture.** Movie Render Queue, 24 fps, 1080p, warm-up 64 frames (Lumen needs it). Replace the previs teaser.

### Likely first-build fixes

* `Audio::FOnAudioCaptureFunction` takes `const void*` in 5.3+. On older engines use `OpenCaptureStream` with `const float*`.
* `SetNetUpdateFrequency` is 5.5+. On 5.4, assign `NetUpdateFrequency` directly.
* Implicit `double`→`float` conversion warnings (server time).
* If `/Engine/BasicShapes/BasicShapeMaterial` has no `Color` parameter in your engine build, everything renders grey. Make a `M_Tint` material with a `Color` vector parameter and point `UHollowStatics::Paint` at it.
