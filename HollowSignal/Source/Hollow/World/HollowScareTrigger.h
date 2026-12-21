#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "GameFramework/Actor.h"
#include "Core/HollowTypes.h"
#include "HollowScareTrigger.generated.h"

class UBoxComponent;
class AHollowCharacter;

/** Reusable, designer-authored scare sequence (Content Browser > Miscellaneous > Data Asset). */
UCLASS(BlueprintType)
class HOLLOW_API UHollowScareData : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Scare")
	TArray<FHollowScareEvent> Events;
};

/**
 * Data-driven scare volume. Fires a timed sequence of events when a survivor enters,
 * but only when the AI Director's tension window allows it - so scares land on the
 * build-up, never on top of a chase, and never twice in a row.
 */
UCLASS()
class HOLLOW_API AHollowScareTrigger : public AActor
{
	GENERATED_BODY()

public:
	AHollowScareTrigger();

	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, Category = "Scare") TObjectPtr<UBoxComponent> Volume;

	UPROPERTY(EditAnywhere, Category = "Scare") TObjectPtr<UHollowScareData> Data;
	UPROPERTY(EditAnywhere, Category = "Scare") TArray<FHollowScareEvent> InlineEvents;
	UPROPERTY(EditAnywhere, Category = "Scare") bool bOnce = true;
	UPROPERTY(EditAnywhere, Category = "Scare") float MinTension = 0.f;
	UPROPERTY(EditAnywhere, Category = "Scare") float MaxTension = 0.85f;
	UPROPERTY(EditAnywhere, Category = "Scare") float Cooldown = 45.f;
	/** If true, the Director's Relax phase can veto the trigger. */
	UPROPERTY(EditAnywhere, Category = "Scare") bool bRespectDirector = true;

	void Fire(AHollowCharacter* Victim);

protected:
	UFUNCTION() void OnOverlap(UPrimitiveComponent* OverlappedComp, AActor* Other, UPrimitiveComponent* OtherComp, int32 BodyIndex, bool bFromSweep, const FHitResult& Sweep);
	void Execute(const FHollowScareEvent& E, TWeakObjectPtr<AHollowCharacter> Victim);

	UFUNCTION(NetMulticast, Unreliable) void Multicast_Sound(EHollowSynth Synth, FVector Location, float InVolume, float Pitch, USoundBase* Override);

	bool bFired = false;
	float LastFireTime = -1000.f;
};
