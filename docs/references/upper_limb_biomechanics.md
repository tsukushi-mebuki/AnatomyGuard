# Upper Limb Biomechanics Reference Dossier

This dossier compiles primary clinical, biomechanical, and computer-graphics references used to calibrate AnatomyGuard's **upper limb & hand** specifications (`spec/rules/modules/upper_limb.yaml` and future `hand.yaml`).

---

## 1. Primary Reference Standards

| Code | Reference | Scope |
| :--- | :--- | :--- |
| **[ISB-2005]** | Wu et al. (2005), *"ISB recommendation on definitions of joint coordinate systems of various joints for the reporting of human joint motion—Part II: shoulder, elbow, wrist and hand"*, *Journal of Biomechanics*, 38(5), 981–992. DOI: `10.1016/j.jbiomech.2004.05.042` | Global biomechanics standard for thorax, clavicle, scapula, humerus, radius/ulna, wrist, and hand Joint Coordinate Systems (JCS). |
| **[JOA-2022]** | 日本整形外科学会・日本リハビリテーション医学会『関節可動域表示ならびに測定法（2022年4月改訂）』 | Official Japanese clinical ROM reference values for shoulder, scapula, elbow, forearm, wrist, thumb, and fingers. |
| **[SHR-LM]** | Ludewig & McClure et al. (3D scapular kinematics studies) | 3D scapulohumeral rhythm: plane-dependent setting phases, upward rotation, posterior tilting, and scapular external rotation. |
| **[AB-2015]** | Akhter & Black (2015), *"Pose-Conditioned Joint Angle Limits for 3D Human Pose Reconstruction"*, CVPR 2015. | Demonstrates why static independent joint bounds admit impossible poses and establishes pose-conditioned joint limits (shoulder/elbow). |
| **[DTM]** | Wrist Dart-Thrower's Motion (DTM) biomechanics literature | Non-rectangular oblique functional wrist envelope (radial-extension <-> ulnar-flexion along a ~30–45° oblique axis). |
| **[ELB-FA]** | Shaaban et al. (2008); Youm et al. (1979) | Elbow flexion angle (0° vs 90°) modulation of forearm pronation/supination ROM via biceps leverage and interosseous membrane tension. |
| **[LWH-2000]** | Lin, Wu, & Huang (2000), *"Modeling the Constraints of Human Hand Motion"*, IEEE HUMO 2000. | Formalizes Type I (static ROM) and Type II (intrafinger & interfinger coupling) hand constraints: `DIP ≈ (2/3) PIP` and MCP flexion–abduction coupling. |
| **[TENO]** | Clinical hand biomechanics & OpenSim Upper-Extremity / Hand Models | Multi-articular tendon tenodesis effect coupling wrist flexion/extension with active/passive finger flexion/extension limits. |

---

## 2. Clinical Reference ROM Summary ([JOA-2022])

### Shoulder Girdle & Glenohumeral Joint
* **Scapula**: Elevation `0–20°` (clinical active), Depression `0–10°` (note: dynamic rigging/extreme stretch allows wider hard bounds with upward rotation up to `~55–60°` and posterior tilt up to `~20–30°`).
* **Shoulder Flexion / Extension**: Flexion `0–180°`, Extension `0–50°`.
* **Shoulder Abduction / Adduction**: Abduction `0–180°`, Horizontal Flexion (adduction across chest) `0–135°`, Horizontal Extension `0–30°`.
* **Shoulder External / Internal Rotation**:
  * Arm at side (`0°` abduction): External `0–60°`, Internal `0–80°`.
  * Arm abducted (`90°` abduction, 2nd position): External increases up to `~90°`; clinical internal rotation is `70°` (AAOS / Norkin & White) to `70–80°` (JOA / Japanese PT standards). AnatomyGuard's `human_standard` uses `-75°` at `90°` abduction, while the `anime_stylized` preset relaxes this to `-90°` so straight-down dangling forearms are allowed.

### Elbow & Forearm
* **Elbow**: Flexion `0–145°`, Extension `0–5°` (hyperextension beyond `~10°` is pathological/dislocated).
* **Forearm** (measured at 90° elbow flexion, neutral thumb-up = `0°`): Pronation `0–90°`, Supination `0–90°`.

### Wrist
* **Palmar Flexion**: `0–90°`, **Dorsiflexion (Extension)**: `0–70°`.
* **Radial Deviation**: `0–25°`, **Ulnar Deviation**: `0–55°`.

### Thumb & Fingers (Digits 2–5)
* **Thumb**:
  * Radial abduction: `0–60°`, Palmar abduction: `0–90°`
  * MCP flexion: `0–60°`, extension: `0–10°`
  * IP flexion: `0–80°`, extension: `0–10°`
* **Index / Middle / Ring / Little Fingers (Digits 2–5)**:
  * MCP flexion: `0–90°`, hyperextension: `0–45°` (varies by finger and passive vs active)
  * PIP flexion: `0–100°`, extension: `0°`
  * DIP flexion: `0–80°`, extension: `0–10°`

---

## 3. High-Value Biomechanical Coupling Rules to Implement

These findings directly identify gaps in the v0.1.0 `upper_limb.yaml` MVP and guide the v0.2.0 deep-dive upgrade:

1. **Scapula 3D Kinematics (Upward Rotation + Posterior Tilt + Plane-Dependent Setting Phase)** [SHR-LM]
   * Add `posterior_tilt` axis to `scapula`.
   * Separate setting phases: abduction rhythm activates above `~30°`, whereas forward **flexion** rhythm activates above `~60°`.
   * Require posterior tilting during high overhead elevation (`> 100°`) to model realistic acromial clearance.

2. **Shoulder Rotation Envelope Dependent on Elevation Plane** [JOA-2022] [AB-2015]
   * At `0°` abduction (arm hanging at side), external rotation is tighter (`~60–70°`) than at `90°` abduction (`~90°`).
   * At high abduction (`> 90°`) and during shoulder extension (`< 0°`), internal/external rotation envelopes tighten sharply.
   * Add `horizontal_adduction` / cross-body constraints or 2D envelope checks (preventing arm-through-torso poses).

3. **Elbow Flexion Modulating Forearm Pronation/Supination** [ELB-FA]
   * Full elbow extension (`0°`) favors pronation and slightly narrows pure radioulnar supination compared to `90°` elbow flexion.

4. **Asymmetric Wrist Envelope (Dart-Thrower's Motion: DTM)** [DTM]
   * Replace the symmetric wrist flexion–deviation approximation with an **asymmetric 2D polygon / skewed envelope** evaluator (`polygon_envelope` or skewed `conditional_limit`):
     * Wide corridor along **dorsiflexion + radial deviation** and **palmar flexion + ulnar deviation**.
     * Tight corridor along **palmar flexion + radial deviation** and **dorsiflexion + ulnar deviation**.

5. **Dedicated Hand & Finger Module (`modules/hand.yaml`)** [JOA-2022] [LWH-2000] [TENO]
   * **Single-joint limits**: Thumb (CMC, MCP, IP) + Digits 2–5 (MCP flexion & abduction, PIP flexion, DIP flexion).
   * **Intrafinger PIP–DIP coupling**: `DIP ≈ (2/3) * PIP` (with tolerance band) — eliminates broken/clawed fingertip artifacts.
   * **MCP flexion–abduction lock**: As MCP flexes toward `90°` (closed fist), collateral ligaments tighten and finger spread (`abduction`) collapses toward `0°`.
   * **Interfinger enslaving (adjacent MCP coupling)**: Ring and middle/little fingers cannot diverge in extreme opposite directions at the MCP joint (intertendinous connections / juncturae tendinum).
   * **Tenodesis effect**: Extreme wrist palmar flexion (`> 60°`) limits full finger flexion (active insufficiency); extreme wrist dorsiflexion (`< -55°`) limits full simultaneous finger extension (passive flexor tension).

6. **Self-Collision Guard (Layer 2 Geometry Evaluator)** [Live2D/AI Pose Need]
   * Forward kinematics (segment lengths in normalized ratios) + simple capsule/ellipsoid torso & head collision check so arms/hands cannot clip through the ribcage or head even when all joint angles are individually valid.

---

## 4. Schema Enhancement Needed for Traceability

To keep AnatomyGuard academically auditable as an OSS standard, add an optional `references: list[str]` field to `joints` and `constraints` in `spec/schemas/ruleset.schema.json` so every anatomical threshold cites its primary source (e.g., `["JOA-2022", "ISB-2005"]`).
