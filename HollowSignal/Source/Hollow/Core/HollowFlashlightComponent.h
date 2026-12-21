#pragma once

#include "CoreMinimal.h"
#include "Components/SpotLightComponent.h"
#include "HollowFlashlightComponent.generated.h"

/** Physical flashlight: replicated on/battery state, battery drain, low-battery and entity-interference flicker. */
UCLASS(ClassGroup = (Hollow), meta = (BlueprintSpawnableComponent))
class HOLLOW_API UHollowFlashlightComponent : public USpotLightComponent
{
	GENERATED_BODY()

public:
	UHollowFlashlightComponent();

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Server only. Returns the new state. */
	bool ServerToggle();
	void AddBattery(float Amount);

	UFUNCTION(BlueprintPure, Category = "Flashlight")
	bool IsOn() const { return bOn; }

	UFUNCTION(BlueprintPure, Category = "Flashlight")
	float GetBattery() const { return Battery; }

	/** Local cosmetic: 0..1 how hard the entity's presence is disturbing the bulb. */
	void SetInterference(float Value) { Interference = FMath::Clamp(Value, 0.f, 1.f); }

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flashlight")
	float MaxLumens = 1100.f;

	/** Full battery lasts ~4.5 minutes of continuous use. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flashlight")
	float DrainPerSecond = 1.f / 270.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Flashlight")
	float LowBatteryThreshold = 0.2f;

protected:
	UPROPERTY(Replicated)
	bool bOn = false;

	UPROPERTY(Replicated)
	float Battery = 1.f;

	float Interference = 0.f;
	float FlickerTimer = 0.f;
	float FlickerValue = 1.f;
	float CurrentLumens = 0.f;
};
