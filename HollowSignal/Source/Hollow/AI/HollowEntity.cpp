#include "AI/HollowEntity.h"
#include "UObject/ConstructorHelpers.h"
#include "AI/HollowEntityController.h"
#include "Core/HollowStatics.h"
#include "Audio/HollowAudio.h"
#include "Components/AudioComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "NavigationInvokerComponent.h"
#include "Net/UnrealNetwork.h"

AHollowEntity::AHollowEntity()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	AIControllerClass = AHollowEntityController::StaticClass();
	AutoPossessAI = EAutoPossessAI::PlacedInWorldOrSpawned;

	GetCapsuleComponent()->InitCapsuleSize(36.f, 105.f);
	bUseControllerRotationYaw = false;
	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->bOrientRotationToMovement = true;
	Move->RotationRate = FRotator(0.f, 220.f, 0.f);	// slow, deliberate turns
	Move->MaxWalkSpeed = StalkSpeed;
	Move->MaxAcceleration = 700.f;
	Move->BrakingDecelerationWalking = 900.f;

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CylinderMesh(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereMesh(TEXT("/Engine/BasicShapes/Sphere.Sphere"));

	auto MakePart = [this](const TCHAR* Name, UStaticMesh* Mesh, const FVector& Loc, const FRotator& Rot, const FVector& Scale)
	{
		UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(Name);
		C->SetupAttachment(GetCapsuleComponent());
		C->SetStaticMesh(Mesh);
		C->SetRelativeLocation(Loc);
		C->SetRelativeRotation(Rot);
		C->SetRelativeScale3D(Scale);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		return C;
	};
	UStaticMesh* Cyl = CylinderMesh.Succeeded() ? CylinderMesh.Object : nullptr;
	UStaticMesh* Sph = SphereMesh.Succeeded() ? SphereMesh.Object : nullptr;
	Torso = MakePart(TEXT("Torso"), Cyl, FVector(0, 0, -5), FRotator::ZeroRotator, FVector(0.36f, 0.24f, 2.0f));
	Head = MakePart(TEXT("Head"), Sph, FVector(8, 0, 108), FRotator(-20, 0, 0), FVector(0.22f, 0.2f, 0.34f));
	ArmL = MakePart(TEXT("ArmL"), Cyl, FVector(10, -26, 10), FRotator(-8, 0, -6), FVector(0.07f, 0.07f, 1.75f));
	ArmR = MakePart(TEXT("ArmR"), Cyl, FVector(10, 26, 10), FRotator(-8, 0, 6), FVector(0.07f, 0.07f, 1.75f));

	EyeGlint = CreateDefaultSubobject<UPointLightComponent>(TEXT("EyeGlint"));
	EyeGlint->SetupAttachment(Head);
	EyeGlint->SetAbsolute(false, false, true);
	EyeGlint->SetRelativeLocation(FVector(45, 0, 5));
	EyeGlint->IntensityUnits = ELightUnits::Lumens;
	EyeGlint->Intensity = 1.2f;
	EyeGlint->AttenuationRadius = 60.f;
	EyeGlint->CastShadows = false;
	EyeGlint->SetLightColor(FLinearColor(0.9f, 0.95f, 1.f));

	NavInvoker = CreateDefaultSubobject<UNavigationInvokerComponent>(TEXT("NavInvoker"));
	NavInvoker->SetGenerationRadii(6000.f, 7000.f);
}

void AHollowEntity::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowEntity, EntityState);
}

void AHollowEntity::BeginPlay()
{
	Super::BeginPlay();
	const FLinearColor Skin(0.012f, 0.011f, 0.011f);
	UHollowStatics::Paint(Torso, Skin);
	UHollowStatics::Paint(Head, FLinearColor(0.06f, 0.055f, 0.05f));
	UHollowStatics::Paint(ArmL, Skin);
	UHollowStatics::Paint(ArmR, Skin);

	// Radio-static aura: you hear it in the walls before you see it.
	StaticLoop = UHollowAudio::AttachSynth(Head, EHollowSynth::Static, 0.35f, 1.f);
	ApplyState();
}

void AHollowEntity::EndPlay(const EEndPlayReason::Type Reason)
{
	if (StaticLoop)
	{
		StaticLoop->Stop();
	}
	Super::EndPlay(Reason);
}

void AHollowEntity::SetEntityState(EHollowEntityState NewState)
{
	if (EntityState != NewState)
	{
		EntityState = NewState;
		ApplyState();
	}
}

void AHollowEntity::OnRep_EntityState()
{
	ApplyState();
}

void AHollowEntity::ApplyState()
{
	float Speed = StalkSpeed;
	float StaticVol = 0.3f;
	switch (EntityState)
	{
	case EHollowEntityState::Dormant:     Speed = 0.f; StaticVol = 0.12f; break;
	case EHollowEntityState::Stalk:       Speed = StalkSpeed; StaticVol = 0.3f; break;
	case EHollowEntityState::Investigate: Speed = InvestigateSpeed; StaticVol = 0.4f; break;
	case EHollowEntityState::Hunt:        Speed = HuntSpeed; StaticVol = 0.9f; break;
	case EHollowEntityState::Retreat:     Speed = RetreatSpeed; StaticVol = 0.15f; break;
	}
	GetCharacterMovement()->MaxWalkSpeed = Speed;
	if (StaticLoop)
	{
		StaticLoop->AdjustVolume(0.6f, StaticVol);
	}
	if (EntityState == EHollowEntityState::Hunt && GetNetMode() != NM_DedicatedServer)
	{
		// The hunt announces itself: a deep, close sting at the entity.
		UHollowAudio::PlaySynthAt(this, EHollowSynth::Stinger, GetActorLocation() + FVector(0, 0, 100), 1.f, 0.55f);
	}
}

void AHollowEntity::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	// Heavy, irregular footfalls (cosmetic; computed everywhere from replicated velocity).
	const float Speed = GetVelocity().Size2D();
	if (Speed > 30.f && GetNetMode() != NM_DedicatedServer)
	{
		StepAccum += Speed * DeltaSeconds;
		const float Stride = EntityState == EHollowEntityState::Hunt ? 210.f : 160.f;
		if (StepAccum >= Stride)
		{
			StepAccum = FMath::FRandRange(-20.f, 10.f);	// uneven gait
			UHollowAudio::PlaySynthAt(this, EHollowSynth::Footstep, GetActorLocation() - FVector(0, 0, 100.f),
				EntityState == EHollowEntityState::Stalk ? 0.55f : 1.f, FMath::FRandRange(0.5f, 0.6f));
		}
	}

	// Arms hang and drift; twitch when hunting.
	const float T = GetWorld()->GetTimeSeconds();
	const float Twitch = EntityState == EHollowEntityState::Hunt ? 14.f : 4.f;
	ArmL->SetRelativeRotation(FRotator(-8.f + Twitch * FMath::Sin(T * 2.3f), 0.f, -6.f));
	ArmR->SetRelativeRotation(FRotator(-8.f + Twitch * FMath::Sin(T * 2.1f + 2.f), 0.f, 6.f));
	Head->SetRelativeRotation(FRotator(-20.f, 8.f * FMath::Sin(T * 0.7f), 6.f * FMath::Sin(T * 1.9f)));
}
