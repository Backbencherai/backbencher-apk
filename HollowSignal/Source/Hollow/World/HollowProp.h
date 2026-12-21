#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "HollowProp.generated.h"

UENUM()
enum class EHollowPropShape : uint8
{
	Cube,
	Cylinder,
	Sphere
};

/** Replicated movable prop. Tag it and a GeometryShift scare can move it while nobody watches. */
UCLASS()
class HOLLOW_API AHollowProp : public AActor
{
	GENERATED_BODY()

public:
	AHollowProp();

	/** Call on the server before FinishSpawning. */
	void Setup(EHollowPropShape InShape, const FVector& InScale, const FLinearColor& InColor);

	virtual void BeginPlay() override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	UPROPERTY(VisibleAnywhere, Category = "Prop") TObjectPtr<UStaticMeshComponent> Mesh;

protected:
	UPROPERTY(Replicated) EHollowPropShape Shape = EHollowPropShape::Cube;
	UPROPERTY(Replicated) FVector Scale = FVector::OneVector;
	UPROPERTY(Replicated) FLinearColor Color = FLinearColor(0.2f, 0.2f, 0.2f);
};
