"""Example: Registering a custom constraint evaluator without modifying core code."""

from anatomy_guard import (
    ConstraintSpec,
    Pose,
    RuleSet,
    Violation,
    default_registry,
    validate,
)


class CustomTorqueLimitEvaluator:
    """Example custom evaluator checking if an extended heavy arm stays below a threshold."""

    constraint_type = "custom_reach_guard"

    def evaluate(
        self,
        pose: Pose,
        constraint: ConstraintSpec,
        side_prefix: str,
        ruleset: RuleSet,
    ) -> list[Violation]:
        params = constraint.extra_params()
        max_abduction = float(params["max_abduction"])
        joint = f"{side_prefix}shoulder"
        actual = pose.joints.get(joint, {}).get("abduction")
        if actual is None or actual <= max_abduction:
            return []
        return [
            Violation(
                rule_id=constraint.id,
                rule_type=self.constraint_type,
                severity=constraint.severity,
                joint=joint,
                axis="abduction",
                actual=actual,
                allowed_range=(0.0, max_abduction),
                suggested_value=max_abduction,
                message=(
                    f"{joint}.abduction = {actual:.1f} deg exceeds "
                    f"custom guard {max_abduction:.1f} deg."
                ),
                rationale=constraint.rationale,
            )
        ]


def main() -> None:
    registry = default_registry().with_evaluator(CustomTorqueLimitEvaluator())
    ruleset = RuleSet(
        id="custom_demo",
        constraints=(
            ConstraintSpec(
                id="armored_pauldron_clearance",
                type="custom_reach_guard",
                bilateral=True,
                severity="error",
                max_abduction=110.0,
                rationale="Heavy shoulder armor physically blocks abduction past 110 deg.",
            ),
        ),
    )

    pose = {"schema_version": "0.1.0", "joints": {"right_shoulder": {"abduction": 140.0}}}
    report = validate(pose, ruleset, registry=registry)
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
