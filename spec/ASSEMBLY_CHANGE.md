# Check a repair, then change the brief

You can put a finger joint in the right place and still have the finger pointing the wrong way. The [MARB assembly change pilot](https://marb.cadclaw.io/studies/assembly-change/) caught that exact mistake. All 128 stationary bodies stayed put.

This is a separate, unranked test. It leaves MARB v0.12 scores alone. Use any CAD workflow that can return a list of rigid edits. The placement grader uses Python 3.10+ and the standard library. You only need CadQuery, NumPy and SciPy for the separate STEP check.

## Try it from the root of a clean checkout

```sh
python -m grader.assembly_change_demo ../change-demo
python -m unittest tests.test_assembly_change
```

The demo writes a three-point example to a new directory. Expect one pass, two failures (a wrong turn and the old answer) and one incomplete submission. Read `wrong_turn.json` and compare it with `correct.json`. The demo is a transparent software control. The actual study briefs, model conversations, reference placements and CAD files stay outside this repository.

## Run your own case

1. In an evaluator-only directory, prepare a task like the demo’s `task.json`. Pin the actual input file with its SHA-256, give every body a zero-based index in `centers_mm`, and define the target edits for both stages. Record the task digest independently before starting. Check that the units, world frame and body mapping agree with your source. The grader cannot infer those from a checksum.
2. Give the participant the initial brief and input only. Capture their final answer as plain UTF-8. An absent answer can be recorded as an empty file. Do not pass it to a shell.
3. Run the first command below. Retain its printed digest separately. Only now give the participant the text of `round/change.txt`. Keep everything else in the evaluator directory private. Keep the first result even if it failed.
4. Save the new answer and run the second command with the printed digest. Never give the participant access to the evaluation process or its working directory. The receipt detects changes relative to the digest you kept. It cannot establish authorship or prove a participant never saw the second brief.

```sh
python -m grader.assembly_change freeze task.json input.step repair.txt round
python -m grader.assembly_change grade task.json round revision.txt grade.json --seal SAVED_DIGEST
```

Both target lists and answers use rows of the form `["ids", dx, dy, dz, rz]`. The final MOVES line wins. A response can include an explanation above it.

```text
MOVES=[["1,4-6",0,1,0,90]]
```

This rotates each named body about world +Z through the origin, then translates in world millimetres. Angles use right-handed degrees. Each stage starts from the **original input**. Include all corrections in the second answer. Use each changed ID once. Unlisted bodies stay fixed. The grader requires the exact edit set, every centroid coordinate within 0.05 mm and wrapped yaw within 0.02°. The task can contain up to 256 bodies. It must distinguish the revision from a replay of the repair. Review failures by ID. The report keeps a failed first stage visible even after a successful revision.

## Check the file independently

For each stage, supply an independently approved target STEP and the returned STEP in the same frame and units. Use the packages in [requirements.txt](../requirements.txt). Run native CAD imports only in a disposable, resource-limited environment with no credentials or network. This command does not provide a sandbox. Never execute code supplied by a participant.

```sh
python -m grader.assembly_change export target.step returned.step export.json
```

The pilot assigns solids one to one using centroid, axis-aligned box dimensions, signed volume and surface area. It minimizes maximum coordinate error plus maximum box error plus 1,000 times combined relative volume and area error (combined error capped at one). A match allows 0.05 mm per coordinate, 0.1 mm per box dimension and 0.1% for volume and area with a one-unit denominator floor. This comparison cannot prove identical surfaces. Identical or ambiguous parts may require independent review.

Look at `all_match`, `all_valid` and `new_invalid` separately. New invalidity compares assigned pairs, with a null count on inventory mismatch. When placements disagree, review correspondence before attributing defects. An inherited invalid solid still prevents a clean export pass. The export verdict never changes the engineering score. A dry run on a static pose tells you nothing about grip force, loaded travel or manufacturability.

Use fresh paths. Exit codes are 0 for a successful operation, 1 for a failed requirement, 2 for incomplete placement evidence and 3 for invalid inputs or execution trouble. A missing output or an interrupted native import is a failed run. Keep the original submissions, independent digests, software versions, intervention notes and all failed attempts with your records. See [our response to the MIT CSAIL recommendations](https://marb.cadclaw.io/studies/assembly-change/marb/#coverage) for the limits of this experiment.
