#include "Core/HollowCharacter.h"
#include "UObject/ConstructorHelpers.h"
#include "Core/HollowFlashlightComponent.h"
#include "Core/HollowInteractionComponent.h"
#include "Core/HollowInteractable.h"
#include "Core/HollowStressComponent.h"
#include "Core/HollowVoiceComponent.h"
#include "Core/HollowStatics.h"
#include "Game/HollowPlayerState.h"
#include "Game/HollowGameMode.h"
#include "Game/HollowGameState.h"
#include "UI/HollowHUD.h"
#include "Audio/HollowAudio.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Net/UnrealNetwork.h"
#include "Perception/AISense_Hearing.h"

AHollowCharacter::AHollowCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	GetCapsuleComponent()->InitCapsuleSize(34.f, 88.f);

	bUseControllerRotationYaw = true;
	bUseControllerRotationPitch = false;
	bUseControllerRotationRoll = false;

	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->MaxWalkSpeed = WalkSpeed;
	Move->MaxWalkSpeedCrouched = CrouchSpeed;
	Move->MaxAcceleration = 950.f;			// weight: slow to get going...
	Move->BrakingDecelerationWalking = 1150.f;	// ...and a step to stop
	Move->GroundFriction = 7.f;
	Move->JumpZVelocity = 320.f;
	Move->AirControl = 0.08f;
	Move->NavAgentProps.bCanCrouch = true;
	Move->bCanWalkOffLedgesWhenCrouching = true;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(GetCapsuleComponent());
	Camera->SetRelativeLocation(FVector(0.f, 0.f, EyeHeight));
	Camera->bUsePawnControlRotation = false;	// rotation is set every tick (adds lean roll)
	Camera->SetFieldOfView(82.f);
	{
		FPostProcessSettings& S = Camera->PostProcessSettings;
		S.bOverride_FilmGrainIntensity = true;
		S.bOverride_SceneFringeIntensity = true;
		S.bOverride_VignetteIntensity = true;
		S.bOverride_ColorSaturation = true;
		S.FilmGrainIntensity = 0.3f;
		S.SceneFringeIntensity = 0.5f;
		S.VignetteIntensity = 0.45f;
	}

	Flashlight = CreateDefaultSubobject<UHollowFlashlightComponent>(TEXT("Flashlight"));
	Flashlight->SetupAttachment(Camera);
	Flashlight->SetRelativeLocation(FVector(12.f, 16.f, -14.f));

	ReadabilityFill = CreateDefaultSubobject<UPointLightComponent>(TEXT("ReadabilityFill"));
	ReadabilityFill->SetupAttachment(Camera);
	ReadabilityFill->IntensityUnits = ELightUnits::Lumens;
	ReadabilityFill->Intensity = 6.f;
	ReadabilityFill->AttenuationRadius = 420.f;
	ReadabilityFill->CastShadows = false;
	ReadabilityFill->bAffectsWorld = true;
	ReadabilityFill->SetLightColor(FLinearColor(0.55f, 0.62f, 0.8f));
	ReadabilityFill->bUseInverseSquaredFalloff = true;

	Interaction = CreateDefaultSubobject<UHollowInteractionComponent>(TEXT("Interaction"));
	Stress = CreateDefaultSubobject<UHollowStressComponent>(TEXT("Stress"));
	Voice = CreateDefaultSubobject<UHollowVoiceComponent>(TEXT("Voice"));

	// Simple body other players see (swap for a MetaHuman / skeletal mesh in production).
	BodyMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BodyMesh"));
	BodyMesh->SetupAttachment(GetCapsuleComponent());
	BodyMesh->SetRelativeLocation(FVector(0.f, 0.f, -12.f));
	BodyMesh->SetRelativeScale3D(FVector(0.55f, 0.45f, 1.5f));
	BodyMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BodyMesh->SetOwnerNoSee(true);
	HeadMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("HeadMesh"));
	HeadMesh->SetupAttachment(GetCapsuleComponent());
	HeadMesh->SetRelativeLocation(FVector(0.f, 0.f, 70.f));
	HeadMesh->SetRelativeScale3D(FVector(0.26f));
	HeadMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	HeadMesh->SetOwnerNoSee(true);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CylinderMesh(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereMesh(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (CylinderMesh.Succeeded()) { BodyMesh->SetStaticMesh(CylinderMesh.Object); }
	if (SphereMesh.Succeeded()) { HeadMesh->SetStaticMesh(SphereMesh.Object); }
}

void AHollowCharacter::BeginPlay()
{
	Super::BeginPlay();
	UHollowStatics::Paint(BodyMesh, FLinearColor(0.05f, 0.06f, 0.07f));
	UHollowStatics::Paint(HeadMesh, FLinearColor(0.35f, 0.27f, 0.22f));
	if (!IsLocallyControlled())
	{
		ReadabilityFill->SetVisibility(false);
	}
}

void AHollowCharacter::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(AHollowCharacter, FusesCarried, COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AHollowCharacter, Keys, COND_OwnerOnly);
}

AHollowPlayerState* AHollowCharacter::GetHollowPS() const
{
	return GetPlayerState<AHollowPlayerState>();
}

bool AHollowCharacter::IsAlive() const
{
	const AHollowPlayerState* PS = GetHollowPS();
	return !PS || PS->HollowStatus == EHollowStatus::Alive;
}

EHollowRole AHollowCharacter::GetRole() const
{
	const AHollowPlayerState* PS = GetHollowPS();
	return PS ? PS->HollowRole : EHollowRole::Survivor;
}

FVector AHollowCharacter::GetEyeLocation() const
{
	return Camera->GetComponentLocation();
}

FVector AHollowCharacter::GetViewDirection() const
{
	return (IsLocallyControlled() ? GetControlRotation() : GetBaseAimRotation()).Vector();
}

// ---------------------------------------------------------------------------
// Input (Enhanced Input assets are created in code so the project needs no .uasset files)
// ---------------------------------------------------------------------------

void AHollowCharacter::BuildInput()
{
	if (IMC)
	{
		return;
	}
	auto MakeAction = [this](const TCHAR* Name, EInputActionValueType Type)
	{
		UInputAction* A = NewObject<UInputAction>(this, FName(Name));
		A->ValueType = Type;
		return A;
	};
	IA_Move = MakeAction(TEXT("IA_Move"), EInputActionValueType::Axis2D);
	IA_Look = MakeAction(TEXT("IA_Look"), EInputActionValueType::Axis2D);
	IA_Sprint = MakeAction(TEXT("IA_Sprint"), EInputActionValueType::Boolean);
	IA_Crouch = MakeAction(TEXT("IA_Crouch"), EInputActionValueType::Boolean);
	IA_LeanLeft = MakeAction(TEXT("IA_LeanLeft"), EInputActionValueType::Boolean);
	IA_LeanRight = MakeAction(TEXT("IA_LeanRight"), EInputActionValueType::Boolean);
	IA_Flashlight = MakeAction(TEXT("IA_Flashlight"), EInputActionValueType::Boolean);
	IA_Interact = MakeAction(TEXT("IA_Interact"), EInputActionValueType::Boolean);
	IA_Ability = MakeAction(TEXT("IA_Ability"), EInputActionValueType::Boolean);

	IMC = NewObject<UInputMappingContext>(this, TEXT("IMC_Hollow"));
	auto Map = [this](UInputAction* Action, const FKey& Key, bool bNegate = false, bool bSwizzle = false)
	{
		FEnhancedActionKeyMapping& M = IMC->MapKey(Action, Key);
		if (bSwizzle)
		{
			UInputModifierSwizzleAxis* S = NewObject<UInputModifierSwizzleAxis>(IMC);
			S->Order = EInputAxisSwizzle::YXZ;
			M.Modifiers.Add(S);
		}
		if (bNegate)
		{
			M.Modifiers.Add(NewObject<UInputModifierNegate>(IMC));
		}
	};

	Map(IA_Move, EKeys::W, false, true);
	Map(IA_Move, EKeys::S, true, true);
	Map(IA_Move, EKeys::A, true);
	Map(IA_Move, EKeys::D);
	Map(IA_Move, EKeys::Gamepad_Left2D);
	Map(IA_Look, EKeys::Mouse2D);
	Map(IA_Look, EKeys::Gamepad_Right2D);
	Map(IA_Sprint, EKeys::LeftShift);
	Map(IA_Sprint, EKeys::Gamepad_LeftThumbstick);
	Map(IA_Crouch, EKeys::LeftControl);
	Map(IA_Crouch, EKeys::C);
	Map(IA_Crouch, EKeys::Gamepad_FaceButton_Right);
	Map(IA_LeanLeft, EKeys::Q);
	Map(IA_LeanLeft, EKeys::Gamepad_LeftShoulder);
	Map(IA_LeanRight, EKeys::E);
	Map(IA_LeanRight, EKeys::Gamepad_RightShoulder);
	Map(IA_Flashlight, EKeys::F);
	Map(IA_Flashlight, EKeys::Gamepad_FaceButton_Top);
	Map(IA_Interact, EKeys::LeftMouseButton);
	Map(IA_Interact, EKeys::Gamepad_FaceButton_Bottom);
	Map(IA_Ability, EKeys::G);
	Map(IA_Ability, EKeys::Gamepad_FaceButton_Left);
}

void AHollowCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);

	UEnhancedInputComponent* EIC = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!EIC)
	{
		UE_LOG(LogTemp, Error, TEXT("HOLLOW: Enhanced Input is not the default input component class (see Config/DefaultInput.ini)."));
		return;
	}
	BuildInput();

	EIC->BindAction(IA_Move, ETriggerEvent::Triggered, this, &AHollowCharacter::InMove);
	EIC->BindAction(IA_Look, ETriggerEvent::Triggered, this, &AHollowCharacter::InLook);
	EIC->BindAction(IA_Sprint, ETriggerEvent::Started, this, &AHollowCharacter::InSprintStart);
	EIC->BindAction(IA_Sprint, ETriggerEvent::Completed, this, &AHollowCharacter::InSprintStop);
	EIC->BindAction(IA_Crouch, ETriggerEvent::Started, this, &AHollowCharacter::InCrouch);
	EIC->BindAction(IA_LeanLeft, ETriggerEvent::Started, this, &AHollowCharacter::InLeanLeft);
	EIC->BindAction(IA_LeanLeft, ETriggerEvent::Completed, this, &AHollowCharacter::InLeanLeft);
	EIC->BindAction(IA_LeanRight, ETriggerEvent::Started, this, &AHollowCharacter::InLeanRight);
	EIC->BindAction(IA_LeanRight, ETriggerEvent::Completed, this, &AHollowCharacter::InLeanRight);
	EIC->BindAction(IA_Flashlight, ETriggerEvent::Started, this, &AHollowCharacter::InFlashlight);
	EIC->BindAction(IA_Interact, ETriggerEvent::Started, this, &AHollowCharacter::InInteract);
	EIC->BindAction(IA_Ability, ETriggerEvent::Started, this, &AHollowCharacter::InAbility);

	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (ULocalPlayer* LP = PC->GetLocalPlayer())
		{
			if (UEnhancedInputLocalPlayerSubsystem* Sub = LP->GetSubsystem<UEnhancedInputLocalPlayerSubsystem>())
			{
				Sub->ClearAllMappings();
				Sub->AddMappingContext(IMC, 0);
			}
		}
	}
}

void AHollowCharacter::InMove(const FInputActionValue& Value)
{
	if (bNoteOpen)
	{
		return;
	}
	const FVector2D V = Value.Get<FVector2D>();
	const FRotator Yaw(0.f, GetControlRotation().Yaw, 0.f);
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), V.Y);
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), V.X);
}

void AHollowCharacter::InLook(const FInputActionValue& Value)
{
	const FVector2D V = Value.Get<FVector2D>();
	AddControllerYawInput(V.X * LookSensitivity);
	AddControllerPitchInput(-V.Y * LookSensitivity);
}

void AHollowCharacter::InSprintStart()
{
	bWantsSprint = true;
	Server_SetSprint(true);
}

void AHollowCharacter::InSprintStop()
{
	bWantsSprint = false;
	Server_SetSprint(false);
}

void AHollowCharacter::InCrouch()
{
	if (bIsCrouched) { UnCrouch(); } else { Crouch(); }
}

void AHollowCharacter::InLeanLeft(const FInputActionValue& Value)
{
	LeanInputL = Value.Get<bool>() ? 1.f : 0.f;
}

void AHollowCharacter::InLeanRight(const FInputActionValue& Value)
{
	LeanInputR = Value.Get<bool>() ? 1.f : 0.f;
}

void AHollowCharacter::InFlashlight()
{
	if (IsAlive())
	{
		Server_ToggleFlashlight();
	}
}

void AHollowCharacter::InInteract()
{
	if (bNoteOpen)
	{
		bNoteOpen = false;
		UHollowAudio::PlaySynth2D(this, EHollowSynth::Click, 0.25f);
		return;
	}
	Interaction->TryInteract();
}

void AHollowCharacter::InAbility()
{
	if (GetRole() != EHollowRole::Imposter)
	{
		return;
	}
	FHitResult Hit;
	const FVector Start = GetEyeLocation();
	const FVector End = Start + GetViewDirection() * 1500.f;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowAbility), false, this);
	const bool bHit = GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Params);
	Server_UseAbility(bHit ? Hit.ImpactPoint : End);
}

// ---------------------------------------------------------------------------
// Tick
// ---------------------------------------------------------------------------

void AHollowCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	UpdateStamina(DeltaSeconds);
	UpdateCamera(DeltaSeconds);
	UpdateFootsteps(DeltaSeconds);
}

void AHollowCharacter::UpdateStamina(float Dt)
{
	// Simulated on server and owning client alike (cosmetic drift is corrected by movement replication).
	if (!HasAuthority() && !IsLocallyControlled())
	{
		return;
	}
	const float Speed2D = GetVelocity().Size2D();
	bSprinting = bWantsSprint && !bExhausted && !bIsCrouched && Speed2D > 50.f && Stamina > 0.f;
	if (bSprinting)
	{
		Stamina = FMath::Max(0.f, Stamina - StaminaDrain * Dt);
		RegenDelay = 1.2f;
		if (Stamina <= 0.f)
		{
			bExhausted = true;	// you can't sprint again until you've caught your breath
		}
	}
	else
	{
		RegenDelay -= Dt;
		if (RegenDelay <= 0.f)
		{
			Stamina = FMath::Min(1.f, Stamina + StaminaRegen * Dt);
		}
		if (bExhausted && Stamina > 0.4f)
		{
			bExhausted = false;
		}
	}
	GetCharacterMovement()->MaxWalkSpeed = bSprinting ? SprintSpeed : (bExhausted ? WalkSpeed * 0.8f : WalkSpeed);
}

void AHollowCharacter::UpdateCamera(float Dt)
{
	const FRotator ViewRot = IsLocallyControlled() ? GetControlRotation() : GetBaseAimRotation();
	if (!IsLocallyControlled())
	{
		// Remote: just aim the head/flashlight so others see where you look.
		Camera->SetWorldRotation(ViewRot);
		return;
	}

	const float Speed2D = GetVelocity().Size2D();
	const bool bGrounded = GetCharacterMovement()->IsMovingOnGround();

	// Head-bob: frequency and weight scale with speed; crouching is softer.
	const float TargetWeight = bGrounded ? FMath::Clamp(Speed2D / WalkSpeed, 0.f, 1.7f) * (bIsCrouched ? 0.6f : 1.f) : 0.f;
	BobWeight = FMath::FInterpTo(BobWeight, TargetWeight, Dt, 6.f);
	BobTime += Dt * (bSprinting ? 13.f : (bIsCrouched ? 7.f : 9.f));
	const float BobZ = FMath::Sin(BobTime) * 1.7f * BobWeight * BobAmount;
	const float BobY = FMath::Cos(BobTime * 0.5f) * 1.2f * BobWeight * BobAmount;
	const float BobRoll = FMath::Cos(BobTime * 0.5f) * 0.55f * BobWeight * BobAmount;

	// Lean with wall collision check so you can't peek through geometry.
	const float LeanInput = LeanInputR - LeanInputL;
	LeanAlpha = FMath::FInterpTo(LeanAlpha, LeanInput, Dt, 7.f);
	float LeanAllowed = 1.f;
	if (FMath::Abs(LeanAlpha) > 0.01f)
	{
		const FVector EyeBase = GetActorLocation() + FVector(0.f, 0.f, EyeHeight);
		const FVector LeanEnd = EyeBase + GetActorRightVector() * LeanAlpha * LeanDistance;
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(HollowLean), false, this);
		if (GetWorld()->SweepSingleByChannel(Hit, EyeBase, LeanEnd, FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(12.f), Params))
		{
			LeanAllowed = Hit.Time;
		}
	}

	const float TargetEye = bIsCrouched ? 8.f : 64.f;	// eye ~1.52 m standing, ~0.96 m crouched
	EyeHeight = FMath::FInterpTo(EyeHeight, TargetEye, Dt, 10.f);
	// When crouched the capsule (and actor origin) drop by the half-height difference; compensate.
	const float CrouchOffset = bIsCrouched ? (GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight() - 88.f) : 0.f;

	Camera->SetRelativeLocation(FVector(0.f, BobY + LeanAlpha * LeanDistance * LeanAllowed, EyeHeight + BobZ - CrouchOffset));
	Camera->SetWorldRotation(FRotator(ViewRot.Pitch, ViewRot.Yaw, BobRoll + LeanAlpha * LeanRoll * LeanAllowed));
	Camera->SetFieldOfView(FMath::FInterpTo(Camera->FieldOfView, bSprinting ? 87.f : 82.f, Dt, 4.f));

	// The flashlight lags the view a touch: a physical object in your hand, not a laser.
	FlashlightRot = FMath::RInterpTo(FlashlightRot.IsNearlyZero() ? ViewRot : FlashlightRot, ViewRot, Dt, 11.f);
	Flashlight->SetWorldRotation(FlashlightRot);
}

void AHollowCharacter::UpdateFootsteps(float Dt)
{
	const float Speed2D = GetVelocity().Size2D();
	if (!GetCharacterMovement()->IsMovingOnGround() || Speed2D < 25.f)
	{
		StepAccum = FMath::Max(0.f, StepAccum - Dt * 60.f);
		return;
	}
	StepAccum += Speed2D * Dt;
	const float Stride = bIsCrouched ? 95.f : (Speed2D > 300.f ? 175.f : 135.f);
	if (StepAccum >= Stride)
	{
		StepAccum = 0.f;
		Footstep(Speed2D);
	}
}

void AHollowCharacter::Footstep(float Speed2D)
{
	const float Loudness = bIsCrouched ? 0.12f : (Speed2D > 300.f ? 1.f : 0.42f);
	if (GetNetMode() != NM_DedicatedServer)
	{
		const float Vol = IsLocallyControlled() ? 0.25f + 0.35f * Loudness : 0.45f + 0.55f * Loudness;
		UHollowAudio::PlaySynthAt(this, EHollowSynth::Footstep, GetActorLocation() - FVector(0, 0, 85.f), Vol, FMath::FRandRange(0.9f, 1.1f));
	}
	if (HasAuthority() && IsAlive())
	{
		UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), Loudness, this, 350.f + 1650.f * Loudness, FName(TEXT("Footstep")));
	}
}

// ---------------------------------------------------------------------------
// RPCs
// ---------------------------------------------------------------------------

void AHollowCharacter::Server_Interact_Implementation(AActor* Target)
{
	if (!Target || !IsAlive() || !Target->Implements<UHollowInteractable>())
	{
		return;
	}
	if (FVector::Dist(Target->GetActorLocation(), GetActorLocation()) > 400.f)
	{
		return;	// anti-cheat sanity check
	}
	if (IHollowInteractable::Execute_CanInteract(Target, this))
	{
		IHollowInteractable::Execute_Interact(Target, this);
	}
}

void AHollowCharacter::Server_ToggleFlashlight_Implementation()
{
	Flashlight->ServerToggle();
	Multicast_FlashlightClick();
	// The click itself is a (quiet) noise.
	UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), 0.15f, this, 500.f, FName(TEXT("Click")));
}

void AHollowCharacter::Server_SetSprint_Implementation(bool bNewWantsSprint)
{
	bWantsSprint = bNewWantsSprint;
}

void AHollowCharacter::Server_ReportStress_Implementation(float InStress)
{
	ReportedStress = FMath::Clamp(InStress, 0.f, 1.f);
}

void AHollowCharacter::Server_ReportVoice_Implementation(float InLoudness)
{
	const AHollowGameState* GS = GetWorld()->GetGameState<AHollowGameState>();
	if (!IsAlive() || !GS || GS->RoundPhase != EHollowRoundPhase::Playing)
	{
		return;
	}
	const float L = FMath::Clamp(InLoudness, 0.f, 1.f);
	UAISense_Hearing::ReportNoiseEvent(GetWorld(), GetActorLocation(), L, this, 500.f + 2600.f * L, FName(TEXT("Voice")));
}

void AHollowCharacter::Server_UseAbility_Implementation(FVector AimPoint)
{
	if (AHollowGameMode* GM = GetWorld()->GetAuthGameMode<AHollowGameMode>())
	{
		GM->HandleImposterAbility(this, AimPoint);
	}
}

void AHollowCharacter::Multicast_FlashlightClick_Implementation()
{
	UHollowAudio::PlaySynthAt(this, EHollowSynth::Click, Camera->GetComponentLocation(), IsLocallyControlled() ? 0.35f : 0.5f);
}

void AHollowCharacter::Multicast_OnCaught_Implementation()
{
	UHollowAudio::PlaySynthAt(this, EHollowSynth::Static, GetActorLocation(), 1.f);
	if (IsLocallyControlled())
	{
		UHollowAudio::PlaySynth2D(this, EHollowSynth::Stinger, 1.f);
		if (APlayerController* PC = Cast<APlayerController>(GetController()))
		{
			PC->PlayerCameraManager->StartCameraFade(0.f, 1.f, 2.2f, FLinearColor::Black, false, true);
		}
	}
	Flashlight->SetVisibility(false);
}

void AHollowCharacter::Client_ShowNote_Implementation(const FText& Title, const FText& Body)
{
	NoteTitle = Title;
	NoteBody = Body;
	bNoteOpen = true;
	UHollowAudio::PlaySynth2D(this, EHollowSynth::Click, 0.3f);
}

void AHollowCharacter::Client_AddStress_Implementation(float Amount)
{
	Stress->AddStress(Amount);
}

void AHollowCharacter::Client_Message_Implementation(const FText& Message, float Duration)
{
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (AHollowHUD* HUD = PC->GetHUD<AHollowHUD>())
		{
			HUD->PushMessage(Message, Duration);
		}
	}
}

void AHollowCharacter::Client_PlaySynth2D_Implementation(EHollowSynth Synth, float Volume)
{
	UHollowAudio::PlaySynth2D(this, Synth, Volume);
}
