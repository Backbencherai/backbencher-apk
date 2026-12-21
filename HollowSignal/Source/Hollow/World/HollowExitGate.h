#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "HollowExitGate.generated.h"

class UBoxComponent;

/** Roller gate that lifts once power is restored. Survivors who step through escape. */
UCLASS()
class HOLLOW_API AHollowExitGate : public AActor
{
	GENERATED_BODY()

public:
	AHollowExitGate();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	UPROPERTY(VisibleAnywhere, Category = "Gate") TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere, Category = "Gate") TObjectPtr<UStaticMeshComponent> Gate;
	UPROPERTY(VisibleAnywhere, Category = "Gate") TObjectPtr<UBoxComponent> EscapeZone;

	UPROPERTY(EditAnywhere, Category = "Gate") float GateWidth = 200.f;
	UPROPERTY(EditAnywhere, Category = "Gate") float GateHeight = 240.f;

protected:
	UFUNCTION() void OnEscapeOverlap(UPrimitiveComponent* OverlappedComp, AActor* Other, UPrimitiveComponent* OtherComp, int32 BodyIndex, bool bFromSweep, const FHitResult& Sweep);
	UFUNCTION(NetMulticast, Reliable) void Multicast_Opening();

	UPROPERTY(Replicated) bool bOpen = false;
	float Lift = 0.f;
};
