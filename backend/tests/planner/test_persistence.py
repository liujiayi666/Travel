from app.agents.planner.persistence import checkpoint_serializer, normalize_postgres_dsn
from app.agents.planner.schemas import DurableTravelPreferences


def test_normalize_postgres_dsn_removes_sqlalchemy_driver() -> None:
    assert (
        normalize_postgres_dsn("postgresql+psycopg_async://travel:travel@localhost:5432/travel")
        == "postgresql://travel:travel@localhost:5432/travel"
    )


def test_checkpoint_serializer_round_trips_allowlisted_planner_state_types() -> None:
    serializer = checkpoint_serializer()
    value = DurableTravelPreferences(travelers=3)

    type_name, payload = serializer.dumps_typed(value)

    assert serializer.loads_typed((type_name, payload)) == value
