# Spine, Neck, and Lower Limb Biomechanics Reference Dossier

This dossier compiles primary clinical and biomechanical references used to calibrate AnatomyGuard's **spine/neck** (`spec/rules/modules/spine_neck.yaml`) and **lower-limb** (`spec/rules/modules/lower_limb.yaml`) specifications.

---

## 1. Primary Reference Standards

| Code | Reference | Scope |
| :--- | :--- | :--- |
| **[ISB-2002]** | Wu et al. (2002), *"ISB recommendation on definitions of joint coordinate system of various joints for the reporting of human joint motion—Part I: ankle, hip, and spine"*, *Journal of Biomechanics*, 35(4), 543–548. | Global biomechanics standard for pelvis, hip, ankle/foot, and spinal Joint Coordinate Systems (JCS). |
| **[JOA-2022]** | 日本整形外科学会・日本リハビリテーション医学会・日本足の外科学会『関節可動域表示ならびに測定法（2022年4月改訂・6月修正版）』 | Official Japanese clinical ROM standards including the 2022 ankle/foot terminology revision (`dorsiflexion`/`plantarflexion`, `inversion`/`eversion`). |
| **[SPINE-KIN]** | White & Panjabi (1990), *Clinical Biomechanics of the Spine*; regional facet-joint kinematics & lumbopelvic rhythm literature. | Regional spinal mobility: minimal lumbar axial rotation (~10–15° due to sagittal facet orientation) vs dominant thoracic axial rotation (~35–40°), and lumbopelvic coupling during trunk flexion. |
| **[SHM]** | Knee Screw-Home Mechanism biomechanics literature | Obligatory tibial locking near full extension (0°–20° flexion) preventing axial rotation, vs increased tibial rotation laxity peaking near 90° flexion (~30–40° total, external > internal). |
| **[BIART]** | Lower-limb biarticular muscle biomechanics (Hamstrings, Rectus Femoris, Gastrocnemius / Silfverskiöld) | Multi-articular passive insufficiency coupling: knee extension narrows hip flexion (SLR) and ankle dorsiflexion (gastrocnemius); hip extension narrows knee flexion (rectus femoris). |

---

## 2. Clinical Reference ROM Summary ([JOA-2022])

* **Neck (Cervical Spine)**: Flexion `0–60°`, Extension `0–50°`, Lateral Bending `0–50°` (L/R), Axial Rotation `0–60°` (L/R; combined stretch up to `~80°`).
* **Thoracolumbar Spine**: Flexion `0–45°`, Extension `0–30°`, Lateral Bending `0–50°` (L/R), Axial Rotation `0–40°` (L/R).
* **Hip**: Flexion `0–125°` (knee flexed), Extension `0–15°`, Abduction `0–45°`, Adduction `0–20°`, External Rotation `0–45°`, Internal Rotation `0–45°`.
* **Knee**: Flexion `0–130°` (passive full squat/seiza up to `~150°`), Extension `0°`.
* **Ankle & Foot (2022 revised terminology)**: Dorsiflexion `0–20°` (up to `~30°` with knee flexed), Plantarflexion `0–45°` (up to `~60°` pointe), Inversion `0–30°`, Eversion `0–20°`.

---

## 3. Key Multi-Joint Constraints Modeled

1. **Regional Spine Decomposition**: Separate `lumbar_spine` (tight axial rotation `±15°`) and `thoracic_spine` (primary torso twist `±40°`), bounded by combined thoracolumbar flexion and rotation sums plus lumbopelvic rhythm.
2. **Knee Screw-Home Rotation Lock**: Locks tibial axial rotation near `0°` at full knee extension while unlocking physiological rotation toward `90°` flexion.
3. **Biarticular Posterior/Anterior Chain Constraints**:
   * **Hamstrings**: Extended knee (`0°`) restricts hip flexion to `~95°`; flexing the knee (`≥60°`) unlocks full `135°` hip flexion.
   * **Rectus Femoris**: Extended hip (`<0°`) restricts maximal knee flexion.
   * **Gastrocnemius**: Extended knee (`0°`) restricts ankle dorsiflexion (`~22°`); flexed knee (`≥60°`) unlocks `30°`.
4. **Hip Deep-Flexion FAI Limit**: Deep hip flexion (`>90°`) restricts hip internal rotation due to femoroacetabular clearance.
5. **Ankle Asymmetric 2D Envelope**: Tall mortise geometry narrows inversion/eversion during high dorsiflexion and restricts eversion during deep plantarflexion.
