#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "Core/HollowTypes.h"
#include "HollowEntity.generated.h"

class UAudioComponent;
class UPointLightComponent;
class UNavigationInvokerComponent;

/**
 * The stalker. Too tall, too thin, arms too long. Built from primitives so the slice runs
 * with zero assets; swap the visual components for a skeletal mesh + AnimBP when art lands.
 */
UCLASS()
class HOLLOW_API AHollowEntity : public ACharacter
{
	GENERATED_BODY()

public:
	AHollowEntity();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Server. */
	void SetEntityState(EHollowEntityState NewState);
	EHollowEntityState GetEntityState() const { return EntityState; }

	UPROPERTY(VisibleAnywhere, Category = "Entity") TObjectPtr<UStaticMeshComponent> Torso;
	UPROPERTY(VisibleAnywhere, Category = "Entity") TObjectPtr<UStaticMeshComponent> Head;
	UPROPERTY(VisibleAnywhere, Category = "Entity") TObjectPtr<UStaticMeshComponent> ArmL;
	UPROPERTY(VisibleAnywhere, Category = "Entity") TObjectPtr<UStaticMeshComponent> ArmR;
	UPROPERTY(VisibleAnywhere, Category = "Entity") TObjectPtr<UPointLightComponent> EyeGlint;
	UPROPERTY(VisibleAnywhere, Category = "Entity") TObjectPtr<UNavigationInvokerComponent> NavInvoker;

	UPROPERTY(EditAnywhere, Category = "Entity|Speed") float StalkSpeed = 165.f;
	UPROPERTY(EditAnywhere, Category = "Entity|Speed") float InvestigateSpeed = 255.f;
	/** Slightly faster than a sprint: you survive a hunt by breaking line of sight, not by outrunning it. */
	UPROPERTY(EditAnywhere, Category = "Entity|Speed") float HuntSpeed = 400.f;
	UPROPERTY(EditAnywhere, Category = "Entity|Speed") float RetreatSpeed = 520.f;

protected:
	UFUNCTION() void OnRep_EntityState();
	void ApplyState();

	UPROPERTY(ReplicatedUsing = OnRep_EntityState) EHollowEntityState EntityState = EHollowEntityState::Dormant;

	UPROPERTY(Transient) TObjectPtr<UAudioComponent> StaticLoop;
	float StepAccum = 0.f;
};
