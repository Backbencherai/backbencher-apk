#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "HollowInteractionComponent.generated.h"

/** Local trace-based focus for interactables. Actual use is a server RPC on the character. */
UCLASS(ClassGroup = (Hollow), meta = (BlueprintSpawnableComponent))
class HOLLOW_API UHollowInteractionComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UHollowInteractionComponent();

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	void TryInteract();

	AActor* GetFocused() const { return Focused.Get(); }
	const FText& GetPrompt() const { return Prompt; }

	UPROPERTY(EditAnywhere, Category = "Interaction")
	float Reach = 230.f;

private:
	TWeakObjectPtr<AActor> Focused;
	FText Prompt;
};
