#include "Game/HollowGameMode.h"
#include "Game/HollowDirector.h"
#include "Game/HollowGameState.h"
#include "Game/HollowPlayerController.h"
#include "Game/HollowPlayerState.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "World/HollowFuseBox.h"
#include "World/HollowLevelBuilder.h"
#include "UI/HollowHUD.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "TimerManager.h"

#define LOCTEXT_NAMESPACE "Hollow"

AHollowGameMode::AHollowGameMode()
{
	DefaultPawnClass = AHollowCharacter::StaticClass();
	PlayerControllerClass = AHollowPlayerController::StaticClass();
	PlayerStateClass = AHollowPlayerState::StaticClass();
	GameStateClass = AHollowGameState::StaticClass();
	HUDClass = AHollowHUD::StaticClass();
	bDelayedStart = false;
}

void AHollowGameMode::StartPlay()
{
	// The slice is fully procedural: build the clinic if the map doesn't already contain a builder.
	for (TActorIterator<AHollowLevelBuilder> It(GetWorld()); It; ++It)
	{
		Builder = *It;
		break;
	}
	if (!Builder)
	{
		FActorSpawnParameters P;
		P.Name = TEXT("HollowLevelBuilder");
		Builder = GetWorld()->SpawnActor<AHollowLevelBuilder>(AHollowLevelBuilder::StaticClass(), FTransform::Identity, P);
	}

	FActorSpawnParameters DP;
	Director = GetWorld()->SpawnActor<AHollowDirector>(AHollowDirector::StaticClass(), FTransform::Identity, DP);

	Super::StartPlay();
}

void AHollowGameMode::PostLogin(APlayerController* NewPlayer)
{
	Super::PostLogin(NewPlayer);
	if (GetNetMode() == NM_Standalone)
	{
		GetWorldTimerManager().SetTimer(AutoStartHandle, FTimerDelegate::CreateUObject(this, &AHollowGameMode::StartRound), 4.f, false);
	}
}

bool AHollowGameMode::PlayerCanRestart_Implementation(APlayerController* Player)
{
	const AHollowGameState* GS = GetGameState<AHollowGameState>();
	const AHollowPlayerState* PS = Player ? Player->GetPlayerState<AHollowPlayerState>() : nullptr;
	if (GS && GS->RoundPhase == EHollowRoundPhase::Playing && PS && PS->HollowStatus != EHollowStatus::Alive)
	{
		return false;
	}
	return Super::PlayerCanRestart_Implementation(Player);
}

void AHollowGameMode::StartRound()
{
	AHollowGameState* GS = GetGameState<AHollowGameState>();
	if (!GS || GS->RoundPhase != EHollowRoundPhase::Lobby)
	{
		return;
	}

	TArray<APlayerController*> PCs;
	for (FConstPlayerControllerIterator It = GetWorld()->GetPlayerControllerIterator(); It; ++It)
	{
		if (APlayerController* PC = It->Get())
		{
			PCs.Add(PC);
		}
	}
	const int32 ImposterIndex = PCs.Num() >= MinPlayersForImposter ? FMath::RandRange(0, PCs.Num() - 1) : INDEX_NONE;

	GS->RoundPhase = EHollowRoundPhase::Playing;
	GS->FusesInserted = 0;
	GS->SabotageUntil = 0.f;
	GS->RoundStartTime = GS->GetServerWorldTimeSeconds();
	GS->ResultText.Reset();
	GS->RevealedImposter.Reset();

	for (int32 i = 0; i < PCs.Num(); ++i)
	{
		APlayerController* PC = PCs[i];
		AHollowPlayerState* PS = PC->GetPlayerState<AHollowPlayerState>();
		if (!PS)
		{
			continue;
		}
		PS->HollowRole = i == ImposterIndex ? EHollowRole::Imposter : EHollowRole::Survivor;
		PS->HollowStatus = EHollowStatus::Alive;
		PS->AbilityReadyTime = GS->RoundStartTime + 45.f;

		// Everyone starts the round fresh at the reception.
		if (APawn* Old = PC->GetPawn())
		{
			PC->UnPossess();
			Old->Destroy();
		}
		RestartPlayer(PC);

		if (AHollowCharacter* C = Cast<AHollowCharacter>(PC->GetPawn()))
		{
			const FText Msg = PS->HollowRole == EHollowRole::Imposter
				? LOCTEXT("RoleImposter", "YOU ARE ITS VOICE.\nIt will not touch you. Keep the power dead and lead them astray.\n[G] near the fuse box: sabotage    [G] elsewhere: lure it to where you look")
				: LOCTEXT("RoleSurvivor", "SURVIVOR.\nFind 3 fuses, restore power, open the gate. It hunts by sound - your voice included.\nKeep your voice down.");
			C->Client_Message(Msg, 9.f);
			C->Client_PlaySynth2D(EHollowSynth::Stinger, 0.3f);
		}
	}

	if (Builder)
	{
		Builder->ResetRound();
	}
	if (Director)
	{
		Director->BeginRound();
	}
}

void AHollowGameMode::PlayerCaught(AHollowCharacter* Victim)
{
	AHollowPlayerState* PS = Victim ? Victim->GetHollowPS() : nullptr;
	if (!PS || PS->HollowStatus != EHollowStatus::Alive)
	{
		return;
	}
	PS->HollowStatus = EHollowStatus::Lost;
	Victim->Multicast_OnCaught();
	Victim->GetCharacterMovement()->DisableMovement();

	TWeakObjectPtr<AHollowCharacter> Weak(Victim);
	FTimerHandle H;
	GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this, Weak]()
	{
		if (!Weak.IsValid())
		{
			return;
		}
		if (APlayerController* PC = Cast<APlayerController>(Weak->GetController()))
		{
			// Message first: client RPCs need the pawn to still be owned by the connection.
			Weak->Client_Message(LOCTEXT("Lost", "YOU ARE LOST.\nOnly the other lost can hear you now."), 8.f);
			PC->UnPossess();
			PC->ChangeState(NAME_Spectating);
			PC->ClientGotoState(NAME_Spectating);
		}
		Weak->Destroy();
		CheckRoundEnd();
	}), 2.6f, false);
}

void AHollowGameMode::PlayerEscaped(AHollowCharacter* Survivor)
{
	AHollowPlayerState* PS = Survivor ? Survivor->GetHollowPS() : nullptr;
	if (!PS || PS->HollowStatus != EHollowStatus::Alive)
	{
		return;
	}
	PS->HollowStatus = EHollowStatus::Escaped;
	if (AHollowGameState* GS = GetGameState<AHollowGameState>())
	{
		GS->Multicast_Announce(FText::Format(LOCTEXT("Escaped", "{0} made it out."), FText::FromString(PS->GetPlayerName())), 4.f, false);
	}
	if (APlayerController* PC = Cast<APlayerController>(Survivor->GetController()))
	{
		PC->UnPossess();
		PC->ChangeState(NAME_Spectating);
		PC->ClientGotoState(NAME_Spectating);
	}
	Survivor->Destroy();
	CheckRoundEnd();
}

void AHollowGameMode::CheckRoundEnd()
{
	const AHollowGameState* GS = GetGameState<AHollowGameState>();
	if (!GS || GS->RoundPhase != EHollowRoundPhase::Playing)
	{
		return;
	}
	int32 Alive = 0;
	int32 Escaped = 0;
	for (APlayerState* P : GS->PlayerArray)
	{
		const AHollowPlayerState* PS = Cast<AHollowPlayerState>(P);
		if (!PS || PS->HollowRole != EHollowRole::Survivor)
		{
			continue;
		}
		Alive += PS->HollowStatus == EHollowStatus::Alive ? 1 : 0;
		Escaped += PS->HollowStatus == EHollowStatus::Escaped ? 1 : 0;
	}
	if (Alive == 0)
	{
		EndRound(Escaped > 0);
	}
}

void AHollowGameMode::EndRound(bool bSurvivorsWin)
{
	AHollowGameState* GS = GetGameState<AHollowGameState>();
	GS->RoundPhase = EHollowRoundPhase::Ended;
	GS->ResultText = bSurvivorsWin ? TEXT("SOMEONE GOT OUT.") : TEXT("NOBODY GOT OUT.");
	for (APlayerState* P : GS->PlayerArray)
	{
		const AHollowPlayerState* PS = Cast<AHollowPlayerState>(P);
		if (PS && PS->HollowRole == EHollowRole::Imposter)
		{
			GS->RevealedImposter = PS->GetPlayerName();
		}
	}
	GS->Multicast_Announce(FText::FromString(GS->ResultText), 10.f, true);

	FTimerHandle H;
	GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this]() { RestartGame(); }), 12.f, false);
}

void AHollowGameMode::HandleImposterAbility(AHollowCharacter* Imposter, const FVector& AimPoint)
{
	AHollowGameState* GS = GetGameState<AHollowGameState>();
	AHollowPlayerState* PS = Imposter ? Imposter->GetHollowPS() : nullptr;
	if (!GS || !PS || PS->HollowRole != EHollowRole::Imposter || !Imposter->IsAlive() || GS->RoundPhase != EHollowRoundPhase::Playing)
	{
		return;
	}
	const float Now = GS->GetServerWorldTimeSeconds();
	if (Now < PS->AbilityReadyTime)
	{
		Imposter->Client_Message(FText::Format(LOCTEXT("Cooldown", "It isn't listening yet ({0}s)."), FText::AsNumber(FMath::CeilToInt(PS->AbilityReadyTime - Now))), 2.f);
		return;
	}

	bool bNearFuseBox = false;
	for (TActorIterator<AHollowFuseBox> It(GetWorld()); It; ++It)
	{
		bNearFuseBox |= FVector::Dist(It->GetActorLocation(), Imposter->GetActorLocation()) < 260.f;
	}

	if (bNearFuseBox)
	{
		GS->SabotageUntil = Now + SabotageDuration;
		PS->AbilityReadyTime = Now + SabotageCooldown;
		GS->Multicast_PlaySynthAt(EHollowSynth::Static, Imposter->GetActorLocation(), 1.f, 0.7f);
		GS->Multicast_Announce(LOCTEXT("Sabotaged", "Something tore the wiring loose."), 4.f, true);
		if (Director) { Director->AddSpike(0.2f); }
	}
	else
	{
		PS->AbilityReadyTime = Now + LureCooldown;
		if (Director) { Director->LureEntity(AimPoint); }
		// A whisper at the lure point: survivors might notice it came from where *you* were looking.
		GS->Multicast_PlaySynthAt(EHollowSynth::Whisper, AimPoint, 0.45f, 0.9f);
		Imposter->Client_Message(LOCTEXT("Lured", "It turns toward the sound."), 2.f);
	}
}

#undef LOCTEXT_NAMESPACE
