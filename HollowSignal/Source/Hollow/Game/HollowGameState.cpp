#include "Game/HollowGameState.h"
#include "Game/HollowDirector.h"
#include "Core/HollowStatics.h"
#include "UI/HollowHUD.h"
#include "Audio/HollowAudio.h"
#include "GameFramework/PlayerController.h"
#include "Net/UnrealNetwork.h"

#define LOCTEXT_NAMESPACE "Hollow"

AHollowGameState::AHollowGameState()
{
	PrimaryActorTick.bCanEverTick = true;
}

void AHollowGameState::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowGameState, RoundPhase);
	DOREPLIFETIME(AHollowGameState, FusesInserted);
	DOREPLIFETIME(AHollowGameState, FusesRequired);
	DOREPLIFETIME(AHollowGameState, bPowerOn);
	DOREPLIFETIME(AHollowGameState, SabotageUntil);
	DOREPLIFETIME(AHollowGameState, RoundStartTime);
	DOREPLIFETIME(AHollowGameState, ResultText);
	DOREPLIFETIME(AHollowGameState, RevealedImposter);
}

bool AHollowGameState::IsSabotaged() const
{
	return GetServerWorldTimeSeconds() < SabotageUntil;
}

void AHollowGameState::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority())
	{
		return;
	}
	const bool bNewPower = RoundPhase == EHollowRoundPhase::Playing && FusesInserted >= FusesRequired && !IsSabotaged();
	if (bNewPower != bPowerOn)
	{
		bPowerOn = bNewPower;
		if (bPowerOn && !bEverPowered)
		{
			bEverPowered = true;
			Multicast_Announce(LOCTEXT("PowerOn", "The generator coughs awake. Somewhere, a gate starts grinding open."), 6.f, false);
			if (AHollowDirector* Dir = AHollowDirector::Get(this))
			{
				Dir->OnPowerRestored();
			}
		}
		else if (bPowerOn)
		{
			Multicast_Announce(LOCTEXT("PowerBack", "The power stutters back."), 3.f, false);
		}
	}
}

void AHollowGameState::Multicast_PlaySynthAt_Implementation(EHollowSynth Synth, FVector_NetQuantize Location, float Volume, float Pitch)
{
	UHollowAudio::PlaySynthAt(this, Synth, Location, Volume, Pitch);
}

void AHollowGameState::Multicast_Announce_Implementation(const FText& Message, float Duration, bool bSting)
{
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (AHollowHUD* HUD = PC->GetHUD<AHollowHUD>())
		{
			HUD->PushMessage(Message, Duration);
		}
	}
	if (bSting)
	{
		UHollowAudio::PlaySynth2D(this, EHollowSynth::Stinger, 0.45f);
	}
}

#undef LOCTEXT_NAMESPACE
