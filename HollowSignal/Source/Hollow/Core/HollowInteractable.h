#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"
#include "HollowInteractable.generated.h"

class AHollowCharacter;

UINTERFACE(MinimalAPI, Blueprintable)
class UHollowInteractable : public UInterface
{
	GENERATED_BODY()
};

/** Anything the player can use: doors, switches, pickups, notes, the fuse box. Interact() runs on the server. */
class HOLLOW_API IHollowInteractable
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Hollow|Interaction")
	FText GetPrompt(AHollowCharacter* By) const;

	UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Hollow|Interaction")
	bool CanInteract(AHollowCharacter* By) const;

	UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Hollow|Interaction")
	void Interact(AHollowCharacter* By);
};
