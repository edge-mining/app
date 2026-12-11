"""Rule condition evaluator for YAML-based rules."""

import re
from enum import Enum
from typing import Any, Tuple, Union

from edge_mining.adapters.domain.policy.schemas import (
    LogicalGroupSchema,
    RuleConditionSchema,
    convert_conditions_to_schema,
)
from edge_mining.domain.policy.common import OperatorType
from edge_mining.domain.policy.value_objects import DecisionalContext


class RuleEvaluator:
    """Evaluates rule conditions against decisional context."""

    @staticmethod
    def evaluate_rule_conditions(
        context: DecisionalContext,
        conditions: Union[dict, RuleConditionSchema, LogicalGroupSchema],
    ) -> bool:
        """Evaluate rule conditions against the decisional context."""

        # Convert conditions to schema if they are in dict format
        if isinstance(conditions, dict):
            conditions = RuleEvaluator._convert_conditions_to_schema(conditions)

        if isinstance(conditions, RuleConditionSchema):
            return RuleEvaluator._evaluate_single_condition(context, conditions)
        elif isinstance(conditions, LogicalGroupSchema):
            return RuleEvaluator._evaluate_logical_group(context, conditions)
        else:
            raise ValueError(f"Unsupported condition type: {type(conditions)}")

    @staticmethod
    def _convert_conditions_to_schema(
        conditions: dict,
    ) -> Union[LogicalGroupSchema, RuleConditionSchema]:
        try:
            return convert_conditions_to_schema(conditions)
        except Exception as e:
            print(f"Error converting conditions to schema: {e}")
            raise

    @staticmethod
    def _evaluate_single_condition(context: DecisionalContext, condition: RuleConditionSchema) -> bool:
        """Evaluate a single condition."""
        try:
            # Get field value from context using dot notation
            field_value = RuleEvaluator._get_field_value(context, condition.field)

            if field_value is None:
                # Check if the root attribute is an optional field that is simply not configured
                root_field = condition.field.split(".")[0]
                root_value = getattr(context, root_field, None)
                if root_value is None:
                    # Optional data not available (e.g. no home_load profile configured) — skip silently
                    return False
                print(f"Field '{condition.field}' not found in context.")
                return False

            # Resolve comparison value: static value or dynamic value_ref
            if condition.value_ref is not None:
                compare_value = RuleEvaluator._get_field_value(context, condition.value_ref)
                if compare_value is None:
                    # Referenced field not available — condition cannot be evaluated
                    return False
            else:
                compare_value = condition.value

            # Apply operator
            return RuleEvaluator._apply_operator(field_value, condition.operator, compare_value)

        except Exception as e:
            print(f"Error evaluating condition '{condition.field}': {e}")
            return False

    @staticmethod
    def _evaluate_logical_group(context: DecisionalContext, group: LogicalGroupSchema) -> bool:
        """Evaluate a logical group (AND/OR/NOT)."""
        if group.all_of:
            # ALL conditions must be true (AND)
            return all(RuleEvaluator.evaluate_rule_conditions(context, cond) for cond in group.all_of)

        elif group.any_of:
            # ANY condition must be true (OR)
            return any(RuleEvaluator.evaluate_rule_conditions(context, cond) for cond in group.any_of)

        elif group.not_:
            # NOT condition
            return not RuleEvaluator.evaluate_rule_conditions(context, group.not_)

        return False

    @staticmethod
    def _get_field_value(context: DecisionalContext, field_path: str) -> Any:
        """Get value from DecisionalContext using dot notation.

        Supports:
        - Attribute access (dataclass fields, properties)
        - Dict key lookup (e.g. ``home_load.devices.boiler``)
        """
        parts = field_path.split(".")
        current = context

        for part in parts:
            if current is None:
                return None
            if isinstance(current, dict):
                current = current.get(part)
            elif hasattr(current, part):
                current = getattr(current, part)
            else:
                return None

        return current

    @staticmethod
    def _normalize_enums(field_value: Any, expected_value: Any) -> Tuple[Any, Any]:
        """Compare enum fields by their value, as rules hold plain values.

        An enum such as ``MinerStatus.ON`` becomes ``"on"``. When the field
        is a string enum, the comparison ignores case, so ``"ERROR"`` and
        ``"error"`` both match.
        """

        def plain(value: Any) -> Any:
            return value.value if isinstance(value, Enum) else value

        def lower(value: Any) -> Any:
            if isinstance(value, str):
                return value.lower()
            if isinstance(value, (list, tuple, set)):
                return [lower(plain(item)) for item in value]
            return value

        if not isinstance(field_value, Enum):
            return field_value, plain(expected_value)

        field_plain = plain(field_value)
        if isinstance(field_plain, str):
            return field_plain.lower(), lower(plain(expected_value))
        expected = plain(expected_value)
        if isinstance(expected, (list, tuple, set)):
            expected = [plain(item) for item in expected]
        return field_plain, expected

    @staticmethod
    def _apply_operator(field_value: Any, operator: OperatorType, expected_value: Any) -> bool:
        """Apply comparison operator."""
        field_value, expected_value = RuleEvaluator._normalize_enums(field_value, expected_value)
        try:
            if operator == OperatorType.EQ:
                return bool(field_value == expected_value)
            elif operator == OperatorType.NE:
                return bool(field_value != expected_value)
            elif operator == OperatorType.GT:
                return float(field_value) > float(expected_value)
            elif operator == OperatorType.GTE:
                return float(field_value) >= float(expected_value)
            elif operator == OperatorType.LT:
                return float(field_value) < float(expected_value)
            elif operator == OperatorType.LTE:
                return float(field_value) <= float(expected_value)
            elif operator == OperatorType.IN:
                return field_value in expected_value
            elif operator == OperatorType.NOT_IN:
                return field_value not in expected_value
            elif operator == OperatorType.CONTAINS:
                return str(expected_value) in str(field_value)
            elif operator == OperatorType.STARTS_WITH:
                return str(field_value).startswith(str(expected_value))
            elif operator == OperatorType.ENDS_WITH:
                return str(field_value).endswith(str(expected_value))
            elif operator == OperatorType.REGEX:
                return bool(re.match(str(expected_value), str(field_value)))
            else:
                raise ValueError(f"Unsupported operator: {operator}")

        except (ValueError, TypeError) as e:
            print(f"Error applying operator {operator}: {e}")
            return False
