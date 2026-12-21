#include "World/HollowSilhouette.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "Audio/HollowAudio.h"
#include "Components/StaticMeshComponent.h"
#include "EngineUtils.h"

AHollowSilhouette::AHollowSilhouette()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;

	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	RootComponent = Body;
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Head = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Head"));
	Head->SetupAttachment(Body);
	Head->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CylinderMesh(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereMesh(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (CylinderMesh.Succeeded()) { Body->SetStaticMesh(CylinderMesh.Object); }
	if (SphereMesh.Succeeded()) { Head->SetStaticMesh(SphereMesh.Object); }
	Body->SetRelativeScale3D(FVector(0.42f, 0.3f, 2.0f));
	Head->SetAbsolute(false, false, true);
	Head->SetWorldScale3D(FVector(0.24f, 0.22f, 0.3f));
	Head->SetRelativeLocation(FVector(0.f, 0.f, 62.f));
}

void AHollowSilhouette::BeginPlay()
{
	Super::BeginPlay();
	UHollowStatics::Paint(Body, FLinearColor(0.005f, 0.005f, 0.006f));
	UHollowStatics::Paint(Head, FLinearColor(0.005f, 0.005f, 0.006f));
}

void AHollowSilhouette::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority())
	{
		return;
	}
	Age += DeltaSeconds;
	const FVector HeadLoc = GetActorLocation() + FVector(0, 0, 70.f);
	if (UHollowStatics::IsVisibleToAnySurvivor(GetWorld(), HeadLoc, 0.97f, this, 4000.f))
	{
		Watched += DeltaSeconds;
	}
	if (Watched > 0.25f || Age > Lifetime)
	{
		Multicast_Vanish();
		SetLifeSpan(0.1f);
		SetActorTickEnabled(false);
	}
}

void AHollowSilhouette::Multicast_Vanish_Implementation()
{
	SetActorHiddenInGame(true);
	if (Watched > 0.25f)
	{
		UHollowAudio::PlaySynthAt(this, EHollowSynth::Whisper, GetActorLocation() + FVector(0, 0, 60.f), 0.6f, 0.8f);
	}
}
