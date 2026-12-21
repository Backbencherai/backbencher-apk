#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/HollowInteractable.h"
#include "Core/HollowTypes.h"
#include "HollowFuseBox.generated.h"

class UPointLightComponent;

/** Main objective. Survivors insert fuses; the imposter can tear the wiring (temporary blackout). */
UCLASS()
class HOLLOW_API AHollowFuseBox : public AActor, public IHollowInteractable
{
	GENERATED_BODY()

public:
	AHollowFuseBox();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	virtual FText GetPrompt_Implementation(AHollowCharacter* By) const override;
	virtual bool CanInteract_Implementation(AHollowCharacter* By) const override;
	virtual void Interact_Implementation(AHollowCharacter* By) override;

	UPROPERTY(VisibleAnywhere, Category = "FuseBox") TObjectPtr<UStaticMeshComponent> Cabinet;
	UPROPERTY(VisibleAnywhere, Category = "FuseBox") TArray<TObjectPtr<UPointLightComponent>> Indicators;

protected:
	UFUNCTION(NetMulticast, Unreliable) void Multicast_Sound(EHollowSynth Synth, float Pitch);
};
