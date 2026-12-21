#include "Game/HollowPlayerController.h"
#include "Game/HollowGameMode.h"
#include "TimerManager.h"

void AHollowPlayerController::BeginPlay()
{
	Super::BeginPlay();
	if (IsLocalController())
	{
		SetInputMode(FInputModeGameOnly());
		bShowMouseCursor = false;
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateUObject(this, &AHollowPlayerController::EnableVoice), 2.f, false);
	}
}

void AHollowPlayerController::EnableVoice()
{
	// Open mic (DefaultGame.ini sets bRequiresPushToTalk=false); make sure networked voice is transmitting.
	if (GetNetMode() != NM_Standalone)
	{
		ToggleSpeaking(true);
	}
}

void AHollowPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	if (InputComponent)
	{
		InputComponent->BindKey(EKeys::F5, IE_Pressed, this, &AHollowPlayerController::StartRound);
	}
}

void AHollowPlayerController::Host()
{
	ConsoleCommand(TEXT("open /Engine/Maps/Entry?listen"));
}

void AHollowPlayerController::Join(const FString& Address)
{
	ClientTravel(Address, TRAVEL_Absolute);
}

void AHollowPlayerController::StartRound()
{
	Server_StartRound();
}

void AHollowPlayerController::Server_StartRound_Implementation()
{
	// Only the host (the listen server's own controller) may start the round.
	if (!IsLocalController() && GetNetMode() != NM_Standalone)
	{
		return;
	}
	if (AHollowGameMode* GM = GetWorld()->GetAuthGameMode<AHollowGameMode>())
	{
		GM->StartRound();
	}
}
