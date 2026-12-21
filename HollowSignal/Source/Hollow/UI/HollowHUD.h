#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "HollowHUD.generated.h"

/**
 * Minimal, diegetic-leaning HUD drawn on canvas (no UMG assets needed):
 *  - near-invisible reticle that only firms up over something usable
 *  - camcorder-style "BATT" + "REC" overlay, scanlines, tracking glitches under stress
 *  - notes as a paper overlay; whispers of text for objectives
 * Stamina is never shown: you hear it in your breathing.
 */
UCLASS()
class HOLLOW_API AHollowHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

	void PushMessage(const FText& Message, float Duration);

private:
	void DrawScanlines(float Stress);
	void DrawCamcorder(class AHollowCharacter* Char);
	void DrawReticle(class AHollowCharacter* Char);
	void DrawNote(class AHollowCharacter* Char);
	void DrawMessages();
	void DrawPhase();
	void DrawCentered(const FString& Text, float Y, const FLinearColor& Color, float Scale, UFont* Font = nullptr);

	struct FMessage
	{
		FString Text;
		float Expire = 0.f;
		float Duration = 1.f;
	};
	TArray<FMessage> Messages;
};
