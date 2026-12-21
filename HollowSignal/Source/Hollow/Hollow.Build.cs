using UnrealBuildTool;

public class Hollow : ModuleRules
{
	public Hollow(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicIncludePaths.Add(ModuleDirectory);

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core", "CoreUObject", "Engine", "InputCore",
			"EnhancedInput",
			"AIModule", "NavigationSystem", "GameplayTasks",
			"AudioCaptureCore", "AudioMixer",
			"OnlineSubsystem", "OnlineSubsystemUtils"
		});
	}
}
