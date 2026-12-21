#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameState.h"
#include "Core/HollowTypes.h"
#include "HollowGameState.generated.h"

UCLASS()
class HOLLOW_API AHollowGameState : public AGameState
{
	GENERATED_BODY()

public:
	AHollowGameState();

	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	bool IsSabotaged() const;

	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") EHollowRoundPhase RoundPhase = EHollowRoundPhase::Lobby;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") int32 FusesInserted = 0;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") int32 FusesRequired = 3;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") bool bPowerOn = false;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") float SabotageUntil = 0.f;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") float RoundStartTime = 0.f;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") FString ResultText;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") FString RevealedImposter;

	UFUNCTION(NetMulticast, Unreliable)
	void Multicast_PlaySynthAt(EHollowSynth Synth, FVector_NetQuantize Location, float Volume, float Pitch);

	UFUNCTION(NetMulticast, Reliable)
	void Multicast_Announce(const FText& Message, float Duration, bool bSting);

private:
	bool bEverPowered = false;
};
