# Blender-based dataset generators we could learn from or add

Date: 2026-12-06. Scope: public code that renders synthetic images or videos with Blender (or a
Blender-backed framework such as Kubric, BlenderProc, Infinigen), mapped to task families our
library could add under the generator contract (src/vtf/core/contract.py).

## How this was done

- Every source cited here was saved with the project's own `fetch_source` tool
  (src/vtf/agents/tools.py), pointed at `docs/sources/blender/`. Each saved file starts with the
  URL and fetch date. The gauge paper sources were already in `docs/sources/` from earlier work.
- Licences were checked three ways: the GitHub API licence field, the raw LICENSE file in the repo
  (saved as `*_license.txt`), and for datasets the Hugging Face dataset card. GitHub reports
  `NOASSERTION` for several CLEVR forks; reading the files showed they are BSD or MIT (details below).
- Quotes are written as `Quote (<slug>): "<text>"`, where the slug is the file name in
  `docs/sources/blender/` (or `docs/sources/` for the gauge paper). Every quote in this file was
  checked with `vtf.agents.tools.quote_check` (whitespace and case normalised, as the project's
  prior-work test does).
- Render costs marked "estimate" are our own estimates, not claims from the sources.
- No third-party code was copied anywhere. Nothing outside `docs/` was changed.

Our worker has Blender 4.2. That matters: most CLEVR-era code targets Blender 2.78 to 2.79
(pre-2.8 API, Blender Internal materials), so it cannot run unchanged; Infinigen and BlenderProc
already target 4.2.

## Licence rules applied

- BSD, MIT, Apache-2.0: code may be copied or adapted, keeping the copyright notice (Apache also
  needs NOTICE handling). Even so, the recommendation below is to reimplement scenes in our own
  `blender_scene.py` style (as gauge_3d does) and only borrow ideas, because the old code does not
  run on Blender 4.2 anyway.
- GPL-3.0 (BlenderProc, CoPhy, and the BlenderProc fork inside MirrorVerse): copyleft. Do not copy
  into `src/` without an explicit licence decision. Using the tool as a separate program is a
  different question we have not settled.
- No licence file: all rights reserved by default. Do not copy code; reading for ideas only.
- Dataset licences (images, questions) are separate from code licences and are listed per entry.
  We would generate our own images, so dataset licences matter only if we reuse their assets.

## Candidate inventory

Columns: code licence as found in the repo; Blender version as stated; what it asks; what ground
truth it exports; render cost; fit to our contract.

### 1. CLEVR generator (facebookresearch/clevr-dataset-gen)

- Repo: https://github.com/facebookresearch/clevr-dataset-gen
- Code licence: BSD (Facebook BSD 3-clause text). Quote (clevr_gen_license): "BSD License For clevr-dataset-gen software"
- Dataset licence: CC BY 4.0. Quote (clevr_page): "All data is released under the Creative Commons CC BY 4.0 license."
- Blender: 2.78c. Quote (clevr_gen_image_readme): "code has been developed and tested using Blender version 2.78c but other versions may work as well"
- Questions: compositional attribute, counting, comparison, spatial relations, via functional
  programs executed on the scene JSON. Quote (clevr_gen_readme): "There is a cylinder that is on the right side of the large yellow object behind the blue ball; is there a shiny cube in front of it?"
- Ground truth: scene JSON (3D coords, pixel coords, attributes, relations); a flat-shaded
  index pre-render used to reject hidden objects. Quote (clevr_gen_image_readme): "each object must occupy at least 100 pixels in the rendered image"
- Cost (estimate): 480x320 Cycles, about 1 to 5 s per image on a modern GPU.
- Fit: this is exactly program(spec): scene spec = list of objects; answers are program
  executions on the spec. Gate = per-object visible pixel count from an object-index pass (same
  mechanism gauge_3d already uses for the needle), plus projected centroid vs mask centroid for each
  object to confirm placement, plus relation checks recomputed from measured centroids and depth.
  The CLEVR look itself is saturated (old models score very high), so the value is in the harder
  variants below, not plain CLEVR.

### 2. Super-CLEVR (Lizw14/Super-CLEVR)

- Repo: https://github.com/Lizw14/Super-CLEVR
- Code licence: a copy of the CLEVR BSD licence (GitHub shows NOASSERTION). Quote (superclevr_license): "BSD License For clevr-dataset-gen software"
- Dataset licence: MIT on Hugging Face. Quote (superclevr_hf_card): "license: mit"
- Blender: 2.79b. Quote (superclevr_readme): "Install Blender 2.79b. This repo is highly built on the"
- Questions: CLEVR-style plus object parts on vehicles. Quote (superclevr_readme): "Super-CLEVR contains 30k images of vehicles"
- Ground truth: scene JSON with part annotations.
- Assets: CGPart vehicle models; their licence was not verified. We would need our own CC0 models.
- Fit: same as CLEVR with oriented, part-bearing objects. Base for Spatial457 and Super-CLEVR-3D.

### 3. Super-CLEVR-3D (XingruiWang/superclevr-3D-question; wrapper repo XingruiWang/3D-Aware-VQA)

- Repos: https://github.com/XingruiWang/superclevr-3D-question , https://github.com/XingruiWang/3D-Aware-VQA
- Code licence: superclevr-3D-question is MIT. Quote (superclevr3d_license): "MIT License Copyright (c) 2024 Xingrui Wang". The 3D-Aware-VQA wrapper has no licence file found.
- Blender: inherits Super-CLEVR (2.79b).
- Questions: 3D pose, parts, occlusion. Quote (superclevr3d_readme): "the questions are about the explicit 3D configuration of the objects from images"
- Fit: occlusion and pose questions; answers from spec (yaw angle buckets, which object occludes
  which). Gate: amodal vs visible mask per object (render each object's full mask with an
  object-index pass where other objects are set to holdout, compare with in-scene visible mask)
  gives a measured occlusion ratio to compare with the spec's intended occlusion.

### 4. Spatial457 (XingruiWang/Spatial457), CVPR 2025

- Repo: https://github.com/XingruiWang/Spatial457
- Code licence: no licence found (GitHub API reports none; no LICENSE file at HEAD). Do not copy.
- Dataset licence: Apache-2.0 on Hugging Face. Quote (spatial457_hf_card): "license: apache-2.0"
- Blender: bpy 3.5. Quote (spatial457_readme): "pip install bpy==3.5.0"
- Assets: Quote (spatial457_readme): "Contents: CGPart 3D models, colored variants, textures, HDRI maps, Blender scenes" (asset licence not verified).
- Questions: 7 types over 5 levels (single object, multi-object, 2D spatial, occlusion, 3D pose,
  collision prediction, 6D spatial). Frontier result, same order of columns as the paper table.
  Quote (spatial457_fulltext): "Single Object Multi-Obj. 2D Spatial Occlusion 3D Pose Collisions 6D Spatial"
  Quote (spatial457_fulltext): "GPT-4o [29] 74.46 62.88 56.14 48.40 42.41 38.41 37.01"
  Quote (spatial457_fulltext): "Human 89.97 86.83 84.95 82.76 84.95 81.82 79.94"
  Quote (spatial457_paper): "observing a general decline in performance as task complexity increases, particularly in 3D reasoning and 6D spatial tasks"
- Fit: the strongest evidence in this survey that 3D pose and occlusion questions separate
  frontier models (GPT-4o 37 vs human 80 on 6D spatial). We would reimplement from the paper's
  design, not the code.

### 5. CLEVRER (chuangg/CLEVRER)

- Repo: https://github.com/chuangg/CLEVRER (model code only). Project page http://clevrer.csail.mit.edu/
- Code licence: no licence found. The repo contains the model, not the generator. Quote (clevrer_repo_readme): "The code mainly consists of two parts, including the"
- Questions: Quote (clevrer_page): "CLEVRER includes four types of question: descriptive"
- Fit: design reference only (collision event questions). Use DynSuperCLEVR or Kubric instead,
  which have licensed generator code.

### 6. DynSuperCLEVR, formerly SuperCLEVR-Physics (XingruiWang/DynSuperCLEVR), ICLR 2025

- Repo: https://github.com/XingruiWang/DynSuperCLEVR
- Code licence: MIT. Quote (dynsuperclevr_license): "MIT License Copyright (c) 2024 Xingrui Wang"
- Dataset licence: Apache-2.0 on Hugging Face (dynsuperclevr_hf_card).
- Blender: bpy 3.5, on a modified Kubric. Quote (dynsuperclevr_readme): "pip install bpy==3.5" and Quote (dynsuperclevr_readme): "We modified the original package to control more dynamical properties."
- Questions: velocity, acceleration, collisions; factual, predictive, counterfactual. Quote (dynsuperclevr_paper): "previous video question answering models and large multimodal models struggle with questions about 4D dynamics"
- Ground truth: per-scene events.json and metadata.json with 3D positions, velocities, forces, mass,
  friction, collision events.
- Cost (estimate): 120 frames per video; one to several GPU-minutes per video.
- Fit: program(spec) = run PyBullet from the spec's initial state, answer from the simulated
  trajectory (which object hits which, which moves fastest, will X stop before Y). Gate = per-frame
  segmentation centroids reprojected and compared with simulated positions; collision frames
  checked by mask contact. Determinism needs care (pin PyBullet version and step size).

### 7. Kubric and MOVi (google-research/kubric)

- Repo: https://github.com/google-research/kubric
- Code licence: Apache-2.0 (kubric_license).
- Blender: a custom bpy build of 2.93. Quote (kubric_blender_dockerfile): "--branch blender-v2.93-release"
- What it is: Quote (kubric_readme): "Kubric is mainly built on-top of pybullet (for physics simulation) and Blender (for rendering)"
- Ground truth: Quote (kubric_readme): "rich annotations such as instance segmentation masks, depth maps, and optical flow"; MOVi adds per-instance 3D positions, quaternions, velocities, visibility and collision events. Quote (kubric_movi_readme): "Instance segmentation as per-pixel object-id with"
- Scenes: Quote (kubric_movi_readme): "Each dataset consists of random scenes, each being a 2 second rigid body simulation with a few objects falling."
- Assets: MOVi-C to E use Google Scanned Objects and Poly Haven HDRIs (asset licences to be checked before use).
- Cost (estimate): 24 frames at 256x256, tens of seconds to a few minutes per scene on GPU.
- Fit: best licensed engine for physics plus perfect masks. Problem: the 2.93 pin does not match
  our Blender 4.2 worker; we would either run Kubric's own container on the cluster or port the
  few pieces we need (camera, object placement, PyBullet loop) into our own 4.2 script.

### 8. CATER (rohitgirdhar/CATER)

- Repo: https://github.com/rohitgirdhar/CATER
- Code licence: Apache-2.0. Quote (cater_readme): "CATER is Apache 2.0 licensed, as found in the LICENSE file."
- Blender: 2.79b. Quote (cater_generate_readme): "the code was tested with v2.79b"
- Questions: action recognition and final location of a target object hidden by cups (the cup
  game). Quote (cater_paper): "tests the ability to recognize compositions of object movements that require long-term reasoning"
- Fit: video task "where is the ball at the end" with answer from the scripted motion plan; gate =
  object-index masks per frame confirm containment and final grid cell. Needs multi-frame input.

### 9. CLEVR-Change (Seth-Park/RobustChangeCaptioning)

- Repo: https://github.com/Seth-Park/RobustChangeCaptioning
- Code licence: no licence found. Do not copy. (It also ships model code and a data download, not a generator.)
- Design: Quote (clevr_change_paper): "we collect a CLEVR-Change dataset, built off the CLEVR engine, with 5 types of scene changes"
- Fit: easy to build ourselves: render spec A and spec B = A plus one edit (move, recolour, add,
  drop, swap) under a camera nuisance change. Answer from the spec diff. Gate: object-index masks
  of both renders confirm the edited object is visible in both and nothing else moved.

### 10. CLEVR-Ref+ (ccvl/clevr-refplus-dataset-gen)

- Repo: https://github.com/ccvl/clevr-refplus-dataset-gen
- Code licence: BSD (CLEVR text plus a second copyright). Quote (clevr_refplus_license): "For clevr-refplus-dataset-gen software"
- Ground truth: Quote (clevr_refplus_readme): "the bounding box and segmentation mask annotations are ready"
- Fit: referring expressions with box or mask answers; for VQA we would ask "which object (A to E
  labels) is ...". Gate = mask of the referred object.

### 11. ClevrTex (karazijal/clevrtex-generation)

- Repo: https://github.com/karazijal/clevrtex-generation
- Code licence: BSD-3-Clause. Quote (clevrtex_license): "BSD 3-Clause License Copyright (c) 2021, Laurynas Karazija"
- Blender: 2.92. Quote (clevrtex_readme): "We used blender 2.92.3 for rendering."
- Materials v2 are CC0. Quote (clevrtex_readme): "available under CC0 licenses"
- Scenes: Quote (clevrtex_paper): "It includes 50k examples depicting 3-10 objects arranged on a background"
- Fit: textured objects on textured floors (camouflage variant) make counting and segmentation
  much harder than CLEVR. Good nuisance and difficulty knob for a counting generator.

### 12. CLEVR-Hans, CLEVR-X, CLOSURE, CLEVR-Math (question or label layers on CLEVR)

- CLEVR-Hans (ml-research/CLEVR-Hans): MIT. Quote (clevr_hans_readme): "we have created a confounded data set"
- CLEVR-X (ExplainableML/CLEVR-X): BSD-3-Clause. Quote (clevr_x_readme): "It contains code to generate the CLEVR-X dataset"
- CLOSURE (rizar/CLOSURE): MIT in a NOTICE_AND_LICENSE file. Quote (closure_license): "This code is released under the MIT License"
- CLEVR-Math (dali-does/clevr-math): CLEVR BSD copy. Quote (clevr_math_readme): "contains the code necessary to generate the dataset"
- Fit: these are question templates over CLEVR scenes. CLEVR-Math (arithmetic over "remove all
  red cubes, how many are left") is a cheap extra family on any counting generator.

### 13. CLEVR-Object-Centric, multi-view (NanboLi/CLEVR-Object-Centric, was CLEVR-MultiView)

- Repo: https://github.com/NanboLi/CLEVR-Object-Centric
- Code licence: MIT (clevr_multiview_license). Blender 2.79b.
- Quote (clevr_multiview_readme): "Multi-view image observation generations"
- Fit: two views of one scene: "which object in view 2 is the red cube from view 1", "how many
  objects are hidden in view 1 but visible in view 2". Gate = object-index masks in both views.

### 14. CLEVR Mental Rotation Tests (christopher-beckham/clevr-mrt)

- Code licence: no licence found. Do not copy. The README has no generator instructions.
- Fit: design idea only (answer a spatial question from a viewpoint different from the image).

### 15. BlenderProc (DLR-RM/BlenderProc)

- Repo: https://github.com/DLR-RM/BlenderProc
- Code licence: GPL-3.0. Quote (blenderproc_license): "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007"
- Blender: 4.2.1. Quote (blenderproc_install_utility): "right now only support blender-4.2.1"
- Ground truth: Quote (blenderproc_readme): "Rendering: RGB, stereo, depth, normal and segmentation images/sequences."
- Fit: matches our Blender version and has good loaders (ShapeNet, 3D-FRONT, BOP), but GPL.
  Treat as a reference for how to do things in 4.2, not as a dependency of `src/`.

### 16. Infinigen and Infinigen Indoors (princeton-vl/infinigen)

- Repo: https://github.com/princeton-vl/infinigen
- Code licence: BSD-3-Clause. Quote (infinigen_license): "BSD 3-Clause License Copyright (c) 2023, Princeton University" and Quote (infinigen_indoors_paper): "Infinigen Indoors is open-sourced under the BSD license."
- Blender: bpy 4.2.0, same major version as our worker. Quote (infinigen_pyproject): "bpy==4.2.0"
- What it is: Quote (infinigen_indoors_paper): "a Blender-based procedural generator of photorealistic indoor scenes"
- Ground truth: Quote (infinigen_gt): "Infinigen saves three types of semantic segmentation masks" and Quote (infinigen_gt): "Depth is stored as a 2H x 2W 32-bit floating point numpy array." Basic passes need no GPU: Quote (infinigen_gt): "It is also able to run without a GPU."
- Cost (estimate): the heaviest here; one indoor scene takes tens of minutes to hours of CPU time
  to generate and solve, then Cycles renders per camera. Many cameras per scene amortise it.
- Fit: photoreal rooms with exact instance masks and depth: "how many chairs are in the room",
  "which is closer to the camera, the lamp or the sofa", "is the mug on the table left of the
  laptop". program(spec) answers from the solved scene graph (object list, 3D boxes, relations);
  gate = instance masks (visible pixel thresholds, ambiguity bands), depth map at mask pixels for
  depth comparisons. Highest realism and best licence match; highest engineering cost.
- Infinigen-Articulated (princeton-vl/infinigen-articulated): no licence file found at HEAD of that
  repo; the same work is also on a branch of the BSD main repo.

### 17. Objaverse rendering (allenai/objaverse-rendering)

- Code licence: Apache-2.0 (objaverse_rendering_license). Blender 3.2.2.
- Quote (objaverse_rendering_readme): "Scripts to perform distributed rendering of Objaverse objects in Blender across many GPUs and processes."
- Fit: an asset source, not a task. Objaverse objects carry per-object licences (many CC BY,
  some non-commercial); filter by licence before use.

### 18. Stanford ShapeNet renderer (panmari/stanford-shapenet-renderer)

- Code licence: MIT (shapenet_renderer_license). Quote (shapenet_renderer_readme): "Tested with Blender 2.9"
- Ground truth: Quote (shapenet_renderer_readme): "depth, albedo, normal and id maps are dumped for every image"
- Fit: small reference for multi-pass output; ShapeNet itself has restrictive terms, so prefer
  CC0 assets.

### 19. BYO-Eval (byoeval/BYO-EVAL), 2025

- Repo: https://github.com/byoeval/BYO-EVAL
- Code licence: MIT (byo_eval_license). Blender: bpy 4.0. Quote (byo_eval_requirements): "bpy==4.0.0"
- Questions: Quote (byo_eval_readme): "Counting, Identification, and Localization of objects" on chess and poker scenes, with blur and card-overlap knobs. Quote (byo_eval_paper): "we build collections of images with gradually more challenging variations in the content of interest"
- Fit: closest in spirit to our library (procedural difficulty ladders for VLM diagnosis). Chess
  piece counting and card counting under overlap are direct counting families; our addition would
  be the gate (object-index visibility) and nuisance-invariance tests.

### 20. GRiD-3D (relative directions), IJCAI 2022

- Paper only saved; we did not locate a licensed code repo.
- Quote (grid3d_fulltext): "rendered using Blender" and Quote (grid3d_fulltext): "All 3D models of the objects were obtained from BlenderKit"
- Fit: "is the cup in front of the horse from the horse's point of view" (intrinsic frame).
  Answer from object yaw in the spec; gate = front-marker projection.

### 21. 3DSRBench, ICCV 2025

- Paper only; no code repo found. Quote (threedsrbench_paper): "2,772 manually annotated visual question-answer pairs across 12 question types"
- Relevant remark on synthetic data: Quote (threedsrbench_fulltext): "previous datasets often adopted synthetic environments, e.g., Blender"
- Fit: question taxonomy (height, orientation, location, multi-object) and the FlipEval idea
  (paired images with opposite answers) map well onto our answer-balance requirement.

### 22. SPEC (wjpoom/SPEC), CVPR 2024

- Code licence: no licence found. Dataset Apache-2.0 on Hugging Face (spec_hf_card).
- Not Blender as far as the saved README and abstract show (the abstract describes a synthesis
  pipeline, not a renderer). Questions: Quote (spec_paper): "to diagnose the comprehension of object size, position, existence, and count". Result: Quote (spec_paper): "their performance is close to random guess" (for CLIP-style models).
- Fit: design reference for size, position, existence, count families with minimal pairs.

### 23. ComPhy, ICLR 2022

- Project page only; no generator code found. Quote (comphy_page): "others like mass and electric charge are not directly visible"
- Fit: hidden property inference (which object is heavier from how it moves after a collision).
  Can be built on a PyBullet plus Blender loop like DynSuperCLEVR.

### 24. CoPhy (fabienbaradel/cophy)

- Code licence: GPL-3.0 (cophy_license). Do not copy.
- Ground truth: Quote (cophy_readme): "the sequence of state information of each block (3D position, 4D quaternion and their associated velocities)"
- Fit: block tower stability and counterfactual outcomes; reimplement from scratch.

### 25. CRIPP-VQA (maitreyapatel/cripp-vqa)

- Code licence: MIT (cripp_vqa_license). Quote (cripp_vqa_readme): "Counterfactual Reasoning about Implicit Physical Properties via Video Question Answering"
- The repo has model code and instructions to regenerate videos from annotations.

### 26. Physion (not Blender)

- Generated with ThreeDWorld (Unity), not Blender. Quote (physion_repo_readme): "This repo depends on outputs from"
  (followed by `tdw_physics`). Listed only to rule it out.

### 27. Mirrors: SynMirror and MirrorVerse (val-iisc)

- Repos: https://github.com/val-iisc/Reflecting-Reality (MIT), https://github.com/val-iisc/MirrorVerse (MIT at the top level).
- The dataset generator lives in a BlenderProc fork inside MirrorVerse. Quote (mirrorverse_readme): "BlenderProc/reflection/README.md". BlenderProc is GPL-3.0, so treat that folder as GPL. Do not copy.
- Dataset: SynMirror is ODC-BY (synmirror_hf); assets are Objaverse and ABO.
- Ground truth: Quote (reflecting_reality_readme): "along with their associated depth maps, normal maps and instance-wise segmentation masks"
- Fit: built for diffusion training, not QA, but shows mirror scenes render well in Blender.
  QA ideas: "how many cups are on the table (ignore reflections)", "in the mirror, is the red
  object to the left or right of the blue one", "which object is not reflected". Answers from the
  spec (object list, mirror plane, camera). Gate: render with and without each object and
  difference the mirror region to get each object's reflected mask (the object-index pass gives the
  mirror's own index on mirror pixels, so masks of reflections need this difference trick).

### 28. Shadows: Shadow-Sunlight and Shadow-Pointlight

- Paper only. Quote (shadow_datasets_fulltext): "Shadow datasets are generated using Blender [3] with the Cycle rendering engine." Quote (shadow_datasets_fulltext): "simulate the causal relations between light, object, floor, and shadow"
- Fit: "which direction is the light coming from", "which shadow belongs to the cone", "which
  object is taller, judged from shadow length with the sun at a known elevation". Answers from
  light and object positions in the spec. Gate: shadow mask from a render with versus without the
  light (or with the object set to shadow-only), its direction and length measured against the
  spec.

### 29. Scene text and documents in 3D

- Sim2Real Docs (fidelity/sim2real-docs): Apache-2.0 (sim2real_docs_license). Quote (sim2real_docs_readme): "It enables programmatic 3D rendering of documents using Blender" and Quote (sim2real_docs_readme): "tested on Blender version >=2.91"
- UnrealText and SynthText3D are Unreal Engine, not Blender (not saved, not cited further).
- Fit: we already composite exact charts onto photographed pages (src/vtf/photoreal). A Blender
  version would put our exact chart or label texture on a curved or folded surface (bottle label,
  bent page, signboard at an angle). Answer from the spec; gate = UV-projected registration of known
  marker corners plus OCR identity of the rendered text, as the photoreal gate already does.

### 30. Instrument reading in 3D

- Ours: gauge_3d (src/vtf/generators/gauge3d), Blender 4.2, object-index needle mask gate.
- Prior work: the WACV 2024 gauge paper used Blender. Quote (wacv_gauge): "We use the 3D creation suite Blender to generate diverse synthetic training samples." Its repo (fuankarion/automatic-gauge-reading) has no licence found. Do not copy.
- Fit: extend the gauge_3d pattern to our other meters (clock, thermometer, measuring cylinder,
  dial meter) by using their 2D renders as textures in 3D housings, adding glass, parallax and
  glare. A measuring cylinder with a real liquid meniscus seen through curved glass is a genuinely
  3D reading task that 2D drawings cannot pose.

### 31. Helper libraries

- BlenderSynth (OllieBoyne/BlenderSynth): MIT. Quote (blendersynth_readme): "BlenderSynth supports Blender 3 and 4." Useful reference for AOV passes and multiview rendering on 4.x.

## Task categories we could add

| Category | Example questions | Exact answer from spec | Gate measures | Prior work |
|---|---|---|---|---|
| A. 3D counting under occlusion and clutter | How many mugs? How many red metal objects? | object list with attributes | per-object visible pixels from object-index pass; ban objects in the ambiguity band | CLEVR, ClevrTex, BYO-Eval, Infinigen |
| B. 3D orientation and 6D spatial relations | Is the bus facing the car? Is the bike left of the truck from the truck's view? | object yaw, 3D positions, camera | front-marker projection, mask centroids, depth at masks | Spatial457, Super-CLEVR-3D, GRiD-3D, 3DSRBench |
| C. Depth and size comparison | Which is closer to the camera? Which is physically larger (perspective trap)? | 3D positions, true sizes | depth pass at each mask; projected size vs spec size | CLEVR coords, Kubric depth, Infinigen depth |
| D. Occlusion reasoning | What is hidden behind the cube? Which object is partly occluded? | depth order from positions and camera | amodal vs visible mask ratio | Super-CLEVR-3D, Spatial457 L4 |
| E. Multi-view and viewpoint | Which object in view 2 is the red cube from view 1? | shared scene, two cameras | masks in both views | CLEVR-Object-Centric, clevr-mrt (idea only), 3DSRBench viewpoint split |
| F. Physical outcomes and dynamics | Which ball hits the blue cube? Will the tower fall? Which object is heavier? | PyBullet simulation from spec | per-frame mask centroids vs simulated states; contact frames | DynSuperCLEVR, Kubric MOVi, CLEVRER and ComPhy (design only), CoPhy (GPL, design only) |
| G. Change detection | What changed between the two images? | spec diff | masks of both renders; only the edited object differs | CLEVR-Change (design only) |
| H. Instrument reading in 3D | What does the gauge, thermometer, cylinder read? | meter spec | needle or liquid mask vs spec value (gauge_3d pattern) | gauge_3d, WACV gauge paper |
| I. Mirror and reflection reasoning | How many real objects? Left or right in the mirror? | object list, mirror plane | reflected masks by with/without differencing | SynMirror, MirrorVerse (GPL folder, design only) |
| J. Shadow and lighting reasoning | Where is the light? Which shadow is the cone's? | light and object positions | shadow masks by light on/off differencing | Shadow datasets |
| K. Text and labels on 3D surfaces | What is written on the curved label? Read the bent chart. | text or chart spec | marker registration plus OCR identity | Sim2Real Docs, our photoreal gate |
| L. Object tracking in video | Where is the ball under the cups at the end? | scripted motion plan | per-frame masks of the target and containers | CATER |
| M. Parts and attributes | What colour is the wheel of the bus? | part attributes in spec | part masks (needs per-part index) | Super-CLEVR |
| N. Arithmetic over scenes | Remove all red cubes; how many objects remain? | program on object list | same as A | CLEVR-Math |

## Top 5 additions, ranked

Scoring: value for separating frontier VLMs (V), ease given our Blender 4.2 worker and gauge_3d
patterns (E), licence safety (L). All five are proposed as our own code, borrowing designs only.

1. **spatial_3d: 3D orientation, occlusion and 6D relations (category B with D).**
   V high: Spatial457 shows GPT-4o at 37.01 on 6D spatial and 38.41 on collisions versus human
   79.94 and 81.82 (quotes in entry 4). E medium: CLEVR-like scene plus oriented CC0 models with a
   clear front, an object-index pass and a front-marker point per object. L safe: reimplement; the
   Spatial457 code has no licence, CLEVR's design is BSD; we must source our own CC0 models instead
   of CGPart. Gate: visible-pixel minimum per object, measured yaw from projected front marker
   within tolerance of spec, occlusion ratio from amodal vs visible masks.

2. **count_3d: counting under occlusion, clutter and texture (categories A and N).**
   V medium-high: counting past 6 to 10 objects with partial occlusion and camouflage textures is
   a known weak spot, and BYO-Eval and SPEC exist precisely to diagnose it (quotes in entries 19,
   22). E high: closest to gauge_3d; CLEVR's own 100-pixel visibility rule is already a gate
   (entry 1). Levels: object count, occlusion, ClevrTex-style CC0 textures, lighting. L safe: CLEVR
   BSD, ClevrTex BSD with CC0 materials, BYO-Eval MIT. Answer only counts objects whose visible
   fraction is above a high threshold; specs with any object inside the ambiguity band are
   resampled.

3. **meters_3d: instrument reading in 3D for clock, thermometer, measuring cylinder, dial meter (H).**
   V medium-high: our 2D meter families already separate models; 3D adds perspective, glass
   refraction, glare and parallax. E high: same pipeline as gauge_3d, reusing frozen 2D renders as
   textures and the object-index mask gate. L safe: all our own code; the WACV gauge repo has no
   licence, so we keep citing the paper only.

4. **physics_3d: physical outcomes from short clips or frame pairs (F).**
   V high: DynSuperCLEVR reports that large multimodal models struggle with 4D dynamics questions
   (entry 6); single-image variants (will the tower fall, which ball reaches the wall first) remain
   open even for frontier models. E medium-low: needs PyBullet in the worker, deterministic
   stepping, and multi-frame evaluation in our harness. L safe: Kubric Apache-2.0 and DynSuperCLEVR
   MIT may be adapted if needed, but Kubric pins Blender 2.93, so a small own PyBullet plus Blender
   4.2 loop is likely simpler. Gate: per-frame mask centroids vs simulated positions; collision
   frame from mask contact vs simulated contact.

5. **mirror_shadow: reflection and shadow reasoning (I and J).**
   V high: little prior QA work exists (the mirror datasets found target diffusion training, the
   shadow datasets target causal representation learning), so it adds a capability no current
   benchmark in our library covers. E medium: Cycles renders mirrors and shadows natively; the gate
   needs extra renders (with/without object or light) to get reflected and shadow masks, which
   multiplies cost by 2 to 4. L safe if written from scratch; do not copy the MirrorVerse
   BlenderProc folder (GPL).

Honourable mentions: change detection (G) is the cheapest to add once count_3d exists (two renders
of one spec family, answers from the diff), but needs multi-image prompts. Infinigen Indoors (BSD,
bpy 4.2.0) is the long-term route to photoreal rooms for A, B, C with exact masks; it is too heavy
for a first step. Text on 3D surfaces (K) extends our photoreal chart work but overlaps it.

## Repos with no licence (do not copy code)

- chuangg/CLEVRER (and it contains no generator)
- Seth-Park/RobustChangeCaptioning (CLEVR-Change)
- XingruiWang/Spatial457 (code; its dataset is Apache-2.0)
- XingruiWang/3D-Aware-VQA (wrapper; the superclevr-3D-question subrepo is MIT)
- wjpoom/SPEC (code; its dataset is Apache-2.0)
- christopher-beckham/clevr-mrt
- princeton-vl/infinigen-articulated (separate repo; main Infinigen repo is BSD)
- fuankarion/automatic-gauge-reading (WACV gauge paper)
- No code found at all: ComPhy generator, 3DSRBench, GRiD-3D, Shadow datasets

## Copyleft (do not copy into src/ without a licence decision)

- DLR-RM/BlenderProc (GPL-3.0)
- fabienbaradel/cophy (GPL-3.0)
- val-iisc/MirrorVerse, BlenderProc/reflection folder (BlenderProc fork, treat as GPL-3.0)

## Saved sources

All in `docs/sources/blender/` (README, LICENSE, paper abstract or full text per entry), plus the
existing `docs/sources/wacv_gauge.txt`. File names match the slugs used in the quotes above.
