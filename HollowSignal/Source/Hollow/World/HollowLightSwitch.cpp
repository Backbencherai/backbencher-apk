#include "World/HollowLightSwitch.h"
#include "UObject/ConstructorHelpers.h"
#include "World/HollowFlickerLight.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "Game/HollowGameState.h"
#include "Audio/HollowAudio.h"
#include "Components/StaticMeshComponent.h"
#include "Perception/AISense_Hearing.h"

#define LOCTEXT_NAMESPACE "Hollow"

AHollowLightSwitch::AHollowLightSwitch()
{
	bReplicates = true;
	Plate = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Plate"));
	RootComponent = Plate;
	Plate->SetCollisionProfileName(TEXT("BlockAllDynamic"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeMesh.Succeeded())
	{
		Plate->SetStaticMesh(CubeMesh.Object);
	}
	Plate->SetRelativeScale3D(FVector(0.03f, 0.08f, 0.12f));
}

void AHollowLightSwitch::BeginPlay()
{
	Super::BeginPlay();
	UHollowStatics::Paint(Plate, FLinearColor(0.45f, 0.43f, 0.38f));
}

FText AHollowLightSwitch::GetPrompt_Implementation(AHollowCharacter* By) const
{
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	if (GS && !GS->bPowerOn)
	{
		return LOCTEXT("SwitchDead", "Light switch (no power)");
	}
	return LOCTEXT("Switch", "Light switch");
}

void AHollowLightSwitch::Interact_Implementation(AHollowCharacter* By)
{
	for (AHollowFlickerLight* L : Lights)
	{
		if (L)
		{
			L->SetSwitchedOn(!L->IsSwitchedOn());
		}
	}
	Multicast_Click();
	UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), 0.15f, By, 450.f, FName(TEXT("Switch")));
}

void AHollowLightSwitch::Multicast_Click_Implementation()
{
	UHollowAudio::PlaySynthAt(this, EHollowSynth::Click, GetActorLocation(), 0.5f, 0.8f);
}

#undef LOCTEXT_NAMESPACE
