#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "Core/HollowTypes.h"
#include "HollowCharacter.generated.h"

class UCameraComponent;
class UPointLightComponent;
class UStaticMeshComponent;
class UHollowFlashlightComponent;
class UHollowInteractionComponent;
class UHollowStressComponent;
class UHollowVoiceComponent;
class UInputAction;
class UInputMappingContext;
class AHollowPlayerState;
struct FInputActionValue;

/**
 * Weighty first-person survivor: slow acceleration, head-bob, stamina + breathing,
 * collision-aware lean, physical flashlight with battery, procedural footsteps that
 * are real AI noise events, and server-authoritative interaction.
 */
UCLASS()
class HOLLOW_API AHollowCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AHollowCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	// --- Components ---
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UCameraComponent> Camera;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UHollowFlashlightComponent> Flashlight;
	/** Tiny shadowless fill so pitch-black areas stay readable without killing the mood. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UPointLightComponent> ReadabilityFill;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UHollowInteractionComponent> Interaction;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UHollowStressComponent> Stress;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UHollowVoiceComponent> Voice;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UStaticMeshComponent> BodyMesh;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Hollow") TObjectPtr<UStaticMeshComponent> HeadMesh;

	// --- Tuning ---
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Movement") float WalkSpeed = 210.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Movement") float SprintSpeed = 385.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Movement") float CrouchSpeed = 110.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Movement") float StaminaDrain = 0.17f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Movement") float StaminaRegen = 0.11f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Movement") float LookSensitivity = 0.45f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Camera") float LeanDistance = 34.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Camera") float LeanRoll = 9.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hollow|Camera") float BobAmount = 1.f;

	// --- Inventory (server authoritative) ---
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") int32 FusesCarried = 0;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Hollow") TArray<FName> Keys;

	// --- Queries ---
	UFUNCTION(BlueprintPure, Category = "Hollow") float GetStamina() const { return Stamina; }
	UFUNCTION(BlueprintPure, Category = "Hollow") bool IsSprinting() const { return bSprinting; }
	UFUNCTION(BlueprintPure, Category = "Hollow") bool IsAlive() const;
	UFUNCTION(BlueprintPure, Category = "Hollow") EHollowRole GetRole() const;
	AHollowPlayerState* GetHollowPS() const;
	FVector GetEyeLocation() const;
	FVector GetViewDirection() const;

	// --- Networking ---
	UFUNCTION(Server, Reliable) void Server_Interact(AActor* Target);
	UFUNCTION(Server, Reliable) void Server_ToggleFlashlight();
	UFUNCTION(Server, Reliable) void Server_SetSprint(bool bNewWantsSprint);
	UFUNCTION(Server, Unreliable) void Server_ReportStress(float InStress);
	UFUNCTION(Server, Unreliable) void Server_ReportVoice(float InLoudness);
	UFUNCTION(Server, Reliable) void Server_UseAbility(FVector AimPoint);

	UFUNCTION(NetMulticast, Unreliable) void Multicast_FlashlightClick();
	UFUNCTION(NetMulticast, Reliable) void Multicast_OnCaught();

	UFUNCTION(Client, Reliable) void Client_ShowNote(const FText& Title, const FText& Body);
	UFUNCTION(Client, Reliable) void Client_AddStress(float Amount);
	UFUNCTION(Client, Reliable) void Client_Message(const FText& Message, float Duration);
	UFUNCTION(Client, Reliable) void Client_PlaySynth2D(EHollowSynth Synth, float Volume);

	/** Last stress value the owning client reported (server side, read by the Director). */
	float ReportedStress = 0.f;

	// --- Local UI state (read by AHollowHUD) ---
	bool bNoteOpen = false;
	FText NoteTitle;
	FText NoteBody;

protected:
	void BuildInput();
	void InMove(const FInputActionValue& Value);
	void InLook(const FInputActionValue& Value);
	void InSprintStart();
	void InSprintStop();
	void InCrouch();
	void InLeanLeft(const FInputActionValue& Value);
	void InLeanRight(const FInputActionValue& Value);
	void InFlashlight();
	void InInteract();
	void InAbility();

	void UpdateStamina(float Dt);
	void UpdateCamera(float Dt);
	void UpdateFootsteps(float Dt);
	void Footstep(float Speed2D);

	UPROPERTY(Transient) TObjectPtr<UInputMappingContext> IMC;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Move;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Look;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Sprint;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Crouch;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_LeanLeft;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_LeanRight;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Flashlight;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Interact;
	UPROPERTY(Transient) TObjectPtr<UInputAction> IA_Ability;

private:
	float Stamina = 1.f;
	bool bWantsSprint = false;
	bool bSprinting = false;
	bool bExhausted = false;
	float RegenDelay = 0.f;

	float StepAccum = 0.f;
	float BobTime = 0.f;
	float BobWeight = 0.f;
	float LeanInputL = 0.f;
	float LeanInputR = 0.f;
	float LeanAlpha = 0.f;
	float EyeHeight = 64.f;
	FRotator FlashlightRot = FRotator::ZeroRotator;
};
