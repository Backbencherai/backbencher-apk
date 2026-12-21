#include "World/HollowFlickerLight.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowStatics.h"
#include "Game/HollowGameState.h"
#include "Audio/HollowAudio.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Net/UnrealNetwork.h"

AHollowFlickerLight::AHollowFlickerLight()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	bAlwaysRelevant = true;
	SetNetUpdateFrequency(4.f);

	Pivot = CreateDefaultSubobject<USceneComponent>(TEXT("Pivot"));
	RootComponent = Pivot;

	Fixture = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Fixture"));
	Fixture->SetupAttachment(Pivot);
	Fixture->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Fixture->CastShadow = false;
	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereMesh(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (SphereMesh.Succeeded())
	{
		Fixture->SetStaticMesh(SphereMesh.Object);
	}

	Light = CreateDefaultSubobject<UPointLightComponent>(TEXT("Light"));
	Light->SetupAttachment(Pivot);
	Light->IntensityUnits = ELightUnits::Lumens;
	Light->Intensity = 0.f;
	Light->CastShadows = true;
	Light->SourceRadius = 4.f;
	Light->VolumetricScatteringIntensity = 1.5f;
	Light->bUseInverseSquaredFalloff = true;
}

void AHollowFlickerLight::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowFlickerLight, Lumens);
	DOREPLIFETIME(AHollowFlickerLight, Color);
	DOREPLIFETIME(AHollowFlickerLight, bEmergency);
	DOREPLIFETIME(AHollowFlickerLight, bFaulty);
	DOREPLIFETIME(AHollowFlickerLight, bSway);
	DOREPLIFETIME(AHollowFlickerLight, Radius);
	DOREPLIFETIME(AHollowFlickerLight, bSwitchedOn);
	DOREPLIFETIME(AHollowFlickerLight, FlickerUntil);
	DOREPLIFETIME(AHollowFlickerLight, BlackoutUntil);
}

void AHollowFlickerLight::BeginPlay()
{
	Super::BeginPlay();
	if (bSway)
	{
		// Hanging lamp: the light (and its shadows) swing below the pivot.
		Fixture->SetRelativeLocation(FVector(0, 0, -60.f));
		Light->SetRelativeLocation(FVector(0, 0, -68.f));
	}
	Fixture->SetRelativeScale3D(FVector(0.12f));
	UHollowStatics::Paint(Fixture, Color * 0.6f);
}

void AHollowFlickerLight::TriggerFlicker(float Duration)
{
	FlickerUntil = FMath::Max(FlickerUntil, UHollowStatics::ServerTime(this) + Duration);
}

void AHollowFlickerLight::TriggerBlackout(float Duration)
{
	BlackoutUntil = FMath::Max(BlackoutUntil, UHollowStatics::ServerTime(this) + Duration);
}

void AHollowFlickerLight::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	const float Now = UHollowStatics::ServerTime(this);
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	const bool bPowered = bEmergency || (GS && GS->bPowerOn);
	const bool bOn = bPowered && bSwitchedOn && Now >= BlackoutUntil;

	// Flicker: short random dips; stronger during scripted windows or for faulty tubes.
	const bool bFlickering = Now < FlickerUntil || bFaulty;
	FlickerTimer -= DeltaSeconds;
	if (FlickerTimer <= 0.f)
	{
		const float Chance = Now < FlickerUntil ? 0.6f : (bFaulty ? 0.12f : 0.f);
		if (bFlickering && FMath::FRand() < Chance)
		{
			FlickerValue = FMath::FRandRange(0.f, 0.3f);
			FlickerTimer = FMath::FRandRange(0.03f, 0.14f);
		}
		else
		{
			FlickerValue = 1.f;
			FlickerTimer = FMath::FRandRange(0.06f, bFaulty ? 0.9f : 0.3f);
		}
	}

	float Target = bOn ? Lumens * FlickerValue : 0.f;
	if (bOn && bEmergency)
	{
		Target *= 0.85f + 0.15f * FMath::Sin(GetWorld()->GetTimeSeconds() * 2.1f);
	}
	Current = FMath::FInterpTo(Current, Target, DeltaSeconds, Target > Current ? 18.f : 30.f);
	Light->SetIntensity(Current);
	Light->SetLightColor(Color);
	Light->SetAttenuationRadius(Radius);

	// A powered fixture coming on makes a relay "clunk"; one dying makes a pop.
	if (bOn != bWasOn && !bEmergency && GetWorld()->GetTimeSeconds() > 2.f)
	{
		UHollowAudio::PlaySynthAt(this, EHollowSynth::Click, Light->GetComponentLocation(), 0.35f, bOn ? 0.6f : 0.4f);
	}
	bWasOn = bOn;

	if (bSway)
	{
		const float T = GetWorld()->GetTimeSeconds();
		Pivot->SetRelativeRotation(FRotator(6.f * FMath::Sin(T * 0.83f), 0.f, 4.f * FMath::Sin(T * 0.61f + 1.3f)));
	}
}
