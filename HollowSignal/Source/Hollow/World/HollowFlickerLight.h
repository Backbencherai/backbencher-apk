#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "HollowFlickerLight.generated.h"

class UPointLightComponent;

/**
 * Practical light fixture. Mains lights need building power + their switch; emergency
 * lights run off battery. Supports scripted flicker/blackout windows (server time, replicated)
 * and an optional pendulum sway for moving shadows.
 */
UCLASS()
class HOLLOW_API AHollowFlickerLight : public AActor
{
	GENERATED_BODY()

public:
	AHollowFlickerLight();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Server. */
	void TriggerFlicker(float Duration);
	void TriggerBlackout(float Duration);
	void SetSwitchedOn(bool bOn) { bSwitchedOn = bOn; }
	bool IsSwitchedOn() const { return bSwitchedOn; }

	UPROPERTY(VisibleAnywhere, Category = "Light") TObjectPtr<USceneComponent> Pivot;
	UPROPERTY(VisibleAnywhere, Category = "Light") TObjectPtr<UPointLightComponent> Light;
	UPROPERTY(VisibleAnywhere, Category = "Light") TObjectPtr<UStaticMeshComponent> Fixture;

	UPROPERTY(EditAnywhere, Replicated, Category = "Light") float Lumens = 900.f;
	UPROPERTY(EditAnywhere, Replicated, Category = "Light") FLinearColor Color = FLinearColor(1.f, 0.86f, 0.7f);
	UPROPERTY(EditAnywhere, Replicated, Category = "Light") bool bEmergency = false;
	UPROPERTY(EditAnywhere, Replicated, Category = "Light") bool bFaulty = false;
	UPROPERTY(EditAnywhere, Replicated, Category = "Light") bool bSway = false;
	UPROPERTY(EditAnywhere, Replicated, Category = "Light") float Radius = 900.f;

protected:
	UPROPERTY(Replicated) bool bSwitchedOn = true;
	UPROPERTY(Replicated) float FlickerUntil = 0.f;
	UPROPERTY(Replicated) float BlackoutUntil = 0.f;

	float Current = 0.f;
	float FlickerValue = 1.f;
	float FlickerTimer = 0.f;
	bool bWasOn = false;
};
