#include "World/HollowExitGate.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowStatics.h"
#include "Game/HollowGameMode.h"
#include "Game/HollowGameState.h"
#include "Audio/HollowAudio.h"
#include "Components/BoxComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Net/UnrealNetwork.h"

AHollowExitGate::AHollowExitGate()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	bAlwaysRelevant = true;

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;

	Gate = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Gate"));
	Gate->SetupAttachment(Root);
	Gate->SetCollisionProfileName(TEXT("BlockAll"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeMesh(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeMesh.Succeeded())
	{
		Gate->SetStaticMesh(CubeMesh.Object);
	}

	EscapeZone = CreateDefaultSubobject<UBoxComponent>(TEXT("EscapeZone"));
	EscapeZone->SetupAttachment(Root);
	EscapeZone->SetCollisionProfileName(TEXT("Trigger"));
}

void AHollowExitGate::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowExitGate, bOpen);
}

void AHollowExitGate::BeginPlay()
{
	Super::BeginPlay();
	Gate->SetRelativeScale3D(FVector(0.12f, GateWidth / 100.f, GateHeight / 100.f));
	Gate->SetRelativeLocation(FVector(0.f, 0.f, GateHeight * 0.5f));
	EscapeZone->SetRelativeLocation(FVector(250.f, 0.f, 100.f));
	EscapeZone->SetBoxExtent(FVector(120.f, GateWidth * 0.6f, 120.f));
	UHollowStatics::Paint(Gate, FLinearColor(0.12f, 0.13f, 0.14f));
	if (HasAuthority())
	{
		EscapeZone->OnComponentBeginOverlap.AddDynamic(this, &AHollowExitGate::OnEscapeOverlap);
	}
}

void AHollowExitGate::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (HasAuthority() && !bOpen)
	{
		const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
		if (GS && GS->bPowerOn && GS->RoundPhase == EHollowRoundPhase::Playing)
		{
			bOpen = true;
			Multicast_Opening();
		}
	}
	// Slow, grinding lift: the escape is a tense wait, not an instant door.
	Lift = FMath::FInterpConstantTo(Lift, bOpen ? GateHeight - 10.f : 0.f, DeltaSeconds, 22.f);
	Gate->SetRelativeLocation(FVector(0.f, 0.f, GateHeight * 0.5f + Lift));
}

void AHollowExitGate::Multicast_Opening_Implementation()
{
	UHollowAudio::PlaySynthAt(this, EHollowSynth::Creak, GetActorLocation() + FVector(0, 0, 200.f), 1.f, 0.45f);
}

void AHollowExitGate::OnEscapeOverlap(UPrimitiveComponent* OverlappedComp, AActor* Other, UPrimitiveComponent* OtherComp, int32 BodyIndex, bool bFromSweep, const FHitResult& Sweep)
{
	AHollowCharacter* C = Cast<AHollowCharacter>(Other);
	if (C && bOpen && C->IsAlive() && C->GetRole() == EHollowRole::Survivor)
	{
		if (AHollowGameMode* GM = GetWorld()->GetAuthGameMode<AHollowGameMode>())
		{
			GM->PlayerEscaped(C);
		}
	}
}
