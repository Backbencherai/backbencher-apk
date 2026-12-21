#include "Core/HollowInteractionComponent.h"
#include "Core/HollowCharacter.h"
#include "Core/HollowInteractable.h"

UHollowInteractionComponent::UHollowInteractionComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UHollowInteractionComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	if (!Char || !Char->IsLocallyControlled())
	{
		return;
	}

	Focused.Reset();
	Prompt = FText::GetEmpty();
	if (!Char->IsAlive())
	{
		return;
	}

	const FVector Start = Char->GetEyeLocation();
	const FVector End = Start + Char->GetViewDirection() * Reach;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowInteract), false, Char);
	FHitResult Hit;
	// Small sphere sweep so thin objects (notes, keys) are forgiving to aim at.
	if (GetWorld()->SweepSingleByChannel(Hit, Start, End, FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(6.f), Params))
	{
		AActor* A = Hit.GetActor();
		if (A && A->Implements<UHollowInteractable>() && IHollowInteractable::Execute_CanInteract(A, Char))
		{
			Focused = A;
			Prompt = IHollowInteractable::Execute_GetPrompt(A, Char);
		}
	}
}

void UHollowInteractionComponent::TryInteract()
{
	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	if (Char && Focused.IsValid())
	{
		Char->Server_Interact(Focused.Get());
	}
}
