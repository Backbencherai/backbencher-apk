#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include <atomic>
#include "HollowVoiceComponent.generated.h"

#include "AudioCaptureCore.h"
class UVOIPTalker;

/**
 * The heart of the co-op design:
 *  - LOCAL player: reads the real microphone level and reports it to the server as an AI
 *    hearing stimulus. Talk loudly and the stalker comes. Whisper and it might not.
 *  - REMOTE players: their VoIP is spatialised on their head (proximity chat, occluded by walls).
 *  - Lost (caught) players are muted for the living.
 */
UCLASS(ClassGroup = (Hollow), meta = (BlueprintSpawnableComponent))
class HOLLOW_API UHollowVoiceComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UHollowVoiceComponent();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	/** 0..1 local microphone loudness (smoothed). */
	UFUNCTION(BlueprintPure, Category = "Voice")
	float GetLocalLoudness() const { return Loudness; }

	/** Mic level (dBFS) treated as silence. */
	UPROPERTY(EditAnywhere, Category = "Voice") float SilenceDb = -50.f;
	/** Mic level (dBFS) treated as a shout. */
	UPROPERTY(EditAnywhere, Category = "Voice") float ShoutDb = -12.f;
	/** Loudness above which the entity can hear you. Whispering stays under it. */
	UPROPERTY(EditAnywhere, Category = "Voice") float AudibleThreshold = 0.22f;
	UPROPERTY(EditAnywhere, Category = "Voice") float ReportInterval = 0.25f;

private:
	void StartCapture();
	void StopCapture();
	void TrySetupTalker();
	void UpdateDeadMuting();

	TUniquePtr<Audio::FAudioCapture> Capture;
	std::atomic<float> MicRms{ 0.f };
	float Loudness = 0.f;
	float ReportTimer = 0.f;
	bool bTalkerReady = false;
	TMap<TWeakObjectPtr<APlayerState>, bool> MutedState;

	UPROPERTY(Transient)
	TObjectPtr<UVOIPTalker> Talker;
};
