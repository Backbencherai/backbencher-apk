#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "HollowStatics.generated.h"

class UStaticMesh;
class UPrimitiveComponent;
class AHollowCharacter;

UCLASS()
class HOLLOW_API UHollowStatics : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	static UStaticMesh* Cube();
	static UStaticMesh* Sphere();
	static UStaticMesh* Cylinder();

	/** Tints a basic-shape mesh with a cached dynamic material instance (uses BasicShapeMaterial's "Color" parameter). */
	UFUNCTION(BlueprintCallable, Category = "Hollow")
	static void Paint(UPrimitiveComponent* Comp, FLinearColor Color);

	/** True if any living survivor has an unobstructed line of sight to Point inside their view cone (dot >= MinDot). */
	static bool IsVisibleToAnySurvivor(const UWorld* World, const FVector& Point, float MinDot, const AActor* Ignore = nullptr, float MaxDistance = 3500.f);

	/** Server time when available (replicated through the game state), otherwise local time. */
	static float ServerTime(const UObject* WorldContext);
};
