# Upgrading the slice to photoreal: Fab, Higgsfield, MetaSounds, MetaHuman

The code is built so **art can be dropped in without touching gameplay**. The slice runs on
primitives and procedural audio today. Here is how to replace each layer.

## 1. Environment from Fab (e.g. the listing you linked)

This sandbox could not open fab.com (network policy) or sign in to Epic, so the listing
`fab.com/listings/d79688f5-29be-4fb2-a650-2d4a813f5306` was **not** downloaded or inspected. For any
Fab interior pack (abandoned hospital, asylum, apartment):

1. In the Epic Launcher → Fab → *Add to project* → **HollowSignal** (or drag from the Fab plugin in-editor).
2. Open `/Engine/Maps/Entry`, press Play once and let the builder generate the clinic. Then *File → Save Current Level As* `/Game/Environment/Maps/L_Ashgrove`.
3. Delete the `HollowLevelBuilder` actor from the saved map, and set it as `GameDefaultMap` in `Config/DefaultEngine.ini`.
   When a map has no builder, the game mode spawns one, so **instead** subclass `AHollowLevelBuilder`
   with geometry building disabled, or place the gameplay actors by hand (all are placeable):
   `AHollowDoor`, `AHollowFlickerLight`, `AHollowLightSwitch`, `AHollowPickup`, `AHollowFuseBox`,
   `AHollowExitGate`, `AHollowScareTrigger`, `AHollowProp`, `AHollowEntity`, `APlayerStart`.
4. Dress the Fab meshes over the blockout and keep the sightlines (long corridor, rooms off both sides, a single exit).
5. Add a **NavMeshBoundsVolume** around the building (more reliable than invoker-only navmesh) and an
   **AudioVolume** per room with a reverb preset (replaces the runtime reverb zones).

## 2. Higgsfield (AI image/video)

The Higgsfield connector in this session is **read-only** (browse generations, check credits). It cannot
generate or upload. To generate, add the full connector: https://higgsfield.ai/mcp?tab=claude. Good uses:

* **Key art / store capsule** from the previs stills in `Media/`.
* **Concept frames** for the entity (tall, thin, arms past the knees, head tilted down) to brief a 3D artist or a MetaHuman/Mesh-to-MetaHuman pass.
* **Texture reference** (grime, peeling plaster, tiled morgue) for Substance or Fab material picks.
* **Trailer inserts**: stylised VHS dream cut-ins, *not* fake gameplay. Label any AI footage honestly in marketing.

## 3. Audio → MetaSounds

Every sound goes through `UHollowAudio` with an optional `USoundBase*` override (`FHollowScareEvent::SoundOverride`; extend the character/entity the same way). Suggested MetaSound Sources:

* `MS_Heartbeat` with a float input **Stress** (0..1) → BPM 56–140 and gain. Call `SetFloatParameter("Stress", ...)` on the audio component from `UHollowStressComponent`.
* `MS_Footstep` with **Surface** (int) and **Loudness** inputs, plus random variation (Random Get on a wave array).
* `MS_EntityAura`: radio static + sub-growl with an **Aggression** input fed from `EHollowEntityState`.

Keep the attenuation assets: occlusion and the reverb send are what sell "in the next room".

## 4. Characters → MetaHuman / skeletal meshes

* Survivors: `AHollowCharacter` uses `BodyMesh`/`HeadMesh` (owner-no-see) for other players. Replace them with a MetaHuman or skeletal mesh on the inherited `ACharacter::Mesh`, with a locomotion AnimBP (speed/crouch/lean).
* Entity: `AHollowEntity` builds its body from primitives. Swap in a skeletal mesh with a slow, wrong-jointed walk cycle. Keep the radio-static aura and the uneven gait.

## 5. Plugins worth adding

| Plugin | Why |
|---|---|
| OnlineSubsystemSteam | play with friends over the internet (config block is already in `DefaultEngine.ini`, commented) |
| Steam Audio or Resonance Audio | HRTF + geometric occlusion/propagation for even better proximity voice |
| Advanced Sessions (Marketplace/Fab) | Blueprint-friendly lobbies and server browser |
| MetaSounds (enabled) | replacement audio graphs |
