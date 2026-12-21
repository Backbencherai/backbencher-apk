#include "UI/HollowHUD.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowFlashlightComponent.h"
#include "Core/HollowInteractionComponent.h"
#include "Core/HollowStressComponent.h"
#include "Core/HollowVoiceComponent.h"
#include "Game/HollowGameState.h"
#include "Game/HollowPlayerState.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"

void AHollowHUD::PushMessage(const FText& Message, float Duration)
{
	FMessage M;
	M.Text = Message.ToString();
	M.Duration = Duration;
	M.Expire = GetWorld()->GetRealTimeSeconds() + Duration;
	Messages.Add(M);
	if (Messages.Num() > 3)
	{
		Messages.RemoveAt(0);
	}
}

void AHollowHUD::DrawCentered(const FString& Text, float Y, const FLinearColor& Color, float Scale, UFont* Font)
{
	Font = Font ? Font : GEngine->GetMediumFont();
	TArray<FString> Lines;
	Text.ParseIntoArrayLines(Lines, false);
	float LineY = Y;
	for (const FString& L : Lines)
	{
		float W = 0.f, H = 0.f;
		GetTextSize(L, W, H, Font, Scale);
		DrawText(L, Color, (Canvas->ClipX - W) * 0.5f, LineY, Font, Scale);
		LineY += H * 1.15f;
	}
}

void AHollowHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas)
	{
		return;
	}
	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwningPawn());
	const float Stress = Char ? Char->Stress->GetStress() : 0.f;

	DrawScanlines(Stress);
	if (Char)
	{
		DrawCamcorder(Char);
		DrawReticle(Char);
		DrawNote(Char);
	}
	DrawMessages();
	DrawPhase();
}

void AHollowHUD::DrawScanlines(float Stress)
{
	const float W = Canvas->ClipX;
	const float H = Canvas->ClipY;
	for (float Y = 0.f; Y < H; Y += 3.f)
	{
		DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.045f), 0.f, Y, W, 1.f);
	}
	// VHS tracking tear: rarer when calm, frequent when terrified.
	if (FMath::FRand() < 0.004f + 0.05f * Stress * Stress)
	{
		const float BandY = FMath::FRandRange(0.f, H);
		const float BandH = FMath::FRandRange(2.f, 10.f + 30.f * Stress);
		DrawRect(FLinearColor(1.f, 1.f, 1.f, 0.04f + 0.06f * Stress), 0.f, BandY, W, BandH);
		DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.15f), FMath::FRandRange(-40.f, 40.f), BandY + BandH, W, 2.f);
	}
}

void AHollowHUD::DrawCamcorder(AHollowCharacter* Char)
{
	const float W = Canvas->ClipX;
	const float H = Canvas->ClipY;
	UFont* Font = GEngine->GetSmallFont();
	const float Scale = FMath::Max(1.f, H / 720.f);
	const float Now = GetWorld()->GetRealTimeSeconds();
	const FLinearColor Ink(0.85f, 0.85f, 0.8f, 0.55f);

	// REC dot + elapsed tape time.
	if (FMath::Fmod(Now, 1.4f) < 0.9f)
	{
		DrawRect(FLinearColor(0.85f, 0.05f, 0.05f, 0.7f), 40.f * Scale, 38.f * Scale, 9.f * Scale, 9.f * Scale);
	}
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	const float Tape = GS && GS->RoundPhase == EHollowRoundPhase::Playing ? GS->GetServerWorldTimeSeconds() - GS->RoundStartTime : 0.f;
	const int32 T = FMath::Max(0, FMath::FloorToInt(Tape));
	DrawText(FString::Printf(TEXT("REC   %02d:%02d:%02d"), T / 3600, (T / 60) % 60, T % 60), Ink, 56.f * Scale, 34.f * Scale, Font, Scale);

	// Battery: 4 cells, last one blinks when low.
	const float Battery = Char->Flashlight->GetBattery();
	const int32 Cells = FMath::CeilToInt(Battery * 4.f);
	const bool bLow = Battery < 0.2f;
	FString Bar = TEXT("BATT [");
	for (int32 i = 0; i < 4; ++i)
	{
		const bool bShow = i < Cells && !(bLow && i == Cells - 1 && FMath::Fmod(Now, 0.8f) < 0.4f);
		Bar += bShow ? TEXT("|") : TEXT(" ");
	}
	Bar += TEXT("]");
	DrawText(Bar, bLow ? FLinearColor(0.9f, 0.3f, 0.2f, 0.7f) : Ink, 40.f * Scale, H - 54.f * Scale, Font, Scale);

	// Mic: a camcorder-style input meter. Above the line, it can hear you.
	const float Loud = Char->Voice->GetLocalLoudness();
	const float MeterW = 90.f * Scale;
	const float X = W - MeterW - 40.f * Scale;
	const float Y = H - 48.f * Scale;
	DrawText(TEXT("MIC"), Ink, X - 34.f * Scale, Y - 6.f * Scale, Font, Scale);
	DrawRect(FLinearColor(1.f, 1.f, 1.f, 0.12f), X, Y, MeterW, 4.f * Scale);
	const float Threshold = Char->Voice->AudibleThreshold;
	DrawRect(Loud > Threshold ? FLinearColor(0.9f, 0.2f, 0.15f, 0.8f) : FLinearColor(0.85f, 0.85f, 0.8f, 0.6f), X, Y, MeterW * Loud, 4.f * Scale);
	DrawRect(FLinearColor(0.9f, 0.2f, 0.15f, 0.6f), X + MeterW * Threshold, Y - 3.f * Scale, 1.f * Scale, 10.f * Scale);

	// Fuses carried (owner-replicated inventory).
	if (Char->FusesCarried > 0)
	{
		DrawText(FString::Printf(TEXT("FUSE x%d"), Char->FusesCarried), Ink, 40.f * Scale, H - 76.f * Scale, Font, Scale);
	}
}

void AHollowHUD::DrawReticle(AHollowCharacter* Char)
{
	if (Char->bNoteOpen || !Char->IsAlive())
	{
		return;
	}
	const float Cx = Canvas->ClipX * 0.5f;
	const float Cy = Canvas->ClipY * 0.5f;
	const bool bFocus = Char->Interaction->GetFocused() != nullptr;
	const float Size = bFocus ? 4.f : 2.f;
	DrawRect(FLinearColor(1.f, 1.f, 1.f, bFocus ? 0.75f : 0.18f), Cx - Size * 0.5f, Cy - Size * 0.5f, Size, Size);
	if (bFocus)
	{
		DrawCentered(Char->Interaction->GetPrompt().ToString(), Cy + 18.f, FLinearColor(0.9f, 0.9f, 0.85f, 0.7f), 1.f, GEngine->GetSmallFont());
	}
}

void AHollowHUD::DrawNote(AHollowCharacter* Char)
{
	if (!Char->bNoteOpen)
	{
		return;
	}
	const float W = Canvas->ClipX;
	const float H = Canvas->ClipY;
	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.55f), 0.f, 0.f, W, H);
	const float PW = W * 0.42f;
	const float PH = H * 0.66f;
	const float PX = (W - PW) * 0.5f;
	const float PY = (H - PH) * 0.5f;
	DrawRect(FLinearColor(0.62f, 0.59f, 0.5f, 0.97f), PX, PY, PW, PH);
	const float Scale = FMath::Max(1.f, H / 900.f);
	UFont* Font = GEngine->GetMediumFont();
	DrawText(Char->NoteTitle.ToString(), FLinearColor(0.08f, 0.06f, 0.05f), PX + 30.f, PY + 26.f, Font, Scale * 1.1f);
	TArray<FString> Lines;
	Char->NoteBody.ToString().ParseIntoArrayLines(Lines, false);
	float Y = PY + 70.f * Scale;
	for (const FString& L : Lines)
	{
		DrawText(L, FLinearColor(0.12f, 0.1f, 0.08f), PX + 30.f, Y, GEngine->GetSmallFont(), Scale * 1.15f);
		Y += 20.f * Scale;
	}
	DrawText(TEXT("[click] put it down"), FLinearColor(0.2f, 0.17f, 0.14f, 0.8f), PX + 30.f, PY + PH - 34.f, GEngine->GetSmallFont(), Scale);
}

void AHollowHUD::DrawMessages()
{
	const float Now = GetWorld()->GetRealTimeSeconds();
	Messages.RemoveAll([Now](const FMessage& M) { return Now > M.Expire; });
	float Y = Canvas->ClipY * 0.2f;
	for (const FMessage& M : Messages)
	{
		const float Remaining = M.Expire - Now;
		const float Age = M.Duration - Remaining;
		const float Alpha = FMath::Clamp(FMath::Min(Age / 0.6f, Remaining / 1.2f), 0.f, 1.f) * 0.8f;
		DrawCentered(M.Text, Y, FLinearColor(0.88f, 0.86f, 0.8f, Alpha), 1.f);
		Y += 30.f * (1 + M.Text.Len() / 80);
	}
}

void AHollowHUD::DrawPhase()
{
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	if (!GS)
	{
		return;
	}
	const float H = Canvas->ClipY;
	if (GS->RoundPhase == EHollowRoundPhase::Lobby)
	{
		const FString Txt = FString::Printf(TEXT("LOBBY  -  %d connected\nHost: press F5 to begin.  Talk now, while it's safe."), GS->PlayerArray.Num());
		DrawCentered(Txt, H * 0.82f, FLinearColor(0.8f, 0.8f, 0.75f, 0.6f), 1.f, GEngine->GetSmallFont());
	}
	else if (GS->RoundPhase == EHollowRoundPhase::Ended)
	{
		FString Txt = GS->ResultText;
		if (!GS->RevealedImposter.IsEmpty())
		{
			Txt += FString::Printf(TEXT("\n%s was its voice."), *GS->RevealedImposter);
		}
		DrawCentered(Txt, H * 0.42f, FLinearColor(0.9f, 0.88f, 0.82f, 0.9f), 1.5f);
	}

	const AHollowPlayerState* PS = GetOwningPlayerController() ? GetOwningPlayerController()->GetPlayerState<AHollowPlayerState>() : nullptr;
	if (PS && PS->HollowStatus == EHollowStatus::Lost && GS->RoundPhase == EHollowRoundPhase::Playing)
	{
		DrawCentered(TEXT("LOST"), H * 0.88f, FLinearColor(0.7f, 0.1f, 0.08f, 0.6f), 1.2f);
	}
}
