#pragma once

#include "CoreMinimal.h"
#include "Sound/SoundWaveProcedural.h"
#include "Core/HollowTypes.h"
#include <atomic>
#include "HollowSynthWave.generated.h"

/**
 * Real-time procedural horror sound source. Generated on the audio render thread,
 * so the slice is fully audible with zero imported assets. Every sound here can be
 * swapped for a MetaSound Source via the SoundOverride hooks.
 */
UCLASS()
class HOLLOW_API UHollowSynthWave : public USoundWaveProcedural
{
	GENERATED_BODY()

public:
	UHollowSynthWave(const FObjectInitializer& ObjectInitializer);

	void Configure(EHollowSynth InType, int32 InSeed, float InIntensity);

	/** 0..1, thread-safe. Drives heartbeat rate, breath depth, drone harmonics, static density. */
	void SetIntensity(float InIntensity) { Intensity.store(FMath::Clamp(InIntensity, 0.f, 1.f)); }

	static bool IsLooping(EHollowSynth Type);
	static float GetLength(EHollowSynth Type);

	virtual int32 OnGeneratePCMAudio(TArray<uint8>& OutAudio, int32 NumSamples) override;

private:
	float NextSample(double T);
	float Noise() { return Rng.FRandRange(-1.f, 1.f); }
	float Osc(int32 Index, float Freq);

	EHollowSynth Type = EHollowSynth::Drone;
	std::atomic<float> Intensity{ 0.f };
	FRandomStream Rng;
	int64 SampleIndex = 0;
	float SR = 48000.f;
	float LP1 = 0.f;
	float LP2 = 0.f;
	float LP3 = 0.f;
	float SmoothedI = 0.f;
	float Phase[8] = { 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f };
	float Variation = 1.f;
};
