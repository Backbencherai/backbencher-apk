#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/HollowTypes.h"
#include "HollowDirector.generated.h"

class AHollowEntityController;

/**
 * Server-side pacing brain (the "AI Director"). Reads every survivor's reported stress and
 * runs a sawtooth tension curve:
 *
 *   BUILD-UP  ambient dread: distant knocks, creaks, whispers, flickers; the stalker shadows you.
 *   PEAK      hunting is permitted. Eye contact, loud voices and noise can trigger a chase.
 *   RELAX     after a hunt or a big scare: the stalker withdraws, scares are vetoed. Breathe.
 *
 * Restoring power flips the slice into its escape finale (a guaranteed hunt).
 */
UCLASS()
class HOLLOW_API AHollowDirector : public AActor
{
	GENERATED_BODY()

public:
	AHollowDirector();

	virtual void Tick(float DeltaSeconds) override;

	static AHollowDirector* Get(const UObject* WorldContext);

	void BeginRound();
	float GetTension() const { return Tension; }
	EHollowPacing GetPacing() const { return Pacing; }
	bool CanHunt() const;
	bool AllowsScare() const { return Pacing == EHollowPacing::BuildUp; }

	void OnHuntStarted();
	void OnHuntEnded();
	void OnEntitySighted();
	void OnScareFired();
	void OnPowerRestored();
	void NotifyNoise(float Score);
	void LureEntity(const FVector& Location);
	void AddSpike(float Amount) { Spike = FMath::Clamp(Spike + Amount, 0.f, 1.f); }

	UPROPERTY(EditAnywhere, Category = "Director") float PeakThreshold = 0.5f;
	UPROPERTY(EditAnywhere, Category = "Director") float MinTimeBetweenHunts = 55.f;
	UPROPERTY(EditAnywhere, Category = "Director") float PeakDuration = 35.f;
	UPROPERTY(EditAnywhere, Category = "Director") FVector2D RelaxDuration = FVector2D(20.f, 32.f);
	UPROPERTY(EditAnywhere, Category = "Director") FVector2D AmbientInterval = FVector2D(18.f, 38.f);

private:
	void SetPacing(EHollowPacing NewPacing);
	void AmbientEvent();
	AHollowEntityController* GetEntityController() const;

	EHollowPacing Pacing = EHollowPacing::BuildUp;
	float Tension = 0.f;
	float Spike = 0.f;
	float PhaseTime = 0.f;
	float PhaseLength = 0.f;
	float AmbientTimer = 20.f;
	float LastHuntEnd = -1000.f;
	bool bHunting = false;
	bool bFinale = false;
	bool bActive = false;
};
