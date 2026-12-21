#include "Core/HollowStressComponent.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowFlashlightComponent.h"
#include "AI/HollowEntity.h"
#include "Game/HollowGameState.h"
#include "Audio/HollowAudio.h"
#include "Audio/HollowSynthWave.h"
#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "EngineUtils.h"
#include "Kismet/GameplayStatics.h"

UHollowStressComponent::UHollowStressComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UHollowStressComponent::EnsureAudio()
{
	if (HeartbeatAC)
	{
		return;
	}
	HeartbeatWave = UHollowAudio::MakeWave(EHollowSynth::Heartbeat, 0.f);
	BreathWave = UHollowAudio::MakeWave(EHollowSynth::Breath, 0.f);
	DroneWave = UHollowAudio::MakeWave(EHollowSynth::Drone, 0.f);

	HeartbeatAC = UGameplayStatics::CreateSound2D(this, HeartbeatWave, 0.9f, 1.f, 0.f, nullptr, false, false);
	BreathAC = UGameplayStatics::CreateSound2D(this, BreathWave, 0.55f, 1.f, 0.f, nullptr, false, false);
	DroneAC = UGameplayStatics::CreateSound2D(this, DroneWave, 0.7f, 1.f, 0.f, nullptr, false, false);
	if (HeartbeatAC) { HeartbeatAC->Play(); }
	if (BreathAC) { BreathAC->Play(); }
	if (DroneAC) { DroneAC->FadeIn(6.f, 0.7f); }
}

void UHollowStressComponent::EndPlay(const EEndPlayReason::Type Reason)
{
	for (UAudioComponent* AC : { HeartbeatAC.Get(), BreathAC.Get(), DroneAC.Get() })
	{
		if (AC)
		{
			AC->Stop();
			AC->DestroyComponent();
		}
	}
	Super::EndPlay(Reason);
}

void UHollowStressComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	if (!Char || !Char->IsLocallyControlled())
	{
		return;
	}
	EnsureAudio();

	// --- Entity proximity (distance, attenuated when there is no line of sight) ---
	float MaxP = 0.f;
	const FVector Eye = Char->GetEyeLocation();
	for (TActorIterator<AHollowEntity> It(GetWorld()); It; ++It)
	{
		const FVector Head = It->GetActorLocation() + FVector(0, 0, 70);
		const float D = FVector::Dist(Eye, Head);
		float P = 1.f - FMath::Clamp((D - 200.f) / 1700.f, 0.f, 1.f);
		if (P <= 0.f)
		{
			continue;
		}
		FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowStressLOS), false, Char);
		Params.AddIgnoredActor(*It);
		FHitResult Hit;
		if (GetWorld()->LineTraceSingleByChannel(Hit, Eye, Head, ECC_Visibility, Params))
		{
			P *= 0.45f;
		}
		MaxP = FMath::Max(MaxP, P);
	}
	Proximity = FMath::FInterpTo(Proximity, MaxP, DeltaTime, 3.f);

	// The imposter has nothing to fear from it; keep their stress (and tells) low.
	const bool bImposter = Char->GetRole() == EHollowRole::Imposter;

	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	const bool bDark = !Char->Flashlight->IsOn() && !(GS && GS->bPowerOn);

	float Rise = EntityRate * Proximity + (bDark ? DarkRate : 0.f) + (Char->IsSprinting() ? SprintRate : 0.f);
	if (bImposter)
	{
		Rise *= 0.25f;
	}
	Stress = FMath::Clamp(Stress + (Rise - DecayRate * (1.f - Proximity)) * DeltaTime, 0.f, 1.f);
	Smoothed = FMath::FInterpTo(Smoothed, Stress, DeltaTime, 1.5f);

	// --- Drives ---
	Char->Flashlight->SetInterference(Proximity > 0.5f ? (Proximity - 0.5f) / 0.5f : 0.f);

	const float Exertion = 1.f - Char->GetStamina();
	if (HeartbeatWave) { HeartbeatWave->SetIntensity(Smoothed); }
	if (BreathWave) { BreathWave->SetIntensity(FMath::Max(Smoothed * 0.8f, Exertion)); }
	if (DroneWave) { DroneWave->SetIntensity(FMath::Max(Proximity, Smoothed * 0.5f)); }

	ApplyPostProcess();

	ReportTimer -= DeltaTime;
	if (ReportTimer <= 0.f)
	{
		ReportTimer = 1.f;
		Char->Server_ReportStress(Smoothed);
	}
}

void UHollowStressComponent::ApplyPostProcess()
{
	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	FPostProcessSettings& S = Char->Camera->PostProcessSettings;
	const float St = Smoothed;
	S.FilmGrainIntensity = 0.28f + 0.45f * St;
	S.SceneFringeIntensity = 0.5f + 2.6f * St + 2.f * Proximity;
	S.VignetteIntensity = 0.45f + 0.35f * St;
	S.ColorSaturation = FVector4(1.f, 1.f, 1.f, 0.82f - 0.3f * St);
}
