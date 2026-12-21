# HOLLOW SIGNAL — Horror Design Bible

> **Source note.** This session's sandbox cannot reach YouTube, so no videos were watched for this
> document. The techniques below are well-established UE5 horror practice (Lumen interior lighting,
> MetaSounds, VHS post stacks, AI-director pacing, as seen in many published breakdowns and shipped
> games). They are written from that general knowledge. Every rule here is implemented in code; the
> file references show where.

## 1. Pillars

1. **It hunts by sound, including your real voice.** The microphone is a game input. Friends whisper because they have to.
2. **Felt more than seen.** The stalker lives just outside your view cone and backs away from eye contact until it's hungry.
3. **Trust is a resource.** At 3+ players, one person is secretly *its voice*.
4. **Light is borrowed.** Flashlight battery, emergency practicals and a power objective. Restoring the light starts the finale.

## 2. Core tension loop

```
 EXPLORE ─► ENVIRONMENTAL STORY ─► AUDIO/VISUAL THREAT ─► ESCALATION ─► ESCAPE / TWIST
   ▲   (notes, props, quiet)   (knock, figure, flicker)   (hunt window)   (power → gate → it wakes)
   └──────────────── RELAX (it withdraws, scares vetoed, 20–32 s) ◄──────────────┘
```

Implemented by `AHollowDirector` (`Source/Hollow/Game/HollowDirector.*`) as a sawtooth:

| Phase | Entry | What happens | Exit |
|---|---|---|---|
| **BuildUp** | round start / after Relax | ambient events every 18–38 s (knocks, creaks, whispers, heavy steps from unseen points; local light stutters); scare triggers armed; tension self-ramps slowly so quiet groups still peak | tension > 0.5 and ≥ 55 s since last hunt |
| **Peak** | from BuildUp | hunting permitted: eye contact within 9 m, loud voice/noise within 11 m, or sight → HUNT | 35 s without a hunt, or hunt ends |
| **Relax** | after a hunt | stalker keeps 15–26 m away; scare triggers vetoed | 20–32 s |
| **Finale** | power restored | 9 s of relief, then every light stutters and a hunt is forced. Hunting is always allowed from then on | round end |

Tension = the most frightened survivor's stress (reported every second by `UHollowStressComponent`) + decaying spikes from scares, sightings and noise.

## 3. Lighting & post-process rules

| Rule | Value | Where |
|---|---|---|
| **Exposure lock**: no auto-exposure "night vision" | Histogram, EV100 range −1.5 … +2.0, bias +0.3, slow adaptation (up 1.2, down 0.6) | `AHollowLevelBuilder::BuildAtmosphere` |
| **Lift blacks a hair, never crush** | `ColorOffsetShadows` (0.002, 0.0025, 0.004); a 6-lumen shadowless camera fill (420 cm) for readability, owner-only | BuildAtmosphere / `AHollowCharacter::ReadabilityFill` |
| **Lumen GI/reflections**, distance fields on | `r.DynamicGlobalIlluminationMethod=1`, `r.ReflectionMethod=1`, final-gather quality 1.5 to reduce GI "boiling" in near-dark | `Config/DefaultEngine.ini`, PPV |
| **Practicals only**: no sky, no fill | Emergency reds/colds 55–170 lm, mains 800–1200 lm behind power + switches | `BuildGameplay` lighting plan |
| **Lumen GI flicker** | Fixtures dip to 0–30 % for 30–140 ms; faulty tubes always do; scripted windows via `TriggerFlicker`/`TriggerBlackout` (server time, replicated) | `AHollowFlickerLight` |
| **Moving shadows** | A pendulum-swinging amber lamp mid-corridor | `bSway` |
| **Volumetric fog** | density 0.03, falloff 0.15, extinction 1.6, scattering 0.75; torch volumetric scattering 3.0 so the beam reads | BuildAtmosphere / `UHollowFlashlightComponent` |
| **Film grain** | 0.28 → 0.73 with stress | `UHollowStressComponent::ApplyPostProcess` |
| **Chromatic aberration** | 0.5 → 3.1 with stress, +2.0 with entity proximity | same |
| **Vignette / desaturation** | 0.45 → 0.8; saturation 0.82 → 0.52 | same |
| **VHS overlay** | 3 px scanlines at 4.5 %, tracking tears whose odds scale with stress² | `AHollowHUD::DrawScanlines` |
| **Flashlight** | 1100 lm, 11°/30° cone, 4800 K, lags the view (RInterp 11) so it feels hand-held; low-battery and entity-interference flicker | `UHollowFlashlightComponent`, `AHollowCharacter::UpdateCamera` |

## 4. Audio design spec

The slice ships **zero audio assets**. Every sound is synthesised in real time by `UHollowSynthWave` (a `USoundWaveProcedural`), and every call site accepts a `USoundBase*` override so MetaSound Sources can replace any of them.

| Layer | Design | Driven by |
|---|---|---|
| **Sub-bass drone** | 36 / 36.6 Hz beating pair + 54 Hz fifth + low-passed noise; a 233 Hz tritone shimmer fades in with threat; 0.06 Hz breathing LFO | entity proximity / stress |
| **Heartbeat** | lub-dub (46 Hz, 15/s decay), 56 → 140 BPM, gain ∝ stress² | stress |
| **Breathing** | band-passed noise, inhale/exhale envelope, period 4.2 → 1.7 s | max(stress, exertion = 1 − stamina) |
| **Footsteps** | 68 Hz thump + gravel noise, stride-based (95 / 135 / 175 cm), ±10 % pitch | velocity; also an **AI noise event** (0.12 crouch / 0.42 walk / 1.0 sprint) |
| **Entity** | half-pitch irregular heavy steps; a radio-static aura attached to its head (0.12 dormant → 0.9 hunting); a deep sting when a hunt begins | entity state (replicated) |
| **Stingers** | dissonant cluster (196/207.7/277.2/415.3 Hz) + air swell + 31 Hz sub. Used sparingly, and never on top of a chase | scare triggers, round start, capture |
| **Diegetic SFX** | knocks, stick-slip creaks (doors, gate), clicks (torch, switches, relays), whispers | interaction |

**Spatialisation** (`UHollowAudio::GetWorldAttenuation`): Natural-Sound falloff 150 → 3350 cm; distance LPF 20 kHz → 1.8 kHz; **occlusion** traces on Visibility (LPF 650 Hz, −65 % volume) so a knock "in the next room" sounds like it; reverb send 0.25 → 0.9 with distance.

**Room acoustics**: nine reverb zones (reception, corridor, ward, pharmacy, records, tiled washroom/generator, cold morgue, exit). `UGameplayStatics::ActivateReverbEffect` swaps them as the local player moves (`AHollowLevelBuilder::Tick`).

**Silence is a layer.** Ambient events come 18–38 s apart; the Relax phase is close to silent apart from your own breathing, so the next knock lands.

## 5. Voice: the signature mechanic

* **Detection**: `UHollowVoiceComponent` opens the default mic through `Audio::FAudioCapture`. It tracks RMS → dBFS → loudness 0..1 (−50 dB silence, −12 dB shout), with fast attack and slow release.
* **Consequence**: above 0.22 (a whisper stays under it), the server receives `ReportNoiseEvent(Tag="Voice")` every 0.25 s, with range 5–31 m scaled by loudness. The stalker weights voices ×1.5 over other noise.
* **Proximity chat**: each remote player's VoIP talker is attached to their head with occlusion. Talking through a wall is muffled, and past ~25 m you can't hear them.
* **Dead talk**: caught players are muted for the living (`GameplayMutePlayer`). The lost can still hear everyone.
* **HUD**: a camcorder-style MIC meter with a red threshold tick. You can see when it can hear you.

## 6. The stalker (AI)

`AHollowEntityController`: perception (sight 19 m / 55°, hearing 32 m) feeding a C++ state machine.

* **Stalk**: picks the most isolated (and most frightened) survivor. Every 7–11 s it moves to a navmesh point 6.5–15 m away that **no survivor can see** (view-cone + line-of-sight test), preferring points behind them. This is an EQS-style generator and scorer written in C++, so it needs no query assets.
* **Being watched**: if your torch is on it (dot > 0.93, < 22 m) or it's right in front of you (< 6.5 m) for 0.45 s, it **retreats** and your stress spikes. During Peak, eye contact within 9 m triggers a hunt instead.
* **Investigate**: goes to noise, listens for 3.5 s with a slow look-around, then gives up.
* **Hunt**: 400 cm/s, faster than your 385 sprint, which you can only hold ~6 s. Survive by **breaking line of sight, closing doors (it pauses 0.8 s to shove them), and going silent**. It loses you after 5 s without sight, and gives up after 24 s.
* **Doors**: pauses behind closed doors (1.6 s stalking, 0.8 s hunting), then shoulders them open with a slam.
* **Robustness**: stuck detection (2.5 s) re-plans. If no navmesh exists it falls back to direct steering.

## 7. Scare grammar (no cheap jump-scares)

Data-driven `AHollowScareTrigger` (inline events or a `UHollowScareData` asset). Event types: Stinger2D, SoundAt, LightsFlicker, Blackout, **Silhouette** (dissolves after 0.25 s of direct gaze), **GeometryShift** (moves tagged props only while no survivor can see them), DoorSlam, LureEntity.

Gating: a trigger fires only inside its tension window and only during BuildUp. If vetoed it **stays armed** for later.

Slice beats: distant knock at the corridor mouth → corridor flicker + figure at the far end + soft sting → records-room door slams behind you + whisper → morgue blackout, a creak, and the gurney in the corridor has moved when you come back → pharmacy: heavy steps in the corridor, then the stalker is lured to the door you're behind → washroom stall knock, and the wheelchair relocates.

## 8. Imposter ("its voice")

Dealt secretly at 3+ players (role replicated owner-only). The stalker ignores them. **[G] near the fuse box**: tear the wiring (25 s blackout, 70 s cooldown). **[G] elsewhere**: lure the stalker to where they're looking, with a faint whisper there (40 s cooldown). Tells for detectives: the whisper comes from where the imposter was facing; the notes say "watch who is always near the fuse box". Revealed at round end.
