"""Minimal Python API example for AnatomyGuard."""

from anatomy_guard import load_ruleset, validate


def main() -> None:
    ruleset = load_ruleset("human_standard")

    # Classic AI "dislocated palm" pose
    pose = {
        "schema_version": "0.1.0",
        "pose_id": "demo_dislocated_palm",
        "joints": {
            "right_scapula": {"upward_rotation": 30.0},
            "right_shoulder": {"abduction": 90.0, "axial_rotation": -50.0},
            "right_elbow": {"flexion": 90.0},
            "right_forearm": {"pronation": -80.0},
        },
    }

    report = validate(pose, ruleset)
    print(f"Status: {report.status} (passed={report.passed})")
    for v in report.violations:
        print(f"  - [{v.severity}] {v.rule_id}: {v.message}")
        print(f"    Rationale: {v.rationale}")
        print(f"    Suggested value: {v.suggested_value} deg")

    print("\nSuggested corrected pose joints:")
    print(report.suggested_pose)


if __name__ == "__main__":
    main()
