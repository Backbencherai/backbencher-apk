#include "World/HollowDoor.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "Audio/HollowAudio.h"
#include "Components/StaticMeshComponent.h"
#include "Net/UnrealNetwork.h"
#include "Perception/AISense_Hearing.h"

#define LOCTEXT_NAMESPACE "Hollow"

AHollowDoor::AHollowDoor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetNetUpdateFrequency(10.f);

	Hinge = CreateDefaultSubobject<USceneComponent>(TEXT("Hinge"));
	RootComponent = Hinge;

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Leaf = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Leaf"));
	Leaf->SetupAttachment(Hinge);
	Leaf->SetCollisionProfileName(TEXT("BlockAll"));
	Leaf->SetCanEverAffectNavigation(false);	// the stalker paths through and opens doors itself
	Handle = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Handle"));
	Handle->SetupAttachment(Leaf);
	Handle->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	if (CubeMesh.Succeeded())
	{
		Leaf->SetStaticMesh(CubeMesh.Object);
		Handle->SetStaticMesh(CubeMesh.Object);
	}
}

void AHollowDoor::BeginPlay()
{
	Super::BeginPlay();
	// Leaf pivots on the hinge at local origin and extends along +X.
	Leaf->SetRelativeLocation(FVector(Width * 0.5f, 0.f, Height * 0.5f));
	Leaf->SetRelativeScale3D(FVector(Width / 100.f, 0.055f, Height / 100.f));
	Handle->SetRelativeLocation(FVector(38.f, 0.f, -2.f));	// parent-scaled space
	Handle->SetRelativeScale3D(FVector(0.08f, 3.2f, 0.02f));
	UHollowStatics::Paint(Leaf, bLocked ? FLinearColor(0.10f, 0.07f, 0.05f) : FLinearColor(0.16f, 0.11f, 0.07f));
	UHollowStatics::Paint(Handle, FLinearColor(0.3f, 0.3f, 0.28f));
}

void AHollowDoor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowDoor, bLocked);
	DOREPLIFETIME(AHollowDoor, KeyId);
	DOREPLIFETIME(AHollowDoor, TargetYaw);
}

void AHollowDoor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// Damped spring toward the target angle (sub-stepped for stability).
	const int32 Steps = 4;
	const float H = DeltaSeconds / Steps;
	for (int32 i = 0; i < Steps; ++i)
	{
		const float Accel = (TargetYaw - CurrentYaw) * Stiffness - YawVelocity * 10.f;
		YawVelocity += Accel * H;
		CurrentYaw += YawVelocity * H;
	}
	Leaf->SetRelativeRotation(FRotator(0.f, CurrentYaw, 0.f));
	// Re-apply location because rotation is about the leaf's centre; keep the hinge edge fixed.
	const float Rad = FMath::DegreesToRadians(CurrentYaw);
	Leaf->SetRelativeLocation(FVector(FMath::Cos(Rad) * Width * 0.5f, FMath::Sin(Rad) * Width * 0.5f, Height * 0.5f));
}

FText AHollowDoor::GetPrompt_Implementation(AHollowCharacter* By) const
{
	if (bLocked)
	{
		return By && By->Keys.Contains(KeyId) ? LOCTEXT("DoorUnlock", "Unlock") : LOCTEXT("DoorLocked", "Locked");
	}
	return IsOpen() ? LOCTEXT("DoorClose", "Close") : LOCTEXT("DoorOpen", "Open");
}

bool AHollowDoor::CanInteract_Implementation(AHollowCharacter* By) const
{
	return true;
}

void AHollowDoor::OpenAwayFrom(const FVector& FromLocation)
{
	const float Side = FVector::DotProduct(FromLocation - GetActorLocation(), GetActorRightVector());
	TargetYaw = Side > 0.f ? -OpenAngle : OpenAngle;
}

void AHollowDoor::Interact_Implementation(AHollowCharacter* By)
{
	if (bLocked)
	{
		if (By->Keys.Contains(KeyId))
		{
			bLocked = false;
			Multicast_DoorSound(EHollowSynth::Click, 0.8f, 0.6f);
			By->Client_Message(LOCTEXT("Unlocked", "The lock gives with a dry click."), 3.f);
		}
		else
		{
			Multicast_DoorSound(EHollowSynth::Knock, 0.35f, 1.6f);	// handle rattle
			By->Client_Message(LOCTEXT("NeedKey", "Locked. There's a pharmacy tag on the plate."), 3.f);
			UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), 0.3f, By, 900.f, FName(TEXT("Door")));
		}
		return;
	}

	Stiffness = 55.f;
	if (IsOpen())
	{
		TargetYaw = 0.f;
	}
	else
	{
		OpenAwayFrom(By->GetActorLocation());
	}
	Multicast_DoorSound(EHollowSynth::Creak, 0.8f, FMath::FRandRange(0.85f, 1.15f));
	UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), 0.35f, By, 1000.f, FName(TEXT("Door")));
}

void AHollowDoor::EntityForceOpen(const FVector& FromLocation)
{
	if (IsOpen())
	{
		return;
	}
	Stiffness = 120.f;	// shoved, not opened
	OpenAwayFrom(FromLocation);
	Multicast_DoorSound(EHollowSynth::Knock, 1.f, 0.55f);
}

void AHollowDoor::Slam()
{
	if (!IsOpen())
	{
		return;
	}
	Stiffness = 160.f;
	TargetYaw = 0.f;
	Multicast_DoorSound(EHollowSynth::Knock, 1.f, 0.7f);
}

void AHollowDoor::Multicast_DoorSound_Implementation(EHollowSynth Synth, float Volume, float Pitch)
{
	UHollowAudio::PlaySynthAt(this, Synth, GetActorLocation() + GetActorForwardVector() * Width * 0.5f + FVector(0, 0, 110.f), Volume, Pitch);
}

#undef LOCTEXT_NAMESPACE
