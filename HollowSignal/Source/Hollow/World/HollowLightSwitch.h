#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/HollowInteractable.h"
#include "HollowLightSwitch.generated.h"

class AHollowFlickerLight;

UCLASS()
class HOLLOW_API AHollowLightSwitch : public AActor, public IHollowInteractable
{
	GENERATED_BODY()

public:
	AHollowLightSwitch();
	virtual void BeginPlay() override;

	virtual FText GetPrompt_Implementation(AHollowCharacter* By) const override;
	virtual bool CanInteract_Implementation(AHollowCharacter* By) const override { return true; }
	virtual void Interact_Implementation(AHollowCharacter* By) override;

	UPROPERTY(VisibleAnywhere, Category = "Switch") TObjectPtr<UStaticMeshComponent> Plate;
	UPROPERTY(EditAnywhere, Category = "Switch") TArray<TObjectPtr<AHollowFlickerLight>> Lights;

protected:
	UFUNCTION(NetMulticast, Unreliable) void Multicast_Click();
};
