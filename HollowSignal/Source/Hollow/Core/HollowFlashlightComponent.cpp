#include "Core/HollowFlashlightComponent.h"
#include "Net/UnrealNetwork.h"

UHollowFlashlightComponent::UHollowFlashlightComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = true;
	SetIsReplicatedByDefault(true);

	IntensityUnits = ELightUnits::Lumens;
	Intensity = 0.f;
	AttenuationRadius = 2400.f;
	InnerConeAngle = 11.f;
	OuterConeAngle = 30.f;
	bUseTemperature = true;
	Temperature = 4800.f;		// slightly warm incandescent
	VolumetricScatteringIntensity = 3.f;	// visible beam in volumetric fog
	CastShadows = true;
	SourceRadius = 1.5f;
	bUseInverseSquaredFalloff = true;
}

void UHollowFlashlightComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(UHollowFlashlightComponent, bOn);
	DOREPLIFETIME(UHollowFlashlightComponent, Battery);
}

bool UHollowFlashlightComponent::ServerToggle()
{
	bOn = !bOn && Battery > 0.f;
	return bOn;
}

void UHollowFlashlightComponent::AddBattery(float Amount)
{
	Battery = FMath::Clamp(Battery + Amount, 0.f, 1.f);
}

void UHollowFlashlightComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	if (GetOwner() && GetOwner()->HasAuthority() && bOn)
	{
		Battery = FMath::Max(0.f, Battery - DrainPerSecond * DeltaTime);
		if (Battery <= 0.f)
		{
			bOn = false;
		}
	}

	// Cosmetic, runs everywhere.
	const float BatteryCurve = Battery > LowBatteryThreshold ? 1.f : FMath::Lerp(0.3f, 1.f, Battery / LowBatteryThreshold);
	const float Low = Battery < LowBatteryThreshold ? 1.f - Battery / LowBatteryThreshold : 0.f;
	const float FlickerChance = 0.22f * Low + 0.65f * Interference;

	FlickerTimer -= DeltaTime;
	if (FlickerTimer <= 0.f)
	{
		if (FlickerChance > 0.f && FMath::FRand() < FlickerChance)
		{
			FlickerValue = FMath::FRandRange(0.f, 0.45f);
			FlickerTimer = FMath::FRandRange(0.03f, 0.12f);
		}
		else
		{
			FlickerValue = 1.f;
			FlickerTimer = FMath::FRandRange(0.08f, 0.35f);
		}
	}

	const float Target = bOn ? MaxLumens * BatteryCurve * FlickerValue : 0.f;
	// Incandescent-style warm up / cool down.
	CurrentLumens = FMath::FInterpTo(CurrentLumens, Target, DeltaTime, Target > CurrentLumens ? 30.f : 45.f);
	SetIntensity(CurrentLumens);
}
