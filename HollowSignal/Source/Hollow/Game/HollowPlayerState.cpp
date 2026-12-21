#include "Game/HollowPlayerState.h"
#include "Net/UnrealNetwork.h"

void AHollowPlayerState::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(AHollowPlayerState, HollowRole, COND_OwnerOnly);
	DOREPLIFETIME(AHollowPlayerState, HollowStatus);
	DOREPLIFETIME_CONDITION(AHollowPlayerState, AbilityReadyTime, COND_OwnerOnly);
}
