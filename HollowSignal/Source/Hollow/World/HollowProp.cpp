#include "World/HollowProp.h"
#include "Core/HollowStatics.h"
#include "Components/StaticMeshComponent.h"
#include "Net/UnrealNetwork.h"

AHollowProp::AHollowProp()
{
	bReplicates = true;
	SetReplicatingMovement(true);
	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	RootComponent = Mesh;
	Mesh->SetMobility(EComponentMobility::Movable);
	Mesh->SetCollisionProfileName(TEXT("BlockAll"));
}

void AHollowProp::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AHollowProp, Shape);
	DOREPLIFETIME(AHollowProp, Scale);
	DOREPLIFETIME(AHollowProp, Color);
}

void AHollowProp::Setup(EHollowPropShape InShape, const FVector& InScale, const FLinearColor& InColor)
{
	Shape = InShape;
	Scale = InScale;
	Color = InColor;
}

void AHollowProp::BeginPlay()
{
	Super::BeginPlay();
	UStaticMesh* M = Shape == EHollowPropShape::Cylinder ? UHollowStatics::Cylinder()
		: (Shape == EHollowPropShape::Sphere ? UHollowStatics::Sphere() : UHollowStatics::Cube());
	Mesh->SetStaticMesh(M);
	Mesh->SetWorldScale3D(Scale);
	UHollowStatics::Paint(Mesh, Color);
}
