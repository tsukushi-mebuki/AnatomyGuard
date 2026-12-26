---
name: Pose Edge Case / Anatomical Rule Feedback
about: Report a dislocated pose that passed validation, or a natural pose that falsely failed.
title: "[Pose Case] "
labels: ["anatomy-rule", "golden-test"]
---

## Summary
Briefly describe the pose and why the current validation result is unexpected.

- **Expected outcome**: `pass` / `warn` / `fail`
- **Actual outcome**: `pass` / `warn` / `fail`
- **Ruleset used**: `human_standard` (or custom)

## Pose JSON
```json
{
  "schema_version": "0.1.0",
  "units": "deg",
  "joints": {
    "right_shoulder": { "abduction": 90.0, "axial_rotation": 0.0 }
  }
}
```

## Anatomical / Visual Rationale
Explain the biomechanical or rigging reason (reference diagrams or screenshots are welcome).
