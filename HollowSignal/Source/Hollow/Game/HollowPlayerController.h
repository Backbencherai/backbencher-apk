#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "HollowPlayerController.generated.h"

UCLASS()
class HOLLOW_API AHollowPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	virtual void BeginPlay() override;
	virtual void SetupInputComponent() override;

	/** Console: Host  -> listen server on this machine. */
	UFUNCTION(Exec) void Host();
	/** Console: Join 192.168.1.20 */
	UFUNCTION(Exec) void Join(const FString& Address);
	/** Console / F5 (host only): deal roles and begin the round. */
	UFUNCTION(Exec) void StartRound();

	UFUNCTION(Server, Reliable) void Server_StartRound();

private:
	void EnableVoice();
};
