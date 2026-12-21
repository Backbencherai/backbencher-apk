#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/HollowInteractable.h"
#include "Core/HollowTypes.h"
#include "HollowDoor.generated.h"

/**
 * Hinged door driven by a damped spring (a little overshoot and settle, like a real slab
 * of wood), replicated by target angle. Opens away from the user. The stalker can force it.
 */
UCLASS()
class HOLLOW_API AHollowDoor : public AActor, public IHollowInteractable
{
	GENERATED_BODY()

public:
	AHollowDoor();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	virtual FText GetPrompt_Implementation(AHollowCharacter* By) const override;
	virtual bool CanInteract_Implementation(AHollowCharacter* By) const override;
	virtual void Interact_Implementation(AHollowCharacter* By) override;

	/** Server: the entity shoulders the door open. */
	void EntityForceOpen(const FVector& FromLocation);
	/** Server: slam shut (scare event). */
	void Slam();

	bool IsOpen() const { return FMath::Abs(TargetYaw) > 1.f; }

	UPROPERTY(VisibleAnywhere, Category = "Door") TObjectPtr<USceneComponent> Hinge;
	UPROPERTY(VisibleAnywhere, Category = "Door") TObjectPtr<UStaticMeshComponent> Leaf;
	UPROPERTY(VisibleAnywhere, Category = "Door") TObjectPtr<UStaticMeshComponent> Handle;

	UPROPERTY(EditAnywhere, Replicated, Category = "Door") bool bLocked = false;
	UPROPERTY(EditAnywhere, Replicated, Category = "Door") FName KeyId;
	UPROPERTY(EditAnywhere, Category = "Door") float OpenAngle = 100.f;
	UPROPERTY(EditAnywhere, Category = "Door") float Width = 110.f;
	UPROPERTY(EditAnywhere, Category = "Door") float Height = 215.f;

protected:
	UFUNCTION(NetMulticast, Unreliable) void Multicast_DoorSound(EHollowSynth Synth, float Volume, float Pitch);

	void OpenAwayFrom(const FVector& FromLocation);

	UPROPERTY(Replicated) float TargetYaw = 0.f;
	float CurrentYaw = 0.f;
	float YawVelocity = 0.f;
	float Stiffness = 55.f;
};
