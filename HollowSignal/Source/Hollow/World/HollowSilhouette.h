#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "HollowSilhouette.generated.h"

/** A figure at the edge of the light. Dissolves the moment someone looks straight at it. */
UCLASS()
class HOLLOW_API AHollowSilhouette : public AActor
{
	GENERATED_BODY()

public:
	AHollowSilhouette();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere, Category = "Silhouette") TObjectPtr<UStaticMeshComponent> Body;
	UPROPERTY(VisibleAnywhere, Category = "Silhouette") TObjectPtr<UStaticMeshComponent> Head;

	float Lifetime = 5.f;

protected:
	UFUNCTION(NetMulticast, Reliable) void Multicast_Vanish();
	float Watched = 0.f;
	float Age = 0.f;
};
