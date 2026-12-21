#include "World/HollowLevelBuilder.h"
#include "World/HollowDoor.h"
#include "World/HollowExitGate.h"
#include "World/HollowFlickerLight.h"
#include "World/HollowFuseBox.h"
#include "World/HollowLightSwitch.h"
#include "World/HollowPickup.h"
#include "World/HollowProp.h"
#include "World/HollowScareTrigger.h"
#include "AI/HollowEntity.h"
#include "Core/HollowStatics.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "GameFramework/PlayerStart.h"
#include "Kismet/GameplayStatics.h"
#include "EngineUtils.h"
#include "Sound/ReverbEffect.h"

#define LOCTEXT_NAMESPACE "Hollow"

namespace HollowLayout
{
	constexpr float WallH = 300.f;
	constexpr float WallT = 20.f;
	const FLinearColor Plaster(0.11f, 0.115f, 0.105f);
	const FLinearColor Tile(0.2f, 0.22f, 0.21f);
	const FLinearColor Floor(0.05f, 0.052f, 0.048f);
	const FLinearColor Ceiling(0.075f, 0.075f, 0.07f);
	const FLinearColor Wood(0.13f, 0.075f, 0.04f);
	const FLinearColor Metal(0.17f, 0.18f, 0.19f);
	const FLinearColor Linen(0.4f, 0.38f, 0.33f);
	const FLinearColor Rust(0.19f, 0.085f, 0.045f);
	const FLinearColor Paper(0.5f, 0.48f, 0.42f);
	const FLinearColor Red(1.f, 0.1f, 0.06f);
	const FLinearColor Warm(1.f, 0.82f, 0.62f);
	const FLinearColor Cold(0.55f, 0.7f, 1.f);
}
using namespace HollowLayout;

AHollowLevelBuilder::AHollowLevelBuilder()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	bAlwaysRelevant = true;
	USceneComponent* Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Root->SetMobility(EComponentMobility::Static);
	RootComponent = Root;
}

void AHollowLevelBuilder::BeginPlay()
{
	Super::BeginPlay();
	BuildGeometry();
	if (GetNetMode() != NM_DedicatedServer)
	{
		BuildAtmosphere();
		BuildRoomZones();
	}
	if (HasAuthority())
	{
		BuildGameplay();
	}
	UE_LOG(LogTemp, Log, TEXT("HollowLevelBuilder: built %d geometry pieces."), BoxCount);
}

// ---------------------------------------------------------------------------
// Geometry (every machine)
// ---------------------------------------------------------------------------

UStaticMeshComponent* AHollowLevelBuilder::Box(const FVector& Center, const FVector& Size, const FLinearColor& Color, const FRotator& Rot, UStaticMesh* Mesh, bool bCollide)
{
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, *FString::Printf(TEXT("Geo_%d"), BoxCount++));
	C->SetMobility(EComponentMobility::Static);
	C->SetStaticMesh(Mesh ? Mesh : UHollowStatics::Cube());
	C->SetupAttachment(RootComponent);
	C->SetRelativeLocationAndRotation(Center, Rot);
	C->SetRelativeScale3D(Size / 100.f);
	if (bCollide)
	{
		C->SetCollisionProfileName(TEXT("BlockAll"));
	}
	else
	{
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
	C->RegisterComponent();
	UHollowStatics::Paint(C, Color);
	return C;
}

void AHollowLevelBuilder::WallX(float Y, float X0, float X1, const TArray<float>& Openings, const FLinearColor& Color, float OpenW, float OpenH)
{
	TArray<float> Sorted = Openings;
	Sorted.Sort();
	float Cursor = X0;
	for (float D : Sorted)
	{
		const float A = D - OpenW * 0.5f;
		if (A > Cursor)
		{
			Box(FVector((Cursor + A) * 0.5f, Y, WallH * 0.5f), FVector(A - Cursor, WallT, WallH), Color);
		}
		Box(FVector(D, Y, (OpenH + WallH) * 0.5f), FVector(OpenW, WallT, WallH - OpenH), Color);	// lintel
		Cursor = D + OpenW * 0.5f;
	}
	if (X1 > Cursor)
	{
		Box(FVector((Cursor + X1) * 0.5f, Y, WallH * 0.5f), FVector(X1 - Cursor, WallT, WallH), Color);
	}
}

void AHollowLevelBuilder::WallY(float X, float Y0, float Y1, const TArray<float>& Openings, const FLinearColor& Color, float OpenW, float OpenH)
{
	TArray<float> Sorted = Openings;
	Sorted.Sort();
	float Cursor = Y0;
	for (float D : Sorted)
	{
		const float A = D - OpenW * 0.5f;
		if (A > Cursor)
		{
			Box(FVector(X, (Cursor + A) * 0.5f, WallH * 0.5f), FVector(WallT, A - Cursor, WallH), Color);
		}
		Box(FVector(X, D, (OpenH + WallH) * 0.5f), FVector(WallT, OpenW, WallH - OpenH), Color);
		Cursor = D + OpenW * 0.5f;
	}
	if (Y1 > Cursor)
	{
		Box(FVector(X, (Cursor + Y1) * 0.5f, WallH * 0.5f), FVector(WallT, Y1 - Cursor, WallH), Color);
	}
}

void AHollowLevelBuilder::BuildGeometry()
{
	UStaticMesh* Cyl = UHollowStatics::Cylinder();

	// Floor / ceiling slabs.
	Box(FVector(1600.f, 0.f, -10.f), FVector(4840.f, 1540.f, 20.f), Floor);
	Box(FVector(1600.f, 0.f, WallH + 10.f), FVector(4840.f, 1540.f, 20.f), Ceiling);

	// Reception.
	WallY(-800.f, -400.f, 400.f, {}, Plaster);
	WallX(400.f, -800.f, 0.f, {}, Plaster);
	WallX(-400.f, -800.f, 0.f, {}, Plaster);
	WallY(0.f, 150.f, 750.f, {}, Plaster);
	WallY(0.f, -400.f, -150.f, {}, Plaster);

	// Corridor.
	WallX(150.f, 0.f, 3600.f, { 400.f, 1400.f, 2400.f }, Plaster);
	WallX(-150.f, 0.f, 3600.f, { 800.f, 1800.f, 2800.f }, Plaster);
	WallY(3600.f, -150.f, 150.f, { 0.f }, Plaster, 200.f, 240.f);

	// North rooms (Ward A, Pharmacy, Records).
	WallX(750.f, 0.f, 2800.f, {}, Plaster);
	for (float X : { 800.f, 1000.f, 1800.f, 2000.f, 2800.f })
	{
		WallY(X, 150.f, 750.f, {}, Plaster);
	}

	// South rooms (Washroom, Generator, Morgue).
	WallX(-750.f, 400.f, 3200.f, {}, Tile);
	for (float X : { 400.f, 1200.f, 1400.f, 2200.f, 2400.f, 3200.f })
	{
		WallY(X, -750.f, -150.f, {}, Tile);
	}

	// Exit vestibule.
	WallX(150.f, 3600.f, 4000.f, {}, Plaster);
	WallX(-150.f, 3600.f, 4000.f, {}, Plaster);
	WallY(4000.f, -150.f, 150.f, {}, Plaster);

	// ---- Set dressing: environmental storytelling built from primitives ----
	// Reception: desk, benches, a toppled chair, a fallen ceiling tile.
	Box(FVector(-450.f, -200.f, 50.f), FVector(250.f, 70.f, 100.f), Wood);
	Box(FVector(-700.f, 250.f, 22.f), FVector(60.f, 220.f, 44.f), Wood);
	Box(FVector(-700.f, -250.f, 22.f), FVector(60.f, 220.f, 44.f), Wood);
	Box(FVector(-300.f, 120.f, 25.f), FVector(45.f, 45.f, 8.f), Wood, FRotator(70.f, 30.f, 0.f));
	Box(FVector(-300.f, 150.f, 18.f), FVector(45.f, 6.f, 50.f), Wood, FRotator(0.f, 30.f, 80.f));
	Box(FVector(-200.f, -60.f, 4.f), FVector(120.f, 60.f, 3.f), Ceiling, FRotator(4.f, 20.f, 2.f));
	Box(FVector(-200.f, -60.f, WallH - 2.f), FVector(120.f, 60.f, 4.f), FLinearColor(0.01f, 0.01f, 0.01f), FRotator::ZeroRotator, nullptr, false); // the hole it fell from

	// Ward A (N1): beds, one flipped; bedside tables.
	for (int32 i = 0; i < 3; ++i)
	{
		const float X = 150.f + i * 250.f;
		const bool bFlipped = i == 2;
		Box(FVector(X, 600.f, bFlipped ? 45.f : 30.f), FVector(90.f, 200.f, 15.f), Metal, bFlipped ? FRotator(0.f, 8.f, 75.f) : FRotator::ZeroRotator);
		if (!bFlipped)
		{
			Box(FVector(X, 600.f, 45.f), FVector(85.f, 190.f, 14.f), Linen);
			Box(FVector(X, 700.f, 70.f), FVector(90.f, 6.f, 80.f), Metal);
		}
	}
	Box(FVector(520.f, 690.f, 30.f), FVector(40.f, 40.f, 60.f), Wood);
	Box(FVector(80.f, 300.f, 100.f), FVector(30.f, 80.f, 200.f), Linen, FRotator(0.f, 0.f, 0.f)); // privacy curtain

	// Pharmacy (N2): shelving and counter.
	Box(FVector(1400.f, 720.f, 100.f), FVector(600.f, 40.f, 200.f), Wood);
	for (float Z : { 50.f, 100.f, 150.f })
	{
		Box(FVector(1400.f, 690.f, Z), FVector(590.f, 30.f, 3.f), Wood);
	}
	Box(FVector(1250.f, 400.f, 45.f), FVector(150.f, 60.f, 90.f), Wood);
	for (int32 i = 0; i < 6; ++i)
	{
		Box(FVector(1180.f + i * 80.f, 600.f + (i % 2) * 30.f, 3.f), FVector(10.f, 10.f, 16.f), Paper, FRotator(90.f, i * 37.f, 0.f), Cyl, false); // spilled bottles
	}

	// Records (N3): desk, filing cabinets, scattered paper.
	Box(FVector(2400.f, 600.f, 38.f), FVector(160.f, 80.f, 76.f), Wood);
	for (int32 i = 0; i < 4; ++i)
	{
		Box(FVector(2080.f, 260.f + i * 110.f, 70.f), FVector(60.f, 90.f, 140.f), Metal, FRotator(0.f, 0.f, i == 2 ? 6.f : 0.f));
	}
	for (int32 i = 0; i < 10; ++i)
	{
		Box(FVector(2250.f + (i * 53) % 300, 300.f + (i * 71) % 300, 0.6f), FVector(21.f, 29.f, 0.4f), Paper, FRotator(0.f, i * 41.f, 0.f), nullptr, false);
	}

	// Washroom (S1): stalls.
	for (int32 i = 0; i < 3; ++i)
	{
		const float X = 550.f + i * 180.f;
		Box(FVector(X, -600.f, 95.f), FVector(6.f, 300.f, 190.f), Tile);
	}
	Box(FVector(1080.f, -600.f, 85.f), FVector(60.f, 250.f, 10.f), Tile); // sink counter
	Box(FVector(950.f, -700.f, 50.f), FVector(80.f, 40.f, 100.f), Metal);

	// Generator room (S2): generator and pipes.
	Box(FVector(1900.f, -520.f, 75.f), FVector(180.f, 120.f, 150.f), Rust);
	for (int32 i = 0; i < 3; ++i)
	{
		Box(FVector(1800.f, -735.f, 200.f + i * 25.f), FVector(16.f, 16.f, 800.f), Metal, FRotator(90.f, 0.f, 0.f), Cyl);
	}

	// Morgue (S3): slabs and drawer wall.
	for (int32 i = 0; i < 3; ++i)
	{
		Box(FVector(2600.f + (i == 2 ? 300.f : 0.f), i == 1 ? -350.f : -600.f, 45.f), FVector(200.f, 80.f, 90.f), Metal);
	}
	for (int32 Row = 0; Row < 3; ++Row)
	{
		for (int32 Col = 0; Col < 6; ++Col)
		{
			Box(FVector(2480.f + Col * 120.f, -735.f, 50.f + Row * 70.f), FVector(110.f, 20.f, 62.f), Metal);
		}
	}
	Box(FVector(2620.f, -735.f, 120.f), FVector(110.f, 120.f, 62.f), Metal, FRotator(0.f, 0.f, 0.f)); // one drawer left open
}

void AHollowLevelBuilder::BuildAtmosphere()
{
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

	// Volumetric fog: thin, dark, catches the torch beam.
	if (AExponentialHeightFog* Fog = GetWorld()->SpawnActor<AExponentialHeightFog>(AExponentialHeightFog::StaticClass(), FTransform(FVector(0, 0, 0)), P))
	{
		UExponentialHeightFogComponent* F = Fog->GetComponent();
		F->SetFogDensity(0.03f);
		F->SetFogHeightFalloff(0.15f);
		F->SetFogInscatteringColor(FLinearColor(0.004f, 0.005f, 0.007f));
		F->SetVolumetricFog(true);
		F->SetVolumetricFogScatteringDistribution(0.75f);
		F->SetVolumetricFogExtinctionScale(1.6f);
		F->SetVolumetricFogAlbedo(FColor(200, 205, 210));
	}

	// Global post-process: a narrow exposure range so dark stays dark (no auto-exposure "night vision")
	// but blacks are lifted a hair so you can still read silhouettes.
	if (APostProcessVolume* PPV = GetWorld()->SpawnActor<APostProcessVolume>(APostProcessVolume::StaticClass(), FTransform::Identity, P))
	{
		PPV->bUnbound = true;
		FPostProcessSettings& S = PPV->Settings;
		S.bOverride_AutoExposureMethod = true;          S.AutoExposureMethod = EAutoExposureMethod::AEM_Histogram;
		S.bOverride_AutoExposureMinBrightness = true;   S.AutoExposureMinBrightness = -1.5f;
		S.bOverride_AutoExposureMaxBrightness = true;   S.AutoExposureMaxBrightness = 2.0f;
		S.bOverride_AutoExposureBias = true;            S.AutoExposureBias = 0.3f;
		S.bOverride_AutoExposureSpeedUp = true;         S.AutoExposureSpeedUp = 1.2f;
		S.bOverride_AutoExposureSpeedDown = true;       S.AutoExposureSpeedDown = 0.6f;
		S.bOverride_BloomIntensity = true;              S.BloomIntensity = 0.4f;
		S.bOverride_ColorSaturation = true;             S.ColorSaturation = FVector4(0.8f, 0.82f, 0.88f, 1.f);
		S.bOverride_ColorContrast = true;               S.ColorContrast = FVector4(1.06f, 1.06f, 1.06f, 1.f);
		S.bOverride_ColorOffsetShadows = true;          S.ColorOffsetShadows = FVector4(0.002f, 0.0025f, 0.004f, 0.f);
		S.bOverride_SceneColorTint = true;              S.SceneColorTint = FLinearColor(0.96f, 0.98f, 1.f);
		S.bOverride_MotionBlurAmount = true;            S.MotionBlurAmount = 0.25f;
		S.bOverride_DynamicGlobalIlluminationMethod = true; S.DynamicGlobalIlluminationMethod = EDynamicGlobalIlluminationMethod::Lumen;
		S.bOverride_ReflectionMethod = true;            S.ReflectionMethod = EReflectionMethod::Lumen;
		S.bOverride_LumenSceneLightingQuality = true;   S.LumenSceneLightingQuality = 1.f;
		S.bOverride_LumenFinalGatherQuality = true;     S.LumenFinalGatherQuality = 1.5f;	// fewer GI "boils" in the dark
	}
}

void AHollowLevelBuilder::BuildRoomZones()
{
	auto MakeReverb = [this](float Decay, float Density, float Diffusion, float HFRatio, float Reflections, float Gain)
	{
		UReverbEffect* R = NewObject<UReverbEffect>(this);
		R->DecayTime = Decay;
		R->Density = Density;
		R->Diffusion = Diffusion;
		R->DecayHFRatio = HFRatio;
		R->ReflectionsGain = Reflections;
		R->Gain = Gain;
		R->GainHF = 0.6f;
		return Reverbs.Add(R);
	};
	const int32 RvMedium = MakeReverb(1.3f, 0.8f, 0.9f, 0.7f, 0.15f, 0.35f);
	const int32 RvCorridor = MakeReverb(1.9f, 1.f, 0.7f, 0.6f, 0.3f, 0.4f);
	const int32 RvTiled = MakeReverb(2.4f, 1.f, 1.f, 0.9f, 0.5f, 0.45f);
	const int32 RvCold = MakeReverb(3.0f, 0.6f, 0.5f, 0.8f, 0.4f, 0.4f);
	const int32 RvSmall = MakeReverb(0.6f, 1.f, 1.f, 0.5f, 0.1f, 0.3f);

	auto Zone = [this](float X0, float X1, float Y0, float Y1, const TCHAR* Name, int32 Reverb)
	{
		FRoomZone Z;
		Z.Bounds = FBox(FVector(X0, Y0, -50.f), FVector(X1, Y1, WallH + 50.f));
		Z.Name = Name;
		Z.ReverbIndex = Reverb;
		Zones.Add(Z);
	};
	Zone(-800.f, 0.f, -400.f, 400.f, TEXT("Reception"), RvMedium);
	Zone(0.f, 3600.f, -150.f, 150.f, TEXT("Corridor"), RvCorridor);
	Zone(0.f, 800.f, 150.f, 750.f, TEXT("Ward A"), RvMedium);
	Zone(1000.f, 1800.f, 150.f, 750.f, TEXT("Pharmacy"), RvSmall);
	Zone(2000.f, 2800.f, 150.f, 750.f, TEXT("Records"), RvSmall);
	Zone(400.f, 1200.f, -750.f, -150.f, TEXT("Washroom"), RvTiled);
	Zone(1400.f, 2200.f, -750.f, -150.f, TEXT("Generator"), RvTiled);
	Zone(2400.f, 3200.f, -750.f, -150.f, TEXT("Morgue"), RvCold);
	Zone(3600.f, 4000.f, -150.f, 150.f, TEXT("Exit"), RvMedium);
}

void AHollowLevelBuilder::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (GetNetMode() == NM_DedicatedServer)
	{
		return;
	}
	const APawn* Pawn = UGameplayStatics::GetPlayerPawn(this, 0);
	if (!Pawn)
	{
		return;
	}
	int32 Found = INDEX_NONE;
	for (int32 i = 0; i < Zones.Num(); ++i)
	{
		if (Zones[i].Bounds.IsInside(Pawn->GetActorLocation()))
		{
			Found = i;
			break;
		}
	}
	if (Found != CurrentZone)
	{
		CurrentZone = Found;
		if (Found != INDEX_NONE && Reverbs.IsValidIndex(Zones[Found].ReverbIndex))
		{
			UGameplayStatics::ActivateReverbEffect(this, Reverbs[Zones[Found].ReverbIndex], TEXT("HollowRoom"), 1.f, 0.9f, 0.6f);
		}
	}
}

// ---------------------------------------------------------------------------
// Gameplay actors (server)
// ---------------------------------------------------------------------------

AHollowDoor* AHollowLevelBuilder::SpawnDoor(const FVector& Hinge, float Yaw, bool bLocked, FName Key)
{
	AHollowDoor* D = GetWorld()->SpawnActorDeferred<AHollowDoor>(AHollowDoor::StaticClass(), FTransform(FRotator(0.f, Yaw, 0.f), Hinge), nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	D->bLocked = bLocked;
	D->KeyId = Key;
	D->FinishSpawning(FTransform(FRotator(0.f, Yaw, 0.f), Hinge));
	return D;
}

AHollowFlickerLight* AHollowLevelBuilder::SpawnLight(const FVector& Loc, float Lumens, const FLinearColor& Color, float Radius, bool bEmergency, bool bSwitchedOn, bool bFaulty, bool bSway)
{
	const FTransform T(Loc);
	AHollowFlickerLight* L = GetWorld()->SpawnActorDeferred<AHollowFlickerLight>(AHollowFlickerLight::StaticClass(), T, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	L->Lumens = Lumens;
	L->Color = Color;
	L->Radius = Radius;
	L->bEmergency = bEmergency;
	L->bFaulty = bFaulty;
	L->bSway = bSway;
	L->SetSwitchedOn(bSwitchedOn);
	L->FinishSpawning(T);
	return L;
}

void AHollowLevelBuilder::SpawnSwitch(const FVector& Loc, float Yaw, const TArray<AHollowFlickerLight*>& Lights)
{
	const FTransform T(FRotator(0.f, Yaw, 0.f), Loc);
	AHollowLightSwitch* S = GetWorld()->SpawnActorDeferred<AHollowLightSwitch>(AHollowLightSwitch::StaticClass(), T, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	for (AHollowFlickerLight* L : Lights)
	{
		S->Lights.Add(L);
	}
	S->FinishSpawning(T);
}

AHollowPickup* AHollowLevelBuilder::SpawnPickup(const FVector& Loc, EHollowPickupType Type, FName Key, const FText& Title, const FText& Body)
{
	const FTransform T(FRotator(0.f, FMath::FRandRange(-30.f, 30.f), 0.f), Loc);
	AHollowPickup* P = GetWorld()->SpawnActorDeferred<AHollowPickup>(AHollowPickup::StaticClass(), T, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	P->Type = Type;
	P->KeyId = Key;
	P->NoteTitle = Title;
	P->NoteBody = Body;
	P->FinishSpawning(T);
	return P;
}

AHollowProp* AHollowLevelBuilder::SpawnProp(const FVector& Loc, const FRotator& Rot, EHollowPropShape Shape, const FVector& Size, const FLinearColor& Color, FName Tag)
{
	const FTransform T(Rot, Loc);
	AHollowProp* P = GetWorld()->SpawnActorDeferred<AHollowProp>(AHollowProp::StaticClass(), T, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	P->Setup(Shape, Size / 100.f, Color);
	if (!Tag.IsNone())
	{
		P->Tags.Add(Tag);
	}
	P->FinishSpawning(T);
	return P;
}

AHollowScareTrigger* AHollowLevelBuilder::SpawnTrigger(const FVector& Center, const FVector& Extent, const TArray<FHollowScareEvent>& Events, float MinTension, float MaxTension)
{
	const FTransform T(Center);
	AHollowScareTrigger* Tr = GetWorld()->SpawnActorDeferred<AHollowScareTrigger>(AHollowScareTrigger::StaticClass(), T, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	Tr->InlineEvents = Events;
	Tr->MinTension = MinTension;
	Tr->MaxTension = MaxTension;
	Tr->FinishSpawning(T);
	Tr->Volume->SetBoxExtent(Extent);
	return Tr;
}

void AHollowLevelBuilder::BuildGameplay()
{
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

	// Player starts in reception, facing the corridor.
	for (const FVector& L : { FVector(-550, -100, 100), FVector(-550, 100, 100), FVector(-400, -260, 100),
		FVector(-400, 260, 100), FVector(-680, 0, 100), FVector(-300, 0, 100) })
	{
		GetWorld()->SpawnActor<APlayerStart>(APlayerStart::StaticClass(), L, FRotator::ZeroRotator, P);
	}

	// Doors (hinges sit 5 cm inside each 120 cm opening).
	SpawnDoor(FVector(345.f, 150.f, 0.f), 0.f);
	SpawnDoor(FVector(1345.f, 150.f, 0.f), 0.f, true, TEXT("PharmacyKey"));
	SpawnDoor(FVector(2345.f, 150.f, 0.f), 0.f);
	SpawnDoor(FVector(745.f, -150.f, 0.f), 0.f);
	SpawnDoor(FVector(1745.f, -150.f, 0.f), 0.f);
	SpawnDoor(FVector(2745.f, -150.f, 0.f), 0.f);

	// --- Lighting plan: before power, only scattered emergency practicals. ---
	SpawnLight(FVector(-400, 0, 282), 110.f, Red, 750.f, true);
	AHollowFlickerLight* RecMain = SpawnLight(FVector(-400, 0, 286), 1200.f, Warm, 1100.f, false, true, true);

	TArray<AHollowFlickerLight*> CorridorLights;
	for (float X : { 300.f, 900.f, 1500.f, 2100.f, 2700.f, 3300.f })
	{
		CorridorLights.Add(SpawnLight(FVector(X, 0, 286), 850.f, Warm, 900.f, false, true, X == 1500.f || X == 2700.f));
	}
	SpawnLight(FVector(1800, 0, 290), 170.f, FLinearColor(1.f, 0.55f, 0.2f), 700.f, true, true, true, true);	// swinging amber lamp
	SpawnLight(FVector(3560, 0, 262), 55.f, FLinearColor(0.1f, 1.f, 0.3f), 450.f, true);	// EXIT sign glow
	SpawnLight(FVector(3850, 0, 280), 380.f, FLinearColor(0.45f, 0.55f, 0.9f), 800.f, true);	// moonlight past the gate
	SpawnSwitch(FVector(-12.f, 200.f, 140.f), 180.f, { RecMain });
	SpawnSwitch(FVector(-12.f, 240.f, 140.f), 180.f, CorridorLights);

	struct FRoomDef { float DoorX; float CenterX; float CenterY; bool bNorth; FLinearColor Emergency; float EmLumens; bool bEmFaulty; };
	const FRoomDef Rooms[] = {
		{ 400.f, 400.f, 450.f, true, Red, 70.f, false },	// Ward A
		{ 1400.f, 1400.f, 450.f, true, Red, 0.f, false },	// Pharmacy: pitch black
		{ 2400.f, 2400.f, 450.f, true, Warm, 0.f, false },	// Records: desk lamp below
		{ 800.f, 800.f, -450.f, false, Cold, 60.f, true },	// Washroom
		{ 1800.f, 1800.f, -450.f, false, Red, 100.f, false },	// Generator
		{ 2800.f, 2800.f, -450.f, false, Cold, 80.f, true },	// Morgue
	};
	for (const FRoomDef& R : Rooms)
	{
		AHollowFlickerLight* Main = SpawnLight(FVector(R.CenterX, R.CenterY, 286), 800.f, Warm, 900.f, false, false, false);
		if (R.EmLumens > 0.f)
		{
			SpawnLight(FVector(R.CenterX + 250.f, R.CenterY + (R.bNorth ? 200.f : -200.f), 270), R.EmLumens, R.Emergency, 650.f, true, true, R.bEmFaulty);
		}
		const float SwitchY = R.bNorth ? 162.f : -162.f;
		SpawnSwitch(FVector(R.DoorX + 95.f, SwitchY, 140.f), R.bNorth ? 90.f : -90.f, { Main });
	}
	SpawnLight(FVector(2440, 560, 100), 140.f, Warm, 500.f, true);	// battery desk lamp: someone was here

	// Objective and exit.
	GetWorld()->SpawnActor<AHollowFuseBox>(AHollowFuseBox::StaticClass(), FVector(1423.f, -450.f, 120.f), FRotator::ZeroRotator, P);
	GetWorld()->SpawnActor<AHollowExitGate>(AHollowExitGate::StaticClass(), FVector(3600.f, 0.f, 0.f), FRotator::ZeroRotator, P);

	// Props the Director can move while nobody is looking.
	SpawnProp(FVector(1650, 60, 45), FRotator(0, 4, 0), EHollowPropShape::Cube, FVector(200, 70, 90), Metal, TEXT("Shift_Gurney"));
	SpawnProp(FVector(2950, -80, 45), FRotator(0, 25, 0), EHollowPropShape::Cube, FVector(60, 60, 90), Metal, TEXT("Shift_Chair"));

	// --- Data-driven scare beats (the tension curve, in space) ---
	{
		FHollowScareEvent Knock = FHollowScareEvent::Make(EHollowScareType::SoundAt);
		Knock.Synth = EHollowSynth::Knock; Knock.Offset = FVector(2850, 0, 0); Knock.Pitch = 0.9f;
		SpawnTrigger(FVector(150, 0, 120), FVector(80, 150, 120), { Knock }, 0.f, 1.f);
	}
	{
		FHollowScareEvent Flicker = FHollowScareEvent::Make(EHollowScareType::LightsFlicker);
		Flicker.Offset = FVector(300, 0, 0); Flicker.Radius = 1000.f; Flicker.Duration = 2.5f;
		FHollowScareEvent Figure = FHollowScareEvent::Make(EHollowScareType::Silhouette, 0.3f);
		Figure.Offset = FVector(2000, 0, -120); Figure.Duration = 5.f;
		FHollowScareEvent Sting = FHollowScareEvent::Make(EHollowScareType::Stinger2D, 0.8f);
		Sting.Synth = EHollowSynth::Stinger; Sting.Volume = 0.3f;
		SpawnTrigger(FVector(1300, 0, 120), FVector(60, 150, 120), { Flicker, Figure, Sting }, 0.f, 0.7f);
	}
	{
		FHollowScareEvent Slam = FHollowScareEvent::Make(EHollowScareType::DoorSlam, 2.f);
		Slam.Offset = FVector(0, -200, 0); Slam.Radius = 300.f;
		FHollowScareEvent Whisper = FHollowScareEvent::Make(EHollowScareType::SoundAt, 3.2f);
		Whisper.Synth = EHollowSynth::Whisper; Whisper.Offset = FVector(300, 150, 0); Whisper.Volume = 0.5f;
		SpawnTrigger(FVector(2400, 350, 120), FVector(150, 100, 120), { Slam, Whisper });
	}
	{
		FHollowScareEvent Dark = FHollowScareEvent::Make(EHollowScareType::Blackout, 0.5f);
		Dark.Offset = FVector(0, -150, 0); Dark.Radius = 600.f; Dark.Duration = 6.f;
		FHollowScareEvent Creak = FHollowScareEvent::Make(EHollowScareType::SoundAt, 2.f);
		Creak.Synth = EHollowSynth::Creak; Creak.Offset = FVector(-200, -350, 0); Creak.Volume = 0.8f;
		FHollowScareEvent Shift = FHollowScareEvent::Make(EHollowScareType::GeometryShift, 4.f);
		Shift.TargetTag = TEXT("Shift_Gurney"); Shift.ShiftOffset = FVector(-60, -70, 0); Shift.ShiftRotation = FRotator(0, 35, 0);
		SpawnTrigger(FVector(2800, -300, 120), FVector(150, 100, 120), { Dark, Creak, Shift });
	}
	{
		FHollowScareEvent Steps = FHollowScareEvent::Make(EHollowScareType::SoundAt, 1.5f);
		Steps.Synth = EHollowSynth::Footstep; Steps.Pitch = 0.55f; Steps.Offset = FVector(900, -300, -100);
		FHollowScareEvent Lure = FHollowScareEvent::Make(EHollowScareType::LureEntity, 6.f);
		Lure.Offset = FVector(0, -300, -120);
		SpawnTrigger(FVector(1400, 300, 120), FVector(150, 100, 120), { Steps, Lure }, 0.f, 0.9f);
	}
	{
		FHollowScareEvent StallKnock = FHollowScareEvent::Make(EHollowScareType::SoundAt, 0.8f);
		StallKnock.Synth = EHollowSynth::Knock; StallKnock.Offset = FVector(-140, -350, -40); StallKnock.Volume = 0.7f; StallKnock.Pitch = 1.2f;
		FHollowScareEvent Flick = FHollowScareEvent::Make(EHollowScareType::LightsFlicker);
		Flick.Radius = 500.f; Flick.Duration = 1.5f;
		FHollowScareEvent Shift = FHollowScareEvent::Make(EHollowScareType::GeometryShift, 3.f);
		Shift.TargetTag = TEXT("Shift_Chair"); Shift.ShiftOffset = FVector(-500, 60, 0); Shift.ShiftRotation = FRotator(0, 160, 0);
		SpawnTrigger(FVector(800, -300, 120), FVector(150, 100, 120), { StallKnock, Flick, Shift });
	}

	SpawnPickups();
	SpawnEntity();
}

void AHollowLevelBuilder::SpawnPickups()
{
	SpawnPickup(FVector(150, 600, 61), EHollowPickupType::Fuse);
	SpawnPickup(FVector(2600, -600, 99), EHollowPickupType::Fuse);
	SpawnPickup(FVector(1250, 400, 99), EHollowPickupType::Fuse);
	SpawnPickup(FVector(2370, 610, 78), EHollowPickupType::Key, TEXT("PharmacyKey"), LOCTEXT("KeyName", "Pharmacy key"));
	SpawnPickup(FVector(-420, -200, 106), EHollowPickupType::Battery);
	SpawnPickup(FVector(950, -700, 106), EHollowPickupType::Battery);

	SpawnPickup(FVector(-480, -185, 100.5f), EHollowPickupType::Note, NAME_None,
		LOCTEXT("Note1Title", "NIGHT SHIFT LOG - Ashgrove Clinic"),
		LOCTEXT("Note1Body",
			"02:10  Power out again. Somebody pulled the fuses.\n"
			"02:40  Patient 14 humming through the wall.\n"
			"       Stopped when we stopped talking.\n"
			"03:15  Nobody speaks above a whisper on the ward now.\n"
			"03:16  I heard my name from the morgue.\n"
			"03:17  Do not answer it."));
	SpawnPickup(FVector(520, 690, 60.5f), EHollowPickupType::Note, NAME_None,
		LOCTEXT("Note2Title", "PATIENT 14 - chart, back page"),
		LOCTEXT("Note2Body",
			"It doesn't see well. It listens.\n"
			"It came every time Dr. Hale raised her voice.\n"
			"It hates a light in its face, and it will back away -\n"
			"but only when it isn't hungry.\n"
			"Close the doors behind you. It has to stop and push."));
	SpawnPickup(FVector(2440, 585, 77), EHollowPickupType::Note, NAME_None,
		LOCTEXT("Note3Title", "MEMO - DO NOT CIRCULATE"),
		LOCTEXT("Note3Body",
			"Three fuses were removed from the main panel.\n"
			"Ward A. The morgue. The last is locked in the pharmacy.\n"
			"The pharmacy key is in this office. It always was.\n\n"
			"One of the night staff keeps tearing out the wiring\n"
			"and walking it toward us. I don't know which one."));
	SpawnPickup(FVector(2600, -350, 90.5f), EHollowPickupType::Note, NAME_None,
		LOCTEXT("Note4Title", "Scratched into the steel"),
		LOCTEXT("Note4Body",
			"ONE OF US IS NOT ONE OF US\n"
			"IT SPEAKS THROUGH THEM\n"
			"WATCH WHO IS ALWAYS NEAR THE FUSE BOX\n"
			"WATCH WHO WHISPERS WHEN IT TURNS"));
}

void AHollowLevelBuilder::SpawnEntity()
{
	EntitySpawn = FVector(3100.f, -450.f, 115.f);
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	Entity = GetWorld()->SpawnActor<AHollowEntity>(AHollowEntity::StaticClass(), EntitySpawn, FRotator(0.f, 180.f, 0.f), P);
}

void AHollowLevelBuilder::ResetRound()
{
	for (TActorIterator<AHollowPickup> It(GetWorld()); It; ++It)
	{
		It->Destroy();
	}
	SpawnPickups();
	if (Entity)
	{
		Entity->TeleportTo(EntitySpawn, FRotator(0.f, 180.f, 0.f));
	}
}

#undef LOCTEXT_NAMESPACE
