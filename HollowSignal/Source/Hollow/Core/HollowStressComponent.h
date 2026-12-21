#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "HollowStressComponent.generated.h"

class UAudioComponent;
class UHollowSynthWave;

/**
 * Local-player fear model. Stress rises with darkness, the entity's proximity and scares,
 * and drives heartbeat, breathing, drone harmonics, flashlight interference and the
 * VHS post-process. Reported to the server so the AI Director can pace the session.
 */
UCLASS(ClassGroup = (Hollow), meta = (BlueprintSpawnableComponent))
class HOLLOW_API UHollowStressComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UHollowStressComponent();

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

	UFUNCTION(BlueprintPure, Category = "Stress")
	float GetStress() const { return Smoothed; }

	UFUNCTION(BlueprintPure, Category = "Stress")
	float GetEntityProximity() const { return Proximity; }

	UFUNCTION(BlueprintCallable, Category = "Stress")
	void AddStress(float Amount) { Stress = FMath::Clamp(Stress + Amount, 0.f, 1.f); }

	UPROPERTY(EditAnywhere, Category = "Stress") float DarkRate = 0.025f;
	UPROPERTY(EditAnywhere, Category = "Stress") float EntityRate = 0.4f;
	UPROPERTY(EditAnywhere, Category = "Stress") float SprintRate = 0.02f;
	UPROPERTY(EditAnywhere, Category = "Stress") float DecayRate = 0.05f;

private:
	void EnsureAudio();
	void ApplyPostProcess();

	float Stress = 0.f;
	float Smoothed = 0.f;
	float Proximity = 0.f;
	float ReportTimer = 0.f;

	UPROPERTY(Transient) TObjectPtr<UAudioComponent> HeartbeatAC;
	UPROPERTY(Transient) TObjectPtr<UAudioComponent> BreathAC;
	UPROPERTY(Transient) TObjectPtr<UAudioComponent> DroneAC;
	UPROPERTY(Transient) TObjectPtr<UHollowSynthWave> HeartbeatWave;
	UPROPERTY(Transient) TObjectPtr<UHollowSynthWave> BreathWave;
	UPROPERTY(Transient) TObjectPtr<UHollowSynthWave> DroneWave;
};
