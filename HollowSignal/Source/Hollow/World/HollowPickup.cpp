#include "World/HollowPickup.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowFlashlightComponent.h"
#include "Core/HollowStatics.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Net/UnrealNetwork.h"

#define LOCTEXT_NAMESPACE "Hollow"

AHollowPickup::AHollowPickup()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	RootComponent = Mesh;
	Mesh->SetCollisionProfileName(TEXT("BlockAllDynamic"));
	Mesh->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeMesh.Succeeded())
	{
		Mesh->SetStaticMesh(CubeMesh.Object);
	}

	Glint = CreateDefaultSubobject<UPointLightComponent>(TEXT("Glint"));
	Glint->SetupAttachment(Mesh);
	Glint->IntensityUnits = ELightUnits::Lumens;
	Glint->Intensity = 3.f;
	Glint->AttenuationRadius = 70.f;
	Glint->CastShadows = false;
	Glint->SetAbsolute(false, false, true);
}

void AHollowPickup::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowPickup, Type);
	DOREPLIFETIME(AHollowPickup, KeyId);
}

void AHollowPickup::BeginPlay()
{
	Super::BeginPlay();
	FVector Scale(0.2f);
	FLinearColor Color(0.5f, 0.5f, 0.5f);
	FLinearColor GlintColor(1.f, 0.85f, 0.6f);
	switch (Type)
	{
	case EHollowPickupType::Key:     Scale = FVector(0.09f, 0.03f, 0.015f); Color = FLinearColor(0.55f, 0.45f, 0.2f); break;
	case EHollowPickupType::Fuse:    Scale = FVector(0.06f, 0.06f, 0.16f);  Color = FLinearColor(0.6f, 0.08f, 0.05f); GlintColor = FLinearColor(1.f, 0.4f, 0.3f); break;
	case EHollowPickupType::Battery: Scale = FVector(0.05f, 0.05f, 0.1f);   Color = FLinearColor(0.15f, 0.3f, 0.15f); break;
	case EHollowPickupType::Note:    Scale = FVector(0.21f, 0.15f, 0.004f); Color = FLinearColor(0.62f, 0.6f, 0.52f); Glint->SetIntensity(1.5f); break;
	}
	Mesh->SetWorldScale3D(Scale);
	Glint->SetLightColor(GlintColor);
	UHollowStatics::Paint(Mesh, Color);
}

void AHollowPickup::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// Slow, subtle breathing glint.
	const float T = GetWorld()->GetTimeSeconds();
	const float Base = Type == EHollowPickupType::Note ? 1.5f : 3.f;
	Glint->SetIntensity(Base * (0.6f + 0.4f * FMath::Sin(T * 1.7f + GetUniqueID())));
}

FText AHollowPickup::GetPrompt_Implementation(AHollowCharacter* By) const
{
	switch (Type)
	{
	case EHollowPickupType::Key:     return LOCTEXT("TakeKey", "Take key");
	case EHollowPickupType::Fuse:    return LOCTEXT("TakeFuse", "Take fuse");
	case EHollowPickupType::Battery: return LOCTEXT("TakeBattery", "Take batteries");
	default:                         return LOCTEXT("ReadNote", "Read");
	}
}

void AHollowPickup::Interact_Implementation(AHollowCharacter* By)
{
	switch (Type)
	{
	case EHollowPickupType::Key:
		By->Keys.AddUnique(KeyId);
		By->Client_Message(FText::Format(LOCTEXT("GotKey", "Picked up: {0}"), NoteTitle.IsEmpty() ? FText::FromName(KeyId) : NoteTitle), 3.f);
		Destroy();
		break;
	case EHollowPickupType::Fuse:
		++By->FusesCarried;
		By->Client_Message(FText::Format(LOCTEXT("GotFuse", "Fuse ({0} carried). The fuse box is in the generator room."), FText::AsNumber(By->FusesCarried)), 4.f);
		Destroy();
		break;
	case EHollowPickupType::Battery:
		By->Flashlight->AddBattery(0.55f);
		By->Client_Message(LOCTEXT("GotBattery", "Batteries. The beam steadies."), 3.f);
		Destroy();
		break;
	case EHollowPickupType::Note:
		By->Client_ShowNote(NoteTitle, NoteBody);
		break;
	}
}

#undef LOCTEXT_NAMESPACE
