#include "Audio/HollowSynthWave.h"

UHollowSynthWave::UHollowSynthWave(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SetSampleRate(48000);
	NumChannels = 1;
	Duration = INDEFINITELY_LOOPING_DURATION;
	bLooping = true;
	SoundGroup = SOUNDGROUP_Default;
}

void UHollowSynthWave::Configure(EHollowSynth InType, int32 InSeed, float InIntensity)
{
	Type = InType;
	Rng.Initialize(InSeed);
	Variation = Rng.FRandRange(0.88f, 1.12f);
	SetIntensity(InIntensity);
	SmoothedI = Intensity.load();
}

bool UHollowSynthWave::IsLooping(EHollowSynth InType)
{
	return InType == EHollowSynth::Drone || InType == EHollowSynth::Heartbeat
		|| InType == EHollowSynth::Breath || InType == EHollowSynth::Static;
}

float UHollowSynthWave::GetLength(EHollowSynth InType)
{
	switch (InType)
	{
	case EHollowSynth::Footstep: return 0.4f;
	case EHollowSynth::Stinger:  return 3.6f;
	case EHollowSynth::Knock:    return 1.4f;
	case EHollowSynth::Creak:    return 1.9f;
	case EHollowSynth::Whisper:  return 2.6f;
	case EHollowSynth::Click:    return 0.12f;
	default:                     return 0.f;
	}
}

float UHollowSynthWave::Osc(int32 Index, float Freq)
{
	float& P = Phase[Index];
	P += Freq / SR;
	P -= FMath::FloorToFloat(P);
	return FMath::Sin(P * 2.f * PI);
}

int32 UHollowSynthWave::OnGeneratePCMAudio(TArray<uint8>& OutAudio, int32 NumSamples)
{
	OutAudio.Reset();
	OutAudio.AddUninitialized(NumSamples * sizeof(int16));
	int16* Out = reinterpret_cast<int16*>(OutAudio.GetData());
	for (int32 i = 0; i < NumSamples; ++i)
	{
		const double T = static_cast<double>(SampleIndex) / SR;
		const float S = FMath::Clamp(NextSample(T), -1.f, 1.f);
		Out[i] = static_cast<int16>(S * 32000.f);
		++SampleIndex;
	}
	return NumSamples;
}

float UHollowSynthWave::NextSample(double T)
{
	// Smooth intensity changes to avoid zipper noise.
	SmoothedI += (Intensity.load() - SmoothedI) * 0.0005f;
	const float I = SmoothedI;
	const float N = Noise();
	const float t = static_cast<float>(T);

	switch (Type)
	{
	case EHollowSynth::Drone:
	{
		// Sub-bass beating pair (36 / 36.6 Hz) + fifth + dissonant tritone shimmer that grows with threat.
		const float Lfo = 0.65f + 0.35f * Osc(7, 0.06f);
		float S = 0.45f * Osc(0, 36.f * Variation) + 0.35f * Osc(1, 36.6f * Variation)
			+ (0.10f + 0.20f * I) * Osc(2, 54.f * Variation)
			+ 0.05f * I * Osc(3, 233.1f) * Osc(4, 0.31f);
		LP1 += 0.015f * (N - LP1);
		S += (0.6f + 1.6f * I) * LP1;
		return S * Lfo * 0.42f;
	}
	case EHollowSynth::Heartbeat:
	{
		const double Bpm = 56.0 + 84.0 * I;
		const double Period = 60.0 / Bpm;
		const float Local = static_cast<float>(FMath::Fmod(T, Period));
		auto Beat = [](float X) { return X >= 0.f ? FMath::Sin(2.f * PI * 46.f * X) * FMath::Exp(-X * 15.f) : 0.f; };
		const float S = Beat(Local) + 0.62f * Beat(Local - 0.27f);
		const float Gain = 0.04f + 0.96f * I * I;
		return S * Gain * 0.95f;
	}
	case EHollowSynth::Breath:
	{
		const double Period = 4.2 - 2.5 * I;
		const float Ph = static_cast<float>(FMath::Fmod(T, Period) / Period);
		float Env = 0.f;
		if (Ph < 0.38f)       { Env = 0.7f * FMath::Square(FMath::Sin(PI * Ph / 0.38f)); }
		else if (Ph > 0.44f && Ph < 0.94f) { Env = FMath::Square(FMath::Sin(PI * (Ph - 0.44f) / 0.5f)); }
		LP1 += 0.30f * (N - LP1);
		LP2 += 0.04f * (LP1 - LP2);
		const float Band = LP1 - LP2;
		return Band * Env * (0.05f + 0.95f * I) * 1.4f;
	}
	case EHollowSynth::Footstep:
	{
		if (t > 0.4f) { return 0.f; }
		const float Thump = FMath::Sin(2.f * PI * 68.f * Variation * t) * FMath::Exp(-t * 28.f);
		LP1 += 0.35f * (N - LP1);
		const float Grit = LP1 * FMath::Exp(-t * 42.f);
		return (Thump * 0.75f + Grit * 0.9f) * 0.9f;
	}
	case EHollowSynth::Stinger:
	{
		if (t > 3.6f) { return 0.f; }
		const float Env = FMath::Min(1.f, t / 0.03f) * FMath::Exp(-t * 0.95f);
		const float Trem = 0.7f + 0.3f * Osc(5, 7.3f);
		const float Cluster = 0.25f * (Osc(0, 196.f * Variation) + Osc(1, 207.7f * Variation) + Osc(2, 277.2f * Variation) + Osc(3, 415.3f * Variation));
		LP1 += 0.09f * (N - LP1);
		const float Air = LP1 * 2.2f * FMath::Exp(-t * 1.4f);
		const float Sub = FMath::Sin(2.f * PI * 31.f * t) * FMath::Exp(-t * 1.8f) * 0.7f;
		return (Cluster * Trem * 0.6f + Air + Sub) * Env * 0.8f;
	}
	case EHollowSynth::Knock:
	{
		static const float Hits[3] = { 0.f, 0.34f, 0.63f };
		float S = 0.f;
		for (float H : Hits)
		{
			const float X = t - H;
			if (X >= 0.f && X < 0.4f)
			{
				S += (FMath::Sin(2.f * PI * 92.f * Variation * X) * 0.8f + N * 0.35f) * FMath::Exp(-X * 30.f);
			}
		}
		return S * 0.9f;
	}
	case EHollowSynth::Creak:
	{
		if (t > 1.9f) { return 0.f; }
		const float Env = FMath::Pow(FMath::Max(0.f, FMath::Sin(PI * t / 1.9f)), 1.5f);
		LP3 += 0.001f * (N - LP3);
		const float Freq = 110.f * Variation + 30.f * FMath::Sin(2.f * PI * 0.55f * t) + 400.f * LP3;
		Phase[0] += FMath::Max(Freq, 20.f) / SR;
		Phase[0] -= FMath::FloorToFloat(Phase[0]);
		const float Pulse = Phase[0] < 0.12f ? 1.f : -0.14f;	// stick-slip friction
		LP1 += 0.22f * (Pulse - LP1);
		LP2 += 0.02f * (LP1 - LP2);
		return (LP1 - LP2) * Env * 0.75f;
	}
	case EHollowSynth::Static:
	{
		LP1 += 0.55f * (N - LP1);
		const bool bBurst = Rng.FRand() < 0.0004f + 0.002f * I;
		const float Crackle = bBurst ? Rng.FRandRange(-1.f, 1.f) : 0.f;
		return (LP1 * (0.12f + 0.5f * I) + Crackle * 0.8f) * 0.6f;
	}
	case EHollowSynth::Whisper:
	{
		if (t > 2.6f) { return 0.f; }
		const float Env = FMath::Sin(PI * t / 2.6f);
		const float Syll = 0.5f + 0.5f * FMath::Sin(2.f * PI * 4.4f * t + 1.7f * FMath::Sin(2.f * PI * 1.3f * t));
		LP1 += 0.6f * (N - LP1);
		LP2 += 0.12f * (LP1 - LP2);
		const float Hiss = LP1 - LP2;
		return Hiss * Env * Syll * 1.1f;
	}
	case EHollowSynth::Click:
	{
		if (t > 0.12f) { return 0.f; }
		const float A = FMath::Exp(-t * 180.f) * (N * 0.6f + FMath::Sin(2.f * PI * 1900.f * t) * 0.4f);
		const float X = t - 0.045f;
		const float B = X > 0.f ? FMath::Exp(-X * 220.f) * N * 0.4f : 0.f;
		return (A + B) * 0.8f;
	}
	default:
		return 0.f;
	}
}
