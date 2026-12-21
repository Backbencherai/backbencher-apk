#include "Game/HollowDirector.h"
#include "Game/HollowGameMode.h"
#include "Game/HollowGameState.h"
#include "AI/HollowEntity.h"
#include "AI/HollowEntityController.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "World/HollowFlickerLight.h"
#include "EngineUtils.h"
#include "TimerManager.h"

AHollowDirector::AHollowDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = false;	// server-only brain
}

AHollowDirector* AHollowDirector::Get(const UObject* WorldContext)
{
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	const AHollowGameMode* GM = World ? World->GetAuthGameMode<AHollowGameMode>() : nullptr;
	return GM ? GM->Director : nullptr;
}

AHollowEntityController* AHollowDirector::GetEntityController() const
{
	for (TActorIterator<AHollowEntity> It(GetWorld()); It; ++It)
	{
		if (AHollowEntityController* C = Cast<AHollowEntityController>(It->GetController()))
		{
			return C;
		}
	}
	return nullptr;
}

void AHollowDirector::BeginRound()
{
	bActive = true;
	bFinale = false;
	Tension = 0.f;
	Spike = 0.f;
	LastHuntEnd = GetWorld()->GetTimeSeconds() - MinTimeBetweenHunts + 60.f;	// no hunts in the first minute
	AmbientTimer = 12.f;
	SetPacing(EHollowPacing::BuildUp);
}

void AHollowDirector::SetPacing(EHollowPacing NewPacing)
{
	Pacing = NewPacing;
	PhaseTime = 0.f;
	PhaseLength = NewPacing == EHollowPacing::Relax ? FMath::FRandRange(RelaxDuration.X, RelaxDuration.Y)
		: (NewPacing == EHollowPacing::Peak ? PeakDuration : 0.f);
	UE_LOG(LogTemp, Verbose, TEXT("HollowDirector: pacing -> %d (tension %.2f)"), static_cast<int32>(NewPacing), Tension);
}

bool AHollowDirector::CanHunt() const
{
	if (!bActive)
	{
		return false;
	}
	if (bFinale)
	{
		return true;
	}
	return Pacing == EHollowPacing::Peak && GetWorld()->GetTimeSeconds() - LastHuntEnd > MinTimeBetweenHunts;
}

void AHollowDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	if (!bActive || !GS || GS->RoundPhase != EHollowRoundPhase::Playing)
	{
		return;
	}

	// Tension = the most frightened survivor + transient spikes.
	float MaxStress = 0.f;
	for (TActorIterator<AHollowCharacter> It(GetWorld()); It; ++It)
	{
		if (It->IsAlive() && It->GetRole() == EHollowRole::Survivor)
		{
			MaxStress = FMath::Max(MaxStress, It->ReportedStress);
		}
	}
	Spike = FMath::Max(0.f, Spike - 0.04f * DeltaSeconds);
	Tension = FMath::FInterpTo(Tension, FMath::Clamp(MaxStress + Spike, 0.f, 1.f), DeltaSeconds, 0.8f);

	PhaseTime += DeltaSeconds;
	switch (Pacing)
	{
	case EHollowPacing::BuildUp:
		// Build-up also ramps on its own so a careful, quiet group still gets a peak.
		Spike = FMath::Min(1.f, Spike + 0.004f * DeltaSeconds);
		AmbientTimer -= DeltaSeconds;
		if (AmbientTimer <= 0.f)
		{
			AmbientEvent();
			AmbientTimer = FMath::FRandRange(AmbientInterval.X, AmbientInterval.Y);
		}
		if (Tension > PeakThreshold && GetWorld()->GetTimeSeconds() - LastHuntEnd > MinTimeBetweenHunts)
		{
			SetPacing(EHollowPacing::Peak);
		}
		break;

	case EHollowPacing::Peak:
		if (!bHunting && PhaseTime > PhaseLength)
		{
			SetPacing(EHollowPacing::Relax);
		}
		break;

	case EHollowPacing::Relax:
		Spike = FMath::Max(0.f, Spike - 0.1f * DeltaSeconds);
		if (PhaseTime > PhaseLength)
		{
			SetPacing(EHollowPacing::BuildUp);
		}
		break;
	}
}

void AHollowDirector::AmbientEvent()
{
	// Choose a random living survivor and make the building react somewhere they can't see.
	TArray<AHollowCharacter*> Alive;
	for (TActorIterator<AHollowCharacter> It(GetWorld()); It; ++It)
	{
		if (It->IsAlive() && It->GetRole() == EHollowRole::Survivor)
		{
			Alive.Add(*It);
		}
	}
	if (Alive.Num() == 0)
	{
		return;
	}
	AHollowCharacter* C = Alive[FMath::RandRange(0, Alive.Num() - 1)];
	AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();

	const int32 Roll = FMath::RandRange(0, 9);
	if (Roll <= 1)
	{
		// Nearby lights stutter.
		for (TActorIterator<AHollowFlickerLight> It(GetWorld()); It; ++It)
		{
			if (FVector::Dist(It->GetActorLocation(), C->GetActorLocation()) < 900.f)
			{
				It->TriggerFlicker(FMath::FRandRange(0.8f, 2.2f));
			}
		}
		return;
	}

	// Sound from an unseen spot 6-14 m away (or from the entity itself if it's close).
	FVector Loc = C->GetActorLocation();
	bool bFound = false;
	for (TActorIterator<AHollowEntity> It(GetWorld()); It; ++It)
	{
		if (FVector::Dist(It->GetActorLocation(), Loc) < 1800.f)
		{
			Loc = It->GetActorLocation() + FVector(0, 0, 80.f);
			bFound = true;
		}
	}
	for (int32 i = 0; i < 10 && !bFound; ++i)
	{
		const FVector Dir = FVector(FMath::FRandRange(-1.f, 1.f), FMath::FRandRange(-1.f, 1.f), 0.f).GetSafeNormal();
		const FVector P = C->GetActorLocation() + Dir * FMath::FRandRange(600.f, 1400.f) + FVector(0, 0, 60.f);
		if (!UHollowStatics::IsVisibleToAnySurvivor(GetWorld(), P, 0.2f))
		{
			Loc = P;
			bFound = true;
		}
	}
	if (!bFound || !GS)
	{
		return;
	}

	static const EHollowSynth Options[] = { EHollowSynth::Knock, EHollowSynth::Creak, EHollowSynth::Whisper, EHollowSynth::Footstep, EHollowSynth::Knock };
	const EHollowSynth S = Options[FMath::RandRange(0, UE_ARRAY_COUNT(Options) - 1)];
	const float Pitch = S == EHollowSynth::Footstep ? 0.55f : FMath::FRandRange(0.8f, 1.1f);
	GS->Multicast_PlaySynthAt(S, Loc, S == EHollowSynth::Whisper ? 0.5f : 0.85f, Pitch);
	AddSpike(0.04f);
}

void AHollowDirector::OnHuntStarted()
{
	bHunting = true;
	AddSpike(0.3f);
}

void AHollowDirector::OnHuntEnded()
{
	bHunting = false;
	LastHuntEnd = GetWorld()->GetTimeSeconds();
	Spike = 0.f;
	if (!bFinale)
	{
		SetPacing(EHollowPacing::Relax);
	}
}

void AHollowDirector::OnEntitySighted()
{
	AddSpike(0.15f);
}

void AHollowDirector::OnScareFired()
{
	AddSpike(0.12f);
}

void AHollowDirector::NotifyNoise(float Score)
{
	AddSpike(Score * 0.05f);
}

void AHollowDirector::LureEntity(const FVector& Location)
{
	if (AHollowEntityController* C = GetEntityController())
	{
		C->LureTo(Location);
	}
}

void AHollowDirector::OnPowerRestored()
{
	if (bFinale)
	{
		return;
	}
	bFinale = true;
	// Relief... then the twist: the light woke it fully.
	FTimerHandle H;
	GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this]()
	{
		for (TActorIterator<AHollowFlickerLight> It(GetWorld()); It; ++It)
		{
			It->TriggerFlicker(3.f);
		}
		if (AHollowEntityController* C = GetEntityController())
		{
			C->ForceHunt();
		}
	}), 9.f, false);
}
