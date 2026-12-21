#include "Core/HollowVoiceComponent.h"
#include "Core/HollowCharacter.h"
#include "Game/HollowPlayerState.h"
#include "Audio/HollowAudio.h"
#include "AudioCaptureCore.h"
#include "Camera/CameraComponent.h"
#include "Net/VoiceConfig.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/PlayerController.h"

UHollowVoiceComponent::UHollowVoiceComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UHollowVoiceComponent::BeginPlay()
{
	Super::BeginPlay();
}

void UHollowVoiceComponent::EndPlay(const EEndPlayReason::Type Reason)
{
	StopCapture();
	Super::EndPlay(Reason);
}

void UHollowVoiceComponent::StartCapture()
{
	if (Capture)
	{
		return;
	}
	Capture = MakeUnique<Audio::FAudioCapture>();
	Audio::FAudioCaptureDeviceParams Params;	// default input device

	Audio::FOnAudioCaptureFunction OnCapture = [this](const void* InAudio, int32 NumFrames, int32 NumChannels, int32 SampleRate, double StreamTime, bool bOverflow)
	{
		const float* Samples = static_cast<const float*>(InAudio);
		const int32 Count = NumFrames * NumChannels;
		if (!Samples || Count <= 0)
		{
			return;
		}
		double Sum = 0.0;
		for (int32 i = 0; i < Count; ++i)
		{
			Sum += static_cast<double>(Samples[i]) * Samples[i];
		}
		const float Rms = static_cast<float>(FMath::Sqrt(Sum / Count));
		// Fast attack, slow release peak follower.
		const float Prev = MicRms.load();
		MicRms.store(FMath::Max(Rms, Prev * 0.8f));
	};

	if (Capture->OpenAudioCaptureStream(Params, MoveTemp(OnCapture), 1024))
	{
		Capture->StartStream();
	}
	else
	{
		UE_LOG(LogTemp, Warning, TEXT("HollowVoice: could not open microphone; voice detection disabled."));
	}
}

void UHollowVoiceComponent::StopCapture()
{
	if (Capture)
	{
		if (Capture->IsStreamOpen())
		{
			Capture->StopStream();
			Capture->CloseStream();
		}
		Capture.Reset();
	}
}

void UHollowVoiceComponent::TrySetupTalker()
{
	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	APlayerState* PS = Char ? Char->GetPlayerState() : nullptr;
	if (!PS)
	{
		return;	// not replicated yet, retry next tick
	}
	Talker = UVOIPTalker::CreateTalkerForPlayer(PS);
	if (Talker)
	{
		Talker->Settings.ComponentToAttachTo = Char->Camera;
		Talker->Settings.AttenuationSettings = UHollowAudio::GetVoiceAttenuation();
	}
	bTalkerReady = true;
}

void UHollowVoiceComponent::UpdateDeadMuting()
{
	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	APlayerController* PC = Char ? Cast<APlayerController>(Char->GetController()) : nullptr;
	const AGameStateBase* GS = GetWorld()->GetGameState();
	if (!PC || !GS)
	{
		return;
	}
	const bool bIAmAlive = Char->IsAlive();
	for (APlayerState* Other : GS->PlayerArray)
	{
		const AHollowPlayerState* HPS = Cast<AHollowPlayerState>(Other);
		if (!HPS || Other == Char->GetPlayerState())
		{
			continue;
		}
		// The living cannot hear the lost. The lost hear everyone.
		const bool bShouldMute = bIAmAlive && HPS->HollowStatus == EHollowStatus::Lost;
		bool& State = MutedState.FindOrAdd(Other);
		if (State != bShouldMute)
		{
			State = bShouldMute;
			if (bShouldMute)
			{
				PC->GameplayMutePlayer(Other->GetUniqueId());
			}
			else
			{
				PC->GameplayUnmutePlayer(Other->GetUniqueId());
			}
		}
	}
}

void UHollowVoiceComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	AHollowCharacter* Char = Cast<AHollowCharacter>(GetOwner());
	if (!Char || GetWorld()->GetNetMode() == NM_DedicatedServer)
	{
		return;
	}

	if (!Char->IsLocallyControlled())
	{
		if (!bTalkerReady && GetWorld()->GetNetMode() != NM_Standalone)
		{
			TrySetupTalker();
		}
		return;
	}

	StartCapture();
	UpdateDeadMuting();

	const float Rms = MicRms.load();
	const float Db = 20.f * FMath::LogX(10.f, FMath::Max(Rms, 1e-5f));
	const float Target = FMath::Clamp((Db - SilenceDb) / (ShoutDb - SilenceDb), 0.f, 1.f);
	Loudness = Target > Loudness ? FMath::FInterpTo(Loudness, Target, DeltaTime, 25.f) : FMath::FInterpTo(Loudness, Target, DeltaTime, 4.f);

	ReportTimer -= DeltaTime;
	if (Loudness > AudibleThreshold && ReportTimer <= 0.f && Char->IsAlive())
	{
		ReportTimer = ReportInterval;
		Char->Server_ReportVoice(Loudness);
	}
}
