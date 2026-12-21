#pragma once

#include "CoreMinimal.h"
#include "HollowTypes.generated.h"

class USoundBase;

UENUM(BlueprintType)
enum class EHollowRole : uint8
{
	Survivor,
	Imposter	// "The Hollow's Voice": looks like a survivor, works for the entity
};

UENUM(BlueprintType)
enum class EHollowStatus : uint8
{
	Alive,
	Escaped,
	Lost
};

UENUM(BlueprintType)
enum class EHollowRoundPhase : uint8
{
	Lobby,
	Playing,
	Ended
};

UENUM(BlueprintType)
enum class EHollowEntityState : uint8
{
	Dormant,
	Stalk,
	Investigate,
	Hunt,
	Retreat
};

UENUM(BlueprintType)
enum class EHollowPacing : uint8
{
	BuildUp,
	Peak,
	Relax
};

/** Procedurally synthesised sounds: the slice needs no imported audio. Any of these can be overridden by a MetaSound. */
UENUM(BlueprintType)
enum class EHollowSynth : uint8
{
	Drone,
	Heartbeat,
	Breath,
	Footstep,
	Stinger,
	Knock,
	Creak,
	Static,
	Whisper,
	Click
};

UENUM(BlueprintType)
enum class EHollowScareType : uint8
{
	Stinger2D,		// non-diegetic sting, victim only
	SoundAt,		// spatial sound at Offset
	LightsFlicker,	// lights within Radius stutter for Duration
	Blackout,		// lights within Radius die for Duration
	Silhouette,		// distant figure that dissolves when looked at
	GeometryShift,	// tagged props move while nobody is looking
	DoorSlam,		// doors within Radius slam shut
	LureEntity		// send the stalker to investigate Offset
};

USTRUCT(BlueprintType)
struct FHollowScareEvent
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	EHollowScareType Type = EHollowScareType::SoundAt;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	float Delay = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	float Duration = 2.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	EHollowSynth Synth = EHollowSynth::Knock;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	TObjectPtr<USoundBase> SoundOverride = nullptr;

	/** World-space offset from the trigger's location. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare", meta = (MakeEditWidget))
	FVector Offset = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	float Radius = 800.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	float Volume = 1.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	float Pitch = 1.f;

	/** GeometryShift: actors carrying this tag are moved. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	FName TargetTag;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	FVector ShiftOffset = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scare")
	FRotator ShiftRotation = FRotator::ZeroRotator;

	static FHollowScareEvent Make(EHollowScareType InType, float InDelay = 0.f)
	{
		FHollowScareEvent E;
		E.Type = InType;
		E.Delay = InDelay;
		return E;
	}
};
