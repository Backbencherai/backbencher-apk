#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Core/HollowTypes.h"
#include "HollowAudio.generated.h"

class UAudioComponent;
class USoundAttenuation;
class USoundBase;
class USceneComponent;
class UHollowSynthWave;

UCLASS()
class HOLLOW_API UHollowAudio : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Spatialised one-shot or loop at a location, with occlusion low-pass and reverb send. */
	UFUNCTION(BlueprintCallable, Category = "Hollow|Audio", meta = (WorldContext = "WorldContext"))
	static UAudioComponent* PlaySynthAt(UObject* WorldContext, EHollowSynth Type, FVector Location, float Volume = 1.f, float Pitch = 1.f, USoundBase* Override = nullptr);

	/** Non-spatial sound (heartbeat, breathing, stingers). Loops are returned unstarted-safe and persistent. */
	UFUNCTION(BlueprintCallable, Category = "Hollow|Audio", meta = (WorldContext = "WorldContext"))
	static UAudioComponent* PlaySynth2D(UObject* WorldContext, EHollowSynth Type, float Volume = 1.f, float Intensity = 1.f, USoundBase* Override = nullptr);

	/** Spatial sound that follows a component (entity static, etc.). */
	UFUNCTION(BlueprintCallable, Category = "Hollow|Audio")
	static UAudioComponent* AttachSynth(USceneComponent* AttachTo, EHollowSynth Type, float Volume = 1.f, float Pitch = 1.f);

	static UHollowSynthWave* MakeWave(EHollowSynth Type, float Intensity);
	static USoundAttenuation* GetWorldAttenuation();
	static USoundAttenuation* GetVoiceAttenuation();

private:
	static void ScheduleStop(UWorld* World, UAudioComponent* AC, EHollowSynth Type, float Pitch);
};
