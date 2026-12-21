#include "AI/HollowEntityController.h"
#include "AI/HollowEntity.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowFlashlightComponent.h"
#include "Core/HollowStatics.h"
#include "Game/HollowDirector.h"
#include "Game/HollowGameMode.h"
#include "Game/HollowGameState.h"
#include "World/HollowDoor.h"
#include "EngineUtils.h"
#include "NavigationSystem.h"
#include "Navigation/PathFollowingComponent.h"
#include "Perception/AIPerceptionComponent.h"
#include "Perception/AISenseConfig_Hearing.h"
#include "Perception/AISenseConfig_Sight.h"
#include "Perception/AISense_Hearing.h"
#include "Perception/AISense_Sight.h"

AHollowEntityController::AHollowEntityController()
{
	PrimaryActorTick.bCanEverTick = true;

	SetPerceptionComponent(*CreateDefaultSubobject<UAIPerceptionComponent>(TEXT("Perception")));

	SightConfig = CreateDefaultSubobject<UAISenseConfig_Sight>(TEXT("Sight"));
	SightConfig->SightRadius = 1900.f;
	SightConfig->LoseSightRadius = 2300.f;
	SightConfig->PeripheralVisionAngleDegrees = 55.f;
	SightConfig->SetMaxAge(4.f);
	SightConfig->DetectionByAffiliation.bDetectEnemies = true;
	SightConfig->DetectionByAffiliation.bDetectNeutrals = true;
	SightConfig->DetectionByAffiliation.bDetectFriendlies = true;

	HearingConfig = CreateDefaultSubobject<UAISenseConfig_Hearing>(TEXT("Hearing"));
	HearingConfig->HearingRange = 3200.f;
	HearingConfig->SetMaxAge(6.f);
	HearingConfig->DetectionByAffiliation.bDetectEnemies = true;
	HearingConfig->DetectionByAffiliation.bDetectNeutrals = true;
	HearingConfig->DetectionByAffiliation.bDetectFriendlies = true;

	GetPerceptionComponent()->ConfigureSense(*SightConfig);
	GetPerceptionComponent()->ConfigureSense(*HearingConfig);
	GetPerceptionComponent()->SetDominantSense(SightConfig->GetSenseImplementation());
}

void AHollowEntityController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	GetPerceptionComponent()->OnTargetPerceptionUpdated.AddUniqueDynamic(this, &AHollowEntityController::OnPerception);
	SetState(EHollowEntityState::Dormant);
}

AHollowEntity* AHollowEntityController::GetEntity() const
{
	return Cast<AHollowEntity>(GetPawn());
}

void AHollowEntityController::SetState(EHollowEntityState NewState)
{
	const EHollowEntityState Old = State;
	State = NewState;
	StateTime = 0.f;
	RepathTimer = 0.f;
	LingerTime = 0.f;
	ObservedTime = 0.f;
	bHasGoal = false;
	StopMovement();
	ClearFocus(EAIFocusPriority::Gameplay);
	if (AHollowEntity* E = GetEntity())
	{
		E->SetEntityState(NewState);
	}
	if (AHollowDirector* Dir = AHollowDirector::Get(this))
	{
		if (NewState == EHollowEntityState::Hunt && Old != EHollowEntityState::Hunt) { Dir->OnHuntStarted(); }
		if (Old == EHollowEntityState::Hunt && NewState != EHollowEntityState::Hunt) { Dir->OnHuntEnded(); }
	}
}

// ---------------------------------------------------------------------------
// Perception
// ---------------------------------------------------------------------------

void AHollowEntityController::OnPerception(AActor* Actor, FAIStimulus Stimulus)
{
	if (State == EHollowEntityState::Dormant)
	{
		return;
	}
	AHollowCharacter* C = Cast<AHollowCharacter>(Actor);
	// It does not hunt its own voice, and it does not hunt the lost.
	if (C && (C->GetRole() == EHollowRole::Imposter || !C->IsAlive()))
	{
		return;
	}

	if (Stimulus.Type == UAISense::GetSenseID<UAISense_Hearing>())
	{
		HeardNoise(Stimulus.StimulusLocation, Stimulus.Strength, Stimulus.Tag, C);
	}
	else if (Stimulus.Type == UAISense::GetSenseID<UAISense_Sight>() && C)
	{
		if (Stimulus.WasSuccessfullySensed())
		{
			LastKnown = C->GetActorLocation();
			if (State == EHollowEntityState::Hunt && Target == C)
			{
				LostSightTime = 0.f;
			}
			else if (State != EHollowEntityState::Hunt && State != EHollowEntityState::Retreat)
			{
				AHollowDirector* Dir = AHollowDirector::Get(this);
				if (Dir && Dir->CanHunt())
				{
					StartHunt(C);
				}
			}
		}
		else if (Target == C)
		{
			LastKnown = Stimulus.StimulusLocation;
		}
	}
}

void AHollowEntityController::HeardNoise(const FVector& Location, float Strength, FName Tag, AHollowCharacter* Source)
{
	APawn* P = GetPawn();
	if (!P || State == EHollowEntityState::Retreat)
	{
		return;
	}
	const float Dist = FVector::Dist(P->GetActorLocation(), Location);
	// Human voices carry further in its world than anything else.
	const float VoiceWeight = Tag == FName(TEXT("Voice")) ? 1.5f : 1.f;
	const float Score = Strength * VoiceWeight * (1.f - FMath::Clamp(Dist / 3200.f, 0.f, 1.f));

	if (AHollowDirector* Dir = AHollowDirector::Get(this))
	{
		Dir->NotifyNoise(Score);
	}

	if (State == EHollowEntityState::Hunt)
	{
		if (Source && Source == Target.Get())
		{
			LastKnown = Location;
		}
		return;
	}

	AHollowDirector* Dir = AHollowDirector::Get(this);
	if (Source && Score > 0.55f && Dist < 1100.f && Dir && Dir->CanHunt())
	{
		StartHunt(Source);
	}
	else if (Score > 0.12f)
	{
		LastKnown = Location;
		SetState(EHollowEntityState::Investigate);
		Goal = Location;
		MoveToPoint(Goal, 120.f);
	}
}

void AHollowEntityController::StartHunt(AHollowCharacter* Victim)
{
	if (!Victim)
	{
		return;
	}
	Target = Victim;
	LastKnown = Victim->GetActorLocation();
	LostSightTime = 0.f;
	SetState(EHollowEntityState::Hunt);
	Victim->Client_AddStress(0.5f);
}

void AHollowEntityController::LureTo(const FVector& Location)
{
	if (State == EHollowEntityState::Hunt || State == EHollowEntityState::Dormant)
	{
		return;
	}
	LastKnown = Location;
	SetState(EHollowEntityState::Investigate);
	Goal = Location;
	MoveToPoint(Goal, 120.f);
}

void AHollowEntityController::ForceHunt()
{
	if (AHollowCharacter* C = PickStalkTarget())
	{
		StartHunt(C);
	}
}

// ---------------------------------------------------------------------------
// Tick / states
// ---------------------------------------------------------------------------

void AHollowEntityController::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!GetPawn())
	{
		return;
	}
	StateTime += DeltaSeconds;

	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	const bool bPlaying = GS && GS->RoundPhase == EHollowRoundPhase::Playing;
	const bool bGrace = GS && UHollowStatics::ServerTime(this) < GS->RoundStartTime + 25.f;
	if (!bPlaying || bGrace)
	{
		if (State != EHollowEntityState::Dormant)
		{
			SetState(EHollowEntityState::Dormant);
		}
		return;
	}
	if (State == EHollowEntityState::Dormant)
	{
		SetState(EHollowEntityState::Stalk);
	}

	HandleDoors(DeltaSeconds);
	HandleStuck(DeltaSeconds);

	switch (State)
	{
	case EHollowEntityState::Dormant:     TickDormant(DeltaSeconds); break;
	case EHollowEntityState::Stalk:       TickStalk(DeltaSeconds); break;
	case EHollowEntityState::Investigate: TickInvestigate(DeltaSeconds); break;
	case EHollowEntityState::Hunt:        TickHunt(DeltaSeconds); break;
	case EHollowEntityState::Retreat:     TickRetreat(DeltaSeconds); break;
	}

	// Pathfinding fallback: if the navmesh is missing, steer straight (still blocked by walls/doors).
	if (bSteerDirect && bHasGoal && !ReachedGoal(80.f))
	{
		GetPawn()->AddMovementInput((Goal - GetPawn()->GetActorLocation()).GetSafeNormal2D());
	}
}

void AHollowEntityController::TickDormant(float Dt)
{
}

void AHollowEntityController::TickStalk(float Dt)
{
	APawn* P = GetPawn();
	TargetPickTimer -= Dt;
	if (!Target.IsValid() || !Target->IsAlive() || TargetPickTimer <= 0.f)
	{
		Target = PickStalkTarget();
		TargetPickTimer = 12.f;
	}
	if (!Target.IsValid())
	{
		return;
	}

	// Being looked at is intolerable to it: withdraw (and the viewer's heart jumps).
	if (AHollowCharacter* Observer = FindObserver())
	{
		ObservedTime += Dt;
		if (ObservedTime > 0.45f)
		{
			Observer->Client_AddStress(0.35f);
			if (AHollowDirector* Dir = AHollowDirector::Get(this))
			{
				Dir->OnEntitySighted();
				if (Dir->CanHunt() && FVector::Dist(Observer->GetActorLocation(), P->GetActorLocation()) < 900.f)
				{
					StartHunt(Observer);	// at the peak, eye contact is a mistake
					return;
				}
			}
			SetState(EHollowEntityState::Retreat);
			return;
		}
	}
	else
	{
		ObservedTime = FMath::Max(0.f, ObservedTime - Dt);
	}

	const AHollowDirector* Dir = AHollowDirector::Get(this);
	const bool bRelax = Dir && Dir->GetPacing() == EHollowPacing::Relax;
	const float MinR = bRelax ? 1500.f : 650.f;
	const float MaxR = bRelax ? 2600.f : 1500.f;

	RepathTimer -= Dt;
	if (!bHasGoal || RepathTimer <= 0.f || (ReachedGoal(90.f) && (LingerTime += Dt) > FMath::FRandRange(2.f, 5.f)))
	{
		FVector Point;
		if (FindHiddenPoint(Target->GetActorLocation(), Target->GetViewDirection(), MinR, MaxR, bRelax, Point))
		{
			MoveToPoint(Point, 60.f);
			LingerTime = 0.f;
		}
		RepathTimer = FMath::FRandRange(7.f, 11.f);
	}
	else if (ReachedGoal(90.f))
	{
		SetFocus(Target.Get());	// standing still in the dark, facing you
	}
}

void AHollowEntityController::TickInvestigate(float Dt)
{
	if (ReachedGoal(140.f))
	{
		LingerTime += Dt;
		// Listen: slow look around.
		const FRotator R = GetPawn()->GetActorRotation();
		GetPawn()->SetActorRotation(FRotator(0.f, R.Yaw + 50.f * Dt * FMath::Sin(StateTime * 0.8f), 0.f));
		if (LingerTime > 3.5f)
		{
			SetState(EHollowEntityState::Stalk);
		}
	}
	else if (StateTime > 16.f)
	{
		SetState(EHollowEntityState::Stalk);
	}
}

void AHollowEntityController::TickHunt(float Dt)
{
	APawn* P = GetPawn();
	AHollowCharacter* C = Target.Get();
	if (!C || !C->IsAlive())
	{
		SetState(EHollowEntityState::Retreat);
		return;
	}

	const bool bSees = HasLineOfSight(C);
	if (bSees)
	{
		LostSightTime = 0.f;
		LastKnown = C->GetActorLocation();
	}
	else
	{
		LostSightTime += Dt;
	}

	const float Dist = FVector::Dist(P->GetActorLocation(), C->GetActorLocation());
	if (bSees && Dist < 140.f)
	{
		if (AHollowGameMode* GM = GetWorld()->GetAuthGameMode<AHollowGameMode>())
		{
			GM->PlayerCaught(C);
		}
		SetState(EHollowEntityState::Retreat);
		return;
	}

	RepathTimer -= Dt;
	if (RepathTimer <= 0.f)
	{
		RepathTimer = 0.4f;
		MoveToPoint(bSees ? C->GetActorLocation() : LastKnown, 40.f);
	}

	if (LostSightTime > 5.f)
	{
		const FVector Last = LastKnown;
		SetState(EHollowEntityState::Investigate);
		Goal = Last;
		MoveToPoint(Goal, 120.f);
	}
	else if (StateTime > 24.f)
	{
		SetState(EHollowEntityState::Retreat);
	}
}

void AHollowEntityController::TickRetreat(float Dt)
{
	if (!bHasGoal)
	{
		const AHollowCharacter* C = Target.IsValid() ? Target.Get() : PickStalkTarget();
		const FVector Around = C ? C->GetActorLocation() : GetPawn()->GetActorLocation();
		const FVector Fwd = C ? C->GetViewDirection() : FVector::ForwardVector;
		FVector Point;
		if (FindHiddenPoint(Around, Fwd, 1600.f, 3200.f, true, Point))
		{
			MoveToPoint(Point, 100.f);
		}
		else
		{
			bHasGoal = true;	// nowhere to go: just wait it out
			Goal = GetPawn()->GetActorLocation();
		}
	}
	if (ReachedGoal(150.f) || StateTime > 9.f)
	{
		SetState(EHollowEntityState::Stalk);
	}
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

void AHollowEntityController::MoveToPoint(const FVector& Point, float Acceptance)
{
	Goal = Point;
	bHasGoal = true;
	const EPathFollowingRequestResult::Type Result = MoveToLocation(Point, Acceptance, true, true, true, false, {}, true);
	bSteerDirect = Result == EPathFollowingRequestResult::Failed;
}

bool AHollowEntityController::ReachedGoal(float Acceptance) const
{
	return bHasGoal && GetPawn() && FVector::Dist2D(GetPawn()->GetActorLocation(), Goal) <= Acceptance;
}

bool AHollowEntityController::FindHiddenPoint(const FVector& Around, const FVector& AroundForward, float MinR, float MaxR, bool bPreferFar, FVector& Out) const
{
	const UNavigationSystemV1* Nav = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	const APawn* P = GetPawn();
	float BestScore = -UE_BIG_NUMBER;
	bool bFound = false;

	for (int32 i = 0; i < 24; ++i)
	{
		FVector Candidate;
		FNavLocation NavLoc;
		if (Nav && Nav->GetRandomReachablePointInRadius(Around, MaxR, NavLoc))
		{
			Candidate = NavLoc.Location;
		}
		else
		{
			// No navmesh: sample a ring point the pawn can walk to in a straight line.
			const FVector Dir = FVector(FMath::FRandRange(-1.f, 1.f), FMath::FRandRange(-1.f, 1.f), 0.f).GetSafeNormal();
			Candidate = Around + Dir * FMath::FRandRange(MinR, MaxR);
			Candidate.Z = P->GetActorLocation().Z;
			FHitResult Hit;
			FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowHidden), false, P);
			if (GetWorld()->SweepSingleByChannel(Hit, P->GetActorLocation(), Candidate, FQuat::Identity, ECC_Pawn, FCollisionShape::MakeSphere(30.f), Params))
			{
				continue;
			}
		}

		const float D = FVector::Dist2D(Candidate, Around);
		if (D < MinR)
		{
			continue;
		}
		// The core rule: never stand where a survivor can see.
		if (UHollowStatics::IsVisibleToAnySurvivor(GetWorld(), Candidate + FVector(0, 0, 80.f), 0.35f, P))
		{
			continue;
		}
		float Score = bPreferFar ? D : -FMath::Abs(D - (MinR + MaxR) * 0.5f);
		// Prefer being behind them.
		if (!bPreferFar && FVector::DotProduct(AroundForward.GetSafeNormal2D(), (Candidate - Around).GetSafeNormal2D()) < -0.3f)
		{
			Score += 350.f;
		}
		Score += FMath::FRandRange(0.f, 120.f);	// keep it unpredictable
		if (Score > BestScore)
		{
			BestScore = Score;
			Out = Candidate;
			bFound = true;
		}
	}
	return bFound;
}

AHollowCharacter* AHollowEntityController::PickStalkTarget() const
{
	// Prefer the most isolated living survivor; ties broken by stress (fear feeds it).
	AHollowCharacter* Best = nullptr;
	float BestScore = -UE_BIG_NUMBER;
	for (TActorIterator<AHollowCharacter> It(GetWorld()); It; ++It)
	{
		AHollowCharacter* C = *It;
		if (!C->IsAlive() || C->GetRole() == EHollowRole::Imposter)
		{
			continue;
		}
		float Nearest = 5000.f;
		for (TActorIterator<AHollowCharacter> Jt(GetWorld()); Jt; ++Jt)
		{
			if (*Jt != C && Jt->IsAlive())
			{
				Nearest = FMath::Min(Nearest, FVector::Dist(C->GetActorLocation(), Jt->GetActorLocation()));
			}
		}
		const float Score = Nearest + C->ReportedStress * 800.f;
		if (Score > BestScore)
		{
			BestScore = Score;
			Best = C;
		}
	}
	return Best;
}

bool AHollowEntityController::HasLineOfSight(const AHollowCharacter* C) const
{
	const APawn* P = GetPawn();
	if (!P || !C)
	{
		return false;
	}
	FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowEntityLOS), false, P);
	Params.AddIgnoredActor(C);
	FHitResult Hit;
	return !GetWorld()->LineTraceSingleByChannel(Hit, P->GetActorLocation() + FVector(0, 0, 90.f), C->GetEyeLocation(), ECC_Visibility, Params);
}

AHollowCharacter* AHollowEntityController::FindObserver() const
{
	const APawn* P = GetPawn();
	const FVector HeadLoc = P->GetActorLocation() + FVector(0, 0, 80.f);
	for (TActorIterator<AHollowCharacter> It(GetWorld()); It; ++It)
	{
		AHollowCharacter* C = *It;
		if (!C->IsAlive() || C->GetRole() == EHollowRole::Imposter)
		{
			continue;
		}
		const FVector ToHead = HeadLoc - C->GetEyeLocation();
		const float Dist = ToHead.Size();
		const float Dot = FVector::DotProduct(C->GetViewDirection(), ToHead / FMath::Max(Dist, 1.f));
		// You can only "see" it if it's lit by your torch or right in front of you.
		const bool bCanPerceive = (C->Flashlight->IsOn() && Dot > 0.93f && Dist < 2200.f) || (Dot > 0.8f && Dist < 650.f);
		if (bCanPerceive && HasLineOfSight(C))
		{
			return C;
		}
	}
	return nullptr;
}

void AHollowEntityController::HandleDoors(float Dt)
{
	APawn* P = GetPawn();
	for (TActorIterator<AHollowDoor> It(GetWorld()); It; ++It)
	{
		AHollowDoor* D = *It;
		const FVector DoorMid = D->GetActorLocation() + D->GetActorForwardVector() * D->Width * 0.5f;
		if (D->IsOpen() || FVector::Dist2D(DoorMid, P->GetActorLocation()) > 170.f)
		{
			DoorWait.Remove(D);
			continue;
		}
		float& W = DoorWait.FindOrAdd(D);
		W += Dt;
		// A beat of silence behind the door... then it gives.
		if (W > (State == EHollowEntityState::Hunt ? 0.8f : 1.6f))
		{
			D->EntityForceOpen(P->GetActorLocation());
			DoorWait.Remove(D);
		}
	}
}

void AHollowEntityController::HandleStuck(float Dt)
{
	APawn* P = GetPawn();
	if (bHasGoal && !ReachedGoal(150.f) && P->GetVelocity().Size2D() < 15.f && State != EHollowEntityState::Dormant)
	{
		StuckTime += Dt;
		if (StuckTime > 2.5f)
		{
			StuckTime = 0.f;
			bHasGoal = false;	// pick a fresh goal next tick
			RepathTimer = 0.f;
			if (State == EHollowEntityState::Investigate)
			{
				SetState(EHollowEntityState::Stalk);
			}
		}
	}
	else
	{
		StuckTime = 0.f;
	}
}
