# Games in Godot, Unity or Unreal

Find the engine and its exact version first (`project.godot`, `ProjectSettings/ProjectVersion.txt`, the `.uproject`). Write for that version. If you are unsure of an API, look in the project or the version's documentation instead of remembering.

## In every engine
- Keep each object's job small, and let parts talk through signals or events, not by searching the scene for each other. Rules and numbers live in data files that a designer can change.
- Physics goes in the fixed step, input is read every frame, cameras move after everything else. Multiply by the step's time once, never twice.
- Do not move a physics body by setting its position. Set velocity, or use the body's own move function.
- Name collision layers and write down what meets what. Most "it falls through" bugs are here.
- Pool what appears often. Load large things before they are needed.
- Never edit generated folders. Keep `.import`, `.meta` and scene files together with what they belong to, or links break.

## Godot 4
GDScript with types. `CharacterBody2D/3D`: set `velocity`, call `move_and_slide()` without arguments, in `_physics_process`. Signals with `signal.connect(callable)`; `await`, not `yield`; `@export`, `@onready`. `TileMapLayer` nodes in newer versions instead of one `TileMap`. Custom `Resource` classes for data, `duplicate()` before changing a shared one. Interfaces with containers and anchors, not positions. Check without a window: `godot --headless --path . --import`, then run a small test scene with `--quit-after`.

## Unity
Look at which render pipeline and which input system the project uses, and keep to them. Cache `GetComponent` in `Awake`. Physics in `FixedUpdate`; newer versions call it `linearVelocity`. `[SerializeField] private`, not public fields. ScriptableObjects for data, never written to during play. Unsubscribe in `OnDisable` what was subscribed in `OnEnable`. `TryGetComponent`; `== null` works for destroyed objects, `?.` does not. Check with a batch-mode build or tests and read the log.

## Unreal 5
Every `UObject` pointer kept in a class is a `UPROPERTY` with `TObjectPtr`, or it can be collected. `GENERATED_BODY()`, the `.generated.h` include last, and the module listed in `Build.cs`. Rules in GameMode (server only), shared state in GameState, per player in PlayerState. Enhanced Input for controls. Bind delegates in `BeginPlay`, not in constructors. Turn off ticking where it is not needed. After changing headers close the editor and build; live coding does not handle those safely. Blueprints for tuning and looks, C++ for systems.

## Multiplayer
The server decides. A client sends what it wants to do, never results. Decide this at the start; it cannot be added at the end.

## Before it is done
The project opens and builds with no new errors. Play the changed part from a cold start, not only from the test scene. Test the lowest frame rate you support by capping it to 30, and pausing, restarting and changing scenes in the middle. Say plainly what you could not run.
