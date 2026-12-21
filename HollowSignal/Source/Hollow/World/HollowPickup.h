#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/HollowInteractable.h"
#include "HollowPickup.generated.h"

class UPointLightComponent;

UENUM(BlueprintType)
enum class EHollowPickupType : uint8
{
	Key,
	Fuse,
	Battery,
	Note
};

UCLASS()
class HOLLOW_API AHollowPickup : public AActor, public IHollowInteractable
{
	GENERATED_BODY()

public:
	AHollowPickup();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	virtual FText GetPrompt_Implementation(AHollowCharacter* By) const override;
	virtual bool CanInteract_Implementation(AHollowCharacter* By) const override { return true; }
	virtual void Interact_Implementation(AHollowCharacter* By) override;

	UPROPERTY(VisibleAnywhere, Category = "Pickup") TObjectPtr<UStaticMeshComponent> Mesh;
	/** Faint glint so key items are findable in the dark without a HUD marker. */
	UPROPERTY(VisibleAnywhere, Category = "Pickup") TObjectPtr<UPointLightComponent> Glint;

	UPROPERTY(EditAnywhere, Replicated, Category = "Pickup") EHollowPickupType Type = EHollowPickupType::Note;
	UPROPERTY(EditAnywhere, Replicated, Category = "Pickup") FName KeyId;
	UPROPERTY(EditAnywhere, Category = "Pickup") FText NoteTitle;
	UPROPERTY(EditAnywhere, Category = "Pickup", meta = (MultiLine = true)) FText NoteBody;
};
