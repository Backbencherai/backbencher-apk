#include "World/HollowFuseBox.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "Game/HollowGameMode.h"
#include "Game/HollowGameState.h"
#include "Audio/HollowAudio.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Perception/AISense_Hearing.h"

#define LOCTEXT_NAMESPACE "Hollow"

AHollowFuseBox::AHollowFuseBox()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	bAlwaysRelevant = true;

	Cabinet = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Cabinet"));
	RootComponent = Cabinet;
	Cabinet->SetCollisionProfileName(TEXT("BlockAll"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeMesh.Succeeded())
	{
		Cabinet->SetStaticMesh(CubeMesh.Object);
	}
	Cabinet->SetRelativeScale3D(FVector(0.25f, 0.7f, 0.9f));

	for (int32 i = 0; i < 3; ++i)
	{
		UPointLightComponent* L = CreateDefaultSubobject<UPointLightComponent>(*FString::Printf(TEXT("Indicator%d"), i));
		L->SetupAttachment(Cabinet);
		L->SetAbsolute(false, false, true);
		L->SetRelativeLocation(FVector(60.f, -25.f + 25.f * i, 30.f));
		L->IntensityUnits = ELightUnits::Lumens;
		L->Intensity = 4.f;
		L->AttenuationRadius = 90.f;
		L->CastShadows = false;
		Indicators.Add(L);
	}
}

void AHollowFuseBox::BeginPlay()
{
	Super::BeginPlay();
	UHollowStatics::Paint(Cabinet, FLinearColor(0.16f, 0.17f, 0.15f));
}

void AHollowFuseBox::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	const int32 Inserted = GS ? GS->FusesInserted : 0;
	const bool bSabotaged = GS && GS->IsSabotaged();
	const float Blink = FMath::Sin(GetWorld()->GetTimeSeconds() * 9.f) > 0.f ? 1.f : 0.1f;
	for (int32 i = 0; i < Indicators.Num(); ++i)
	{
		const bool bFilled = i < Inserted;
		Indicators[i]->SetLightColor(bFilled && !bSabotaged ? FLinearColor(0.2f, 1.f, 0.3f) : FLinearColor(1.f, 0.1f, 0.05f));
		Indicators[i]->SetIntensity(bSabotaged ? 4.f * Blink : 4.f);
	}
}

FText AHollowFuseBox::GetPrompt_Implementation(AHollowCharacter* By) const
{
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	const int32 Inserted = GS ? GS->FusesInserted : 0;
	const int32 Required = GS ? GS->FusesRequired : 3;
	if (By && By->GetRole() == EHollowRole::Imposter)
	{
		return LOCTEXT("Sabotage", "Tear the wiring  [sabotage]");
	}
	if (By && By->FusesCarried > 0 && Inserted < Required)
	{
		return FText::Format(LOCTEXT("Insert", "Insert fuse  ({0}/{1})"), FText::AsNumber(Inserted), FText::AsNumber(Required));
	}
	return FText::Format(LOCTEXT("FuseStatus", "Fuse box  ({0}/{1})"), FText::AsNumber(Inserted), FText::AsNumber(Required));
}

bool AHollowFuseBox::CanInteract_Implementation(AHollowCharacter* By) const
{
	return true;
}

void AHollowFuseBox::Interact_Implementation(AHollowCharacter* By)
{
	AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	if (!GS)
	{
		return;
	}
	if (By->GetRole() == EHollowRole::Imposter)
	{
		if (AHollowGameMode* GM = GetWorld()->GetAuthGameMode<AHollowGameMode>())
		{
			GM->HandleImposterAbility(By, GetActorLocation());
		}
		return;
	}
	if (By->FusesCarried > 0 && GS->FusesInserted < GS->FusesRequired)
	{
		--By->FusesCarried;
		++GS->FusesInserted;
		Multicast_Sound(EHollowSynth::Click, 0.5f);
		// Seating a fuse is loud metal-on-metal.
		UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), 0.6f, By, 1600.f, FName(TEXT("FuseBox")));
		By->Client_Message(FText::Format(LOCTEXT("Inserted", "Fuse seated. {0} of {1}."), FText::AsNumber(GS->FusesInserted), FText::AsNumber(GS->FusesRequired)), 3.f);
	}
	else if (GS->FusesInserted < GS->FusesRequired)
	{
		By->Client_Message(LOCTEXT("NeedFuse", "Three empty sockets. You need fuses."), 3.f);
	}
}

void AHollowFuseBox::Multicast_Sound_Implementation(EHollowSynth Synth, float Pitch)
{
	UHollowAudio::PlaySynthAt(this, Synth, GetActorLocation(), 1.f, Pitch);
}

#undef LOCTEXT_NAMESPACE
