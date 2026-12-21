#pragma once

#include "CoreMinimal.h"
#include "AIController.h"
#include "Perception/AIPerceptionTypes.h"
#include "Core/HollowTypes.h"
#include "HollowEntityController.generated.h"

class UAISenseConfig_Sight;
class UAISenseConfig_Hearing;
class AHollowCharacter;
class AHollowEntity;
class AHollowDoor;

/**
 * Adaptive stalker brain (C++ state machine, EQS-style point scoring).
 *
 *  STALK       Keep near the Director's chosen target, always on navmesh points nobody can see.
 *              If a survivor looks straight at it, it withdraws: it is felt more than seen.
 *  INVESTIGATE Walk to the last loud noise (voice, footsteps, doors, fuse box) and listen.
 *  HUNT        Only when the Director allows it (tension peak) or a survivor is loud and close.
 *              Faster than a sprint; lose it by breaking line of sight and going quiet.
 *  RETREAT     After a hunt or being observed, vanish to a far hidden point.
 */
UCLASS()
class HOLLOW_API AHollowEntityController : public AAIController
{
	GENERATED_BODY()

public:
	AHollowEntityController();

	virtual void OnPossess(APawn* InPawn) override;
	virtual void Tick(float DeltaSeconds) override;

	void LureTo(const FVector& Location);
	void ForceHunt();
	EHollowEntityState GetState() const { return State; }

protected:
	UFUNCTION() void OnPerception(AActor* Actor, FAIStimulus Stimulus);

	void SetState(EHollowEntityState NewState);
	void TickDormant(float Dt);
	void TickStalk(float Dt);
	void TickInvestigate(float Dt);
	void TickHunt(float Dt);
	void TickRetreat(float Dt);

	void HeardNoise(const FVector& Location, float Strength, FName Tag, AHollowCharacter* Source);
	void StartHunt(AHollowCharacter* Victim);

	bool FindHiddenPoint(const FVector& Around, const FVector& AroundForward, float MinR, float MaxR, bool bPreferFar, FVector& Out) const;
	void MoveToPoint(const FVector& Point, float Acceptance);
	bool ReachedGoal(float Acceptance) const;
	void HandleDoors(float Dt);
	void HandleStuck(float Dt);

	AHollowCharacter* PickStalkTarget() const;
	bool HasLineOfSight(const AHollowCharacter* C) const;
	AHollowCharacter* FindObserver() const;
	AHollowEntity* GetEntity() const;

	UPROPERTY(VisibleAnywhere, Category = "AI") TObjectPtr<UAISenseConfig_Sight> SightConfig;
	UPROPERTY(VisibleAnywhere, Category = "AI") TObjectPtr<UAISenseConfig_Hearing> HearingConfig;

	EHollowEntityState State = EHollowEntityState::Dormant;
	TWeakObjectPtr<AHollowCharacter> Target;
	FVector Goal = FVector::ZeroVector;
	bool bHasGoal = false;
	bool bSteerDirect = false;
	FVector LastKnown = FVector::ZeroVector;
	float StateTime = 0.f;
	float RepathTimer = 0.f;
	float LingerTime = 0.f;
	float ObservedTime = 0.f;
	float LostSightTime = 0.f;
	float StuckTime = 0.f;
	float TargetPickTimer = 0.f;
	TMap<TWeakObjectPtr<AHollowDoor>, float> DoorWait;
};
