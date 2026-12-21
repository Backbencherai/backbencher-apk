#include "Core/HollowStatics.h"
#include "Core/HollowCharacter.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/GameStateBase.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Components/PrimitiveComponent.h"

namespace
{
	template <typename T>
	T* LoadCached(TWeakObjectPtr<T>& Cache, const TCHAR* Path)
	{
		if (!Cache.IsValid())
		{
			Cache = LoadObject<T>(nullptr, Path);
		}
		return Cache.Get();
	}
}

UStaticMesh* UHollowStatics::Cube()
{
	static TWeakObjectPtr<UStaticMesh> C;
	return LoadCached(C, TEXT("/Engine/BasicShapes/Cube.Cube"));
}

UStaticMesh* UHollowStatics::Sphere()
{
	static TWeakObjectPtr<UStaticMesh> C;
	return LoadCached(C, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
}

UStaticMesh* UHollowStatics::Cylinder()
{
	static TWeakObjectPtr<UStaticMesh> C;
	return LoadCached(C, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
}

void UHollowStatics::Paint(UPrimitiveComponent* Comp, FLinearColor Color)
{
	if (!Comp)
	{
		return;
	}
	static TWeakObjectPtr<UMaterialInterface> BaseMat;
	UMaterialInterface* Base = LoadCached(BaseMat, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (!Base)
	{
		return;
	}

	// One MID per colour; components keep them alive through their override materials.
	static TMap<uint32, TWeakObjectPtr<UMaterialInstanceDynamic>> Cache;
	const uint32 Key = GetTypeHash(Color.ToFColor(false));
	UMaterialInstanceDynamic* MID = Cache.FindRef(Key).Get();
	if (!MID)
	{
		MID = UMaterialInstanceDynamic::Create(Base, GetTransientPackage());
		MID->SetVectorParameterValue(TEXT("Color"), Color);
		Cache.Add(Key, MID);
	}
	Comp->SetMaterial(0, MID);
}

bool UHollowStatics::IsVisibleToAnySurvivor(const UWorld* World, const FVector& Point, float MinDot, const AActor* Ignore, float MaxDistance)
{
	if (!World)
	{
		return false;
	}
	for (TActorIterator<AHollowCharacter> It(World); It; ++It)
	{
		AHollowCharacter* C = *It;
		if (!C->IsAlive() || C->GetRole() == EHollowRole::Imposter)
		{
			continue;
		}
		const FVector Eye = C->GetEyeLocation();
		const FVector ToPoint = Point - Eye;
		const float Dist = ToPoint.Size();
		if (Dist > MaxDistance)
		{
			continue;
		}
		if (FVector::DotProduct(C->GetViewDirection(), ToPoint / FMath::Max(Dist, 1.f)) < MinDot)
		{
			continue;
		}
		FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowVisibility), false, C);
		if (Ignore)
		{
			Params.AddIgnoredActor(Ignore);
		}
		FHitResult Hit;
		if (!World->LineTraceSingleByChannel(Hit, Eye, Point, ECC_Visibility, Params))
		{
			return true;
		}
	}
	return false;
}

float UHollowStatics::ServerTime(const UObject* WorldContext)
{
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!World)
	{
		return 0.f;
	}
	if (const AGameStateBase* GS = World->GetGameState())
	{
		return GS->GetServerWorldTimeSeconds();
	}
	return World->GetTimeSeconds();
}
