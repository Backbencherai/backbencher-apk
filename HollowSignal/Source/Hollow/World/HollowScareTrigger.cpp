#include "World/HollowScareTrigger.h"
#include "World/HollowDoor.h"
#include "World/HollowFlickerLight.h"
#include "World/HollowSilhouette.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "Game/HollowDirector.h"
#include "Game/HollowGameState.h"
#include "Audio/HollowAudio.h"
#include "Components/BoxComponent.h"
#include "EngineUtils.h"
#include "TimerManager.h"

AHollowScareTrigger::AHollowScareTrigger()
{
	bReplicates = true;
	bAlwaysRelevant = true;
	Volume = CreateDefaultSubobject<UBoxComponent>(TEXT("Volume"));
	RootComponent = Volume;
	Volume->SetCollisionProfileName(TEXT("Trigger"));
	Volume->SetBoxExtent(FVector(150.f, 150.f, 120.f));
	Volume->SetCanEverAffectNavigation(false);
}

void AHollowScareTrigger::BeginPlay()
{
	Super::BeginPlay();
	if (HasAuthority())
	{
		Volume->OnComponentBeginOverlap.AddDynamic(this, &AHollowScareTrigger::OnOverlap);
	}
}

void AHollowScareTrigger::OnOverlap(UPrimitiveComponent* OverlappedComp, AActor* Other, UPrimitiveComponent* OtherComp, int32 BodyIndex, bool bFromSweep, const FHitResult& Sweep)
{
	AHollowCharacter* C = Cast<AHollowCharacter>(Other);
	if (!C || !C->IsAlive() || C->GetRole() != EHollowRole::Survivor)
	{
		return;
	}
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	if (!GS || GS->RoundPhase != EHollowRoundPhase::Playing)
	{
		return;
	}
	if ((bOnce && bFired) || GetWorld()->GetTimeSeconds() - LastFireTime < Cooldown)
	{
		return;
	}
	if (bRespectDirector)
	{
		if (AHollowDirector* Dir = AHollowDirector::Get(this))
		{
			const float T = Dir->GetTension();
			if (T < MinTension || T > MaxTension || !Dir->AllowsScare())
			{
				return;	// not now - the trigger stays armed for later
			}
		}
	}
	Fire(C);
}

void AHollowScareTrigger::Fire(AHollowCharacter* Victim)
{
	bFired = true;
	LastFireTime = GetWorld()->GetTimeSeconds();

	TArray<FHollowScareEvent> All = InlineEvents;
	if (Data)
	{
		All.Append(Data->Events);
	}
	TWeakObjectPtr<AHollowCharacter> WeakVictim(Victim);
	for (const FHollowScareEvent& E : All)
	{
		if (E.Delay <= 0.f)
		{
			Execute(E, WeakVictim);
		}
		else
		{
			FTimerHandle H;
			GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this, E, WeakVictim]() { Execute(E, WeakVictim); }), E.Delay, false);
		}
	}
	if (AHollowDirector* Dir = AHollowDirector::Get(this))
	{
		Dir->OnScareFired();
	}
}

void AHollowScareTrigger::Execute(const FHollowScareEvent& E, TWeakObjectPtr<AHollowCharacter> Victim)
{
	UWorld* World = GetWorld();
	const FVector Loc = GetActorLocation() + E.Offset;

	switch (E.Type)
	{
	case EHollowScareType::Stinger2D:
		if (Victim.IsValid())
		{
			Victim->Client_PlaySynth2D(E.Synth, E.Volume);
			Victim->Client_AddStress(0.25f * E.Volume);
		}
		break;

	case EHollowScareType::SoundAt:
		Multicast_Sound(E.Synth, Loc, E.Volume, E.Pitch, E.SoundOverride);
		break;

	case EHollowScareType::LightsFlicker:
	case EHollowScareType::Blackout:
		for (TActorIterator<AHollowFlickerLight> It(World); It; ++It)
		{
			if (FVector::Dist(It->GetActorLocation(), Loc) <= E.Radius)
			{
				if (E.Type == EHollowScareType::Blackout) { It->TriggerBlackout(E.Duration); }
				else { It->TriggerFlicker(E.Duration); }
			}
		}
		break;

	case EHollowScareType::Silhouette:
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		FRotator Facing = FRotator::ZeroRotator;
		if (Victim.IsValid())
		{
			Facing = (Victim->GetActorLocation() - Loc).Rotation();
			Facing.Pitch = 0.f;
		}
		if (AHollowSilhouette* S = World->SpawnActor<AHollowSilhouette>(AHollowSilhouette::StaticClass(), Loc + FVector(0, 0, 100.f), Facing, P))
		{
			S->Lifetime = E.Duration;
		}
		break;
	}

	case EHollowScareType::GeometryShift:
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (It->ActorHasTag(E.TargetTag) && !UHollowStatics::IsVisibleToAnySurvivor(World, It->GetActorLocation(), 0.2f, *It, 5000.f))
			{
				It->AddActorWorldOffset(E.ShiftOffset);
				It->AddActorWorldRotation(E.ShiftRotation);
			}
		}
		break;

	case EHollowScareType::DoorSlam:
		for (TActorIterator<AHollowDoor> It(World); It; ++It)
		{
			if (FVector::Dist(It->GetActorLocation(), Loc) <= E.Radius)
			{
				It->Slam();
			}
		}
		break;

	case EHollowScareType::LureEntity:
		if (AHollowDirector* Dir = AHollowDirector::Get(this))
		{
			Dir->LureEntity(Loc);
		}
		break;
	}
}

void AHollowScareTrigger::Multicast_Sound_Implementation(EHollowSynth Synth, FVector Location, float InVolume, float Pitch, USoundBase* Override)
{
	UHollowAudio::PlaySynthAt(this, Synth, Location, InVolume, Pitch, Override);
}
