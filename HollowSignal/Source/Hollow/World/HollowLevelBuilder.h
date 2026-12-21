#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/HollowTypes.h"
#include "HollowLevelBuilder.generated.h"

class AHollowDoor;
class AHollowFlickerLight;
class AHollowPickup;
class AHollowProp;
class AHollowScareTrigger;
class AHollowEntity;
class UReverbEffect;
enum class EHollowPickupType : uint8;
enum class EHollowPropShape : uint8;

/**
 * Builds "Ashgrove Clinic", the vertical-slice map, entirely at runtime:
 *  - static geometry is built locally on every machine (deterministic, no replication cost)
 *  - gameplay actors (doors, lights, pickups, triggers, the entity) are spawned by the server and replicate
 *  - per-room reverb zones are activated locally as you move
 *
 *            N1 Ward A      N2 Pharmacy*    N3 Records
 *   +------+---[ ]---+  +---[ ]---+  +---[ ]---+
 *   | RECEP|=========== CORRIDOR ====================[GATE]= exit
 *   +------+     +---[ ]---+  +---[ ]---+  +---[ ]---+
 *                S1 Washroom  S2 Generator  S3 Morgue        (* locked)
 */
UCLASS()
class HOLLOW_API AHollowLevelBuilder : public AActor
{
	GENERATED_BODY()

public:
	AHollowLevelBuilder();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	/** Server: fresh pickups, entity back to its lair. */
	void ResetRound();

private:
	// ---- local geometry ----
	void BuildGeometry();
	void BuildAtmosphere();
	void BuildRoomZones();
	UStaticMeshComponent* Box(const FVector& Center, const FVector& Size, const FLinearColor& Color, const FRotator& Rot = FRotator::ZeroRotator, UStaticMesh* Mesh = nullptr, bool bCollide = true);
	void WallX(float Y, float X0, float X1, const TArray<float>& Openings, const FLinearColor& Color, float OpenW = 120.f, float OpenH = 220.f);
	void WallY(float X, float Y0, float Y1, const TArray<float>& Openings, const FLinearColor& Color, float OpenW = 120.f, float OpenH = 220.f);

	// ---- server gameplay ----
	void BuildGameplay();
	void SpawnPickups();
	void SpawnEntity();
	AHollowDoor* SpawnDoor(const FVector& Hinge, float Yaw, bool bLocked = false, FName Key = NAME_None);
	AHollowFlickerLight* SpawnLight(const FVector& Loc, float Lumens, const FLinearColor& Color, float Radius, bool bEmergency, bool bSwitchedOn = true, bool bFaulty = false, bool bSway = false);
	void SpawnSwitch(const FVector& Loc, float Yaw, const TArray<AHollowFlickerLight*>& Lights);
	AHollowPickup* SpawnPickup(const FVector& Loc, EHollowPickupType Type, FName Key = NAME_None, const FText& Title = FText::GetEmpty(), const FText& Body = FText::GetEmpty());
	AHollowProp* SpawnProp(const FVector& Loc, const FRotator& Rot, EHollowPropShape Shape, const FVector& Size, const FLinearColor& Color, FName Tag);
	AHollowScareTrigger* SpawnTrigger(const FVector& Center, const FVector& Extent, const TArray<FHollowScareEvent>& Events, float MinTension = 0.f, float MaxTension = 0.85f);

	struct FRoomZone
	{
		FBox Bounds;
		FString Name;
		int32 ReverbIndex = INDEX_NONE;
	};
	TArray<FRoomZone> Zones;
	int32 CurrentZone = INDEX_NONE;

	UPROPERTY(Transient) TArray<TObjectPtr<UReverbEffect>> Reverbs;
	UPROPERTY(Transient) TObjectPtr<AHollowEntity> Entity;
	FVector EntitySpawn = FVector::ZeroVector;
	int32 BoxCount = 0;
};
