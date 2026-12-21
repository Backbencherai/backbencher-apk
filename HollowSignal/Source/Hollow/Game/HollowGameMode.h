#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameMode.h"
#include "HollowGameMode.generated.h"

class AHollowCharacter;
class AHollowDirector;
class AHollowLevelBuilder;

/**
 * Round flow:  LOBBY (talk, wander, entity dormant) -> host presses F5 / "StartRound"
 *   -> roles dealt (1 secret imposter at 3+ players) -> PLAYING -> ENDED -> auto restart.
 * Survivors win if anyone escapes; the imposter wins if nobody does.
 * Solo / standalone starts automatically.
 */
UCLASS()
class HOLLOW_API AHollowGameMode : public AGameMode
{
	GENERATED_BODY()

public:
	AHollowGameMode();

	virtual void StartPlay() override;
	virtual void PostLogin(APlayerController* NewPlayer) override;
	virtual bool PlayerCanRestart_Implementation(APlayerController* Player) override;

	void StartRound();
	void PlayerCaught(AHollowCharacter* Victim);
	void PlayerEscaped(AHollowCharacter* Survivor);
	void HandleImposterAbility(AHollowCharacter* Imposter, const FVector& AimPoint);

	UPROPERTY(Transient) TObjectPtr<AHollowDirector> Director;
	UPROPERTY(Transient) TObjectPtr<AHollowLevelBuilder> Builder;

	UPROPERTY(EditAnywhere, Category = "Hollow") int32 MinPlayersForImposter = 3;
	UPROPERTY(EditAnywhere, Category = "Hollow") float SabotageDuration = 25.f;
	UPROPERTY(EditAnywhere, Category = "Hollow") float SabotageCooldown = 70.f;
	UPROPERTY(EditAnywhere, Category = "Hollow") float LureCooldown = 40.f;

private:
	void CheckRoundEnd();
	void EndRound(bool bSurvivorsWin);
	FTimerHandle AutoStartHandle;
};
