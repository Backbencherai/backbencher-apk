#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerState.h"
#include "Core/HollowTypes.h"
#include "HollowPlayerState.generated.h"

UCLASS()
class HOLLOW_API AHollowPlayerState : public APlayerState
{
	GENERATED_BODY()

public:
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Owner-only: nobody else knows who the imposter is until the round ends. */
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") EHollowRole HollowRole = EHollowRole::Survivor;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") EHollowStatus HollowStatus = EHollowStatus::Alive;
	/** Server time when the imposter ability is ready again (owner-only). */
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") float AbilityReadyTime = 0.f;
};
