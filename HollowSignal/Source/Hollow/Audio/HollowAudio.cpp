#include "Audio/HollowAudio.h"
#include "Audio/HollowSynthWave.h"
#include "Components/AudioComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundAttenuation.h"
#include "TimerManager.h"

namespace
{
	USoundAttenuation* MakeAttenuation(float Inner, float Falloff, float OcclusionLPF, float OcclusionVolume)
	{
		USoundAttenuation* A = NewObject<USoundAttenuation>(GetTransientPackage());
		A->AddToRoot();
		FSoundAttenuationSettings& S = A->Attenuation;
		S.bAttenuate = true;
		S.bSpatialize = true;
		S.AttenuationShape = EAttenuationShape::Sphere;
		S.AttenuationShapeExtents = FVector(Inner, 0.f, 0.f);
		S.FalloffDistance = Falloff;
		S.DistanceAlgorithm = EAttenuationDistanceModel::NaturalSound;
		// Distance air absorption: far sounds get duller.
		S.bAttenuateWithLPF = true;
		S.LPFRadiusMin = Inner;
		S.LPFRadiusMax = Inner + Falloff;
		S.LPFFrequencyAtMin = 20000.f;
		S.LPFFrequencyAtMax = 1800.f;
		// Walls muffle: this is what makes a knock "in the next room".
		S.bEnableOcclusion = true;
		S.OcclusionTraceChannel = ECC_Visibility;
		S.OcclusionLowPassFilterFrequency = OcclusionLPF;
		S.OcclusionVolumeAttenuation = OcclusionVolume;
		S.OcclusionInterpolationTime = 0.2f;
		// Feed the room reverb (per-room reverb is activated by AHollowLevelBuilder).
		S.bEnableReverbSend = true;
		S.ReverbWetLevelMin = 0.25f;
		S.ReverbWetLevelMax = 0.9f;
		S.ReverbDistanceMin = Inner;
		S.ReverbDistanceMax = Inner + Falloff;
		return A;
	}
}

USoundAttenuation* UHollowAudio::GetWorldAttenuation()
{
	static USoundAttenuation* A = nullptr;
	if (!A)
	{
		A = MakeAttenuation(150.f, 3200.f, 650.f, 0.35f);
	}
	return A;
}

USoundAttenuation* UHollowAudio::GetVoiceAttenuation()
{
	static USoundAttenuation* A = nullptr;
	if (!A)
	{
		// Proximity chat: clear within a room, muffled through walls, gone past ~25 m.
		A = MakeAttenuation(250.f, 2300.f, 900.f, 0.45f);
	}
	return A;
}

UHollowSynthWave* UHollowAudio::MakeWave(EHollowSynth Type, float Intensity)
{
	UHollowSynthWave* W = NewObject<UHollowSynthWave>(GetTransientPackage());
	W->Configure(Type, FMath::Rand(), Intensity);
	return W;
}

void UHollowAudio::ScheduleStop(UWorld* World, UAudioComponent* AC, EHollowSynth Type, float Pitch)
{
	if (!World || !AC || UHollowSynthWave::IsLooping(Type))
	{
		return;
	}
	const float Len = UHollowSynthWave::GetLength(Type) / FMath::Max(Pitch, 0.1f) + 0.15f;
	FTimerHandle Handle;
	World->GetTimerManager().SetTimer(Handle, FTimerDelegate::CreateWeakLambda(AC, [AC]() { AC->Stop(); }), Len, false);
}

UAudioComponent* UHollowAudio::PlaySynthAt(UObject* WorldContext, EHollowSynth Type, FVector Location, float Volume, float Pitch, USoundBase* Override)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World || World->GetNetMode() == NM_DedicatedServer)
	{
		return nullptr;
	}
	USoundBase* Sound = Override ? Override : static_cast<USoundBase*>(MakeWave(Type, 1.f));
	UAudioComponent* AC = UGameplayStatics::SpawnSoundAtLocation(World, Sound, Location, FRotator::ZeroRotator, Volume, Pitch, 0.f, GetWorldAttenuation(), nullptr, true);
	if (!Override)
	{
		ScheduleStop(World, AC, Type, Pitch);
	}
	return AC;
}

UAudioComponent* UHollowAudio::PlaySynth2D(UObject* WorldContext, EHollowSynth Type, float Volume, float Intensity, USoundBase* Override)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World || World->GetNetMode() == NM_DedicatedServer)
	{
		return nullptr;
	}
	USoundBase* Sound = Override ? Override : static_cast<USoundBase*>(MakeWave(Type, Intensity));
	const bool bLoop = UHollowSynthWave::IsLooping(Type) && !Override;
	UAudioComponent* AC = UGameplayStatics::CreateSound2D(World, Sound, Volume, 1.f, 0.f, nullptr, false, !bLoop);
	if (AC)
	{
		AC->Play();
		if (!Override)
		{
			ScheduleStop(World, AC, Type, 1.f);
		}
	}
	return AC;
}

UAudioComponent* UHollowAudio::AttachSynth(USceneComponent* AttachTo, EHollowSynth Type, float Volume, float Pitch)
{
	if (!AttachTo || !AttachTo->GetWorld() || AttachTo->GetWorld()->GetNetMode() == NM_DedicatedServer)
	{
		return nullptr;
	}
	const bool bLoop = UHollowSynthWave::IsLooping(Type);
	UAudioComponent* AC = UGameplayStatics::SpawnSoundAttached(MakeWave(Type, 1.f), AttachTo, NAME_None, FVector::ZeroVector,
		EAttachLocation::KeepRelativeOffset, false, Volume, Pitch, 0.f, GetWorldAttenuation(), nullptr, !bLoop);
	ScheduleStop(AttachTo->GetWorld(), AC, Type, Pitch);
	return AC;
}
